import type { Component, Design, Diagnostic, Highlight, Library } from "../types";
import { partOf } from "../partsUtil";
import type { Selection } from "./SchematicEditor";

const FN_LABELS: Record<string, string> = {
  digital_in: "Digital input", digital_out: "Digital output", pwm: "PWM output", analog_in: "Analog input",
  uart_rx: "Serial1 RX", uart_tx: "Serial1 TX", i2c_sda: "I²C SDA", i2c_scl: "I²C SCL",
  spi_miso: "SPI CIPO/MISO", spi_mosi: "SPI COPI/MOSI", spi_sck: "SPI SCK", interrupt: "External interrupt",
};

function PartInspector({ c, library, update, portNet, diagnostics, onHighlight }: {
  c: Component; design: Design; library: Library; update: Props["update"]; portNet: Record<string, string>;
  diagnostics: Diagnostic[]; onHighlight?: (h: Highlight) => void;
}) {
  const p = partOf(c, library)!;
  const set = (patch: Partial<Component>) => update((d) => ({ ...d, components: d.components.map((x) => (x.id === c.id ? { ...x, ...patch } : x)) }));
  const mine = diagnostics.filter((d) => d.component === c.id);
  const assigns = Object.entries(c.params).filter(([k, v]) => k.startsWith("fn:") && v);
  const labels = p.ports.map((q) => q.name);
  return (
    <div className="inspector" data-testid="inspector">
      <h3>{p.label}</h3>
      <p className="muted small">{p.description}</p>
      <label>Reference<input data-testid="insp-ref" value={c.ref} onChange={(e) => set({ ref: e.target.value })} /></label>
      <table className="kv"><tbody>
        <tr><th>Value</th><td>{p.value}</td></tr>
        {p.mpn && <tr><th>Part number</th><td>{p.mpn}</td></tr>}
        <tr><th>Footprint</th><td><code>{p.footprint}</code></td></tr>
        {Object.entries(p.ratings).map(([k, v]) => <tr key={k}><th>{k.replace(/_/g, " ")}</th><td>{k === "i2c_address" ? `0x${v.toString(16).toUpperCase()}` : v}</td></tr>)}
      </tbody></table>
      <div className="row">
        <label>X<input type="number" value={c.x} onChange={(e) => set({ x: parseInt(e.target.value || "0", 10) })} /></label>
        <label>Y<input type="number" value={c.y} onChange={(e) => set({ y: parseInt(e.target.value || "0", 10) })} /></label>
        <label>Rotation
          <select value={c.rotation} onChange={(e) => set({ rotation: Number(e.target.value) as Component["rotation"] })}>
            {[0, 90, 180, 270].map((r) => <option key={r} value={r}>{r}°</option>)}
          </select>
        </label>
      </div>
      {p.category === "board" && (
        <>
          <h4>Pin function assignments</h4>
          <p className="muted small">Functions are inferred from the wired peripherals. Add one here to reserve a pin (for example a pin used only in code).</p>
          <ul className="netlist">{assigns.map(([k, v]) => (
            <li key={k}><code>{k.slice(3)}</code> → {FN_LABELS[v] ?? v} <button className="link" onClick={() => { const params = { ...c.params }; delete params[k]; set({ params }); }}>remove</button></li>
          ))}</ul>
          <form className="row" onSubmit={(e) => {
            e.preventDefault();
            const f = new FormData(e.currentTarget);
            const lab = String(f.get("label")), fn = String(f.get("fn"));
            if (lab && fn) set({ params: { ...c.params, [`fn:${lab}`]: fn } });
          }}>
            <label>Pin<select name="label" data-testid="assign-label">{labels.map((l) => <option key={l}>{l}</option>)}</select></label>
            <label>Function<select name="fn" data-testid="assign-fn">{Object.entries(FN_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
            <button type="submit" data-testid="assign-add">Assign</button>
          </form>
        </>
      )}
      <h4>Pins</h4>
      <ul className="netlist">
        {p.ports.map((q) => {
          const net = portNet[`${c.id}.${q.name}`];
          return (
            <li key={q.name}>
              <button className="link" onClick={() => onHighlight?.({ signal: p.category === "board" ? q.signal ?? null : null, net: net ?? null, source: "inspector" })}>
                <code>{q.label && q.label !== q.name ? `${q.name} ${q.label}` : q.name}</code>
              </button> → <code>{net ?? "unconnected"}</code>
            </li>
          );
        })}
      </ul>
      {mine.length > 0 && <ul className="diag-inline">{mine.map((d, i) => <li key={i} className={d.severity}>{d.message} {d.hint}</li>)}</ul>}
    </div>
  );
}

interface Props {
  design: Design;
  library: Library;
  selection: Selection;
  update: (fn: (d: Design) => Design) => void;
  portNet: Record<string, string>;
  diagnostics: Diagnostic[];
  onHighlight?: (h: Highlight) => void;
}

export function Inspector({ design, library, selection, update, portNet, diagnostics, onHighlight }: Props) {
  if (!selection) {
    const nets = Array.from(new Set(Object.values(portNet))).sort();
    return (
      <div className="inspector">
        <h3>Design</h3>
        <label>Name<input value={design.name} onChange={(e) => update((d) => ({ ...d, name: e.target.value }))} /></label>
        <label>Notes and assumptions<textarea rows={5} value={design.notes} onChange={(e) => update((d) => ({ ...d, notes: e.target.value }))} /></label>
        <p className="muted small">Schema {design.schema_version} · frame {design.coordinate_frame}</p>
        <h4>Nets ({nets.length})</h4>
        <ul className="netlist">{nets.map((n) => <li key={n}><code>{n === "0" ? "0 (ground)" : n}</code></li>)}</ul>
      </div>
    );
  }
  if (selection.type === "wire") {
    const w = design.wires.find((x) => x.id === selection.id);
    if (!w) return <div className="inspector" />;
    const name = (r: { component: string; port: string }) => {
      const c = design.components.find((x) => x.id === r.component);
      return `${c?.ref || c?.kind || "?"}.${r.port}`;
    };
    return (
      <div className="inspector">
        <h3>Wire</h3>
        <p>{name(w.a)} → {name(w.b)}</p>
        <p>Net: <code>{portNet[`${w.a.component}.${w.a.port}`] ?? "?"}</code></p>
        <button onClick={() => update((d) => ({ ...d, wires: d.wires.filter((x) => x.id !== w.id) }))}>Delete wire</button>
      </div>
    );
  }
  const c = design.components.find((x) => x.id === selection.id);
  if (!c) return <div className="inspector" />;
  if (c.kind === "U" && partOf(c, library)) return <PartInspector c={c} design={design} library={library} update={update} portNet={portNet} diagnostics={diagnostics} onHighlight={onHighlight} />;
  const spec = library.kinds[c.kind];
  const set = (patch: Partial<Component>) => update((d) => ({ ...d, components: d.components.map((x) => (x.id === c.id ? { ...x, ...patch } : x)) }));
  const setParam = (k: string, v: string) => set({ params: { ...c.params, [k]: v } });
  const setRating = (k: string, v: string) => set({ ratings: { ...c.ratings, [k]: v } });
  const models = [
    ...design.models.map((m) => ({ ...m, origin: "project" })),
    ...Object.values(library.models).map((m) => ({ ...m, origin: "built-in" })),
  ].filter((m) => spec.model_type?.includes(m.type.toUpperCase()));
  const mine = diagnostics.filter((d) => d.component === c.id);
  const wf = (c.params.waveform || "none").toLowerCase();
  const visible = (name: string) => {
    if (c.kind !== "V") return true;
    if (["v1", "v2", "delay"].includes(name)) return wf !== "none";
    if (["rise", "fall", "width", "period"].includes(name)) return wf === "pulse";
    if (name === "freq") return wf === "sin";
    return true;
  };
  return (
    <div className="inspector" data-testid="inspector">
      <h3>{spec.label}</h3>
      {spec.prefix && (
        <label>Reference<input data-testid="insp-ref" value={c.ref} onChange={(e) => set({ ref: e.target.value })} /></label>
      )}
      {spec.params.filter((p) => visible(p.name)).map((p) => (
        <label key={p.name}>
          {p.label}{p.unit && p.unit !== "text" ? ` (${p.unit})` : ""}
          {p.name === "waveform" ? (
            <select data-testid={`insp-${p.name}`} value={wf} onChange={(e) => setParam("waveform", e.target.value)}>
              <option value="none">none (DC/AC only)</option><option value="pulse">pulse</option><option value="sin">sine</option>
            </select>
          ) : (
            <input data-testid={`insp-${p.name}`} value={c.params[p.name] ?? ""} placeholder={p.default}
              onChange={(e) => setParam(p.name, e.target.value)} />
          )}
        </label>
      ))}
      {spec.model_type && (
        <label>Model
          <select data-testid="insp-model" value={c.model ?? ""} onChange={(e) => set({ model: e.target.value || null })}>
            {models.map((m) => <option key={`${m.origin}-${m.name}`} value={m.name}>{m.name} ({m.type}, {m.origin})</option>)}
            {c.model && !models.some((m) => m.name === c.model) && <option value={c.model}>{c.model} (missing!)</option>}
          </select>
        </label>
      )}
      {spec.notes && <p className="muted small">{spec.notes}</p>}
      {spec.ratings.length > 0 && <h4>Ratings</h4>}
      {spec.ratings.map((p) => (
        <label key={p.name}>{p.label} ({p.unit})
          <input value={c.ratings[p.name] ?? ""} placeholder={p.default} onChange={(e) => setRating(p.name, e.target.value)} />
        </label>
      ))}
      <div className="row">
        <label>X<input type="number" value={c.x} onChange={(e) => set({ x: parseInt(e.target.value || "0", 10) })} /></label>
        <label>Y<input type="number" value={c.y} onChange={(e) => set({ y: parseInt(e.target.value || "0", 10) })} /></label>
        <label>Rotation
          <select value={c.rotation} onChange={(e) => set({ rotation: Number(e.target.value) as Component["rotation"] })}>
            {[0, 90, 180, 270].map((r) => <option key={r} value={r}>{r}°</option>)}
          </select>
        </label>
      </div>
      <h4>Terminals</h4>
      <ul className="netlist">
        {spec.ports.map((p) => <li key={p.name}><code>{p.name}</code> → <code>{portNet[`${c.id}.${p.name}`] ?? "unconnected"}</code></li>)}
      </ul>
      {mine.length > 0 && (
        <ul className="diag-inline">{mine.map((d, i) => <li key={i} className={d.severity}>{d.message} {d.hint}</li>)}</ul>
      )}
    </div>
  );
}

export function DiagnosticsPanel({ diagnostics, onSelect, onIssue, readyText = "Schematic is ready to simulate." }: {
  diagnostics: Diagnostic[]; onSelect: (id: string) => void; onIssue?: (d: Diagnostic) => void; readyText?: string;
}) {
  const errs = diagnostics.filter((d) => d.severity === "error").length;
  const warns = diagnostics.filter((d) => d.severity === "warning").length;
  return (
    <div className="diagnostics" role="log" aria-live="polite" data-testid="diagnostics">
      <strong>Diagnostics</strong> <span className={errs ? "badge error" : "badge ok"}>{errs} errors</span>{" "}
      <span className={warns ? "badge warning" : "badge"}>{warns} warnings</span>
      {diagnostics.length === 0 && <span className="muted"> · {readyText}</span>}
      <ul>
        {diagnostics.map((d, i) => (
          <li key={i} className={d.severity}>
            {d.component || d.net ? <button className="link" data-testid={`diag-${d.code}`} onClick={() => { if (d.component) onSelect(d.component); onIssue?.(d); }}>{d.message}</button> : d.message}
            {(d.net || d.pin) && <span className="tag">{[d.pin, d.net && `net ${d.net}`].filter(Boolean).join(" · ")}</span>}
            {d.hint && <span className="muted"> — {d.hint}</span>}
          </li>
        ))}
      </ul>
    </div>
  );
}
