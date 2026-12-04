import { useMemo, useRef } from "react";
import { eng } from "../util";

export interface Trace { name: string; x: number[]; y: number[]; unit: string; color: string; dashed?: boolean }

const W = 860, H = 380, L = 72, R = 20, T = 16, B = 44;
export const COLORS = ["#2563eb", "#dc2626", "#059669", "#d97706", "#7c3aed", "#0891b2", "#db2777", "#65a30d"];

function niceTicks(lo: number, hi: number, n = 6): number[] {
  const span = hi - lo || 1;
  const step0 = span / n;
  const mag = 10 ** Math.floor(Math.log10(step0));
  const step = [1, 2, 5, 10].map((m) => m * mag).find((s) => span / s <= n) ?? 10 * mag;
  const out = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi + step * 1e-9; v += step) out.push(Math.abs(v) < step * 1e-9 ? 0 : v);
  return out;
}

interface Props {
  traces: Trace[];
  logX: boolean;
  xLabel: string;
  xUnit: string;
  yLabel: string;
  cursors: { a: number | null; b: number | null };
  onCursor: (which: "a" | "b", x: number) => void;
}

function interp(xs: number[], ys: number[], x: number): number | null {
  if (!xs.length || x < xs[0] || x > xs[xs.length - 1]) return null;
  let lo = 0, hi = xs.length - 1;
  while (hi - lo > 1) { const m = (lo + hi) >> 1; if (xs[m] <= x) lo = m; else hi = m; }
  const t = xs[hi] === xs[lo] ? 0 : (x - xs[lo]) / (xs[hi] - xs[lo]);
  return ys[lo] + t * (ys[hi] - ys[lo]);
}

export function Plot({ traces, logX, xLabel, xUnit, yLabel, cursors, onCursor }: Props) {
  const ref = useRef<SVGSVGElement>(null);
  const geo = useMemo(() => {
    const fx = (v: number) => (logX ? Math.log10(v) : v);
    let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
    for (const t of traces) {
      t.x.forEach((v, i) => {
        if (logX && v <= 0) return;
        const yy = t.y[i];
        if (!Number.isFinite(yy)) return;
        x0 = Math.min(x0, fx(v)); x1 = Math.max(x1, fx(v));
        y0 = Math.min(y0, yy); y1 = Math.max(y1, yy);
      });
    }
    if (!Number.isFinite(x0)) { x0 = 0; x1 = 1; y0 = 0; y1 = 1; }
    if (y1 === y0) { y0 -= 1; y1 += 1; }
    const pad = (y1 - y0) * 0.06;
    y0 -= pad; y1 += pad;
    const sx = (v: number) => L + ((fx(v) - x0) / (x1 - x0 || 1)) * (W - L - R);
    const sy = (v: number) => T + (1 - (v - y0) / (y1 - y0)) * (H - T - B);
    const inv = (px: number) => { const f = x0 + ((px - L) / (W - L - R)) * (x1 - x0); return logX ? 10 ** f : f; };
    return { x0, x1, y0, y1, sx, sy, inv };
  }, [traces, logX]);

  const xticks = logX
    ? Array.from({ length: Math.floor(geo.x1) - Math.ceil(geo.x0) + 1 }, (_, i) => 10 ** (Math.ceil(geo.x0) + i))
    : niceTicks(geo.x0, geo.x1);
  const yticks = niceTicks(geo.y0, geo.y1);

  const click = (e: React.MouseEvent) => {
    const r = ref.current!.getBoundingClientRect();
    const px = ((e.clientX - r.left) / r.width) * W;
    if (px < L || px > W - R) return;
    onCursor(e.shiftKey ? "b" : "a", geo.inv(px));
  };

  const cursorRows = (["a", "b"] as const).filter((k) => cursors[k] !== null).map((k) => ({
    k, x: cursors[k]!, vals: traces.map((t) => interp(t.x, t.y, cursors[k]!)),
  }));

  return (
    <div className="plot">
      <svg ref={ref} viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${yLabel} versus ${xLabel}`} onClick={click} data-testid="plot">
        <rect x={L} y={T} width={W - L - R} height={H - T - B} className="plot-bg" />
        {yticks.map((v) => (
          <g key={`y${v}`}>
            <line x1={L} x2={W - R} y1={geo.sy(v)} y2={geo.sy(v)} className="gridline" />
            <text x={L - 6} y={geo.sy(v) + 4} textAnchor="end" className="tick">{eng(v, "", 3)}</text>
          </g>
        ))}
        {xticks.map((v) => (
          <g key={`x${v}`}>
            <line x1={geo.sx(v)} x2={geo.sx(v)} y1={T} y2={H - B} className="gridline" />
            <text x={geo.sx(v)} y={H - B + 15} textAnchor="middle" className="tick">{eng(v, "", 3)}</text>
          </g>
        ))}
        {traces.map((t) => {
          const pts: string[] = [];
          t.x.forEach((v, i) => {
            if ((logX && v <= 0) || !Number.isFinite(t.y[i])) return;
            pts.push(`${geo.sx(v).toFixed(1)},${geo.sy(t.y[i]).toFixed(1)}`);
          });
          return <polyline key={t.name} points={pts.join(" ")} fill="none" stroke={t.color} strokeWidth={1.6} strokeDasharray={t.dashed ? "5 4" : undefined} />;
        })}
        {cursorRows.map((c) => (
          <g key={c.k}>
            <line x1={geo.sx(c.x)} x2={geo.sx(c.x)} y1={T} y2={H - B} className={`cursor cursor-${c.k}`} />
            <text x={geo.sx(c.x) + 4} y={T + 12} className="tick">{c.k.toUpperCase()}</text>
          </g>
        ))}
        <text x={(W + L) / 2} y={H - 6} textAnchor="middle" className="axis">{xLabel}{xUnit ? ` (${xUnit})` : ""}</text>
        <text transform={`translate(16,${(H - B + T) / 2}) rotate(-90)`} textAnchor="middle" className="axis">{yLabel}</text>
      </svg>
      <div className="legend">
        {traces.map((t) => <span key={t.name}><i style={{ background: t.color, opacity: t.dashed ? 0.6 : 1 }} />{t.name}</span>)}
      </div>
      {cursorRows.length > 0 && (
        <table className="cursors">
          <thead><tr><th>Cursor</th><th>{xLabel}</th>{traces.map((t) => <th key={t.name}>{t.name}</th>)}</tr></thead>
          <tbody>
            {cursorRows.map((c) => (
              <tr key={c.k}><td>{c.k.toUpperCase()}</td><td>{eng(c.x, xUnit, 5)}</td>{c.vals.map((v, i) => <td key={i}>{eng(v, traces[i].unit, 5)}</td>)}</tr>
            ))}
            {cursorRows.length === 2 && (
              <tr><td>Δ (B−A)</td><td>{eng(cursorRows[1].x - cursorRows[0].x, xUnit, 5)}</td>
                {traces.map((t, i) => <td key={i}>{cursorRows[0].vals[i] !== null && cursorRows[1].vals[i] !== null ? eng(cursorRows[1].vals[i]! - cursorRows[0].vals[i]!, t.unit, 5) : "—"}</td>)}</tr>
            )}
          </tbody>
        </table>
      )}
      <p className="muted small">Click to place cursor A, Shift+click for cursor B. Display is min/max-decimated; CSV holds full resolution.</p>
    </div>
  );
}
