// End-to-end acceptance for Arduino Leonardo design support, driven through the UI:
//  1. Module project: LED on D9 and an I²C sensor on SDA/D2 + SCL/D3, wired in the schematic editor; the board view,
//     schematic highlight, PCB pads and exported sketch agree on all three connections.
//  2. D4 and A6 used for incompatible functions: conflict reported on the shared signal and linked to it.
//  3. Leonardo-compatible PCB from the template: edit, save, reload, check persistence, DRC, and verify the exported
//     manufacturing files against the layout.
// Usage: start the service with a built UI, then  node e2e/leonardo-ui.mjs [baseUrl] [screenshotDir]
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
const page = await browser.newPage({ viewport: { width: 1500, height: 980 }, deviceScaleFactor: SHOTS ? 2 : 1, acceptDownloads: true });
const errors = [];
page.on("pageerror", (e) => errors.push(String(e)));
const shot = async (name) => { if (SHOTS) { fs.mkdirSync(SHOTS, { recursive: true }); await page.screenshot({ path: `${SHOTS}/${name}.png` }); } };
const tid = (id) => page.getByTestId(id);
const settle = async () => { await page.waitForTimeout(250); await page.locator("[data-testid=save-state]", { hasText: /Saved|Revision/ }).waitFor({ timeout: 8000 }); await page.waitForTimeout(450); };
const hasClass = async (loc, cls) => ((await loc.getAttribute("class")) || "").split(/\s+/).includes(cls);
const download = async (testId) => {
  const [dl] = await Promise.all([page.waitForEvent("download"), tid(testId).click()]);
  const p = await dl.path();
  return { name: dl.suggestedFilename(), text: fs.readFileSync(p, "utf8"), bytes: fs.readFileSync(p) };
};

async function placePart(partId, fx, fy) {
  await tid("place-part").selectOption(partId);
  await page.locator(".canvas-hint", { hasText: "Click to place" }).waitFor({ timeout: 5000 });
  const box = await tid("schematic").boundingBox();
  await page.mouse.click(box.x + box.width * fx, box.y + box.height * fy);
  await page.waitForTimeout(120);
}
async function placeKind(kind, fx, fy) {
  await tid(`place-${kind}`).click();
  const box = await tid("schematic").boundingBox();
  await page.mouse.click(box.x + box.width * fx, box.y + box.height * fy);
  await page.waitForTimeout(120);
}
async function connect(a, b) {
  await tid(`port-${a}`).click({ force: true });
  await tid(`port-${b}`).click({ force: true });
  await page.waitForTimeout(80);
}

try {
  // ------------------------------------------------------------------ 1. module project
  await page.goto(BASE + "/#/projects");
  await tid("board-picker").locator("option").first().waitFor({ state: "attached" });
  check("Board picker offers Arduino Leonardo", (await tid("board-picker").textContent()).includes("Arduino Leonardo"));
  await tid("board-name").fill("Leonardo LED and sensor");
  await tid("template-leonardo_module").click();
  await tid("schematic").waitFor();
  await tid("comp-A1").waitFor();
  check("Module project opens with a Leonardo symbol", (await page.locator("[data-testid^=port-A1-]").count()) >= 38,
    `${await page.locator("[data-testid^=port-A1-]").count()} pins`);
  // zoom out so there is room beside the board symbol
  await tid("schematic").click({ position: { x: 5, y: 5 } });
  await page.keyboard.press("-"); await page.keyboard.press("-");
  await placeKind("R", 0.78, 0.25);
  await placePart("LED", 0.9, 0.25);
  await placePart("I2C_SENSOR_5V", 0.85, 0.6);
  await connect("A1-D9", "R1-p");
  await connect("R1-n", "LED1-a");
  await connect("LED1-k", "A1-GND");
  await connect("A1-SDA", "U1-SDA");
  await connect("A1-D3", "U1-SCL");
  await connect("A1-5V", "U1-VIN");
  await connect("A1-GND", "U1-GND");
  await settle();
  const d1 = await tid("diagnostics").innerText();
  check("Wiring checks pass for LED + I²C sensor", /0 errors/.test(d1), d1.split("\n")[0]);
  await shot("leo-01-schematic");

  // board view
  await tid("tab-board").click();
  await tid("boardview").waitFor();
  await page.waitForTimeout(400);
  await tid("pad-J_DH.9").click();
  const n9 = await tid("pin-net").innerText(), c9 = await tid("pin-connected").innerText();
  check("Board view: D9 pin is on net D9 and connects to the LED resistor", n9 === "D9" && c9.includes("R1.p"), `${n9}: ${c9}`);
  check("Board view: D9 is marked used", await hasClass(tid("pad-J_DH.9"), "used"));
  await tid("pad-J_DH.2").click();
  const alias = await tid("pin-aliases").innerText(), n2 = await tid("pin-net").innerText(), c2 = await tid("pin-connected").innerText();
  check("Board view: SDA header position is signal D2 (aliases D2, SDA)", alias.includes("D2") && alias.includes("SDA") && n2 === "D2" && c2.includes("U1.SDA"), `${alias}; ${n2}; ${c2}`);
  check("Board view: both D2 pads highlight", await hasClass(tid("pad-J_DL.6"), "sel") && await hasClass(tid("pad-J_DH.2"), "sel"));
  const fns = await tid("pin-functions").innerText();
  check("Inspector lists D2 functions incl. I²C SDA and interrupt", fns.includes("I²C SDA") && fns.includes("External interrupt"), fns);
  await shot("leo-02-board-sda");
  // schematic shows the same selection
  await tid("tab-design").click();
  await tid("schematic").waitFor();
  check("Schematic: D2 and SDA ports of the Leonardo highlight", await hasClass(tid("port-A1-D2"), "hl") && await hasClass(tid("port-A1-SDA"), "hl")
    && await hasClass(tid("port-U1-SDA"), "hl"));
  await shot("leo-03-schematic-highlight");
  // PCB pads
  await tid("tab-pcb").click();
  await tid("pcbview").waitFor();
  await page.waitForTimeout(300);
  check("PCB: shield pads for D2 (digital header and SDA position) highlight",
    await hasClass(tid("pcbpad-A1-J_DL.6").locator("rect,circle").first(), "hl") && await hasClass(tid("pcbpad-A1-J_DH.2").locator("rect,circle").first(), "hl"));
  check("PCB: shield pads carry the schematic nets", (await tid("pcbpad-A1-J_DH.9").getAttribute("data-net")) === "D9"
    && (await tid("pcbpad-A1-J_DH.1").getAttribute("data-net")) === "D3");
  // board view filters
  await tid("tab-board").click();
  await tid("filter-pwm").click();
  const pwmOn = [];
  for (const pad of ["J_DL.5", "J_DL.3", "J_DL.2", "J_DH.9", "J_DH.8", "J_DH.7", "J_DH.5"]) pwmOn.push(!(await hasClass(tid(`pad-${pad}`), "dim")));
  const nonPwmDim = await hasClass(tid("pad-J_DL.4"), "dim") && await hasClass(tid("pad-J_AN.1"), "dim");
  check("PWM filter shows D3, D5, D6, D9, D10, D11, D13 and dims the rest", pwmOn.every(Boolean) && nonPwmDim);
  await tid("filter-pwm").click();
  await tid("filter-spi").click();
  check("SPI filter points at the ICSP header", !(await hasClass(tid("pad-J_ICSP.1"), "dim")) && await hasClass(tid("pad-J_DH.7"), "dim"));
  await tid("filter-spi").click();
  // sketch
  await tid("tab-firmware").click();
  await tid("sketch-text").waitFor();
  await page.waitForTimeout(300);
  const sk = await tid("sketch-text").inputValue();
  check("Sketch: LED constant is pin 9", /const uint8_t LED1_PIN = 9;/.test(sk));
  check("Sketch: wiring table matches D9, SDA = D2, SCL = D3",
    sk.includes("LED1.A -> D9 (PB5)") && sk.includes("U1.SDA -> SDA = D2 (PD1)") && sk.includes("U1.SCL -> D3 (PD0)") && sk.includes("Wire.begin();"));
  const ino = await download("export-ino");
  check("Exported .ino equals the editor text", ino.name === "Leonardo_LED_and_sensor.ino" && ino.text === sk, ino.name);
  await shot("leo-04-firmware");
  const pdf = await download("export-pdf"), bom = await download("export-bom");
  check("Schematic PDF and BOM CSV export", pdf.bytes.subarray(0, 8).toString() === "%PDF-1.4" && bom.text.includes("Arduino Leonardo") && bom.text.includes("LED1"));

  // ------------------------------------------------------------------ 2. alias conflict D4 / A6
  await tid("tab-design").click();
  await tid("schematic").waitFor();
  await placeKind("R", 0.78, 0.82);
  await placePart("LED", 0.9, 0.82);
  await placePart("POT_10K", 0.08, 0.85);
  await connect("A1-D4", "R2-p");
  await connect("R2-n", "LED2-a");
  await connect("LED2-k", "A1-GND");
  await connect("A1-A6", "RV1-W");
  await settle();
  await tid("diag-alias_conflict").waitFor({ timeout: 6000 });
  const conflict = await tid("diag-alias_conflict").innerText();
  check("D4/A6 conflict is reported on the shared signal", /D4\/A6 \(PD4\)/.test(conflict) && conflict.includes("digital output via D4") && conflict.includes("analog input via A6"), conflict);
  await tid("diag-alias_conflict").click();
  check("Clicking the issue highlights the D4 and A6 ports", await hasClass(tid("port-A1-D4"), "hl") && await hasClass(tid("port-A1-A6"), "hl"));
  await shot("leo-05-conflict");
  await tid("tab-board").click();
  await page.waitForTimeout(300);
  check("Board view marks the D4 pad as a conflict", await hasClass(tid("pad-J_DL.4"), "conflict"));

  // ------------------------------------------------------------------ 3. Leonardo-compatible PCB
  await tid("tab-projects").click();
  await tid("board-name").fill("Leo PCB e2e");
  await tid("template-leonardo_pcb").click();
  await tid("schematic").waitFor();
  await page.waitForTimeout(600);
  const d3 = await tid("diagnostics").innerText();
  check("Reference design passes the electrical checks", /0 errors/.test(d3), d3.split("\n")[0]);
  await shot("leo-06-reference-schematic");
  await tid("tab-pcb").click();
  await tid("pcbview").waitFor();
  await page.waitForTimeout(600);
  const drc0 = await page.locator(".diagnostics").innerText();
  check("Reference PCB: DRC has no errors", /0 errors/.test(drc0), drc0.split("\n").slice(0, 2).join(" "));
  await shot("leo-07-pcb");
  // move and rotate C1 with the inspector, rotate U3 with the keyboard, edit the outline
  await tid("fp-C1").click({ force: true });
  await tid("fp-x").fill("24.5");
  await tid("fp-rot").selectOption("90");
  await tid("fp-U3").click({ force: true });
  await page.keyboard.press("r");
  await tid("tool-outline").click();
  const vtx = tid("vertex-1");
  const vb = await vtx.boundingBox();
  await page.mouse.move(vb.x + vb.width / 2, vb.y + vb.height / 2);
  await page.mouse.down();
  await page.mouse.move(vb.x + vb.width / 2 - 8, vb.y + vb.height / 2, { steps: 4 });
  await page.mouse.up();
  await settle();
  const before = await page.evaluate(async () => {
    const pid = location.hash.match(/p\/([a-z]+_[0-9a-f]{10})/)[1];
    const b = await (await fetch(`/api/projects/${pid}/board`)).json();
    const p = await (await fetch(`/api/projects/${pid}`)).json();
    return { pid, nets: b.port_net, pcb: p.design.pcb };
  });
  await page.reload();
  await tid("pcbview").waitFor();
  await page.waitForTimeout(800);
  const after = await page.evaluate(async (pid) => {
    const b = await (await fetch(`/api/projects/${pid}/board`)).json();
    const p = await (await fetch(`/api/projects/${pid}`)).json();
    return { nets: b.port_net, pcb: p.design.pcb, summary: b.pcb.summary, drc: b.pcb.diagnostics };
  }, before.pid);
  const c1 = after.pcb.footprints.find((f) => f.x === 24.5 && f.rotation === 90);
  check("Reopened PCB keeps the C1 move and rotation", !!c1);
  check("Reopened PCB keeps the edited outline", JSON.stringify(after.pcb.outline) === JSON.stringify(before.pcb.outline) && after.pcb.outline[1][0] !== 66.04,
    `vertex 2 x = ${after.pcb.outline[1][0]}`);
  check("Reopened project keeps every net assignment", JSON.stringify(after.nets) === JSON.stringify(before.nets), `${Object.keys(after.nets).length} pins`);
  check("Reopened PCB keeps footprint orientation and geometry", JSON.stringify(after.pcb) === JSON.stringify(before.pcb));
  const errs = after.drc.filter((x) => x.severity === "error");
  check("DRC after the edits and reopen has no errors", errs.length === 0, errs.length ? errs.map((x) => x.message).join("; ") : `${after.summary.unrouted} unrouted (warning)`);
  await tid("verify-files").click();
  await tid("verify-result").waitFor();
  const vr = await tid("verify-result").innerText();
  check("Exported Gerber and drill files match the layout", vr.includes("All files match the layout."), vr.split("\n")[0]);
  const z = await download("export-gerbers");
  check("Manufacturing ZIP downloads", z.bytes.subarray(0, 2).toString() === "PK" && z.bytes.length > 2000, `${z.name}, ${z.bytes.length} bytes`);
  await shot("leo-08-pcb-verified");
  await tid("tab-board").click();
  await tid("boardview").waitFor();
  check("Board view marks geometry status", (await tid("geometry-status").innerText()).includes("Board geometry"));
  check("No uncaught page errors", errors.length === 0, errors.join(" | "));
} catch (e) {
  check("Unexpected failure", false, String(e?.stack || e));
  await shot("leo-failure");
} finally {
  await browser.close();
}
const failed = results.filter((r) => !r.ok).length;
console.log(`${results.length - failed} passed, ${failed} failed`);
process.exit(failed ? 1 : 0);
