// Interactive 3D assembly viewer drawn as SVG polygons (painter's algorithm, true-scale boxes in mm).
// Rotate (drag), zoom (wheel), explode, section, hide/isolate and measure between two parts.
import { useMemo, useRef, useState, type ReactElement } from "react";
import type { Any } from "./api";

type Node = { id: string; name: string; parent: string | null; kind: string; subsystem: string; box?: number[]; color?: string;
  explode?: number; part?: string | null; mass_g?: number; mates?: string[] };

const FACES: [number[], number[]][] = [
  [[1, 0, 0], [1, 2, 6, 5]], [[-1, 0, 0], [0, 4, 7, 3]], [[0, 1, 0], [3, 7, 6, 2]],
  [[0, -1, 0], [0, 1, 5, 4]], [[0, 0, 1], [4, 5, 6, 7]], [[0, 0, -1], [0, 3, 2, 1]],
];

function corners(b: number[], dz: number): number[][] {
  const [x, y, z, w, d, h] = b;
  const zz = z + dz;
  return [[x, y, zz], [x + w, y, zz], [x + w, y + d, zz], [x, y + d, zz],
    [x, y, zz + h], [x + w, y, zz + h], [x + w, y + d, zz + h], [x, y + d, zz + h]];
}

function shade(hex: string, k: number) {
  const n = parseInt(hex.slice(1), 16);
  const r = Math.min(255, Math.round(((n >> 16) & 255) * k)), g = Math.min(255, Math.round(((n >> 8) & 255) * k)),
    b = Math.min(255, Math.round((n & 255) * k));
  return `rgb(${r},${g},${b})`;
}

export function boxGap(a: number[], b: number[]) {
  let s = 0;
  for (let i = 0; i < 3; i++) {
    const d = Math.max(b[i] - (a[i] + a[i + 3]), a[i] - (b[i] + b[i + 3]), 0);
    s += d * d;
  }
  return Math.sqrt(s);
}

export function Viewer3D({ asm, selected, onSelect, height = 460, compact = false, clashes = [] }: {
  asm: Any; selected: string[]; onSelect?: (ids: string[]) => void; height?: number; compact?: boolean; clashes?: string[];
}) {
  const nodes: Node[] = asm.nodes;
  const [yaw, setYaw] = useState(-0.6);
  const [pitch, setPitch] = useState(0.95);
  const [zoom, setZoom] = useState(1);
  const [explode, setExplode] = useState(0);
  const [section, setSection] = useState(100);
  const [hidden, setHidden] = useState<Set<string>>(new Set());
  const [isolate, setIsolate] = useState<string[] | null>(null);
  const [measure, setMeasure] = useState(false);
  const [mpair, setMpair] = useState<string[]>([]);
  const drag = useRef<{ x: number; y: number; yaw: number; pitch: number } | null>(null);
  const ext = asm.extents as number[];
  const cx = ext[0] + ext[3] / 2, cy = ext[1] + ext[4] / 2, cz = ext[2] + ext[5] / 2;
  const span = Math.max(ext[3], ext[4], ext[5] + 80 * explode);
  const parts = nodes.filter((n) => n.kind === "part" && n.box && Math.min(n.box[3], n.box[4], n.box[5]) > 0);
  const childrenOf = useMemo(() => {
    const m: Record<string, string[]> = {};
    nodes.forEach((n) => { if (n.parent) (m[n.parent] ||= []).push(n.id); });
    return m;
  }, [nodes]);
  const cut = ext[1] + (ext[4] * section) / 100;

  const polys = useMemo(() => {
    const cyw = Math.cos(yaw), syw = Math.sin(yaw), cp = Math.cos(pitch), sp = Math.sin(pitch);
    const rot = (p: number[]) => {
      const x = p[0], y = p[1], z = p[2];
      const x1 = x * cyw - y * syw, y1 = x * syw + y * cyw;
      return [x1, y1 * cp - z * sp, y1 * sp + z * cp];
    };
    // Compact views have no isolate control, so ghost everything except the selection to keep it visible.
    const ghost = compact && selected.length > 0;
    const out: { id: string; pts: string; depth: number; fill: string; sel: boolean; clash: boolean; op: number }[] = [];
    for (const n of parts) {
      if (hidden.has(n.id)) continue;
      if (isolate && !isolate.includes(n.id)) continue;
      if (n.box![1] > cut) continue;
      const dz = (n.explode || 0) * explode * 2;
      const cs = corners(n.box!, dz).map((p) => rot([p[0] - cx, p[1] - cy, p[2] - cz]));
      const sel = selected.includes(n.id);
      const clash = clashes.includes(n.id);
      for (const [nv, idx] of FACES) {
        const rn = rot(nv);
        if (rn[1] >= 0) continue; // facing away
        const light = 0.55 + 0.45 * Math.max(0, -rn[1] * 0.4 + rn[2] * 0.6 + 0.3);
        const pts = idx.map((i) => cs[i]);
        const depth = pts.reduce((a, p) => a + p[1], 0) / 4;
        const base = clash ? "#e53935" : sel ? "#ffb300" : n.color || "#888";
        out.push({ id: n.id, pts: pts.map((p) => `${p[0].toFixed(1)},${(-p[2]).toFixed(1)}`).join(" "), depth,
          fill: shade(base, light), sel, clash, op: ghost && !sel && !clash ? 0.12 : 1 });
      }
    }
    out.sort((a, b) => b.depth - a.depth);
    return out;
  }, [parts, yaw, pitch, explode, hidden, isolate, selected, clashes, cut, cx, cy, cz, compact]);

  const view = span * 0.75 / zoom;
  const byId = Object.fromEntries(parts.map((n) => [n.id, n]));
  const m = mpair.length === 2 && byId[mpair[0]] && byId[mpair[1]] ? (() => {
    const a = byId[mpair[0]].box!, b = byId[mpair[1]].box!;
    const ca = [a[0] + a[3] / 2, a[1] + a[4] / 2, a[2] + a[5] / 2], cb = [b[0] + b[3] / 2, b[1] + b[4] / 2, b[2] + b[5] / 2];
    return { center: Math.hypot(ca[0] - cb[0], ca[1] - cb[1], ca[2] - cb[2]), gap: boxGap(a, b),
      dx: Math.abs(ca[0] - cb[0]), dy: Math.abs(ca[1] - cb[1]), dz: Math.abs(ca[2] - cb[2]) };
  })() : null;

  const click = (id: string) => {
    if (measure) { setMpair((p) => (p.length >= 2 ? [id] : [...p, id])); return; }
    onSelect?.([id]);
  };

  const tree = (id: string, depth: number): ReactElement | null => {
    const n = nodes.find((x) => x.id === id);
    if (!n) return null;
    const kids = childrenOf[id] || [];
    const leafIds = (nid: string): string[] => ((childrenOf[nid] || []).length ? (childrenOf[nid] || []).flatMap(leafIds) : [nid]);
    const leaves = leafIds(id);
    const isHidden = leaves.every((l) => hidden.has(l));
    return (
      <li key={id}>
        <span style={{ paddingLeft: depth * 10 }} className={`tree-row ${selected.includes(id) ? "on" : ""}`}>
          <input type="checkbox" aria-label={`Show ${n.name}`} checked={!isHidden} onChange={() => setHidden((h) => {
            const s = new Set(h);
            leaves.forEach((l) => (isHidden ? s.delete(l) : s.add(l)));
            return s;
          })} />
          <button className="link" onClick={() => onSelect?.(n.kind === "part" ? [id] : leaves)} data-testid={`tree-${id}`}>
            {n.name}</button>
        </span>
        {kids.length > 0 && depth < 3 && <ul>{kids.map((k) => tree(k, depth + 1))}</ul>}
      </li>
    );
  };

  const svg = (
    <svg className="viewer3d" viewBox={`${-view} ${-view * 0.62} ${view * 2} ${view * 1.24}`} style={{ height }}
      data-testid="viewer3d"
      onPointerDown={(e) => { (e.target as Element).setPointerCapture?.(e.pointerId); drag.current = { x: e.clientX, y: e.clientY, yaw, pitch }; }}
      onPointerMove={(e) => {
        if (!drag.current || !(e.buttons & 1)) return;
        setYaw(drag.current.yaw - (e.clientX - drag.current.x) * 0.01);
        setPitch(Math.max(-0.2, Math.min(1.55, drag.current.pitch + (e.clientY - drag.current.y) * 0.01)));
      }}
      onPointerUp={() => { drag.current = null; }}
      onWheel={(e) => setZoom((z) => Math.max(0.3, Math.min(8, z * (e.deltaY < 0 ? 1.15 : 0.87))))}>
      {polys.map((p, i) => (
        <polygon key={i} points={p.pts} fill={p.fill} fillOpacity={p.op} strokeOpacity={p.op < 1 ? 0.3 : 1} stroke={p.sel ? "#b26a00" : "rgba(0,0,0,0.35)"} strokeWidth={view / 400}
          data-node={p.id} onClick={(e) => { e.stopPropagation(); click(p.id); }} style={{ cursor: "pointer" }} />
      ))}
    </svg>
  );
  if (compact) return svg;
  const root = nodes.find((n) => !n.parent);
  return (
    <div className="viewer-wrap">
      <div className="viewer-main">
        <div className="toolbar">
          <button onClick={() => { setYaw(-0.6); setPitch(0.95); setZoom(1); }}>Iso</button>
          <button onClick={() => { setYaw(0); setPitch(1.5707); }}>Top</button>
          <button onClick={() => { setYaw(0); setPitch(0); }}>Front</button>
          <button onClick={() => { setYaw(-1.5707); setPitch(0); }}>Side</button>
          <span className="sep" />
          <label className="chk">Explode <input type="range" min={0} max={10} step={0.5} value={explode} data-testid="explode"
            onChange={(e) => setExplode(Number(e.target.value))} /></label>
          <label className="chk">Section Y <input type="range" min={5} max={100} value={section} data-testid="section"
            onChange={(e) => setSection(Number(e.target.value))} /> {section < 100 ? `${cut.toFixed(0)} mm` : "off"}</label>
          <span className="sep" />
          <button disabled={!selected.length} onClick={() => setIsolate(selected)}>Isolate</button>
          <button disabled={!selected.length} onClick={() => setHidden((h) => new Set([...h, ...selected]))}>Hide</button>
          <button onClick={() => { setIsolate(null); setHidden(new Set()); }}>Show all</button>
          <button className={measure ? "on" : ""} onClick={() => { setMeasure(!measure); setMpair([]); }} data-testid="measure">Measure</button>
        </div>
        {svg}
        <div className="muted small viewer-foot">
          {measure ? (m ? <span data-testid="measure-result">{byId[mpair[0]].name} ↔ {byId[mpair[1]].name}: centres {m.center.toFixed(1)} mm
            (ΔX {m.dx.toFixed(1)}, ΔY {m.dy.toFixed(1)}, ΔZ {m.dz.toFixed(1)}), clearance {m.gap.toFixed(2)} mm</span>
            : "Measure: click two parts.") : "Drag to rotate, scroll to zoom, click a part to select it."}
          {" "}True scale, millimetres. Envelope {ext[3].toFixed(0)} × {ext[4].toFixed(0)} × {ext[5].toFixed(1)} mm.
        </div>
      </div>
      <aside className="viewer-tree">
        <h4>Component tree</h4>
        <ul>{root && tree(root.id, 0)}</ul>
      </aside>
    </div>
  );
}
