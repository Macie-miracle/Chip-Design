import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { Component, Design, Diagnostic, Kind, Library, PortRef } from "../types";
import { newId } from "../util";
import { GRID, SymbolBody, valueText } from "./Symbols";

export type Selection = { type: "component" | "wire"; id: string } | null;
type Mode = { kind: "select" } | { kind: "place"; what: Kind } | { kind: "wire" };

interface Props {
  design: Design;
  library: Library;
  update: (fn: (d: Design) => Design) => void;
  undo: () => void;
  redo: () => void;
  selection: Selection;
  setSelection: (s: Selection) => void;
  diagnostics: Diagnostic[];
  portNet: Record<string, string>;
}

export function portPos(c: Pick<Component, "x" | "y" | "rotation">, p: { x: number; y: number }): [number, number] {
  let x = p.x, y = p.y;
  for (let i = 0; i < ((c.rotation % 360) / 90); i++) [x, y] = [-y, x];
  return [c.x + x, c.y + y];
}

export function nextRef(design: Design, prefix: string): string {
  const used = new Set(design.components.map((c) => c.ref));
  let i = 1;
  while (used.has(`${prefix}${i}`)) i++;
  return `${prefix}${i}`;
}

export function makeComponent(design: Design, lib: Library, kind: Kind, x: number, y: number): Component {
  const spec = lib.kinds[kind];
  const params: Record<string, string> = {};
  for (const p of spec.params) if (p.default !== "") params[p.name] = p.default;
  if (kind === "NET") {
    const names = new Set(design.components.filter((c) => c.kind === "NET").map((c) => c.params.name));
    let i = 1;
    while (names.has(`net${i}`)) i++;
    params.name = `net${i}`;
  }
  const ratings: Record<string, string> = {};
  for (const p of spec.ratings) if (p.default !== "") ratings[p.name] = p.default;
  return {
    id: newId("cmp"), kind, ref: spec.prefix ? nextRef(design, spec.prefix) : "", x, y,
    rotation: kind === "V" || kind === "I" || kind === "GND" || kind === "NET" ? 0 : 0,
    params, ratings, model: spec.default_model ?? null,
  };
}

const PLACEABLE: Kind[] = ["R", "C", "L", "V", "I", "D", "Q", "M", "GND", "NET"];

export function SchematicEditor(props: Props) {
  const { design, library, update, undo, redo, selection, setSelection, diagnostics, portNet } = props;
  const svgRef = useRef<SVGSVGElement>(null);
  const [view, setView] = useState({ x: 200, y: 200, s: 1.4 });
  const [mode, setMode] = useState<Mode>({ kind: "select" });
  const [pending, setPending] = useState<PortRef | null>(null);
  const [mouse, setMouse] = useState<[number, number]>([0, 0]);
  const [showGrid, setShowGrid] = useState(true);
  const drag = useRef<null | { type: "pan"; sx: number; sy: number; vx: number; vy: number; moved: boolean } |
    { type: "move"; id: string; gx: number; gy: number; moved: boolean }>(null);
  const [dragDelta, setDragDelta] = useState<{ id: string; dx: number; dy: number } | null>(null);

  const comps = useMemo(() => new Map(design.components.map((c) => [c.id, c])), [design.components]);
  // Stable, readable test/accessibility tags: ref for parts, GND1.. for grounds, label name for net labels.
  const tags = useMemo(() => {
    const m = new Map<string, string>();
    let g = 0;
    for (const c of design.components) m.set(c.id, c.ref || (c.kind === "GND" ? `GND${++g}` : c.params.name || c.id));
    return m;
  }, [design.components]);
  const errorIds = useMemo(() => new Set(diagnostics.filter((d) => d.severity === "error" && d.component).map((d) => d.component!)), [diagnostics]);
  const wireCount = useMemo(() => {
    const m = new Map<string, number>();
    for (const w of design.wires) for (const e of [w.a, w.b]) m.set(`${e.component}.${e.port}`, (m.get(`${e.component}.${e.port}`) || 0) + 1);
    return m;
  }, [design.wires]);

  const toWorld = useCallback((clientX: number, clientY: number): [number, number] => {
    const r = svgRef.current!.getBoundingClientRect();
    return [(clientX - r.left - view.x) / view.s / GRID, (clientY - r.top - view.y) / view.s / GRID];
  }, [view]);

  const compAt = (c: Component) => (dragDelta && dragDelta.id === c.id ? { ...c, x: c.x + dragDelta.dx, y: c.y + dragDelta.dy } : c);

  const portXY = (ref: PortRef): [number, number] | null => {
    const c = comps.get(ref.component);
    if (!c) return null;
    const p = library.kinds[c.kind].ports.find((q) => q.name === ref.port);
    return p ? portPos(compAt(c), p) : null;
  };

  const place = (what: Kind, gx: number, gy: number) => {
    const created = makeComponent(design, library, what, Math.round(gx), Math.round(gy));
    update((d) => ({ ...d, components: [...d.components, created] }));
    setSelection({ type: "component", id: created.id });
  };

  const deleteSelection = () => {
    if (!selection) return;
    if (selection.type === "component") {
      update((d) => ({
        ...d,
        components: d.components.filter((c) => c.id !== selection.id),
        wires: d.wires.filter((w) => w.a.component !== selection.id && w.b.component !== selection.id),
      }));
    } else {
      update((d) => ({ ...d, wires: d.wires.filter((w) => w.id !== selection.id) }));
    }
    setSelection(null);
  };

  const rotateSelection = () => {
    if (selection?.type !== "component") return;
    update((d) => ({
      ...d,
      components: d.components.map((c) => (c.id === selection.id ? { ...c, rotation: (((c.rotation + 90) % 360) as Component["rotation"]) } : c)),
    }));
  };

  const moveSelection = (dx: number, dy: number) => {
    if (selection?.type !== "component") return;
    update((d) => ({ ...d, components: d.components.map((c) => (c.id === selection.id ? { ...c, x: c.x + dx, y: c.y + dy } : c)) }));
  };

  const fit = useCallback(() => {
    const svg = svgRef.current;
    if (!svg || design.components.length === 0) return;
    const xs = design.components.map((c) => c.x), ys = design.components.map((c) => c.y);
    const minX = Math.min(...xs) - 6, maxX = Math.max(...xs) + 6, minY = Math.min(...ys) - 6, maxY = Math.max(...ys) + 6;
    const r = svg.getBoundingClientRect();
    const s = Math.max(0.4, Math.min(2, Math.min(r.width / ((maxX - minX) * GRID), r.height / ((maxY - minY) * GRID))));
    setView({ s, x: r.width / 2 - ((minX + maxX) / 2) * GRID * s, y: r.height / 2 - ((minY + maxY) / 2) * GRID * s });
  }, [design.components]);

  // fit once when a project opens
  // Fit once when the editor opens on an existing design (not while drawing a new one).
  useEffect(() => {
    if (design.components.length) fit();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const zoom = (factor: number, cx?: number, cy?: number) => {
    const r = svgRef.current!.getBoundingClientRect();
    const px = cx ?? r.width / 2, py = cy ?? r.height / 2;
    setView((v) => {
      const s = Math.max(0.3, Math.min(5, v.s * factor));
      return { s, x: px - ((px - v.x) * s) / v.s, y: py - ((py - v.y) * s) / v.s };
    });
  };

  const onKey = (e: React.KeyboardEvent) => {
    const t = e.target as HTMLElement;
    if (t.tagName === "INPUT" || t.tagName === "SELECT" || t.tagName === "TEXTAREA") return;
    const k = e.key;
    const mod = e.ctrlKey || e.metaKey;
    if (mod && k.toLowerCase() === "z") { e.preventDefault(); if (e.shiftKey) redo(); else undo(); return; }
    if (mod && k.toLowerCase() === "y") { e.preventDefault(); redo(); return; }
    if (mod) return;
    if (k === "Delete" || k === "Backspace") { e.preventDefault(); deleteSelection(); return; }
    if (k === "Escape") { setPending(null); setMode({ kind: "select" }); setSelection(null); return; }
    if (k.startsWith("Arrow") && selection?.type === "component") {
      e.preventDefault();
      const st = e.shiftKey ? 5 : 1;
      moveSelection(k === "ArrowLeft" ? -st : k === "ArrowRight" ? st : 0, k === "ArrowUp" ? -st : k === "ArrowDown" ? st : 0);
      return;
    }
    if (k === "+" || k === "=") { zoom(1.2); return; }
    if (k === "-") { zoom(1 / 1.2); return; }
    if (k === "0") { fit(); return; }
    if (e.shiftKey && k.length === 1) {
      const kind = PLACEABLE.find((q) => library.kinds[q].hotkey === k.toLowerCase());
      if (kind) { e.preventDefault(); setMode({ kind: "place", what: kind }); return; }
    }
    if (k === "r") { rotateSelection(); return; }
    if (k === "w") { setMode((m) => (m.kind === "wire" ? { kind: "select" } : { kind: "wire" })); return; }
    if (k === "Enter" && mode.kind === "place") {
      const r = svgRef.current!.getBoundingClientRect();
      const [gx, gy] = toWorld(r.left + r.width / 2, r.top + r.height / 2);
      place(mode.what, gx, gy);
      setMode({ kind: "select" });
    }
  };

  const onBgDown = (e: React.PointerEvent) => {
    (e.currentTarget as Element).setPointerCapture?.(e.pointerId);
    if (mode.kind === "place") {
      const [gx, gy] = toWorld(e.clientX, e.clientY);
      place(mode.what, gx, gy);
      if (!e.shiftKey) setMode({ kind: "select" });
      return;
    }
    drag.current = { type: "pan", sx: e.clientX, sy: e.clientY, vx: view.x, vy: view.y, moved: false };
  };

  const onMove = (e: React.PointerEvent) => {
    setMouse(toWorld(e.clientX, e.clientY));
    const d = drag.current;
    if (!d) return;
    if (d.type === "pan") {
      const dx = e.clientX - d.sx, dy = e.clientY - d.sy;
      if (Math.abs(dx) + Math.abs(dy) > 3) d.moved = true;
      setView((v) => ({ ...v, x: d.vx + dx, y: d.vy + dy }));
    } else {
      const [gx, gy] = toWorld(e.clientX, e.clientY);
      const dx = Math.round(gx - d.gx), dy = Math.round(gy - d.gy);
      if (dx || dy) d.moved = true;
      setDragDelta({ id: d.id, dx, dy });
    }
  };

  const onUp = () => {
    const d = drag.current;
    drag.current = null;
    if (!d) return;
    if (d.type === "pan" && !d.moved) { setSelection(null); setPending(null); }
    if (d.type === "move" && dragDelta && (dragDelta.dx || dragDelta.dy)) {
      const { id, dx, dy } = dragDelta;
      update((des) => ({ ...des, components: des.components.map((c) => (c.id === id ? { ...c, x: c.x + dx, y: c.y + dy } : c)) }));
    }
    setDragDelta(null);
  };

  const onCompDown = (e: React.PointerEvent, c: Component) => {
    e.stopPropagation();
    (svgRef.current as Element).setPointerCapture?.(e.pointerId);
    setSelection({ type: "component", id: c.id });
    const [gx, gy] = toWorld(e.clientX, e.clientY);
    drag.current = { type: "move", id: c.id, gx, gy, moved: false };
  };

  const onPortDown = (e: React.PointerEvent, ref: PortRef) => {
    e.stopPropagation();
    if (mode.kind === "place") return;
    if (!pending) { setPending(ref); return; }
    if (pending.component === ref.component && pending.port === ref.port) { setPending(null); return; }
    const a = pending;
    const exists = design.wires.some((w) =>
      (w.a.component === a.component && w.a.port === a.port && w.b.component === ref.component && w.b.port === ref.port) ||
      (w.b.component === a.component && w.b.port === a.port && w.a.component === ref.component && w.a.port === ref.port));
    if (!exists) update((d) => ({ ...d, wires: [...d.wires, { id: newId("wir"), a, b: ref }] }));
    setPending(null);
  };

  const wirePath = (a: [number, number], b: [number, number]) =>
    `M${a[0] * GRID} ${a[1] * GRID}H${b[0] * GRID}V${b[1] * GRID}`;

  const pendXY = pending ? portXY(pending) : null;

  return (
    <div className="editor" tabIndex={0} onKeyDown={onKey} aria-label="Schematic editor. Shift plus a letter places a part, W wires, R rotates, Delete removes, arrows move.">
      <div className="toolbar" role="toolbar" aria-label="Schematic tools">
        <button className={mode.kind === "select" ? "on" : ""} onClick={() => { setMode({ kind: "select" }); setPending(null); }} title="Select (Esc)">Select</button>
        <button className={mode.kind === "wire" ? "on" : ""} onClick={() => setMode({ kind: "wire" })} title="Wire (W): click two terminals" data-testid="tool-wire">Wire</button>
        <span className="sep" />
        {PLACEABLE.map((k) => (
          <button key={k} data-testid={`place-${k}`} className={mode.kind === "place" && mode.what === k ? "on" : ""}
            onClick={() => setMode({ kind: "place", what: k })} title={`${library.kinds[k].label} (Shift+${library.kinds[k].hotkey.toUpperCase()})`}>
            {library.kinds[k].label}
          </button>
        ))}
        <span className="sep" />
        <button onClick={rotateSelection} disabled={selection?.type !== "component"} title="Rotate (R)">Rotate</button>
        <button onClick={deleteSelection} disabled={!selection} title="Delete (Del)">Delete</button>
        <button onClick={undo} disabled={false} title="Undo (Ctrl+Z)">Undo</button>
        <button onClick={redo} title="Redo (Ctrl+Y)">Redo</button>
        <span className="sep" />
        <button onClick={() => zoom(1.2)} title="Zoom in (+)">＋</button>
        <button onClick={() => zoom(1 / 1.2)} title="Zoom out (−)">－</button>
        <button onClick={fit} title="Fit (0)">Fit</button>
        <label className="chk"><input type="checkbox" checked={showGrid} onChange={(e) => setShowGrid(e.target.checked)} /> Grid</label>
      </div>
      <div className="canvas-hint">
        {mode.kind === "place" ? `Click to place ${library.kinds[mode.what].label} (hold Shift to place several, Esc to stop)` :
          pending ? "Click a second terminal to connect, or Esc" :
            mode.kind === "wire" ? "Click a terminal to start a wire" : "Drag parts to move · drag background to pan · wheel to zoom · snap: 1 grid unit"}
        <span className="coords">x {Math.round(mouse[0])}, y {Math.round(mouse[1])}</span>
      </div>
      <svg ref={svgRef} className={`schematic mode-${mode.kind}`} data-testid="schematic"
        onPointerMove={onMove} onPointerUp={onUp}
        onWheel={(e) => { const r = svgRef.current!.getBoundingClientRect(); zoom(e.deltaY < 0 ? 1.1 : 1 / 1.1, e.clientX - r.left, e.clientY - r.top); }}>
        <defs>
          <pattern id="grid" width={GRID * view.s} height={GRID * view.s} patternUnits="userSpaceOnUse" x={view.x} y={view.y}>
            <circle cx={0.75} cy={0.75} r={0.75} className="griddot" />
          </pattern>
        </defs>
        <rect width="100%" height="100%" className="bg" fill={showGrid ? "url(#grid)" : undefined} onPointerDown={onBgDown} data-testid="canvas-bg" />
        <g transform={`translate(${view.x},${view.y}) scale(${view.s})`}>
          {design.wires.map((w) => {
            const a = portXY(w.a), b = portXY(w.b);
            if (!a || !b) return null;
            const sel = selection?.type === "wire" && selection.id === w.id;
            return (
              <g key={w.id} className={`wire ${sel ? "sel" : ""}`} onPointerDown={(e) => { e.stopPropagation(); setSelection({ type: "wire", id: w.id }); }}>
                <path d={wirePath(a, b)} className="wire-hit" />
                <path d={wirePath(a, b)} className="wire-line" />
                <title>{portNet[`${w.a.component}.${w.a.port}`] ?? ""}</title>
              </g>
            );
          })}
          {pendXY && <path d={wirePath(pendXY, [Math.round(mouse[0]), Math.round(mouse[1])])} className="wire-ghost" />}
          {design.components.map((c0) => {
            const c = compAt(c0);
            const sel = selection?.type === "component" && selection.id === c.id;
            const vertical = c.rotation === 90 || c.rotation === 270;
            const label = c.kind === "NET" ? c.params.name : c.ref;
            const lx = c.kind === "NET" ? 4 : vertical || c.kind === "V" || c.kind === "I" ? 20 : 0;
            const ly = c.kind === "NET" ? -6 : vertical || c.kind === "V" || c.kind === "I" ? -4 : -14;
            const anchor = c.kind === "NET" || vertical || c.kind === "V" || c.kind === "I" ? "start" : "middle";
            const rotVertical = (c.kind === "V" || c.kind === "I") ? !vertical : vertical;
            return (
              <g key={c.id} transform={`translate(${c.x * GRID},${c.y * GRID})`}
                className={`comp ${sel ? "sel" : ""} ${errorIds.has(c.id) ? "err" : ""}`}
                data-testid={`comp-${tags.get(c.id)}`} onPointerDown={(e) => onCompDown(e, c0)}>
                <rect x={-32} y={-32} width={64} height={64} className="comp-hit" />
                <g transform={`rotate(${c.rotation})`}><SymbolBody kind={c.kind} model={c.model} /></g>
                {c.kind !== "GND" && (
                  <text x={rotVertical ? 20 : lx} y={rotVertical ? -4 : ly} textAnchor={rotVertical ? "start" : anchor} className="ref">{label}</text>
                )}
                {c.kind !== "GND" && c.kind !== "NET" && (
                  <text x={rotVertical ? 20 : lx} y={rotVertical ? 10 : 22} textAnchor={rotVertical ? "start" : anchor} className="val">{valueText(c)}</text>
                )}
              </g>
            );
          })}
          {design.components.map((c0) => {
            const c = compAt(c0);
            return library.kinds[c.kind].ports.map((p) => {
              const [x, y] = portPos(c, p);
              const key = `${c.id}.${p.name}`;
              const isPending = pending?.component === c.id && pending.port === p.name;
              const connected = (wireCount.get(key) || 0) > 0 || c.kind === "GND" || c.kind === "NET";
              return (
                <circle key={key} cx={x * GRID} cy={y * GRID} r={mode.kind === "wire" || pending ? 4.5 : 3.5}
                  className={`port ${connected ? "conn" : "open"} ${isPending ? "pending" : ""}`}
                  data-testid={`port-${tags.get(c.id)}-${p.name}`}
                  onPointerDown={(e) => onPortDown(e, { component: c.id, port: p.name })}>
                  <title>{`${c.ref || c.kind}.${p.name}${portNet[key] ? ` → net ${portNet[key]}` : ""}`}</title>
                </circle>
              );
            });
          })}
        </g>
      </svg>
    </div>
  );
}
