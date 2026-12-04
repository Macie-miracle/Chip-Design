// Client-side mirror of service/workbench/units.py for estimates only; the service is authoritative.
const P: Record<string, number> = { f: 1e-15, p: 1e-12, n: 1e-9, u: 1e-6, "µ": 1e-6, "μ": 1e-6, m: 1e-3, k: 1e3, K: 1e3, M: 1e6, G: 1e9, T: 1e12 };

export function parseQ(text: string): number {
  const m = String(text).trim().match(/^([+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)\s*(meg|Meg|MEG|[fpnuµμmkKMGT])?\s*[A-Za-zΩ°]*$/);
  if (!m) throw new Error(`Cannot read ${text}`);
  const scale = m[2] ? (m[2].toLowerCase() === "meg" ? 1e6 : P[m[2]]) : 1;
  return parseFloat(m[1]) * scale;
}
