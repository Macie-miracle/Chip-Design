const PREFIX: Record<number, string> = { [-15]: "f", [-12]: "p", [-9]: "n", [-6]: "µ", [-3]: "m", 0: "", 3: "k", 6: "M", 9: "G", 12: "T" };

export function eng(v: number | null | undefined, unit = "", digits = 4): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return "—";
  if (v === 0) return `0 ${unit}`.trim();
  if (unit === "dB" || unit === "deg" || unit === "°C" || unit === "") {
    const s = Math.abs(v) >= 1e5 || Math.abs(v) < 1e-3 ? v.toExponential(digits - 1) : Number(v.toPrecision(digits)).toString();
    return `${s} ${unit}`.trim();
  }
  let e = Math.floor(Math.log10(Math.abs(v)) / 3) * 3;
  e = Math.max(-15, Math.min(12, e));
  return `${Number((v / 10 ** e).toPrecision(digits))} ${PREFIX[e]}${unit}`;
}

export function newId(prefix: string): string {
  const b = new Uint8Array(5);
  crypto.getRandomValues(b);
  return `${prefix}_${Array.from(b, (x) => x.toString(16).padStart(2, "0")).join("")}`;
}

export function clone<T>(x: T): T {
  return JSON.parse(JSON.stringify(x));
}

export function fmtTime(iso: string | null | undefined): string {
  if (!iso) return "";
  return new Date(iso).toLocaleString();
}
