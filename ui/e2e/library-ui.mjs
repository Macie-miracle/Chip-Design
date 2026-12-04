// End-to-end acceptance for the engineering Library: browse and filter the catalog, inspect a flagship laptop,
// follow a BOM line into the 3D view, schematic and drawings, copy it to a project, move a mounting hole,
// swap the GPU, review the impact flags, and take the project from Draft to an approved release.
// Usage: start the service (python -m workbench serve) with a built UI, then
//   node e2e/library-ui.mjs [baseUrl] [screenshotDir]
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
const page = await browser.newPage({ viewport: { width: Number(process.env.E2E_WIDTH || 1400), height: 950 }, deviceScaleFactor: SHOTS ? 2 : 1 });
const errors = [];
page.on("pageerror", (e) => errors.push(String(e)));
const shot = async (name) => { if (SHOTS) { fs.mkdirSync(SHOTS, { recursive: true }); await page.screenshot({ path: `${SHOTS}/${name}.png` }); } };
const tid = (id) => page.getByTestId(id);
const api = (path) => page.evaluate(async (p) => (await fetch(p)).json(), path);
const PID = "lenovo-legion-9i-gen10";

try {
  // Browse
  await page.goto(BASE + "/#/library");
  await tid("lib-table").waitFor();
  const total = await tid("lib-count").textContent();
  check("Catalog lists products", /of (\d+) products/.test(total) && Number(total.match(/of (\d+)/)[1]) >= 25, total);
  await tid("lib-search").fill("5090 thermal");
  await page.waitForTimeout(150);
  const hits = await page.locator("[data-testid^=row-]").count();
  check("Search “5090 thermal” finds RTX 5090 products", hits > 0, `${hits} rows`);
  await tid("lib-search").fill("");
  await tid("filter-brand").selectOption("Lenovo");
  const lenovo = await page.locator("[data-testid^=row-]").count();
  check("Brand filter narrows the list", lenovo > 0 && lenovo < Number(total.match(/of (\d+)/)[1]), `${lenovo} Lenovo products`);
  await tid("view-cards").click();
  check("Card view renders", await tid("lib-cards").isVisible());
  await shot("library-catalog");

  // Inspect
  await tid(`card-${PID}`).click();
  await tid("product-title").waitFor();
  const skuCount = await tid("sku-select").locator("option").count();
  check("Model has several SKUs", skuCount >= 3, `${skuCount} SKUs`);
  await tid("identifiers").waitFor();
  await shot("library-product");
  await tid("ptab-assembly").click();
  await tid("viewer3d").first().waitFor();
  check("3D assembly renders", (await page.locator(".viewer3d polygon").count()) > 50);

  // BOM line -> 3D, schematic, drawings
  await tid("ptab-bom").click();
  await tid("bom-nv-rtx5090-laptop").click();
  const links = await tid("bom-links").textContent();
  check("BOM line shows its schematic designators", /U2/.test(links), links.slice(0, 90));
  check("BOM line highlights the part in 3D", (await page.locator('.linkbar-3d polygon[stroke="#b26a00"]').count()) > 0);
  await shot("library-bom");
  await tid("ptab-schematics").click();
  await page.locator(".svgpane svg").first().waitFor();
  await page.waitForTimeout(300);
  check("Same part is highlighted in the schematic", (await page.locator(".svgpane .hl").count()) > 0);
  await tid("ptab-drawings").click();
  await page.locator(".svgpane svg").first().waitFor();
  await page.waitForTimeout(300);
  check("Same part is highlighted in the 2D drawing", (await page.locator(".svgpane .hl").count()) > 0);

  // Copy to Project
  await tid("ptab-overview").click();
  await tid("copy-product").click();
  await tid("copy-dialog").waitFor();
  await tid("copy-preview").waitFor();
  await tid("scope-assembly").click();
  await tid("pick-cooling").check();
  await page.waitForTimeout(500);
  const deps = await tid("copy-deps").textContent();
  check("Copying the cooling assembly pulls in its dependencies", /Main board/.test(deps) && /Processor/.test(deps), deps.slice(0, 120));
  check("Copy preview reports missing references", (await tid("copy-missing").locator("li").count()) > 0);
  await shot("library-copy");
  await tid("scope-full").click();
  await page.waitForTimeout(300);
  await tid("copy-name").fill(`Legion custom e2e ${Date.now().toString(36)}`);
  await tid("copy-create").click();
  await tid("project-title").waitFor();
  const hid = (await page.evaluate(() => location.hash)).match(/hw\/([^/]+)/)[1];
  const proj = await api(`/api/hw/projects/${hid}`);
  check("Project records source product and revision", proj.source?.product_id === PID && !!proj.source?.sku_revision,
    JSON.stringify({ product: proj.source?.product_id, sku: proj.source?.sku_id, rev: proj.source?.sku_revision }));

  // Move a mount point on the 2D layout
  await tid("jtab-layout").click();
  await tid("layout-svg").waitFor();
  const mh = await tid("mount-MH5").locator("circle").boundingBox();
  await page.mouse.move(mh.x + mh.width / 2, mh.y + mh.height / 2);
  await page.mouse.down();
  await page.mouse.move(mh.x + mh.width / 2 + 12, mh.y + mh.height / 2, { steps: 6 });
  await page.mouse.up();
  await tid("toast").waitFor();
  await page.waitForTimeout(400);
  const flagsAfterMove = await api(`/api/hw/projects/${hid}`);
  const drawFlag = flagsAfterMove.flags.some((f) => f.asset === "drawings" && !f.resolved);
  check("Moving a mounting hole flags the drawings", drawFlag, (await tid("toast").textContent()).slice(0, 120));
  await shot("library-layout");

  // Swap the GPU
  await tid("jtab-configure").click();
  await tid("cfg-gpu").selectOption("nv-rtx4070-laptop");
  await page.waitForTimeout(800);
  const after = await api(`/api/hw/projects/${hid}`);
  const assets = new Set(after.flags.filter((f) => !f.resolved).map((f) => f.asset));
  check("Changing the GPU flags calculations, schematics and BOM",
    [...assets].some((a) => a.startsWith("calc:")) && [...assets].some((a) => a.startsWith("schematic:")) && assets.has("bom"),
    [...assets].join(", "));
  const pkg = await api(`/api/hw/projects/${hid}/package`);
  check("Calculations refresh with the new GPU", JSON.stringify(pkg.calcs).includes("115"), "GPU power 115 W appears in worksheets");
  const src = await api(`/api/hw/catalog/${PID}/package`);
  check("Library source is unchanged", src.bom.lines.some((l) => l.part === "nv-rtx5090-laptop"));

  // Review and release
  await tid("jtab-review").click();
  await page.waitForTimeout(300);
  await shot("library-review");
  for (let i = 0; i < 40; i++) {
    const b = page.locator("[data-testid^=resolve-]").first();
    if (!(await b.count())) break;
    await b.click();
    await page.waitForTimeout(350);
    if (await page.locator(".toast.error").count()) break;
  }
  check("All impact flags reviewed", await tid("no-flags").isVisible().catch(() => false),
    (await page.locator(".toast").textContent().catch(() => "")) || "");
  await tid("wf-by").fill("E2E Reviewer");
  await tid("wf-submit").click();
  await tid("wf-approve").waitFor();
  await tid("wf-approve").click();
  await tid("wf-release").waitFor();
  await tid("wf-release").click();
  await tid("releases").waitFor();
  const rel = await tid("releases").textContent();
  check("Approved release package is listed", /R01/.test(rel), rel.slice(0, 120));
  const final = await api(`/api/hw/projects/${hid}`);
  check("Project status is Released", final.status === "Released", final.status);
  await shot("library-released");
} catch (e) {
  check("Workflow ran without exceptions", false, String(e).slice(0, 400));
  await shot("library-failure");
}
check("No uncaught page errors", errors.length === 0, errors.join(" | ").slice(0, 300));
await browser.close();
const failed = results.filter((r) => !r.ok);
console.log(`\n${results.length - failed.length}/${results.length} checks passed`);
process.exit(failed.length ? 1 : 0);
