// Engineering-asset panels shared by Library product pages and hardware projects.
import { useEffect, useRef, useState } from "react";
import { hw, fmt, statusClass, type Any } from "./api";
import { Viewer3D } from "./Viewer3D";

export type Ctx = {
  pkg: Any; base: string; extra: string; selected: string[]; setSelected: (ids: string[]) => void;
  project?: { hid: string; refresh: (msg?: string) => void; onError: (e: unknown) => void; flags: Any[] };
  onCopy?: (assetId: string) => void;
};

export function CopyBtn({ ctx, asset, label = "Copy to Project" }: { ctx: Ctx; asset: string; label?: string }) {
  if (!ctx.onCopy) return null;
  return <button className="copy-btn" onClick={() => ctx.onCopy!(asset)} data-testid={`copy-${asset}`}>{label}</button>;
}

function Evidence({ e }: { e?: string }) {
  if (!e) return null;
  return <span className={`tag ev-${e.toLowerCase().replace(/[^a-z]/g, "")}`}>{e}</span>;
}

/** Fetches a server-rendered SVG and highlights elements whose data-node is selected. */
export function SvgPane({ url, selected, onPick, testid }: { url: string; selected: string[]; onPick?: (node: string) => void; testid?: string }) {
  const [svg, setSvg] = useState("");
  const [err, setErr] = useState("");
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    let live = true;
    setErr("");
    hw.text(url).then((t) => live && setSvg(t)).catch((e) => live && setErr(String(e.message || e)));
    return () => { live = false; };
  }, [url]);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.querySelectorAll("[data-node]").forEach((n) => {
      const id = n.getAttribute("data-node") || "";
      n.classList.toggle("hl", !!id && selected.includes(id));
    });
  }, [svg, selected]);
  if (err) return <p className="error">{err}</p>;
  return (
    <div ref={ref} className="svgpane" data-testid={testid}
      onClick={(e) => {
        const t = (e.target as Element).closest("[data-node]");
        const id = t?.getAttribute("data-node");
        if (id && onPick) onPick(id);
      }}
      // SVG text comes from our own service and is built with escaped values.
      dangerouslySetInnerHTML={{ __html: svg }} />
  );
}

export function AssemblyTab({ ctx }: { ctx: Ctx }) {
  const a = ctx.pkg.assembly;
  const ch = a.checks;
  const clashIds: string[] = ch.interference.flatMap((x: Any) => [x.a, x.b]);
  const flag = ctx.project?.flags.find((f) => f.asset === "fit" && !f.resolved);
  return (
    <div>
      <div className="row-between">
        <h3>3D assembly <Evidence e={ctx.pkg.evidence?.assembly} /></h3>
        <div className="actions">
          <a className="button" href={hw.fileUrl(ctx.base, "assembly.gltf", ctx.extra)}>Download glTF</a>
          <CopyBtn ctx={ctx} asset="assembly" label="Copy assembly to project" />
        </div>
      </div>
      {flag && <FlagBanner ctx={ctx} flag={flag} />}
      <Viewer3D asm={a} selected={ctx.selected} onSelect={ctx.setSelected} clashes={clashIds} />
      <div className="grid2">
        <section>
          <h4>Interference checks</h4>
          {ch.interference.length === 0 && ch.envelope.length === 0
            ? <p className="ok" data-testid="no-clash">No interferences. All parts inside the envelope.</p>
            : <ul data-testid="clash-list">
              {ch.interference.map((x: Any, i: number) => (
                <li key={i} className="error"><button className="link" onClick={() => ctx.setSelected([x.a, x.b])}>
                  {x.a_name} ↔ {x.b_name}</button>: overlap {x.overlap_mm.join(" × ")} mm</li>))}
              {ch.envelope.map((x: Any, i: number) => (
                <li key={`e${i}`} className="error"><button className="link" onClick={() => ctx.setSelected([x.node])}>{x.name}</button>
                  {" "}is {x.excess_mm} mm outside the envelope</li>))}
            </ul>}
          <h4>Mounting points</h4>
          {ch.mounts.length === 0 ? <p className="ok small">All mounting points clear.</p>
            : <ul>{ch.mounts.map((x: Any, i: number) => <li key={i} className="error">{x.message}</li>)}</ul>}
        </section>
        <section>
          <h4>Space checks (heatsink, I/O, battery, connectors)</h4>
          <table className="table small"><thead><tr><th>Part</th><th>Headroom above</th><th>Nearest part (service gap)</th></tr></thead>
            <tbody>{ch.clearance.map((c: Any) => (
              <tr key={c.node} className={ctx.selected.includes(c.node) ? "current" : ""}>
                <td><button className="link" onClick={() => ctx.setSelected([c.node])}>{c.name}</button></td>
                <td>{fmt(c.headroom_mm)} mm <span className="muted">to {c.above}</span></td>
                <td>{c.nearest ? `${fmt(c.clearance_mm)} mm to ${c.nearest_name}` : "—"}</td></tr>))}</tbody></table>
          <p className="muted small">Estimated mass {fmt(a.mass_g / 1000, 3)} kg (sum of parts).</p>
        </section>
      </div>
    </div>
  );
}

export function FlagBanner({ ctx, flag }: { ctx: Ctx; flag: Any }) {
  const [busy, setBusy] = useState(false);
  return (
    <div className="banner flag" data-testid={`flag-${flag.asset}`}>
      <span><b>Needs review:</b> {flag.label} — changed by {flag.reasons.join("; ")}</span>
      {ctx.project && <button disabled={busy} onClick={async () => {
        setBusy(true);
        try { await hw.resolve(ctx.project!.hid, flag.id); ctx.project!.refresh(`Resolved: ${flag.label}`); }
        catch (e) { ctx.project!.onError(e); } finally { setBusy(false); }
      }}>{flag.asset === "drawings" ? "Regenerate and approve" : "Mark reviewed"}</button>}
    </div>
  );
}

export function DrawingsTab({ ctx }: { ctx: Ctx }) {
  const d = ctx.pkg.drawings;
  const [view, setView] = useState("top");
  const flag = ctx.project?.flags.find((f) => f.asset === "drawings" && !f.resolved);
  const status = ctx.pkg.drawing_status;
  return (
    <div>
      <div className="row-between">
        <h3>2D drawings <Evidence e={ctx.pkg.evidence?.drawings} /></h3>
        <div className="actions">
          <a className="button" href={hw.fileUrl(ctx.base, "drawings.svg", ctx.extra)} data-testid="dl-svg">SVG</a>
          <a className="button" href={hw.fileUrl(ctx.base, "drawings.dxf", ctx.extra)} data-testid="dl-dxf">DXF</a>
          <button onClick={() => window.open(hw.fileUrl(ctx.base, "drawings.svg", ctx.extra), "_blank")?.print?.()}
            title="Opens the drawing sheet; use the browser's Print → Save as PDF">PDF (print)</button>
          <CopyBtn ctx={ctx} asset={`drawing:${view}`} label="Copy this drawing" />
        </div>
      </div>
      {status && (status.needs_regeneration
        ? <div className="banner" data-testid="drawings-stale">Geometry changed since drawing revision {status.rev}. The views below already show the new geometry;
          {" "}regenerate to issue revision {status.rev + 1}.
          {ctx.project && <button onClick={async () => {
            try { await hw.regenerate(ctx.project!.hid, ctx.pkg.variant?.id); ctx.project!.refresh("Drawings regenerated"); }
            catch (e) { ctx.project!.onError(e); }
          }} data-testid="regenerate">Regenerate drawings</button>}</div>
        : <p className="muted small">Drawing revision {d.meta.revision} is current.</p>)}
      {flag && !status?.needs_regeneration && <FlagBanner ctx={ctx} flag={flag} />}
      <div className="tabs-inline" role="tablist">
        {d.views.map((v: Any) => <button key={v.id} className={view === v.id ? "on" : ""} onClick={() => setView(v.id)}
          data-testid={`view-${v.id}`}>{v.title.split(" (")[0]}</button>)}
      </div>
      <SvgPane url={hw.svgUrl(ctx.base, "drawing", view, `${ctx.extra}&r=${ctx.pkg.hashes.package}`)} selected={ctx.selected}
        onPick={(n) => ctx.setSelected([n])} testid="drawing-svg" />
      <div className="grid2">
        <section>
          <h4>Mounting holes</h4>
          <table className="table small"><thead><tr><th>Hole</th><th>X (board)</th><th>Y (board)</th><th>Ø / tol.</th></tr></thead>
            <tbody>{d.mount_holes.map((m: Any) => <tr key={m.id}><td>{m.id}{m.moved ? " (moved)" : ""}</td><td>{fmt(m.x_board)}</td>
              <td>{fmt(m.y_board)}</td><td>{m.dia} {m.tol}</td></tr>)}</tbody></table>
        </section>
        <section className="small">
          <h4>Title block</h4>
          <p>{d.meta.title}<br />Drawing {d.meta.drawing_no} · revision {d.meta.revision} · {d.projection} projection<br />
            General tolerance {d.general_tolerance} · units {d.units}<br />Geometry {d.meta.geometry_hash}
            {d.meta.stamp && <><br /><b className="error">{d.meta.stamp}</b></>}</p>
        </section>
      </div>
    </div>
  );
}

export function SchematicsTab({ ctx }: { ctx: Ctx }) {
  const sc = ctx.pkg.schematics;
  const [sheet, setSheet] = useState("S1");
  const [edit, setEdit] = useState({ ref: "", pin: "", net: "" });
  if (!sc) return <MissingAsset label="Schematics" />;
  const sh = sc.sheets.find((s: Any) => s.id === sheet) || sc.sheets[0];
  const flag = ctx.project?.flags.find((f) => f.asset === `schematic:${sh.id}` && !f.resolved);
  const sym = sh.symbols.find((s: Any) => s.ref === edit.ref);
  return (
    <div>
      <div className="row-between">
        <h3>Schematics <Evidence e={ctx.pkg.evidence?.schematics} /></h3>
        <CopyBtn ctx={ctx} asset={`schematic:${sh.id}`} label="Copy this sheet" />
      </div>
      {ctx.pkg.evidence?.schematics === "Concept" &&
        <p className="banner">Reference Concept: board-level details of this product are not published. The verified part is the
          system architecture; the electrical sheets are illustrative.</p>}
      {flag && <FlagBanner ctx={ctx} flag={flag} />}
      <div className="tabs-inline">{sc.sheets.map((s: Any) => (
        <button key={s.id} className={sh.id === s.id ? "on" : ""} onClick={() => setSheet(s.id)} data-testid={`sheet-${s.id}`}>
          {s.id} {s.title}{sc.checks.some((c: Any) => c.sheet === s.id && c.severity === "error") ? " ⚠" : ""}</button>))}</div>
      <SvgPane url={hw.svgUrl(ctx.base, "schematic", sh.id, `${ctx.extra}&r=${ctx.pkg.hashes.package}`)}
        selected={ctx.selected} onPick={(n) => ctx.setSelected([n])} testid="schematic-svg" />
      <h4>Electrical checks</h4>
      {sc.checks.length === 0 ? <p className="ok" data-testid="erc-ok">No missing connections, duplicate designators or pin mismatches.</p>
        : <ul data-testid="erc-list">{sc.checks.map((c: Any, i: number) => (
          <li key={i} className={c.severity}>{c.sheet} {c.ref}: {c.message}</li>))}</ul>}
      {ctx.project && (
        <div className="card inset">
          <h4>Edit a pin connection on {sh.id}</h4>
          <div className="row">
            <label>Symbol<select value={edit.ref} onChange={(e) => setEdit({ ref: e.target.value, pin: "", net: "" })} data-testid="sch-sym">
              <option value="">—</option>{sh.symbols.map((s: Any) => <option key={s.ref} value={s.ref}>{s.ref} {s.name}</option>)}</select></label>
            <label>Pin<select value={edit.pin} onChange={(e) => setEdit({ ...edit, pin: e.target.value,
              net: sym?.pins.find((p: Any) => p.num === e.target.value)?.net || "" })} data-testid="sch-pin">
              <option value="">—</option>{sym?.pins.map((p: Any) => <option key={p.num} value={p.num}>{p.num} {p.name}</option>)}</select></label>
            <label>Net (or NC)<input value={edit.net} onChange={(e) => setEdit({ ...edit, net: e.target.value })} data-testid="sch-net" /></label>
            <button disabled={!edit.ref || !edit.pin} data-testid="sch-apply" onClick={async () => {
              try {
                await hw.schematic(ctx.project!.hid, { pins: { [`${sh.id}/${edit.ref}/${edit.pin}`]: edit.net.trim() || "NC" } });
                ctx.project!.refresh(`${edit.ref} pin ${edit.pin} → ${edit.net || "NC"}`);
              } catch (e) { ctx.project!.onError(e); }
            }}>Apply</button>
          </div>
        </div>
      )}
    </div>
  );
}

export function CalcsTab({ ctx }: { ctx: Ctx }) {
  const calcs: Any[] = ctx.pkg.calcs;
  const [open, setOpen] = useState<string>(calcs[0]?.id);
  const ws = calcs.find((w) => w.id === open) || calcs[0];
  const flag = ctx.project?.flags.find((f) => f.asset === `calc:${ws.id}` && !f.resolved);
  return (
    <div>
      <div className="row-between"><h3>Calculation notes <Evidence e={ctx.pkg.evidence?.calculations} /></h3>
        <CopyBtn ctx={ctx} asset={`calc:${ws.id}`} label="Copy this worksheet" /></div>
      <div className="calc-list">
        {calcs.map((w) => (
          <button key={w.id} className={w.id === ws.id ? "on" : ""} onClick={() => setOpen(w.id)} data-testid={`ws-${w.id}`}>
            {w.title} <span className={`badge ${statusClass(w.status)}`}>{w.status}</span></button>))}
      </div>
      {flag && <FlagBanner ctx={ctx} flag={flag} />}
      <section className="worksheet" data-testid="worksheet">
        <h4>{ws.title} <span className={`badge ${statusClass(ws.status)}`} data-testid="ws-status">{ws.status}</span>
          {" "}<span className="tag">{ws.kind}</span></h4>
        {ws.stale && <p className="warn small">Inputs changed since this worksheet was last reviewed.</p>}
        {ws.missing?.length > 0 && <p className="error small">Missing inputs: {ws.missing.join(", ")}</p>}
        <table className="table small"><thead><tr><th>Input</th><th>Value</th><th>Unit</th><th>Source</th></tr></thead>
          <tbody>{ws.inputs.map((i: Any) => (
            <tr key={i.name}><td>{i.label}</td>
              <td>{ctx.project && i.link === "manual"
                ? <input className="num" defaultValue={i.value} key={`${ws.id}-${i.name}-${i.value}`} data-testid={`in-${ws.id}-${i.name}`}
                  onBlur={async (e) => {
                    const v = e.target.value.trim();
                    if (v === String(i.value)) return;
                    try { await hw.calc(ctx.project!.hid, { worksheet: ws.id, name: i.name, value: v === "" ? null : Number(v) });
                      ctx.project!.refresh(`${ws.title}: ${i.label} = ${v}`); } catch (er) { ctx.project!.onError(er); }
                  }} />
                : fmt(i.value, 3)}{i.overridden ? " ✎" : ""}</td>
              <td>{i.unit}</td><td className="muted">{i.link}</td></tr>))}</tbody></table>
        <table className="table small"><thead><tr><th>Result</th><th>Formula</th><th>Value</th><th>Unit</th></tr></thead>
          <tbody>{ws.formulas.map((f: Any) => (
            <tr key={f.name}><td>{f.label}</td><td><code>{f.expr}</code></td><td data-testid={`res-${ws.id}-${f.name}`}><b>{fmt(f.value)}</b></td>
              <td>{f.unit}</td></tr>))}</tbody></table>
        <table className="table small"><thead><tr><th>Acceptance check</th><th>Level</th><th>Result</th></tr></thead>
          <tbody>{ws.checks.map((c: Any) => (
            <tr key={c.label}><td>{c.label}</td><td>{c.level}</td>
              <td className={c.ok ? "ok" : c.ok === false ? (c.level === "required" ? "error" : "warn") : ""}>
                {c.ok ? "Pass" : c.ok === false ? (c.level === "required" ? "Fail" : "Warning") : "n/a"}</td></tr>))}</tbody></table>
        <p className="small"><b>Assumptions:</b> {ws.assumptions.join(" ")} {ws.references.length > 0 && <><b>References:</b> {ws.references.join("; ")}</>}</p>
        <p className="muted small">Kinds: engineering estimate (this worksheet), simulation output, measured validation. Inputs hash {ws.inputs_hash}.</p>
      </section>
    </div>
  );
}

export function BomTab({ ctx }: { ctx: Ctx }) {
  const b = ctx.pkg.bom;
  const sch = ctx.pkg.schematics;
  const sel = (ln: Any) => ln.node_ids.some((n: string) => ctx.selected.includes(n));
  const active = b.lines.find(sel);
  return (
    <div>
      <div className="row-between">
        <h3>Bill of materials <Evidence e={ctx.pkg.evidence?.bom} /></h3>
        <div className="actions"><a className="button" href={hw.fileUrl(ctx.base, "bom.csv", ctx.extra)}>CSV</a>
          <CopyBtn ctx={ctx} asset={`bom:${active?.section || b.sections[0]}`} label="Copy this BOM section" /></div>
      </div>
      {active && (
        <div className="linkbar" data-testid="bom-links">
          <b>Item {active.item}: {active.name}</b> · Schematic: {active.designators.length ? active.designators.join(", ") : "no symbol"}
          {" "}· 3D / 2D: {active.node_ids.length ? `${active.node_ids.length} placed` : "not modelled (accessory)"}
          {sch && active.designators.length > 0 && <span className="muted"> — open the Schematics tab to see it highlighted.</span>}
          <div className="linkbar-3d"><Viewer3D asm={ctx.pkg.assembly} selected={ctx.selected} compact height={170} /></div>
        </div>
      )}
      <table className="table small bom" data-testid="bom-table">
        <thead><tr><th>#</th><th>Section</th><th>Qty</th><th>Part</th><th>MPN</th><th>Designators</th><th>Unit $</th><th>Ext. $</th>
          <th>Evidence</th><th>Approved alternatives</th></tr></thead>
        <tbody>{b.lines.map((ln: Any) => (
          <tr key={ln.part} className={sel(ln) ? "current" : ""} onClick={() => ctx.setSelected(ln.node_ids)} style={{ cursor: "pointer" }}
            data-testid={`bom-${ln.part}`}>
            <td>{ln.item}</td><td>{ln.section}</td><td>{ln.qty}</td><td>{ln.name}</td><td>{ln.mpn ? <code>{ln.mpn}</code> : <span className="muted">Not verified</span>}</td>
            <td>{ln.designators.join(" ")}</td><td>{fmt(ln.unit_cost)}</td><td>{fmt(ln.ext_cost)}</td><td>{ln.evidence}</td>
            <td className="muted">{ln.alternatives.map((a: Any) => a.name).join("; ")}</td></tr>))}</tbody>
        <tfoot><tr><td colSpan={7}><b>Total parts cost (estimate)</b></td><td><b data-testid="bom-total">{fmt(b.total_cost)}</b></td><td colSpan={2} /></tr></tfoot>
      </table>
      <p className="muted small">Click a line to highlight the part in the 3D view, the drawings and the schematic.</p>
    </div>
  );
}

export function MissingAsset({ label }: { label: string }) {
  return <div className="card inset"><h3>{label}</h3><p className="warn">Not available for this product yet. Reference data is needed
    (manufacturer drawings, published pinouts or measured data) before this asset can be built.</p></div>;
}

export function IssuesList({ pkg }: { pkg: Any }) {
  if (!pkg.issues.length) return <p className="ok">All checks pass.</p>;
  return <ul className="issues">{pkg.issues.map((i: Any, k: number) => <li key={k} className={i.severity === "review" ? "warning" : i.severity}>{i.message}</li>)}</ul>;
}
