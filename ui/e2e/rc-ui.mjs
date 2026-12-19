// End-to-end acceptance: build the RC circuit from a blank project through the UI,
// run real ngspice AC and transient analyses, modify the circuit, rerun, and export CSV.
// Usage: start the service (python -m workbench serve) with a built UI, then
//   node e2e/rc-ui.mjs [baseUrl] [screenshotDir]
import { createRequire } from "node:module";
import fs from "node:fs";
const require = createRequire(import.meta.url);
const { chromium } = require("playwright");

const BASE = process.argv[2] || "http://127.0.0.1:8765";
const SHOTS = process.argv[3] || "";
const results = [];
const check = (name, ok, detail = "") => {
  results.push({ name, ok, detail });
  console.log(`${ok ? "PASS" : "FAIL"}  ${name}${detail ? "  — " + detail : ""}`);
};

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: Number(process.env.E2E_WIDTH || 1400), height: 900 }, deviceScaleFactor: SHOTS ? 2 : 1 });
const errors = [];
page.on("pageerror", (e) => errors.push(String(e)));
const shot = async (name) => { if (SHOTS) { fs.mkdirSync(SHOTS, { recursive: true }); await page.screenshot({ path: `${SHOTS}/${name}.png` }); } };
const tid = (id) => page.getByTestId(id);
// E2E_IN_PAGE=1 (browser edition, scripts/build_web.sh): the API lives inside the page, so
// API reads go through the page's own fetch instead of a separate HTTP request.
const apiGet = async (url) => {
  if (!process.env.E2E_IN_PAGE) return page.request.get(url);
  const path = url.startsWith(BASE) ? url.slice(BASE.length) : url;
  const r = await page.evaluate(async (u) => { const res = await fetch(u); return { status: res.status, text: await res.text() }; }, path);
  return { status: () => r.status, ok: () => r.status < 400, text: async () => r.text, json: async () => JSON.parse(r.text) };
};

try {
  await page.goto(BASE + "/#/projects");
  await tid("new-name").fill("RC built in the UI");
  await tid("new-project").click();
  await tid("schematic").waitFor();

  // grid unit -> screen point (initial view: translate 200,200 scale 1.4, 10 px per unit)
  // Re-measure the canvas before every click: panels around it can change size as the design changes.
  const place = async (kind, gx, gy, expectTag) => {
    await tid(`place-${kind}`).click();
    await page.locator(".canvas-hint", { hasText: "Click to place" }).waitFor({ timeout: 5000 });
    const box = await tid("schematic").boundingBox();
    await page.mouse.click(box.x + 200 + gx * 14, box.y + 200 + gy * 14);
    try {
      await tid(`comp-${expectTag}`).waitFor({ timeout: 5000 });
    } catch {
      const tags = await page.locator('[data-testid^="comp-"]').evaluateAll((els) => els.map((e) => e.getAttribute("data-testid")));
      const hint = await page.locator(".canvas-hint").innerText();
      throw new Error(`Placing ${kind} at (${gx},${gy}) did not create ${expectTag}. Canvas box ${JSON.stringify(box)}; parts ${tags.join(", ")}; hint "${hint}"`);
    }
  };

  await place("V", 0, 0, "V1");
  await place("R", 6, -6, "R1");
  await place("C", 12, 0, "C1");
  await page.getByRole("button", { name: "Rotate" }).click(); // rotate C1 vertical (selected after placement)
  await place("GND", 0, 8, "GND1");
  await place("GND", 12, 8, "GND2");
  await place("NET", 12, -8, "net1");

  const wire = async (a, b) => { await tid(`port-${a}`).click(); await tid(`port-${b}`).click(); };
  await wire("V1-p", "R1-p");
  await wire("R1-n", "C1-p");
  await wire("C1-n", "GND2-g");
  await wire("V1-n", "GND1-g");
  await wire("net1-t", "C1-p");

  // values through the inspector
  await tid("comp-R1").click();
  await tid("insp-resistance").fill("1k");
  await tid("comp-C1").click();
  await tid("insp-capacitance").fill("100n");
  await tid("comp-net1").click({ position: { x: 8, y: 8 } });
  await tid("insp-name").fill("out");
  await page.waitForTimeout(900); // validation + autosave debounce

  const diagText = await tid("diagnostics").innerText();
  check("Schematic has no errors", diagText.includes("0 errors"), diagText.split("\n")[0]);
  await page.locator("details.netlist-preview summary").click();
  const netlist = await tid("netlist").innerText();
  check("Netlist has R1 in→out, C1 out→0", /R1 \S+ out 1000/.test(netlist) && /C1 out 0 1e-07/.test(netlist), netlist.replace(/\n/g, " | "));
  await shot("01-design");

  // AC analysis
  await tid("tab-simulate").click();
  await tid("add-ac").click();
  await tid("ac-points").fill("200");
  await tid("ac-fstart").fill("10");
  await tid("ac-fstop").fill("1meg");
  await tid("add-measurement").click();
  await tid("meas-signal-0").selectOption("v(out)");
  await tid("meas-expected-0").fill("1591.549");
  await page.waitForTimeout(200);
  await tid("run-btn").click();
  await page.waitForFunction(() => /succeeded|failed|timeout|cancelled|partial/.test(document.querySelector('[data-testid="run-state"]')?.textContent || ""), null, { timeout: 30000 });
  const acState = await tid("run-state").innerText();
  check("AC run succeeded", acState === "succeeded", acState);

  const pid = (await page.evaluate(() => location.hash)).match(/p\/([^/]+)/)[1];
  const runsJson = await (await apiGet(`${BASE}/api/projects/${pid}/runs`)).json();
  const ac = runsJson.find((r) => r.analysis_kind === "ac");
  const fc = ac.measurements[0].value;
  const fcErr = (fc - 1591.549) / 1591.549 * 100;
  check("Cutoff within 2% of 1.592 kHz", Math.abs(fcErr) < 2, `${fc.toFixed(3)} Hz (${fcErr.toFixed(4)} %)`);
  await shot("02-simulate-ac");

  // Transient
  await tid("add-tran").click();
  await tid("tran-tstep").fill("100n");
  await tid("tran-tstop").fill("1m");
  await tid("tran-tmax").fill("100n");
  await tid("add-measurement").click();
  await tid("meas-signal-0").selectOption("v(out)");
  await tid("meas-expected-0").fill("100e-6");
  await page.waitForTimeout(200);
  await tid("run-btn").click();
  await page.waitForFunction(() => /succeeded|failed|timeout|cancelled|partial/.test(document.querySelector('[data-testid="run-state"]')?.textContent || "") &&
    document.querySelector('[data-testid="run-status"]')?.textContent?.includes("Time") !== undefined, null, { timeout: 30000 });
  await page.waitForTimeout(400);
  const runs2 = await (await apiGet(`${BASE}/api/projects/${pid}/runs`)).json();
  const tr = runs2.find((r) => r.analysis_kind === "tran");
  const tau = tr?.measurements?.[0]?.value;
  const tauErr = (tau - 100e-6) / 100e-6 * 100;
  check("Transient run succeeded", tr?.status === "succeeded", tr?.status);
  check("Time constant within 2% of 100 µs", Math.abs(tauErr) < 2, `${(tau * 1e6).toFixed(4)} µs (${tauErr.toFixed(4)} %)`);

  // Results screen
  await tid("view-results").click();
  await tid("plot").waitFor();
  const pb = await tid("plot").boundingBox();
  await page.mouse.click(pb.x + pb.width * 0.3, pb.y + pb.height * 0.5);
  await shot("03-results-tran");
  check("Results show measurement table", (await tid("results-measurements").innerText()).includes("PASS"));

  // Reports: CSV and manifest
  await tid("tab-reports").click();
  const href = await tid("csv-link").getAttribute("href");
  const csv = await (await apiGet(BASE + href)).text();
  check("CSV export downloads", csv.startsWith("time [s],") || csv.startsWith("frequency [Hz],"), csv.split("\n")[0]);
  const man = await (await apiGet(`${BASE}/api/projects/${pid}/runs/${tr.run_id}/artifact/manifest`)).json();
  check("Run manifest stored", man.solver.version.startsWith("ngspice") && !!man.inputs.deck_sha256 && man.status === "succeeded",
    `${man.solver.version}, revision ${man.design_revision}`);
  await shot("04-reports");

  // Modify the circuit and rerun: R1 = 2k -> fc halves
  await tid("tab-design").click();
  await tid("comp-R1").click();
  await tid("insp-resistance").fill("2k");
  await page.waitForTimeout(900);
  await tid("tab-simulate").click();
  await tid("analysis-ac").click();
  await tid("run-btn").click();
  await page.waitForFunction(() => /succeeded|failed/.test(document.querySelector('[data-testid="run-state"]')?.textContent || ""), null, { timeout: 30000 });
  await page.waitForTimeout(300);
  const runs3 = await (await apiGet(`${BASE}/api/projects/${pid}/runs`)).json();
  const ac2 = runs3.filter((r) => r.analysis_kind === "ac")[0];
  check("Modified circuit reruns (R1 = 2 kΩ → ~795.8 Hz)", Math.abs(ac2.measurements[0].value - 795.77) / 795.77 < 0.02 && ac2.design_revision > ac.design_revision,
    `${ac2.measurements[0].value.toFixed(3)} Hz at revision ${ac2.design_revision} (was ${ac.design_revision})`);

  // Results: compare the two AC runs
  await tid("tab-results").click();
  await shot("05-results-ac");

  // Reopen after reload
  await page.reload();
  await tid("tab-design").click();
  await tid("comp-R1").click();
  check("Project reopens with saved edit", (await tid("insp-resistance").inputValue()) === "2k");
  check("No uncaught page errors", errors.length === 0, errors.join("; "));
} catch (e) {
  check("E2E script completed", false, String(e));
  await shot("zz-failure");
} finally {
  await browser.close();
}
const failed = results.filter((r) => !r.ok).length;
console.log(`\n${results.length - failed} passed, ${failed} failed`);
fs.writeFileSync(process.env.E2E_JSON || "e2e-results.json", JSON.stringify(results, null, 2));
process.exit(failed ? 1 : 0);
