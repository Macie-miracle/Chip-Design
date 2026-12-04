// Hardware project workspace: customize, see affected assets, manage SKU variants, review and release.
import { useCallback, useEffect, useRef, useState } from "react";
import { hw, fmt, statusClass, type Any, type CatalogResp, type Part } from "./api";
import { AssemblyTab, BomTab, CalcsTab, DrawingsTab, IssuesList, SchematicsTab, type Ctx } from "./Assets";

const TABS = [["configure", "Configure"], ["layout", "2D Layout"], ["assembly", "3D Assembly"], ["drawings", "2D Drawings"],
  ["schematics", "Schematics"], ["calculations", "Calculations"], ["bom", "BOM"], ["variants", "SKU Variants"],
  ["review", "Review & Release"], ["history", "History"]] as const;

const PART_KEYS: [string, string, string][] = [["cpu", "cpu", "Processor"], ["gpu", "gpu", "Graphics"], ["memory", "memory", "Memory"],
  ["ssd", "ssd", "Storage"], ["display", "display", "Display"], ["battery", "battery", "Battery"], ["adapter", "adapter", "Power adapter"],
  ["cooling", "cooling", "Cooling module"], ["keyboard", "keyboard", "Keyboard"], ["enclosure", "enclosure", "Enclosure"],
  ["vram", "vram", "Graphics memory device"], ["gpu-cooler", "gpu-cooler", "Graphics cooler"], ["power-conn", "power-conn", "Power connector"],
  ["cpu-cooler", "cpu-cooler", "CPU heatsink"], ["io_left", "io", "Left I/O module"], ["io_right", "io", "Right I/O module"]];
const NUM_LABELS: Record<string, string> = { chassis_w: "Chassis width (mm)", chassis_d: "Chassis depth (mm)", chassis_h: "Base height (mm)",
  lid_h: "Lid thickness (mm)", memory_qty: "Memory modules", ssd_qty: "SSDs", gpu_tgp_w: "GPU power limit (W)", cpu_pl1_w: "CPU sustained limit (W)",
  platform_limit_w: "Combined CPU+GPU limit (W)", card_l: "Card length (mm)", card_h: "Card height (mm)", pcb_l: "PCB length (mm)",
  slots: "Slot count", vram_qty: "Memory devices", vrm_phases: "Power stages", cpu_qty: "Sockets", dimms_per_cpu: "DIMMs per CPU",
  board_w: "Board width (mm)", board_d: "Board depth (mm)", chassis_h_srv: "Chassis height (mm)", pcie_slots: "PCIe slots", psu_w: "PSU (W)",
  tdp_w: "TDP (W)", ccd_qty: "CCDs" };

export function ProjectPage({ hid, tab, nav, cat, parts }: { hid: string; tab: string; nav: (tab: string) => void; cat: CatalogResp;
  parts: Record<string, Part> }) {
  const [proj, setProj] = useState<Any>(null);
  const [vid, setVid] = useState<string>("v1");
  const [pkg, setPkg] = useState<Any>(null);
  const [selected, setSelected] = useState<string[]>([]);
  const [toast, setToast] = useState<{ kind: string; text: string; flags?: Any[] } | null>(null);
  const load = useCallback(async (msg?: string, newFlags?: Any[]) => {
    const p = await hw.project(hid);
    setProj(p);
    const v = p.variants.some((x: Any) => x.id === vid) ? vid : p.variants[0].id;
    setVid(v);
    setPkg(await hw.projectPkg(hid, v));
    if (msg) setToast({ kind: "ok", text: msg, flags: newFlags });
  }, [hid, vid]);
  useEffect(() => { load().catch((e) => setToast({ kind: "error", text: e.message })); }, [load]);
  const onError = (e: unknown) => setToast({ kind: "error", text: (e as Error).message });
  if (!proj || !pkg) return <div className="card">{toast ? <p className="error">{toast.text}</p> : "Loading project…"}</div>;
  const v = proj.variants.find((x: Any) => x.id === vid);
  const flags = proj.flags.filter((f: Any) => f.variant === vid);
  const open = proj.flags.filter((f: Any) => !f.resolved);
  const ctx: Ctx = { pkg: { ...pkg, evidence: { assembly: "Concept", drawings: "Concept", schematics: "Concept", calculations: "Estimated", bom: "Estimated" } },
    base: `/api/hw/projects/${hid}`, extra: `?variant=${vid}`, selected, setSelected,
    project: { hid, refresh: (m) => { load(m).catch(onError); }, onError, flags } };
  const ident = proj.identity;
  return (
    <div className="product">
      <div className="card">
        <div className="row-between">
          <div>
            <div className="muted small"><button className="link" onClick={() => nav("__projects")}>Hardware projects</button> › {proj.name}</div>
            <h2 data-testid="project-title">{ident.brand} {ident.model} <span className="muted">rev {ident.revision}</span>
              {" "}<span className={`badge st-${proj.status.replace(/\s/g, "")}`} data-testid="project-status">{proj.status}</span></h2>
            <div className="small">From <b>{proj.source.label}</b> (product rev {proj.source.product_revision}, SKU rev {proj.source.sku_revision},
              {" "}package {proj.source.package_hash}) · scope: {proj.scope.kind} · project revision {proj.revision}</div>
          </div>
          <div className="actions">
            <label>SKU<select value={vid} onChange={(e) => { setVid(e.target.value); setSelected([]); }} data-testid="variant-select">
              {proj.variants.map((x: Any) => <option key={x.id} value={x.id}>{x.sku_code} — {x.name}</option>)}</select></label>
            <span className={`badge ${statusClass(pkg.validation)}`} data-testid="validation">{pkg.validation}</span>
            <span className={`badge ${open.length ? "warning" : "ok"}`} data-testid="open-flags">{open.length} to review</span>
          </div>
        </div>
        {toast && (
          <div className={`toast ${toast.kind}`} role="status" data-testid="toast">
            <span>{toast.text}</span>
            {toast.flags && toast.flags.length > 0 && <span> — affected assets flagged for review: {toast.flags.map((f) => f.label.split(" (")[0]).join(", ")}</span>}
            <button className="link" onClick={() => setToast(null)}>dismiss</button>
          </div>
        )}
        <nav className="subtabs" role="tablist">
          {TABS.map(([k, l]) => <button key={k} role="tab" aria-selected={tab === k} className={tab === k ? "on" : ""} onClick={() => nav(k)}
            data-testid={`jtab-${k}`}>{l}{k === "review" && open.length ? ` (${open.length})` : ""}</button>)}
        </nav>
      </div>
      <div className="card">
        {tab === "layout" ? <LayoutEditor ctx={ctx} vid={vid} />
          : tab === "assembly" ? <AssemblyTab ctx={ctx} />
          : tab === "drawings" ? <DrawingsTab ctx={ctx} />
          : tab === "schematics" ? <SchematicsTab ctx={ctx} />
          : tab === "calculations" ? <CalcsTab ctx={ctx} />
          : tab === "bom" ? <BomTab ctx={ctx} />
          : tab === "variants" ? <Variants proj={proj} hid={hid} parts={parts} refresh={(m) => load(m).catch(onError)} onError={onError} setVid={setVid} />
          : tab === "review" ? <Review proj={proj} hid={hid} cat={cat} refresh={(m) => load(m).catch(onError)} onError={onError} />
          : tab === "history" ? <ProjHistory proj={proj} />
          : <Configure proj={proj} v={v} pkg={pkg} hid={hid} parts={parts} vid={vid}
            changed={(r: Any, msg: string) => load(msg, r.new_flags).catch(onError)} onError={onError} />}
      </div>
    </div>
  );
}

function Configure({ proj, v, pkg, hid, parts, vid, changed, onError }: { proj: Any; v: Any; pkg: Any; hid: string; parts: Record<string, Part>;
  vid: string; changed: (r: Any, msg: string) => void; onError: (e: unknown) => void }) {
  const isBase = vid === proj.variants[0].id;
  const [scopeBase, setScopeBase] = useState(true);
  const cfg = pkg.config;
  const target = isBase || scopeBase ? undefined : vid;
  const apply = async (set: Record<string, unknown>, label: string) => {
    try { const r = await hw.config(hid, { variant: target, set }); changed(r, label); } catch (e) { onError(e); }
  };
  const byCls = (cls: string) => Object.values(parts).filter((p) => p.cls === cls);
  const ident = proj.identity;
  return (
    <div className="grid2">
      <section>
        <h3>Hardware</h3>
        {!isBase && (
          <p className="small"><label className="chk"><input type="radio" checked={scopeBase} onChange={() => setScopeBase(true)} /> Change the base model (all SKUs inherit it)</label>
            <label className="chk"><input type="radio" checked={!scopeBase} onChange={() => setScopeBase(false)} data-testid="scope-sku" /> Override only for {v.sku_code}</label></p>
        )}
        <table className="table small cfg"><tbody>
          {PART_KEYS.filter(([k]) => k in cfg).map(([k, cls, label]) => {
            const cur = parts[cfg[k]];
            const opts = byCls(cls).filter((p) => proj.template !== "laptop" || cls !== "gpu" || /Laptop|No discrete/.test(p.name))
              .filter((p) => proj.template !== "gpu-card" || cls !== "gpu" || !/Laptop|No discrete/.test(p.name))
              .filter((p) => proj.template !== "laptop" || cls !== "cpu" || !/EPYC/.test(p.name))
              .filter((p) => proj.template !== "server-board" || cls !== "cpu" || /EPYC/.test(p.name));
            const overridden = !isBase && k in v.overrides;
            return (
              <tr key={k}><th>{label}{overridden && <span className="tag">SKU override</span>}</th>
                <td><select value={cfg[k]} data-testid={`cfg-${k}`} onChange={(e) => apply({ [k]: e.target.value }, `${label}: ${parts[e.target.value]?.name}`)}>
                  {opts.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select>
                  {cur && <div className="muted small">{cur.power_w ? `${cur.power_w} W · ` : ""}{cur.dims.join(" × ")} mm · {cur.mass_g} g · ${cur.cost_usd}
                    {Object.entries(cur.attrs).filter(([a]) => ["cores", "vram_gb", "size_gb", "mts", "wh", "rated_w", "capacity_w", "rth", "fans"].includes(a))
                      .map(([a, val]) => ` · ${a} ${val}`).join("")}</div>}</td></tr>);
          })}
          {Object.keys(NUM_LABELS).filter((k) => k in cfg && typeof cfg[k] === "number").map((k) => (
            <tr key={k}><th>{NUM_LABELS[k]}</th><td>
              <input className="num" type="number" defaultValue={cfg[k]} key={`${k}-${cfg[k]}`} data-testid={`num-${k}`}
                onBlur={(e) => { const n = Number(e.target.value); if (n !== cfg[k] && !Number.isNaN(n)) apply({ [k]: n }, `${NUM_LABELS[k]} → ${n}`); }} /></td></tr>))}
        </tbody></table>
        <p className="muted small">Replacing a part updates geometry, pin mapping, power, thermal and BOM data together. Affected assets are flagged for review.</p>
      </section>
      <section>
        <h3>Identity</h3>
        <IdentityForm hid={hid} ident={ident} name={proj.name} done={(m) => changed({}, m)} onError={onError} />
        <h3>Current result for {v.sku_code}</h3>
        <table className="table small"><tbody>
          <tr><th>Validation</th><td><span className={`badge ${statusClass(pkg.validation)}`}>{pkg.validation}</span></td></tr>
          <tr><th>Sustained / peak power</th><td>{fmt(pkg.summary.sustained_power_w, 0)} W / {fmt(pkg.summary.peak_power_w, 0)} W</td></tr>
          <tr><th>Thermal margin</th><td data-testid="sum-thermal">{fmt(pkg.summary.thermal_margin_c, 1)} °C</td></tr>
          <tr><th>Mass</th><td>{fmt(pkg.summary.mass_kg, 3)} kg</td></tr>
          <tr><th>BOM cost</th><td data-testid="sum-cost">${fmt(pkg.summary.bom_cost_usd, 2)}</td></tr>
        </tbody></table>
        <IssuesList pkg={pkg} />
        <h4>Copied items and lineage</h4>
        <details><summary>{proj.lineage.length} project items with source links</summary>
          <table className="table small"><tbody>{proj.lineage.map((l: Any) => <tr key={l.item}><td><code>{l.item}</code></td><td>{l.label}</td>
            <td className="muted">{l.source}</td></tr>)}</tbody></table></details>
        {proj.scope.dependencies.length > 0 && <p className="small">Dependencies copied as reference: {proj.scope.dependencies.map((d: Any) => d.label).join("; ")}</p>}
        {proj.scope.missing.length > 0 && <p className="small warn">Missing references: {proj.scope.missing.join("; ")}</p>}
        <p className="small"><a className="button" href={hw.exportUrl(hid, vid)}>Download work-in-progress package</a></p>
      </section>
    </div>
  );
}

function IdentityForm({ hid, ident, name, done, onError }: { hid: string; ident: Any; name: string; done: (m: string) => void; onError: (e: unknown) => void }) {
  const [f, setF] = useState({ name, ...ident });
  return (
    <div className="row">
      {[["name", "Project name"], ["brand", "Brand (or internal brand)"], ["family", "Product family"], ["model", "Model name"], ["revision", "Revision"]].map(([k, l]) => (
        <label key={k}>{l}<input value={f[k] ?? ""} onChange={(e) => setF({ ...f, [k]: e.target.value })} data-testid={`id-${k}`} /></label>))}
      <button data-testid="id-save" onClick={async () => {
        try { await hw.identity(hid, f); done("Identity saved"); } catch (e) { onError(e); }
      }}>Save identity</button>
    </div>
  );
}

function LayoutEditor({ ctx, vid }: { ctx: Ctx; vid: string }) {
  const asm = ctx.pkg.assembly;
  const board = asm.nodes.find((n: Any) => n.id === asm.board);
  const [side, setSide] = useState<"top" | "bottom">("top");
  const [drag, setDrag] = useState<{ id: string; kind: "part" | "mount"; dx: number; dy: number; x: number; y: number } | null>(null);
  const svgRef = useRef<SVGSVGElement>(null);
  if (!board) return <p>This assembly has no board to lay out.</p>;
  const bb = board.box;
  const pad = 20;
  const vb = [bb[0] - pad, bb[1] - pad, bb[3] + 2 * pad, bb[4] + 2 * pad];
  const bz = bb[2];
  const parts = asm.nodes.filter((n: Any) => n.kind === "part" && n.placeable &&
    (side === "top" ? n.box[2] >= bz : n.box[2] < bz));
  const other = asm.nodes.filter((n: Any) => n.kind === "part" && !n.placeable && n.id !== board.id && n.box[2] >= (side === "top" ? bz : -1) &&
    n.box[0] < bb[0] + bb[3] && n.box[0] + n.box[3] > bb[0] && n.box[1] < bb[1] + bb[4] && n.box[1] + n.box[4] > bb[1] &&
    !["display", "deck", "bottom_cover", "keyboard", "touchpad", "cooler", "backplate"].includes(n.id) && (side === "top" ? n.box[2] >= bz : n.box[2] < bz));
  const toMm = (e: React.PointerEvent) => {
    const pt = svgRef.current!.createSVGPoint();
    pt.x = e.clientX; pt.y = e.clientY;
    const p = pt.matrixTransform(svgRef.current!.getScreenCTM()!.inverse());
    return { x: p.x, y: vb[1] + vb[3] - (p.y - vb[1]) };
  };
  const Y = (y: number, h = 0) => vb[1] + vb[3] - (y - vb[1]) - h; // flip so +Y (rear) is up
  const ch = asm.checks;
  const badNodes = new Set([...ch.keepouts.map((k: Any) => k.node), ...ch.interference.flatMap((x: Any) => [x.a, x.b])]);
  const badMounts = new Set(ch.mounts.map((m: Any) => m.mount));
  const commit = async () => {
    if (!drag || !ctx.project) return;
    const d = drag;
    setDrag(null);
    if (Math.abs(d.dx) < 0.5 && Math.abs(d.dy) < 0.5) return;
    const body = d.kind === "part" ? { placement: { [d.id]: [d.x + d.dx, d.y + d.dy] } } : { mounts: { [d.id]: [d.x + d.dx, d.y + d.dy] } };
    try {
      const r = await hw.config(ctx.project.hid, { variant: vid === "v1" ? undefined : vid, set: body });
      ctx.project.refresh(`${d.kind === "part" ? "Moved" : "Moved mounting point"} ${d.id} to (${(d.x + d.dx).toFixed(1)}, ${(d.y + d.dy).toFixed(1)}) mm` +
        (r.new_flags?.length ? ` — flagged: ${r.new_flags.map((f: Any) => f.label.split(" (")[0]).join(", ")}` : ""));
    } catch (e) { ctx.project.onError(e); }
  };
  return (
    <div>
      <div className="row-between"><h3>2D layout editor — {board.name}</h3>
        <div className="actions"><button className={side === "top" ? "on" : ""} onClick={() => setSide("top")}>Top side</button>
          <button className={side === "bottom" ? "on" : ""} onClick={() => setSide("bottom")} data-testid="layout-bottom">Underside</button></div></div>
      <p className="muted small">Drag components or mounting holes (red circles). The same geometry drives the 3D assembly, the drawings and the clash checks;
        moving something updates them and flags drawings for regeneration. Hatched areas are keep-outs.</p>
      <svg ref={svgRef} className="layout" viewBox={vb.join(" ")} data-testid="layout-svg"
        onPointerMove={(e) => { if (drag) { const p = toMm(e); setDrag({ ...drag, dx: p.x - drag.x - (drag as Any).ox, dy: p.y - drag.y - (drag as Any).oy }); } }}
        onPointerUp={commit} onPointerLeave={() => drag && commit()}>
        <defs><pattern id="ko" width="4" height="4" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
          <line x1="0" y1="0" x2="0" y2="4" stroke="#c62828" strokeWidth="0.6" /></pattern></defs>
        <rect x={bb[0]} y={Y(bb[1], bb[4])} width={bb[3]} height={bb[4]} className="board" />
        {asm.keepouts.map((k: Any) => <rect key={k.id} x={k.x} y={Y(k.y, k.h)} width={k.w} height={k.h} fill="url(#ko)" stroke="#c62828" strokeWidth={0.3}>
          <title>{k.id}</title></rect>)}
        {other.map((n: Any) => <rect key={n.id} x={n.box[0]} y={Y(n.box[1], n.box[4])} width={n.box[3]} height={n.box[4]} className="fixed">
          <title>{n.name} (fixed)</title></rect>)}
        {parts.map((n: Any) => {
          const dd = drag?.id === n.id ? drag : null;
          const x = n.box[0] + (dd?.dx || 0), y = n.box[1] + (dd?.dy || 0);
          return (
            <g key={n.id} data-testid={`lay-${n.id}`} className={`movable ${badNodes.has(n.id) ? "bad" : ""} ${ctx.selected.includes(n.id) ? "sel" : ""}`}
              onPointerDown={(e) => { (e.target as Element).setPointerCapture?.(e.pointerId); const p = toMm(e);
                setDrag({ id: n.id, kind: "part", dx: 0, dy: 0, x: n.box[0], y: n.box[1], ox: p.x - n.box[0], oy: p.y - n.box[1] } as Any); ctx.setSelected([n.id]); }}>
              <rect x={x} y={Y(y, n.box[4])} width={n.box[3]} height={n.box[4]} fill={n.color} fillOpacity={0.55} />
              <text x={x + 1.5} y={Y(y, n.box[4]) + 5} fontSize={4}>{n.name.slice(0, 26)}</text>
            </g>);
        })}
        {asm.mounts.map((m: Any) => {
          const dd = drag?.id === m.id ? drag : null;
          const x = m.x + (dd?.dx || 0), y = m.y + (dd?.dy || 0);
          return <g key={m.id} data-testid={`mount-${m.id}`} className={`mount ${badMounts.has(m.id) ? "bad" : ""}`}
            onPointerDown={(e) => { (e.target as Element).setPointerCapture?.(e.pointerId); const p = toMm(e);
              setDrag({ id: m.id, kind: "mount", dx: 0, dy: 0, x: m.x, y: m.y, ox: p.x - m.x, oy: p.y - m.y } as Any); }}>
            <circle cx={x} cy={Y(y)} r={2.6} /><text x={x + 3.5} y={Y(y) + 1.5} fontSize={3.6}>{m.id}</text></g>;
        })}
      </svg>
      {drag && <p className="small">Moving {drag.id}: ΔX {drag.dx.toFixed(1)} mm, ΔY {drag.dy.toFixed(1)} mm</p>}
      <div className="grid2">
        <section><h4>Clearance and alignment checks</h4>
          {ch.keepouts.length + ch.mounts.length + ch.interference.length === 0 ? <p className="ok" data-testid="layout-ok">No keep-out, mounting or clash problems.</p>
            : <ul data-testid="layout-issues">{[...ch.keepouts, ...ch.mounts].map((x: Any, i: number) => <li key={i} className="error">{x.message}</li>)}
              {ch.interference.map((x: Any, i: number) => <li key={`i${i}`} className="error">{x.a_name} overlaps {x.b_name}</li>)}</ul>}</section>
        <section><h4>Moved items</h4><ul className="small">
          {asm.nodes.filter((n: Any) => n.moved).map((n: Any) => <li key={n.id}>{n.name} at ({fmt(n.box[0], 1)}, {fmt(n.box[1], 1)}) mm
            <button className="link" onClick={async () => { try { await hw.config(ctx.project!.hid, { variant: vid === "v1" ? undefined : vid, set: { placement: { [n.id]: null } } });
              ctx.project!.refresh(`${n.name} returned to its template position`); } catch (e) { ctx.project!.onError(e); } }}>reset</button></li>)}
          {asm.mounts.filter((m: Any) => m.moved).map((m: Any) => <li key={m.id}>{m.id} at ({fmt(m.x, 1)}, {fmt(m.y, 1)}) mm
            <button className="link" onClick={async () => { try { await hw.config(ctx.project!.hid, { variant: vid === "v1" ? undefined : vid, set: { mounts: { [m.id]: null } } });
              ctx.project!.refresh(`${m.id} returned to its template position`); } catch (e) { ctx.project!.onError(e); } }}>reset</button></li>)}
        </ul></section>
      </div>
    </div>
  );
}

function Variants({ proj, hid, parts, refresh, onError, setVid }: { proj: Any; hid: string; parts: Record<string, Part>; refresh: (m: string) => void;
  onError: (e: unknown) => void; setVid: (v: string) => void }) {
  const [rows, setRows] = useState<Any[]>([]);
  const [nv, setNv] = useState({ sku_code: "", name: "", region: "Global", keyboard: "US English", key: "gpu", part: "" });
  useEffect(() => { hw.compare(hid).then(setRows).catch(onError); }, [hid, proj.revision]); // eslint-disable-line react-hooks/exhaustive-deps
  const keys = Array.from(new Set(rows.flatMap((r) => Object.keys(r.config))));
  const cls = (k: string) => (k.startsWith("io_") ? "io" : k);
  return (
    <div>
      <h3>Variant matrix</h3>
      <p className="muted small">One base model; each SKU inherits the shared assemblies and overrides only its own values (highlighted).</p>
      <div className="scroll-x"><table className="table small" data-testid="variant-table">
        <thead><tr><th></th>{rows.map((r) => <th key={r.variant}><button className="link" onClick={() => setVid(r.variant)}>{r.sku_code}</button></th>)}</tr></thead>
        <tbody>
          <tr><th>Name / region</th>{rows.map((r) => <td key={r.variant}>{r.name}<br /><span className="muted">{r.region} · {r.keyboard}</span></td>)}</tr>
          {keys.map((k) => <tr key={k}><th>{k}</th>{rows.map((r) => {
            const ov = Object.keys(r.overrides).includes(k);
            return <td key={r.variant} className={ov ? "diff" : ""}>{String(r.config[k])}</td>;
          })}</tr>)}
          <tr><th>Sustained power</th>{rows.map((r) => <td key={r.variant}>{fmt(r.sustained_power_w, 0)} W</td>)}</tr>
          <tr><th>Thermal margin</th>{rows.map((r) => <td key={r.variant}>{fmt(r.thermal_margin_c, 1)} °C</td>)}</tr>
          <tr><th>Estimated mass</th>{rows.map((r) => <td key={r.variant}>{fmt(r.mass_kg, 3)} kg</td>)}</tr>
          <tr><th>BOM cost</th>{rows.map((r) => <td key={r.variant}>${fmt(r.bom_cost_usd, 0)} <span className="muted">({r.cost_delta_usd >= 0 ? "+" : ""}{fmt(r.cost_delta_usd, 0)})</span></td>)}</tr>
          <tr><th>Validation</th>{rows.map((r) => <td key={r.variant}><span className={`badge ${statusClass(r.validation)}`}>{r.validation}</span>
            {r.open_flags ? <span className="warn small"> {r.open_flags} to review</span> : null}</td>)}</tr>
          <tr><th></th>{rows.map((r, i) => <td key={r.variant}>{i > 0 && <button className="danger" onClick={async () => {
            try { await hw.delVariant(hid, r.variant); refresh(`Removed ${r.sku_code}`); } catch (e) { onError(e); } }}>Remove</button>}</td>)}</tr>
        </tbody></table></div>
      <h4>Add a SKU</h4>
      <div className="row">
        <label>SKU code<input value={nv.sku_code} placeholder={`${proj.identity.prefix}-0${proj.variants.length + 1}`} onChange={(e) => setNv({ ...nv, sku_code: e.target.value })} data-testid="nv-code" /></label>
        <label>Name<input value={nv.name} onChange={(e) => setNv({ ...nv, name: e.target.value })} data-testid="nv-name" /></label>
        <label>Region<input value={nv.region} onChange={(e) => setNv({ ...nv, region: e.target.value })} /></label>
        <label>Keyboard<input value={nv.keyboard} onChange={(e) => setNv({ ...nv, keyboard: e.target.value })} /></label>
        <label>Override<select value={nv.key} onChange={(e) => setNv({ ...nv, key: e.target.value, part: "" })}>
          {PART_KEYS.filter(([k]) => k in (rows[0]?.config || {})).map(([k, , l]) => <option key={k} value={k}>{l}</option>)}</select></label>
        <label>With<select value={nv.part} onChange={(e) => setNv({ ...nv, part: e.target.value })} data-testid="nv-part">
          <option value="">(no override)</option>{Object.values(parts).filter((p) => p.cls === cls(nv.key)).map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></label>
        <button data-testid="nv-add" onClick={async () => {
          try {
            await hw.addVariant(hid, { sku_code: nv.sku_code || undefined, name: nv.name || undefined, region: nv.region, keyboard: nv.keyboard,
              overrides: nv.part ? { [nv.key]: nv.part } : {} });
            refresh("SKU added"); setNv({ ...nv, sku_code: "", name: "", part: "" });
          } catch (e) { onError(e); }
        }}>Add SKU</button>
      </div>
    </div>
  );
}

function Review({ proj, hid, cat, refresh, onError }: { proj: Any; hid: string; cat: CatalogResp; refresh: (m: string) => void; onError: (e: unknown) => void }) {
  const [by, setBy] = useState("");
  const [pub, setPub] = useState({ mode: "new_family", target_product: "", target_sku: "", flagship_sku: "" });
  const open = proj.flags.filter((f: Any) => !f.resolved);
  const act = async (action: string, extra: Any = {}) => {
    try { await hw.workflow(hid, { action, by, ...extra }); refresh(`Workflow: ${action}`); } catch (e) { onError(e); }
  };
  const targets = cat.products.filter((p) => p.template === proj.template);
  const tgt = targets.find((p) => p.id === pub.target_product);
  return (
    <div className="grid2">
      <section>
        <h3>Affected assets to review ({open.length})</h3>
        {open.length === 0 ? <p className="ok" data-testid="no-flags">Nothing waiting for review.</p> : (
          <table className="table small" data-testid="flag-table"><thead><tr><th>SKU</th><th>Asset</th><th>Changed by</th><th></th></tr></thead>
            <tbody>{open.map((f: Any) => (
              <tr key={f.id}><td>{f.sku_code}</td><td>{f.label}</td><td className="small">{f.reasons.join("; ")}</td>
                <td><button data-testid={`resolve-${f.id}`} onClick={async () => {
                  try { await hw.resolve(hid, f.id); refresh(`Resolved ${f.label}`); } catch (e) { onError(e); }
                }}>{f.asset === "drawings" ? "Regenerate" : "Mark reviewed"}</button></td></tr>))}</tbody></table>)}
        <p className="muted small">A flag can only be cleared when its automatic checks pass (no clashes, no electrical errors, no failed or missing calculation inputs).</p>
        <h3>Release gates</h3>
        <table className="table small" data-testid="gates"><thead><tr><th>SKU</th><th>Validation</th><th>Blocking items</th></tr></thead>
          <tbody>{proj.gates.map((g: Any) => (
            <tr key={g.sku_code}><td>{g.sku_code}</td><td><span className={`badge ${statusClass(g.validation)}`}>{g.validation}</span></td>
              <td className="small">{[...g.errors, ...g.reviews, ...g.open_flags, ...(g.drawings_current ? [] : ["Drawings need regeneration"])].join("; ") || "None"}</td></tr>))}</tbody></table>
      </section>
      <section>
        <h3>Approval workflow</h3>
        <ol className="flow" data-testid="flow">{["Draft", "In review", "Approved", "Released"].map((s) => (
          <li key={s} className={proj.status === s ? "on" : ""}>{s}</li>))}</ol>
        <label>Your name (recorded with the action)<input value={by} onChange={(e) => setBy(e.target.value)} data-testid="wf-by" /></label>
        <div className="actions">
          {proj.status === "Draft" && <button className="primary" onClick={() => act("submit")} data-testid="wf-submit">Submit for review</button>}
          {proj.status === "In review" && <><button className="primary" onClick={() => act("approve")} data-testid="wf-approve">Approve</button>
            <button onClick={() => act("reject")}>Send back to draft</button></>}
        </div>
        {proj.status === "Approved" && (
          <div className="card inset">
            <h4>Release and publish to the Library</h4>
            <label>Publish as<select value={pub.mode} onChange={(e) => setPub({ ...pub, mode: e.target.value })} data-testid="pub-mode">
              <option value="">Do not publish (release package only)</option>
              <option value="new_family">New product family</option><option value="new_sku">New SKU under an existing product</option>
              <option value="new_revision">New revision of an existing SKU</option></select></label>
            {(pub.mode === "new_sku" || pub.mode === "new_revision") && <label>Library product<select value={pub.target_product}
              onChange={(e) => setPub({ ...pub, target_product: e.target.value, target_sku: "" })}><option value="">—</option>
              {targets.map((p) => <option key={p.id} value={p.id}>{p.brand} {p.model}</option>)}</select></label>}
            {pub.mode === "new_revision" && tgt && <label>SKU<select value={pub.target_sku} onChange={(e) => setPub({ ...pub, target_sku: e.target.value })}>
              <option value="">—</option>{tgt.skus.map((s) => <option key={s.id} value={s.id}>{s.id} (rev {s.revision})</option>)}</select></label>}
            {pub.mode && pub.mode !== "new_revision" && <label>Designate as the family's flagship (authorized user)<select value={pub.flagship_sku}
              onChange={(e) => setPub({ ...pub, flagship_sku: e.target.value })} data-testid="pub-flagship"><option value="">No</option>
              {proj.variants.map((v: Any) => <option key={v.id} value={v.sku_code}>{v.sku_code}</option>)}</select></label>}
            <button className="primary" data-testid="wf-release" onClick={() => act("release", { publish: pub.mode ? pub : null })}>Release</button>
          </div>
        )}
        <h4>Releases</h4>
        {proj.releases.length === 0 ? <p className="muted small">None yet.</p> : <ul data-testid="releases">{proj.releases.map((r: Any) => (
          <li key={r.n}><a href={hw.releaseUrl(hid, r.n)}>R{String(r.n).padStart(2, "0")} — {r.sku_codes.join(", ")}</a> · rev {r.identity.revision} · package {r.package_hash}
            {r.published && <> · published to Library ({r.published.mode.replace("_", " ")}: {r.published.product_id})</>}</li>))}</ul>}
        <p className="muted small">Each release package holds drawings (SVG, DXF), schematic sheets, BOM, calculation notes, a glTF assembly and a configuration
          summary for every SKU, all carrying the same revision identifiers, plus a manifest with source lineage.</p>
        <h4>Approval log</h4>
        <ul className="small">{proj.approvals.slice().reverse().map((a: Any, i: number) => <li key={i}>{a.at.replace("T", " ").slice(0, 16)} — {a.action} by {a.by}{a.note ? ` (${a.note})` : ""}</li>)}</ul>
      </section>
    </div>
  );
}

function ProjHistory({ proj }: { proj: Any }) {
  return (
    <div className="grid2">
      <section><h3>Engineering changes</h3>
        <table className="table small"><thead><tr><th>Rev</th><th>When</th><th>Change</th></tr></thead>
          <tbody>{proj.history.slice().reverse().map((h: Any) => <tr key={h.rev}><td>{h.rev}</td><td>{h.at.replace("T", " ").slice(0, 16)}</td><td>{h.message}</td></tr>)}</tbody></table></section>
      <section><h3>Source</h3>
        <table className="table small"><tbody>{Object.entries(proj.source).map(([k, v]) => <tr key={k}><th>{k}</th><td>{String(v)}</td></tr>)}</tbody></table>
        <p className="small">The Library record stays unchanged; this project can always identify the exact source revision it used.</p>
        <h4>Resolved reviews</h4>
        <ul className="small">{proj.flags.filter((f: Any) => f.resolved).map((f: Any) => <li key={f.id}>{f.id} {f.sku_code}: {f.label} — {f.reasons.join("; ")}</li>)}</ul>
      </section>
    </div>
  );
}

export function ProjectList({ open }: { open: (hid: string) => void }) {
  const [rows, setRows] = useState<Any[] | null>(null);
  useEffect(() => { hw.projects().then(setRows).catch(() => setRows([])); }, []);
  return (
    <div className="card">
      <h2>Hardware projects</h2>
      <p className="muted small">Create one with <b>Copy to Project</b> on any Library product, SKU or asset.</p>
      {!rows ? "Loading…" : rows.length === 0 ? <p data-testid="no-projects">No hardware projects yet.</p> : (
        <table className="table" data-testid="hw-projects"><thead><tr><th>Project</th><th>Identity</th><th>Source</th><th>Status</th><th>SKUs</th><th>To review</th><th>Updated</th></tr></thead>
          <tbody>{rows.map((p) => <tr key={p.id} onClick={() => open(p.id)} style={{ cursor: "pointer" }}>
            <td><b>{p.name}</b></td><td>{p.identity.brand} {p.identity.model} rev {p.identity.revision}</td><td className="small">{p.source?.label}</td>
            <td><span className={`badge st-${p.status.replace(/\s/g, "")}`}>{p.status}</span></td><td>{p.variants}</td><td>{p.open_flags}</td>
            <td className="small">{p.updated_at.replace("T", " ").slice(0, 16)}</td></tr>)}</tbody></table>)}
    </div>
  );
}
