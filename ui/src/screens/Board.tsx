import { useMemo, useState } from "react";
import type { BoardBundle, BoardDef, BoardPad, Design, Highlight } from "../types";
import { ExportBar } from "./Exports";

interface Props {
  pid: string;
  design: Design;
  board: BoardDef;
  bundle: BoardBundle | null;
  highlight: Highlight | null;
  setHighlight: (h: Highlight | null) => void;
  flush: () => Promise<void>;
}

const CAT_LABEL: Record<string, string> = {
  digital: "Digital I/O", analog: "Analog input", pwm: "PWM", uart: "UART", i2c: "I²C", spi: "SPI", power: "Power", ground: "Ground",
};

/** Interactive Leonardo board view: outline, connectors, LEDs, headers; pin filters and inspector. */
export function Board({ pid, design, board, bundle, highlight, setHighlight, flush }: Props) {
  const [filters, setFilters] = useState<Set<string>>(new Set());
  const sig = (id: string | null | undefined) => (id ? board.signals.find((s) => s.id === id) ?? null : null);
  const selected = sig(highlight?.signal);
  const uses = bundle?.report.uses ?? [];
  const conflictSignals = useMemo(() => {
    const out = new Set<string>();
    for (const d of bundle?.report.diagnostics ?? []) {
      if (d.severity !== "error" || !d.pin) continue;
      for (const lab of d.pin.split("/")) if (board.label_to_signal[lab]) out.add(board.label_to_signal[lab]);
    }
    return out;
  }, [bundle, board]);
  const used = new Set(uses.map((u) => u.signal));

  const W = 2700, H = 2100, PADX = 300;
  const toX = (x: number) => x + PADX;
  const toY = (y: number) => H - y + 120;
  const matches = (p: BoardPad) => {
    if (filters.size === 0) return true;
    const s = sig(p.signal);
    return !!s && s.categories.some((c) => filters.has(c));
  };
  const toggle = (c: string) => setFilters((f) => { const n = new Set(f); if (n.has(c)) n.delete(c); else n.add(c); return n; });
  const choose = (s: string | null) => {
    if (!s) { setHighlight(null); return; }
    setHighlight({ signal: s, net: bundle?.report.signal_nets[s] ?? null, source: "board" });
  };

  const net = selected ? bundle?.report.signal_nets[selected.id] : undefined;
  const connected = net && bundle ? Object.entries(bundle.port_net).filter(([k, n]) => n === net && !k.startsWith(`${bundle.report.module}.`))
    .map(([k]) => {
      const [cid, port] = k.split(".");
      const c = design.components.find((x) => x.id === cid);
      return c && c.kind !== "NET" && c.kind !== "GND" ? `${c.ref}.${port}` : null;
    }).filter(Boolean) : [];
  const selUses = selected ? uses.filter((u) => u.signal === selected.id) : [];
  const selIssues = selected ? (bundle?.report.diagnostics ?? []).filter((d) => d.pin && d.pin.split("/").some((l) => board.label_to_signal[l] === selected.id)) : [];
  const fnOf = (s: NonNullable<typeof selected>) => Array.from(new Set(Object.values(s.labels).flat()));
  const st = board.status;

  return (
    <div className="board-layout">
      <div className="center">
        <div className="row" style={{ alignItems: "center", justifyContent: "space-between" }}>
          <h2 style={{ margin: 0 }}>Arduino Leonardo <span className="muted small">{board.sku} · ATmega32U4 · 16 MHz · 5 V logic · 12 analog inputs · native USB</span></h2>
          <ExportBar pid={pid} design={design} flush={flush} />
        </div>
        <div className="status-row">
          <span className={`badge ${st.pins[0] === "verified" ? "ok" : "warning"}`} title={st.pins[1]}>Pin map: {st.pins[0]}</span>
          <span className={`badge ${st.geometry[0] === "verified" ? "ok" : "warning"}`} title={st.geometry[1]} data-testid="geometry-status">Board geometry: {st.geometry[0]}</span>
          {design.workflow === "arduino_pcb" && <span className="badge warning" title={st.schematic[1]}>Reference circuit values: {st.schematic[0]}</span>}
        </div>
        <div className="chips" role="group" aria-label="Filter pins">
          {board.categories.map((c) => (
            <button key={c} className={`chip ${filters.has(c) ? "on" : ""}`} aria-pressed={filters.has(c)} data-testid={`filter-${c}`} onClick={() => toggle(c)}>{CAT_LABEL[c]}</button>
          ))}
          {filters.size > 0 && <button className="chip" onClick={() => setFilters(new Set())}>Clear</button>}
        </div>
        <svg className="boardview" viewBox={`0 0 ${W + PADX + 120} ${H + 240}`} data-testid="boardview" onClick={() => choose(null)}>
          <polygon className="bv-outline" points={board.outline_mil.map(([x, y]) => `${toX(x)},${toY(y)}`).join(" ")} />
          {board.keepouts_mil.map((k) => <rect key={k.label} className="bv-keepout" x={toX(k.x)} y={toY(k.y + k.h)} width={k.w} height={k.h}><title>Keep-out for shields: {k.label}</title></rect>)}
          {board.features.map((f) => (
            <g key={f.id} className={`bv-feature ${f.kind}`} data-testid={`feature-${f.id}`}
              onClick={(e) => { if (f.signal) { e.stopPropagation(); choose(f.signal); } }}>
              <rect x={toX(f.x)} y={toY(f.y + f.h)} width={f.w} height={f.h} rx={f.kind === "led" ? 6 : 14} />
              <title>{f.label}</title>
              {f.kind !== "led" && <text x={toX(f.x + f.w / 2)} y={toY(f.y + f.h / 2) + 8} textAnchor="middle">{f.label.split(" (")[0]}</text>}
              {f.kind === "led" && <text x={toX(f.x + f.w + 20)} y={toY(f.y + f.h / 2) + 8}>{f.label.split(" ")[0]}</text>}
            </g>
          ))}
          {board.mounting_holes_mil.map(([x, y, d]) => <circle key={`${x}-${y}`} className="bv-hole" cx={toX(x)} cy={toY(y)} r={d / 2 + 10}><title>Mounting hole Ø{(d * 0.0254).toFixed(2)} mm</title></circle>)}
          {board.headers.map((h) => {
            const xs = h.pins.map((p) => p.x), ys = h.pins.map((p) => p.y);
            return <rect key={h.id} className="bv-header" x={toX(Math.min(...xs)) - 50} y={toY(Math.max(...ys)) - 50}
              width={Math.max(...xs) - Math.min(...xs) + 100} height={Math.max(...ys) - Math.min(...ys) + 100} rx={8}><title>{h.name}</title></rect>;
          })}
          {board.pads.map((p) => {
            const s = sig(p.signal);
            const dim = !matches(p);
            const isSel = !!selected && p.signal === selected.id;
            const cls = ["bv-pad", dim ? "dim" : "", s && used.has(s.id) ? "used" : "", s && conflictSignals.has(s.id) ? "conflict" : "", isSel ? "sel" : ""].join(" ");
            const top = p.y > 1500, icsp = p.header === "J_ICSP";
            const lx = toX(p.x) + (icsp ? (p.pin % 2 ? -50 : 50) : 0);
            const ly = icsp ? toY(p.y) + 9 : top ? toY(p.y) + 95 : toY(p.y) - 70;
            return (
              <g key={p.pad}>
                <rect className={cls} x={toX(p.x) - 32} y={toY(p.y) - 32} width={64} height={64} rx={p.pin === 1 ? 4 : 32}
                  data-testid={`pad-${p.pad}`} data-signal={p.signal ?? ""} onClick={(e) => { e.stopPropagation(); choose(p.signal); }}>
                  <title>{p.label ?? "NC"}{s ? ` — ${Object.keys(s.labels).join(" / ")}${s.mcu_port ? ` (${s.mcu_port})` : ""}` : ""}</title>
                </rect>
                <text className={`bv-label ${dim ? "dim" : ""}`} x={lx} y={ly} textAnchor={icsp ? (p.pin % 2 ? "end" : "start") : "middle"}
                  transform={icsp ? undefined : `rotate(-90 ${lx} ${ly})`}>{p.label ?? "NC"}</text>
              </g>
            );
          })}
        </svg>
        <p className="muted small">Click a pin to select it. The schematic port and PCB pad of the same signal highlight too. Green ring: used by the schematic; red ring: conflict.
          Dashed red: keep-outs for shields over the DC jack and USB plug.</p>
      </div>
      <aside className="side" data-testid="pin-inspector">
        {!selected ? (
          <>
            <h3>Pin inspector</h3>
            <p className="muted">Select a pin on the board, a schematic port of the Leonardo, or a pad in the PCB view.</p>
            <h4>Pins used by this design</h4>
            <table className="kv"><tbody>
              {uses.map((u, i) => (
                <tr key={i}><th><button className="link" onClick={() => choose(u.signal)}>{u.label}</button></th>
                  <td>{board.functions[u.function]} · {design.components.find((c) => c.id === u.component)?.ref}</td></tr>
              ))}
              {uses.length === 0 && <tr><td className="muted">Nothing wired yet.</td></tr>}
            </tbody></table>
            <h4>Sources</h4>
            <ul className="small">{board.sources.map((s) => <li key={s.url}><a href={s.url} target="_blank" rel="noreferrer">{s.title}</a></li>)}</ul>
            <p className="muted small">{st.geometry[1]}</p>
            <p className="muted small">{board.license}</p>
          </>
        ) : (
          <>
            <h3 data-testid="pin-title">{Object.keys(selected.labels).join(" / ")}</h3>
            <table className="kv"><tbody>
              <tr><th>Signal</th><td><code>{selected.id}</code></td></tr>
              <tr><th>Labels (aliases)</th><td data-testid="pin-aliases">{Object.keys(selected.labels).join(", ")}</td></tr>
              {selected.mcu_port && <tr><th>ATmega32U4</th><td>{selected.mcu_port} (TQFP-44 pin {selected.mcu_pin})</td></tr>}
              {selected.arduino !== null && selected.arduino !== undefined && <tr><th>Arduino pin number</th><td>{selected.arduino}</td></tr>}
              <tr><th>Functions</th><td data-testid="pin-functions">{fnOf(selected).map((f) => board.functions[f]).join(", ")}</td></tr>
              {Object.entries(selected.labels).length > 1 && (
                <tr><th>By label</th><td>{Object.entries(selected.labels).map(([l, fns]) => <div key={l}><code>{l}</code>: {fns.map((f) => board.functions[f]).join(", ")}</div>)}</td></tr>
              )}
              {selected.adc_channel && <tr><th>ADC channel</th><td>{selected.adc_channel}</td></tr>}
              {selected.timer && <tr><th>PWM timer</th><td>{selected.timer}</td></tr>}
              <tr><th>Categories</th><td>{selected.categories.map((c) => CAT_LABEL[c]).join(", ")}</td></tr>
              <tr><th>Header positions</th><td>{board.pads.filter((p) => p.signal === selected.id).map((p) => `${board.headers.find((h) => h.id === p.header)?.name.split(" (")[0]} pin ${p.pin}`).join("; ")}</td></tr>
              <tr><th>Net</th><td data-testid="pin-net">{net ?? "not connected"}</td></tr>
              <tr><th>Connected to</th><td data-testid="pin-connected">{connected.length ? connected.join(", ") : "—"}</td></tr>
            </tbody></table>
            {selected.notes && <p className="small">{selected.notes}</p>}
            {selUses.length > 0 && <><h4>Used as</h4><ul className="small">{selUses.map((u, i) => <li key={i}>{board.functions[u.function]} via <code>{u.label}</code> ({design.components.find((c) => c.id === u.component)?.ref})</li>)}</ul></>}
            {selIssues.length > 0 && <ul className="diag-inline">{selIssues.map((d, i) => <li key={i} className={d.severity}>{d.message}</li>)}</ul>}
            <button onClick={() => choose(null)}>Clear selection</button>
          </>
        )}
      </aside>
    </div>
  );
}
