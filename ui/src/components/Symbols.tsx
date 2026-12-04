import type { Component, Kind } from "../types";

export const GRID = 10; // px per schematic grid unit

/** Symbol body in local px coordinates (before rotation). Ports are at the lead ends. */
export function SymbolBody({ kind, model }: { kind: Kind; model?: string | null }) {
  const s = { fill: "none", stroke: "currentColor", strokeWidth: 2, strokeLinecap: "round" as const, strokeLinejoin: "round" as const };
  switch (kind) {
    case "R":
      return (
        <g {...s}>
          <path d="M-30 0H-15l2.5-6 5 12 5-12 5 12 5-12 5 12 2.5-6H30" />
          <rect x={-16} y={-9} width={32} height={18} stroke="none" fill="transparent" />
        </g>
      );
    case "C":
      return (
        <g {...s}>
          <path d="M-30 0H-4M4 0H30M-4 -11V11M4 -11V11" />
        </g>
      );
    case "L":
      return (
        <g {...s}>
          <path d="M-30 0H-20a5 5 0 0 1 10 0a5 5 0 0 1 10 0a5 5 0 0 1 10 0a5 5 0 0 1 10 0H30" />
        </g>
      );
    case "D":
      return (
        <g {...s}>
          <path d="M-30 0H-8M8 0H30M8 -9V9" />
          <path d="M-8 -9V9L8 0Z" fill="currentColor" fillOpacity={0.15} />
        </g>
      );
    case "V":
      return (
        <g {...s}>
          <path d="M0 -30V-14M0 14V30" />
          <circle r={14} />
          <path d="M0 -10V-2M-4 -6H4M-4 7H4" strokeWidth={1.5} />
        </g>
      );
    case "I":
      return (
        <g {...s}>
          <path d="M0 -30V-14M0 14V30" />
          <circle r={14} />
          <path d="M0 -8V8M-4 3L0 8L4 3" strokeWidth={1.5} />
        </g>
      );
    case "GND":
      return (
        <g {...s}>
          <path d="M0 0V8M-10 8H10M-6 12H6M-2 16H2" />
        </g>
      );
    case "NET":
      return (
        <g {...s}>
          <circle r={2.5} fill="currentColor" />
        </g>
      );
    case "Q": {
      const pnp = model?.toUpperCase().includes("PNP");
      return (
        <g {...s}>
          <circle r={18} strokeWidth={1.2} />
          <path d="M-30 0H-8M-8 -12V12M-8 -5L10 -18V-30M-8 5L10 18V30" />
          {pnp ? <path d="M-1 10L-7 5L1 4" fill="currentColor" /> : <path d="M3 11L10 18L1 18" fill="currentColor" />}
        </g>
      );
    }
    case "M": {
      const pmos = model?.toUpperCase().includes("PMOS");
      return (
        <g {...s}>
          <path d="M-30 0H-10M-10 -12V12M-4 -14V-6M-4 -4V4M-4 6V14M-4 -10H10V-30M-4 10H10V30M-4 0H10V10" />
          {pmos ? <path d="M4 -3L-1 0L4 3" fill="currentColor" /> : <path d="M0 -3L5 0L0 3" fill="currentColor" />}
        </g>
      );
    }
  }
}

export function valueText(c: Component): string {
  switch (c.kind) {
    case "R": return c.params.resistance ?? "";
    case "C": return c.params.capacitance ?? "";
    case "L": return c.params.inductance ?? "";
    case "V": {
      const wf = (c.params.waveform || "none").toLowerCase();
      const parts = [`DC ${c.params.dc ?? 0}`];
      if (c.params.ac_mag) parts.push(`AC ${c.params.ac_mag}`);
      if (wf !== "none") parts.push(wf);
      return parts.join(" · ");
    }
    case "I": return `DC ${c.params.dc ?? ""}`;
    case "D": case "Q": case "M": return c.model ?? "";
    case "NET": return c.params.name ?? "";
    default: return "";
  }
}
