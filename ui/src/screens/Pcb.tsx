import { useEffect, useMemo, useRef, useState } from "react";
import { api } from "../api";
import { DiagnosticsPanel } from "../components/Inspector";
import type { BoardBundle, BoardDef, Design, Highlight, PcbFootprint, PcbLayout, PlacedPad } from "../types";
import { newId } from "../util";
import { ExportBar } from "./Exports";

interface Props {
  pid: string;
  design: Design;
  board: BoardDef | null;
  bundle: BoardBundle | null;
  update: (fn: (d: Design) => Design) => void;
  highlight: Highlight | null;
  setHighlight: (h: Highlight | null) => void;
  flush: () => Promise<void>;
}

type Tool = "select" | "track" | "outline";
const MIL = 0.0254;

function setPcb(update: Props["update"], fn: (p: PcbLayout) => PcbLayout) {
  update((d) => (d.pcb ? { ...d, pcb: fn(d.pcb) } : d));
}

export function Pcb({ pid, design, board, bundle, update, highlight, setHighlight, flush }: Props) {
  const svgRef = useRef<SVGSVGElement>(null);
  const pcb = design.pcb!;
  const res = bundle?.pcb;
  const view = res?.view;
  const [sel, setSel] = useState<string | null>(null);
  const [selTrack, setSelTrack] = useState<string | null>(null);
  const [tool, setTool] = useState<Tool>("select");
  const [layer, setLayer] = useState<"F.Cu" | "B.Cu">("F.Cu");
  const [trackStart, setTrackStart] = useState<PlacedPad | null>(null);
  const [drag, setDrag] = useState<null | { kind: "fp"; id: string; sx: number; sy: number; dx: number; dy: number } | { kind: "vertex"; i: number; x: number; y: number }>(null);
  const [verify, setVerify] = useState<Awaited<ReturnType<typeof api.verifyPcb>> | null>(null);
  const [msg, setMsg] = useState("");

  const xs = pcb.outline.map((p) => p[0]), ys = pcb.outline.map((p) => p[1]);
  const bx0 = Math.min(0, ...xs) - 8, bx1 = Math.max(70, ...xs) + 8, by0 = Math.min(0, ...ys) - 8, by1 = Math.max(55, ...ys) + 8;
  const unplacedX = pcb.footprints.some((f) => f.x > bx1 - 8) ? Math.max(...pcb.footprints.map((f) => f.x)) + 12 : bx1;
  const vb = `${bx0} ${-by1} ${unplacedX - bx0} ${by1 - by0}`;

  const world = (e: { clientX: number; clientY: number }): [number, number] => {
    const svg = svgRef.current!;
    const pt = svg.createSVGPoint();
    pt.x = e.clientX; pt.y = e.clientY;
    const m = svg.getScreenCTM();
    const p = m ? pt.matrixTransform(m.inverse()) : pt;
    return [p.x, -p.y];
  };
  const snap = (v: number, fine: boolean) => { const g = fine ? 0.05 : 0.25; return Math.round(v / g) * g; };

  const fpOf = (cid: string) => pcb.footprints.find((f) => f.component === cid);
  const setFp = (cid: string, patch: Partial<PcbFootprint>) =>
    setPcb(update, (p) => ({ ...p, footprints: p.footprints.map((f) => (f.component === cid ? { ...f, ...patch } : f)) }));

  const delta = (cid: string) => (drag?.kind === "fp" && drag.id === cid ? [drag.dx, drag.dy] : [0, 0]);
  const comp = (cid: string) => design.components.find((c) => c.id === cid);
  const moduleId = bundle?.report.module ?? null;

  const padHl = (p: PlacedPad) => {
    if (!highlight) return false;
    if (highlight.net && p.net === highlight.net) return true;
    return !!highlight.signal && p.component === moduleId && !!p.port && board?.label_to_signal[p.port] === highlight.signal;
  };

  const onPadDown = (e: React.PointerEvent, p: PlacedPad) => {
    e.stopPropagation();
    const signal = p.component === moduleId && p.port ? board?.label_to_signal[p.port] ?? null : null;
    setHighlight({ net: p.net, signal, source: "pcb" });
    if (tool === "track") {
      if (!p.net) { setMsg("That pad has no net."); return; }
      if (!trackStart) { setTrackStart(p); setMsg(`Track from ${p.ref}.${p.pad} (${p.net}): click another pad on the same net.`); return; }
      if (trackStart.net !== p.net) { setMsg(`Pads are on different nets (${trackStart.net} / ${p.net}).`); return; }
      const lay = trackStart.layers.includes(layer) && p.layers.includes(layer) ? layer : (trackStart.layers.find((l) => p.layers.includes(l)) as "F.Cu" | "B.Cu" | undefined);
      if (!lay) { setMsg("The two pads share no copper layer; choose THT pads or put the parts on one side."); setTrackStart(null); return; }
      const pts = [[trackStart.x, trackStart.y], [p.x, trackStart.y], [p.x, p.y]].filter((q, i, a) => i === 0 || q[0] !== a[i - 1][0] || q[1] !== a[i - 1][1]);
      setPcb(update, (pc) => ({ ...pc, tracks: [...pc.tracks, { id: newId("trk"), net: p.net!, layer: lay, width: pc.rules.track_width, points: pts }] }));
      setTrackStart(null);
      setMsg(`Track added on ${lay}.`);
      return;
    }
    setSel(p.component);
  };

  const onFpDown = (e: React.PointerEvent, cid: string) => {
    e.stopPropagation();
    setSel(cid); setSelTrack(null);
    const f = fpOf(cid);
    if (tool !== "select" || !f || f.locked) return;
    (svgRef.current as Element).setPointerCapture?.(e.pointerId);
    const [x, y] = world(e);
    setDrag({ kind: "fp", id: cid, sx: x, sy: y, dx: 0, dy: 0 });
  };

  const onMove = (e: React.PointerEvent) => {
    if (!drag) return;
    const [x, y] = world(e);
    if (drag.kind === "fp") {
      const f = fpOf(drag.id)!;
      const nx = snap(f.x + x - drag.sx, e.shiftKey), ny = snap(f.y + y - drag.sy, e.shiftKey);
      setDrag({ ...drag, dx: +(nx - f.x).toFixed(4), dy: +(ny - f.y).toFixed(4) });
    } else {
      setDrag({ ...drag, x: snap(x, e.shiftKey), y: snap(y, e.shiftKey) });
    }
  };
  const onUp = () => {
    if (drag?.kind === "fp" && (drag.dx || drag.dy)) {
      const f = fpOf(drag.id)!;
      setFp(drag.id, { x: +(f.x + drag.dx).toFixed(4), y: +(f.y + drag.dy).toFixed(4) });
    }
    if (drag?.kind === "vertex") {
      const { i, x, y } = drag;
      setPcb(update, (p) => ({ ...p, outline: p.outline.map((q, j) => (j === i ? [+x.toFixed(3), +y.toFixed(3)] : q)) }));
    }
    setDrag(null);
  };

  const rotate = () => { const f = sel && fpOf(sel); if (f && !f.locked) setFp(f.component, { rotation: ((f.rotation + 90) % 360) as PcbFootprint["rotation"] }); };
  const flip = () => { const f = sel && fpOf(sel); if (f && !f.locked) setFp(f.component, { side: f.side === "top" ? "bottom" : "top" }); };
  const remove = () => {
    if (selTrack) { setPcb(update, (p) => ({ ...p, tracks: p.tracks.filter((t) => t.id !== selTrack) })); setSelTrack(null); return; }
    const f = sel && fpOf(sel);
    if (f && !f.locked) { setPcb(update, (p) => ({ ...p, footprints: p.footprints.filter((x) => x.component !== f.component) })); setSel(null); }
  };
  const onKey = (e: React.KeyboardEvent) => {
    const t = e.target as HTMLElement;
    if (["INPUT", "SELECT", "TEXTAREA"].includes(t.tagName)) return;
    if (e.key === "r") rotate();
    else if (e.key === "f") flip();
    else if (e.key === "Delete" || e.key === "Backspace") remove();
    else if (e.key === "Escape") { setTrackStart(null); setTool("select"); setSel(null); setHighlight(null); }
    else if (e.key === "t") setTool("track");
  };

  useEffect(() => { setVerify(null); }, [design.pcb]);

  const fpSel = sel ? fpOf(sel) : undefined;
  const placedSel = view?.footprints.find((f) => f.component === sel);
  const resetOutline = () => board && setPcb(update, (p) => ({ ...p, outline: board.outline_mil.map(([x, y]) => [+(x * MIL).toFixed(4), +(y * MIL).toFixed(4)]) }));
  const [rect, setRect] = useState({ w: 68.58, h: 53.34 });
  const unplaced = useMemo(() => (res?.diagnostics ?? []).filter((d) => d.code === "not_placed").length, [res]);

  return (
    <div className="board-layout" tabIndex={0} onKeyDown={onKey}>
      <div className="center">
        <div className="toolbar" role="toolbar" aria-label="PCB tools">
          <button className={tool === "select" ? "on" : ""} onClick={() => { setTool("select"); setTrackStart(null); }}>Select / move</button>
          <button className={tool === "track" ? "on" : ""} data-testid="tool-track" onClick={() => setTool("track")} title="Track (T): click two pads on one net">Track</button>
          <select value={layer} onChange={(e) => setLayer(e.target.value as "F.Cu" | "B.Cu")} aria-label="Copper layer"><option>F.Cu</option><option>B.Cu</option></select>
          <button className={tool === "outline" ? "on" : ""} data-testid="tool-outline" onClick={() => setTool("outline")}>Edit outline</button>
          <span className="sep" />
          <button onClick={rotate} disabled={!fpSel || fpSel.locked} title="Rotate 90° (R)">Rotate</button>
          <button onClick={flip} disabled={!fpSel || fpSel.locked} title="Move to the other side (F)">Flip side</button>
          <button onClick={remove} disabled={!(fpSel && !fpSel.locked) && !selTrack} title="Delete (Del)">Delete</button>
          <button disabled={!unplaced} data-testid="place-unplaced" onClick={async () => {
            await flush();
            const r = await api.placeUnplaced(design);
            update(() => r.design);
            setMsg(`Placed ${r.placed} footprint(s).`);
          }}>Place unplaced parts{unplaced ? ` (${unplaced})` : ""}</button>
          <span className="sep" />
          <ExportBar pid={pid} design={design} flush={flush} gerbers />
        </div>
        <div className="canvas-hint">{trackStart ? `Track from ${trackStart.ref}.${trackStart.pad} — click a pad on ${trackStart.net}` : msg ||
          "Drag footprints (grid 0.25 mm, Shift 0.05 mm) · R rotate · F flip · click a pad to highlight its net · origin is the board's lower-left corner"}
          <span className="coords">{res ? `${res.summary.width_mm} × ${res.summary.height_mm} mm · ${res.summary.footprints} footprints · ${res.summary.pads} pads · ${res.summary.unrouted} unrouted` : ""}</span></div>
        <svg ref={svgRef} className="pcbview" viewBox={vb} data-testid="pcbview" onPointerMove={onMove} onPointerUp={onUp}
          onPointerDown={() => { setSel(null); setSelTrack(null); }}>
          <polygon className="pcb-outline" points={pcb.outline.map((p, i) => drag?.kind === "vertex" && drag.i === i ? `${drag.x},${-drag.y}` : `${p[0]},${-p[1]}`).join(" ")} />
          {view?.keepouts.map((k, i) => <rect key={i} className="pcb-keepout" x={k.rect[0]} y={-k.rect[3]} width={k.rect[2] - k.rect[0]} height={k.rect[3] - k.rect[1]}><title>{k.label}</title></rect>)}
          {view?.footprints.map((f) => {
            const [dx, dy] = delta(f.component);
            const c = f.courtyard;
            return (
              <g key={f.component} className="pcb-fp" data-testid={`fp-${f.ref}`} onPointerDown={(e) => onFpDown(e, f.component)}>
                {!f.board_interface && <rect className={`pcb-court ${sel === f.component ? "sel" : ""}`} x={c[0] + dx} y={-(c[3] + dy)} width={c[2] - c[0]} height={c[3] - c[1]} />}
                {f.silk.map((s, i) => <line key={i} className="pcb-silk" x1={s[0] + dx} y1={-(s[1] + dy)} x2={s[2] + dx} y2={-(s[3] + dy)} opacity={f.side === "bottom" ? 0.35 : 1} />)}
                {!f.board_interface && <text className="pcb-ref" x={(c[0] + c[2]) / 2 + dx} y={-((c[1] + c[3]) / 2 + dy) + 0.4} textAnchor="middle">{f.ref}</text>}
              </g>
            );
          })}
          {view?.tracks.map((t) => (
            <polyline key={t.id} className={`pcb-track ${t.layer[0]} ${highlight?.net === t.net ? "hl" : ""}`} strokeWidth={selTrack === t.id ? t.width * 1.8 : t.width}
              points={t.points.map((p) => `${p[0]},${-p[1]}`).join(" ")} onPointerDown={(e) => { e.stopPropagation(); setSelTrack(t.id); setSel(null); setHighlight({ net: t.net, source: "pcb" }); }} />
          ))}
          {view?.pads.map((p, i) => {
            const [dx, dy] = delta(p.component);
            const cls = `pcb-pad ${p.drill ? "tht" : p.layers.includes("B.Cu") ? "bottom" : ""} ${padHl(p) ? "hl" : ""}`;
            const x = p.x + dx, y = p.y + dy;
            return (
              <g key={i} onPointerDown={(e) => onPadDown(e, p)} data-testid={`pcbpad-${p.ref}-${p.pad}`} data-net={p.net ?? ""}>
                {p.shape === "circle" ? <circle className={cls} cx={x} cy={-y} r={p.w / 2} /> :
                  <rect className={cls} x={x - p.w / 2} y={-y - p.h / 2} width={p.w} height={p.h} rx={p.shape === "oval" ? Math.min(p.w, p.h) / 2 : 0.05} />}
                {p.drill && <circle className="pcb-drill" cx={x} cy={-y} r={p.drill / 2} />}
                <title>{`${p.ref}.${p.pad}${p.port ? ` (${p.port})` : ""} — ${p.net ?? "no net"}`}</title>
              </g>
            );
          })}
          {view?.holes.map((h, i) => <circle key={i} className="pcb-hole" cx={h.x} cy={-h.y} r={h.drill / 2}><title>{h.label} Ø{h.drill} mm</title></circle>)}
          {!drag && res?.ratsnest.map((r, i) => <line key={i} className={`pcb-rats ${highlight?.net === r.net ? "hl" : ""}`} x1={r.a[0]} y1={-r.a[1]} x2={r.b[0]} y2={-r.b[1]} />)}
          {tool === "outline" && pcb.outline.map((p, i) => (
            <circle key={i} className="pcb-vertex" cx={drag?.kind === "vertex" && drag.i === i ? drag.x : p[0]} cy={-(drag?.kind === "vertex" && drag.i === i ? drag.y : p[1])} r={0.9}
              data-testid={`vertex-${i}`}
              onPointerDown={(e) => { e.stopPropagation(); (svgRef.current as Element).setPointerCapture?.(e.pointerId); setDrag({ kind: "vertex", i, x: p[0], y: p[1] }); }} />
          ))}
        </svg>
        {res && <DiagnosticsPanel diagnostics={res.diagnostics} readyText="No DRC issues."
          onSelect={(id) => setSel(id)} onIssue={(d) => d.net && setHighlight({ net: d.net, source: "drc" })} />}
      </div>
      <aside className="side">
        {placedSel && fpSel ? (
          <>
            <h3>{placedSel.ref} <span className="muted small">{placedSel.footprint}</span></h3>
            <p className="muted small">{comp(fpSel.component)?.kind === "U" ? "" : comp(fpSel.component)?.params.resistance ?? comp(fpSel.component)?.params.capacitance ?? ""}</p>
            <div className="row">
              <label>X (mm)<input type="number" step="0.05" value={fpSel.x} disabled={fpSel.locked} data-testid="fp-x" onChange={(e) => setFp(fpSel.component, { x: +e.target.value })} /></label>
              <label>Y (mm)<input type="number" step="0.05" value={fpSel.y} disabled={fpSel.locked} data-testid="fp-y" onChange={(e) => setFp(fpSel.component, { y: +e.target.value })} /></label>
            </div>
            <div className="row">
              <label>Rotation<select value={fpSel.rotation} disabled={fpSel.locked} data-testid="fp-rot" onChange={(e) => setFp(fpSel.component, { rotation: +e.target.value as PcbFootprint["rotation"] })}>
                {[0, 90, 180, 270].map((r) => <option key={r} value={r}>{r}° CCW</option>)}</select></label>
              <label>Side<select value={fpSel.side} disabled={fpSel.locked} onChange={(e) => setFp(fpSel.component, { side: e.target.value as "top" | "bottom" })}><option value="top">Top</option><option value="bottom">Bottom</option></select></label>
            </div>
            <label className="chk"><input type="checkbox" checked={fpSel.locked} onChange={(e) => setFp(fpSel.component, { locked: e.target.checked })} /> Locked</label>
            <h4>Pads</h4>
            <ul className="netlist">{view?.pads.filter((p) => p.component === fpSel.component).slice(0, 80).map((p) => <li key={p.pad}><code>{p.pad}</code>{p.port && p.port !== p.pad ? ` ${p.port}` : ""} → <code>{p.net ?? "—"}</code></li>)}</ul>
          </>
        ) : (
          <>
            <h3>Board</h3>
            <table className="kv"><tbody>
              <tr><th>Size</th><td>{res?.summary.width_mm} × {res?.summary.height_mm} mm</td></tr>
              <tr><th>Thickness</th><td>{pcb.thickness_mm} mm, 2 layers</td></tr>
              <tr><th>Clearance</th><td>{pcb.rules.clearance} mm</td></tr>
              <tr><th>Track width</th><td>{pcb.rules.track_width} mm</td></tr>
              <tr><th>Edge clearance</th><td>{pcb.rules.edge_clearance} mm</td></tr>
            </tbody></table>
            {board && <p className="muted small" data-testid="pcb-geometry-status">Leonardo geometry: {board.status.geometry[0]}. {board.status.geometry[1]}</p>}
            <h4>Outline (mm)</h4>
            <table className="kv"><tbody>{pcb.outline.map((p, i) => (
              <tr key={i}><th>#{i + 1}</th><td className="row">
                <input type="number" step="0.1" value={p[0]} aria-label={`Vertex ${i + 1} x`} onChange={(e) => setPcb(update, (pc) => ({ ...pc, outline: pc.outline.map((q, j) => (j === i ? [+e.target.value, q[1]] : q)) }))} />
                <input type="number" step="0.1" value={p[1]} aria-label={`Vertex ${i + 1} y`} onChange={(e) => setPcb(update, (pc) => ({ ...pc, outline: pc.outline.map((q, j) => (j === i ? [q[0], +e.target.value] : q)) }))} />
              </td></tr>
            ))}</tbody></table>
            <div className="row">
              <button onClick={resetOutline} disabled={!board}>Leonardo outline</button>
              <label>W<input type="number" value={rect.w} onChange={(e) => setRect({ ...rect, w: +e.target.value })} /></label>
              <label>H<input type="number" value={rect.h} onChange={(e) => setRect({ ...rect, h: +e.target.value })} /></label>
              <button onClick={() => setPcb(update, (p) => ({ ...p, outline: [[0, 0], [rect.w, 0], [rect.w, rect.h], [0, rect.h]] }))}>Rectangle</button>
            </div>
          </>
        )}
        <h4>Manufacturing files</h4>
        <p className="muted small">Gerber X2 (copper, mask, silkscreen, profile) and Excellon drill (plated and non-plated). Export is blocked while DRC has errors.</p>
        <button data-testid="verify-files" onClick={async () => { await flush(); setVerify(await api.verifyPcb(pid)); }}>Verify files against layout</button>
        {verify && (
          <div data-testid="verify-result">
            <p className={verify.ok ? "ok" : "error"}><b>{verify.ok ? "All files match the layout." : "Mismatch between files and layout."}</b>
              {" "}Profile {verify.board.gerber_width_mm} × {verify.board.gerber_height_mm} mm.</p>
            <table className="table small"><thead><tr><th>File</th><th>Expected</th><th>Found</th><th>Mismatch</th></tr></thead>
              <tbody>{verify.layers.map((r) => <tr key={r.file}><td>{r.file}</td><td>{r.expected}</td><td>{r.found}</td><td className={r.mismatches ? "error" : "ok"}>{r.mismatches}</td></tr>)}</tbody></table>
          </div>
        )}
      </aside>
    </div>
  );
}
