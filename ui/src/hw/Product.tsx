// Library product page: Overview, 3D Assembly, 2D Drawings, Schematics, Calculations, BOM, SKU Variants, History.
import { useEffect, useState, type ReactElement } from "react";
import { hw, fmt, statusClass, type Any, type CatalogResp, type Part } from "./api";
import { AssemblyTab, BomTab, CalcsTab, DrawingsTab, IssuesList, MissingAsset, SchematicsTab, type Ctx } from "./Assets";
import { Viewer3D } from "./Viewer3D";

export const PRODUCT_TABS = [["overview", "Overview"], ["assembly", "3D Assembly"], ["drawings", "2D Drawings"],
  ["schematics", "Schematics"], ["calculations", "Calculations"], ["bom", "BOM"], ["variants", "SKU Variants"], ["history", "History"]] as const;

const CFG_LABELS: Record<string, string> = { cpu: "Processor", gpu: "Graphics", memory: "Memory", memory_qty: "Memory modules",
  ssd: "Storage", ssd_qty: "SSDs", display: "Display", battery: "Battery", adapter: "Adapter", cooling: "Cooling", keyboard: "Keyboard",
  enclosure: "Enclosure", vram: "Graphics memory", vram_qty: "Memory devices", "gpu-cooler": "Cooler", "power-conn": "Power connector",
  "cpu-cooler": "CPU heatsink", cpu_qty: "Sockets", dimms_per_cpu: "DIMMs per CPU", gpu_tgp_w: "GPU power limit (W)",
  platform_limit_w: "Platform limit (W)", chassis_w: "Width (mm)", chassis_d: "Depth (mm)", chassis_h: "Base height (mm)",
  card_l: "Card length (mm)", slots: "Slots", chassis_h_server: "Chassis height (mm)", tdp_w: "TDP (W)" };

export function cfgValue(parts: Record<string, Part>, v: unknown) {
  return typeof v === "string" && parts[v] ? parts[v].name : String(v ?? "—");
}

export function ProductPage({ pid, sku, tab, nav, cat, parts, startCopy }: {
  pid: string; sku: string | null; tab: string; nav: (pid: string, sku: string | null, tab: string) => void;
  cat: CatalogResp; parts: Record<string, Part>; startCopy: (opts: { pid: string; sku: string; scope: string; items: string[] }) => void;
}) {
  const [prod, setProd] = useState<Any>(null);
  const [pkg, setPkg] = useState<Any>(null);
  const [err, setErr] = useState("");
  const [selected, setSelected] = useState<string[]>([]);
  useEffect(() => { setProd(null); hw.product(pid).then((r) => setProd(r.product)).catch((e) => setErr(e.message)); }, [pid]);
  const sid = sku || prod?.skus?.[0]?.id || null;
  useEffect(() => {
    setPkg(null);
    if (prod?.template && sid) hw.productPkg(pid, sid).then(setPkg).catch((e) => setErr(e.message));
  }, [pid, sid, prod?.template]);
  if (err) return <div className="card"><p className="error">{err}</p></div>;
  if (!prod) return <div className="card">Loading…</div>;
  const s = prod.skus.find((x: Any) => x.id === sid) || prod.skus[0];
  const catLabel = cat.categories.find((c) => c.id === prod.category)?.label;
  const ctx: Ctx | null = pkg ? {
    pkg, base: `/api/hw/catalog/${pid}`, extra: `?sku=${encodeURIComponent(sid!)}`, selected, setSelected,
    onCopy: (asset) => {
      const kind = asset.split(":")[0];
      if (asset === "assembly") startCopy({ pid, sku: sid!, scope: "assembly", items: [] });
      else if (["drawing", "schematic", "calc", "bom"].includes(kind)) startCopy({ pid, sku: sid!, scope: "assets", items: [asset] });
      else startCopy({ pid, sku: sid!, scope: "full", items: [] });
    },
  } : null;
  const assetTab = (k: string, el: (c: Ctx) => ReactElement) =>
    !prod.template || !cat.templates[prod.template]?.assets.includes(k) ? <MissingAsset label={cat.asset_labels[k]} />
      : ctx ? el(ctx) : <p>Building engineering package…</p>;
  return (
    <div className="product">
      <div className="card">
        <div className="row-between">
          <div>
            <div className="muted small"><button className="link" onClick={() => nav("", null, "")}>Library</button> › {prod.brand} › {catLabel} › {prod.family}</div>
            <h2 data-testid="product-title">{prod.brand} {prod.model} {prod.flagship && <span className="tag">Flagship</span>}
              {" "}<span className={`badge st-${prod.status.replace(/\s/g, "")}`}>{prod.status}</span></h2>
            <div className="small">{prod.generation} · {prod.release_year} · revision {prod.revisions[prod.revisions.length - 1].rev}</div>
          </div>
          <div className="actions">
            <label>SKU<select value={s?.id} onChange={(e) => nav(pid, e.target.value, tab)} data-testid="sku-select">
              {prod.skus.map((x: Any) => <option key={x.id} value={x.id}>{x.name} ({x.region}, rev {x.revision})</option>)}</select></label>
            <button className="primary" disabled={!prod.template} data-testid="copy-product"
              title={prod.template ? "" : "No engineering assets yet"} onClick={() => startCopy({ pid, sku: s.id, scope: "full", items: [] })}>
              Copy to Project</button>
          </div>
        </div>
        <nav className="subtabs" role="tablist">
          {PRODUCT_TABS.map(([k, l]) => <button key={k} role="tab" aria-selected={tab === k} className={tab === k ? "on" : ""}
            onClick={() => nav(pid, s?.id ?? null, k)} data-testid={`ptab-${k}`}>{l}</button>)}
        </nav>
      </div>
      <div className="card">
        {tab === "overview" ? <Overview prod={prod} sku={s} pkg={pkg} cat={cat} parts={parts} startCopy={startCopy} />
          : tab === "assembly" ? assetTab("assembly", (c) => <AssemblyTab ctx={c} />)
          : tab === "drawings" ? assetTab("drawings", (c) => <DrawingsTab ctx={c} />)
          : tab === "schematics" ? assetTab("schematics", (c) => <SchematicsTab ctx={c} />)
          : tab === "calculations" ? assetTab("calculations", (c) => <CalcsTab ctx={c} />)
          : tab === "bom" ? assetTab("bom", (c) => <BomTab ctx={c} />)
          : tab === "variants" ? <SkuVariants prod={prod} parts={parts} current={s.id} nav={(x) => nav(pid, x, "overview")} startCopy={(x) => startCopy({ pid, sku: x, scope: "full", items: [] })} />
          : <History prod={prod} sku={s} />}
      </div>
    </div>
  );
}

function Overview({ prod, sku, pkg, cat, parts, startCopy }: { prod: Any; sku: Any; pkg: Any; cat: CatalogResp; parts: Record<string, Part>;
  startCopy: (o: { pid: string; sku: string; scope: string; items: string[] }) => void }) {
  const tpl = prod.template ? cat.templates[prod.template] : null;
  const [subs, setSubs] = useState<string[]>([]);
  return (
    <div className="grid2 overview">
      <section>
        <div className="hero">{pkg ? <Viewer3D asm={pkg.assembly} selected={[]} compact height={260} />
          : <div className="noimg">{prod.template ? "Building preview…" : "No 3D model yet"}</div>}
          <div className="muted small">Generated preview from the {prod.template ? "reference-concept assembly" : "catalog record"} — not a product photograph.</div></div>
        <h4>Identifiers</h4>
        <table className="table small" data-testid="identifiers"><tbody>
          <tr><th>Commercial model name</th><td>{prod.brand} {prod.model}</td></tr>
          <tr><th>Manufacturer model code</th><td>{prod.model_code || <span className="muted">Not verified</span>}</td></tr>
          <tr><th>Orderable SKU</th><td>{sku.orderable_sku || <span className="muted">Not verified</span>}</td></tr>
          <tr><th>Library SKU</th><td><code>{sku.id}</code> — {sku.name}</td></tr>
          <tr><th>Internal project SKU</th><td><code>{sku.project_sku}</code></td></tr>
          <tr><th>Market / region</th><td>{sku.region} · keyboard {sku.keyboard}</td></tr>
          <tr><th>Revision</th><td>Product {prod.revisions[prod.revisions.length - 1].rev}, SKU {sku.revision}</td></tr>
          <tr><th>Last verification</th><td>{prod.last_verified || <span className="warn">Not yet verified against manufacturer data</span>}</td></tr>
        </tbody></table>
        <h4>Key specifications</h4>
        <table className="table small"><tbody>{prod.key_specs.map((x: Any) => (
          <tr key={x.label}><th>{x.label}</th><td>{x.value}</td><td><span className="tag">{x.evidence}</span></td></tr>))}</tbody></table>
        {pkg && <><h4>This SKU's configuration</h4>
          <table className="table small"><tbody>{Object.entries(pkg.config).filter(([k]) => CFG_LABELS[k]).map(([k, v]) => (
            <tr key={k}><th>{CFG_LABELS[k]}</th><td>{cfgValue(parts, v)}</td></tr>))}</tbody></table></>}
      </section>
      <section>
        <h4>Engineering assets</h4>
        <table className="table small" data-testid="asset-table"><thead><tr><th>Asset</th><th>Status</th><th>Evidence</th></tr></thead><tbody>
          {Object.entries(cat.asset_labels).map(([k, l]) => {
            const have = tpl?.assets.includes(k);
            return <tr key={k}><td>{l}</td><td className={have ? "ok" : "warn"}>{have ? "Available" : "Needs reference data"}</td>
              <td>{have ? <span className="tag">{prod.asset_evidence[k]}</span> : "—"}</td></tr>;
          })}</tbody></table>
        {pkg && <><h4>Validation <span className={`badge ${statusClass(pkg.validation)}`}>{pkg.validation}</span></h4>
          <table className="table small"><tbody>
            <tr><th>Sustained power</th><td>{fmt(pkg.summary.sustained_power_w, 0)} W</td></tr>
            {pkg.summary.peak_power_w && <tr><th>Peak power</th><td>{fmt(pkg.summary.peak_power_w, 0)} W</td></tr>}
            <tr><th>Thermal margin</th><td>{fmt(pkg.summary.thermal_margin_c, 1)} °C</td></tr>
            <tr><th>Estimated mass</th><td>{fmt(pkg.summary.mass_kg, 2)} kg</td></tr>
            <tr><th>BOM cost (estimate)</th><td>${fmt(pkg.summary.bom_cost_usd, 0)}</td></tr></tbody></table>
          <IssuesList pkg={pkg} /></>}
        <h4>Sources</h4>
        <ul className="small">{prod.sources.map((x: Any, i: number) => <li key={i}>{x.url ? <a href={x.url}>{x.title}</a> : x.title}
          {!x.url && <span className="muted"> (link to be added)</span>}</li>)}</ul>
        {prod.notes && <p className="small muted">{prod.notes}</p>}
        {tpl && <>
          <h4>Copy a selected assembly</h4>
          <div className="chips">{tpl.subsystems.map((x) => (
            <label key={x} className="chk"><input type="checkbox" checked={subs.includes(x)} data-testid={`sub-${x}`}
              onChange={(e) => setSubs(e.target.checked ? [...subs, x] : subs.filter((y) => y !== x))} />{cat.subsystem_labels[x] || x}</label>))}</div>
          <button disabled={!subs.length} onClick={() => startCopy({ pid: prod.id, sku: sku.id, scope: "assembly", items: subs })}
            data-testid="copy-assembly">Copy selected assembly…</button>
        </>}
      </section>
    </div>
  );
}

function SkuVariants({ prod, parts, current, nav, startCopy }: { prod: Any; parts: Record<string, Part>; current: string;
  nav: (sku: string) => void; startCopy: (sku: string) => void }) {
  const keys = Array.from(new Set([...Object.keys(prod.base_config), ...prod.skus.flatMap((s: Any) => Object.keys(s.overrides))]))
    .filter((k) => CFG_LABELS[k]);
  const eff = (s: Any) => ({ ...prod.base_config, ...s.overrides });
  return (
    <div>
      <h3>SKU variants — side by side</h3>
      <p className="muted small">Highlighted cells differ from the first SKU.</p>
      <div className="scroll-x"><table className="table small" data-testid="sku-compare">
        <thead><tr><th></th>{prod.skus.map((s: Any) => <th key={s.id} className={s.id === current ? "current" : ""}>
          <button className="link" onClick={() => nav(s.id)}>{s.id}</button></th>)}</tr></thead>
        <tbody>
          <tr><th>Name</th>{prod.skus.map((s: Any) => <td key={s.id}>{s.name}</td>)}</tr>
          <tr><th>Region</th>{prod.skus.map((s: Any) => <td key={s.id}>{s.region}</td>)}</tr>
          <tr><th>Keyboard</th>{prod.skus.map((s: Any) => <td key={s.id} className={s.keyboard !== prod.skus[0].keyboard ? "diff" : ""}>{s.keyboard}</td>)}</tr>
          <tr><th>Revision</th>{prod.skus.map((s: Any) => <td key={s.id}>{s.revision}</td>)}</tr>
          <tr><th>Orderable SKU</th>{prod.skus.map((s: Any) => <td key={s.id}>{s.orderable_sku || <span className="muted">Not verified</span>}</td>)}</tr>
          {keys.map((k) => <tr key={k}><th>{CFG_LABELS[k]}</th>{prod.skus.map((s: Any) => {
            const v = eff(s)[k], v0 = eff(prod.skus[0])[k];
            return <td key={s.id} className={JSON.stringify(v) !== JSON.stringify(v0) ? "diff" : ""}>{cfgValue(parts, v)}</td>;
          })}</tr>)}
          <tr><th></th>{prod.skus.map((s: Any) => <td key={s.id}><button disabled={!prod.template} onClick={() => startCopy(s.id)}
            data-testid={`copy-sku-${s.id}`}>Copy to Project</button></td>)}</tr>
        </tbody></table></div>
    </div>
  );
}

function History({ prod, sku }: { prod: Any; sku: Any }) {
  return (
    <div className="grid2">
      <section>
        <h3>Revisions</h3>
        <table className="table small"><thead><tr><th>Rev</th><th>Date</th><th>Approval</th><th>Change</th></tr></thead>
          <tbody>{[...prod.revisions].reverse().map((r: Any) => <tr key={r.rev}><td>{r.rev}</td><td>{r.date}</td><td>{r.approval}</td><td>{r.note}</td></tr>)}</tbody></table>
        <h4>SKU {sku.id} revisions</h4>
        <table className="table small"><tbody>
          <tr><td><b>{sku.revision}</b> (current)</td><td>{sku.revision_note || "Initial"}</td></tr>
          {(sku.history || []).slice().reverse().map((h: Any) => <tr key={h.revision}><td>{h.revision}</td><td>{h.note}</td></tr>)}
        </tbody></table>
      </section>
      <section>
        <h3>Source lineage</h3>
        <p className="small">Origin: {prod.origin === "seed" ? "starting flagship catalog" : prod.origin}.</p>
        {prod.lineage && <pre className="small">{JSON.stringify(prod.lineage, null, 1)}</pre>}
        {sku.lineage && <pre className="small">{JSON.stringify(sku.lineage, null, 1)}</pre>}
        <h4>Asset provenance</h4>
        <ul className="small">{Object.entries(prod.asset_evidence).map(([k, v]) => <li key={k}>{k}: {String(v)}
          {v === "Concept" ? " — generated from the generic template for this product type" : v === "Estimated" ? " — computed from estimated part data" : ""}</li>)}</ul>
      </section>
    </div>
  );
}

export function CopyDialog({ opts, cat, close, created }: { opts: { pid: string; sku: string; scope: string; items: string[] };
  cat: CatalogResp; close: () => void; created: (hid: string) => void }) {
  const [scope, setScope] = useState(opts.scope);
  const [items, setItems] = useState<string[]>(opts.items);
  const [name, setName] = useState("");
  const [pv, setPv] = useState<Any>(null);
  const [err, setErr] = useState("");
  const [pkg, setPkg] = useState<Any>(null);
  const prod = cat.products.find((p) => p.id === opts.pid)!;
  useEffect(() => { if (prod.template) hw.productPkg(opts.pid, opts.sku).then(setPkg).catch(() => setPkg(null)); }, [opts.pid, opts.sku, prod.template]);
  useEffect(() => {
    setErr("");
    if (scope !== "full" && !items.length) { setPv(null); return; }
    hw.preview({ product_id: opts.pid, sku_id: opts.sku, scope, items }).then(setPv).catch((e) => { setPv(null); setErr(e.message); });
  }, [scope, items, opts.pid, opts.sku]);
  const tpl = prod.template ? cat.templates[prod.template] : null;
  const toggle = (x: string) => setItems(items.includes(x) ? items.filter((y) => y !== x) : [...items, x]);
  const assetChoices: [string, string][] = pkg ? [
    ...pkg.drawings.views.map((v: Any) => [`drawing:${v.id}`, `Drawing — ${v.title}`]),
    ...(pkg.schematics?.sheets || []).map((s: Any) => [`schematic:${s.id}`, `Schematic ${s.id} — ${s.title}`]),
    ...pkg.calcs.map((w: Any) => [`calc:${w.id}`, `Calculation — ${w.title}`]),
    ...pkg.bom.sections.map((s: string) => [`bom:${s}`, `BOM section — ${s}`]),
  ] : [];
  return (
    <div className="modal" role="dialog" aria-modal="true" aria-label="Copy to Project" data-testid="copy-dialog">
      <div className="modal-body card">
        <div className="row-between"><h2>Copy to Project</h2><button onClick={close} aria-label="Close">✕</button></div>
        <div className="scopes">
          {[["full", "Full product template", "Product revision, SKU configuration, linked engineering assets and BOM."],
            ["assembly", "Selected assembly", "A subsystem such as cooling, chassis, power board or display, with its required dependencies."],
            ["assets", "Selected assets", "Specific drawings, schematic sheets, calculation notes or BOM sections."]].map(([k, l, d]) => (
            <label key={k} className={`scope ${scope === k ? "on" : ""}`}><input type="radio" name="scope" checked={scope === k}
              onChange={() => { setScope(k); setItems(k === opts.scope ? opts.items : []); }} data-testid={`scope-${k}`} />
              <b>{l}</b><span className="muted small">{d}</span></label>))}
        </div>
        {scope === "assembly" && tpl && <div className="chips">{tpl.subsystems.map((x) => (
          <label key={x} className="chk"><input type="checkbox" checked={items.includes(x)} onChange={() => toggle(x)} data-testid={`pick-${x}`} />
            {cat.subsystem_labels[x] || x}</label>))}</div>}
        {scope === "assets" && <div className="chips">{assetChoices.map(([k, l]) => (
          <label key={k} className="chk"><input type="checkbox" checked={items.includes(k)} onChange={() => toggle(k)} data-testid={`pick-${k}`} />{l}</label>))}</div>}
        {err && <p className="error">{err}</p>}
        {pv && (
          <div className="preview" data-testid="copy-preview">
            <p><b>Source:</b> {pv.source.label} — product revision {pv.source.product_revision}, SKU revision {pv.source.sku_revision},
              {" "}package {pv.source.package_hash}</p>
            <div className="grid3">
              <section><h4>Selected items ({pv.selected.length})</h4><ul className="small">{pv.selected.map((x: Any) => <li key={x.id}>{x.label}</li>)}</ul></section>
              <section><h4>Dependencies ({pv.dependencies.length})</h4><ul className="small" data-testid="copy-deps">
                {pv.dependencies.length ? pv.dependencies.map((x: Any) => <li key={x.id}>{x.label}</li>) : <li className="muted">None</li>}</ul></section>
              <section><h4>Missing references ({pv.missing.length})</h4><ul className="small warn" data-testid="copy-missing">
                {pv.missing.length ? pv.missing.map((x: string, i: number) => <li key={i}>{x}</li>) : <li className="muted">None</li>}</ul></section>
            </div>
          </div>
        )}
        <div className="row">
          <label>New project name<input value={name} onChange={(e) => setName(e.target.value)} placeholder={`${prod.model} custom`} data-testid="copy-name" /></label>
          <button className="primary" disabled={!pv?.can_create} data-testid="copy-create" onClick={async () => {
            try { const p = await hw.createProject({ product_id: opts.pid, sku_id: opts.sku, scope, items, name }); created(p.id); }
            catch (e) { setErr((e as Error).message); }
          }}>Create project</button>
        </div>
        <p className="muted small">The project gets its own identifiers and keeps a link to this exact source revision. Edits never change the Library record.</p>
      </div>
    </div>
  );
}
