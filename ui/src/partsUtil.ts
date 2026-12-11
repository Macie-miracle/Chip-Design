import type { Component, Library, PartSpec, PortSpec } from "./types";

/** Ports of a component: from its kind, or from its part (kind "U"). Mirrors library.ports_of. */
export function portsOf(c: Pick<Component, "kind" | "part">, lib: Library): PortSpec[] {
  if (c.kind === "U") return lib.parts?.[c.part ?? ""]?.ports ?? [];
  return lib.kinds[c.kind].ports;
}

export function partOf(c: Pick<Component, "kind" | "part">, lib: Library): PartSpec | null {
  return c.kind === "U" ? lib.parts?.[c.part ?? ""] ?? null : null;
}

/** Symbol body box for a multi-pin part, in grid units relative to the origin. */
export function partBox(p: PartSpec): { x0: number; y0: number; x1: number; y1: number } {
  const side = p.ports.filter((q) => q.side === "left" || q.side === "right");
  const ys = side.map((q) => q.y);
  const hw = p.width / 2;
  const y0 = ys.length ? Math.min(...ys) - 1 : -2;
  const y1 = ys.length ? Math.max(...ys) + 1 : 2;
  return { x0: -hw, y0, x1: hw, y1 };
}

export const TWO_PIN_BODIES = new Set(["led", "switch", "fuse", "diode", "varistor"]);
