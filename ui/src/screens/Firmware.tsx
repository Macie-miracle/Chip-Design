import type { BoardBundle, BoardDef, Design } from "../types";
import { ExportBar } from "./Exports";

interface Props {
  pid: string;
  design: Design;
  board: BoardDef | null;
  bundle: BoardBundle | null;
  update: (fn: (d: Design) => Design) => void;
  flush: () => Promise<void>;
}

type Example = NonNullable<Design["sketch"]>["example"];

/** Editable Arduino sketch generated from the schematic's pin assignments. */
export function Firmware({ pid, design, board, bundle, update, flush }: Props) {
  const sk = bundle?.sketch;
  const cur = design.sketch ?? { example: "auto" as Example, text: null };
  const setSketch = (patch: Partial<NonNullable<Design["sketch"]>>) => update((d) => ({ ...d, sketch: { ...cur, ...(d.sketch ?? {}), ...patch } }));
  const text = cur.text ?? sk?.generated ?? "";
  return (
    <div className="screen">
      <section className="card" style={{ flex: "1 1 640px" }}>
        <div className="row" style={{ justifyContent: "space-between", alignItems: "center" }}>
          <h2 style={{ margin: 0 }}>Arduino sketch</h2>
          <ExportBar pid={pid} design={design} flush={flush} />
        </div>
        <div className="row">
          <label>Example
            <select data-testid="sketch-example" value={cur.example} onChange={(e) => setSketch({ example: e.target.value as Example, text: null })}>
              {Object.entries(sk?.examples ?? { auto: "Everything wired in the schematic" }).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          </label>
          <button data-testid="sketch-regenerate" disabled={cur.text === null} onClick={() => setSketch({ text: null })}>Regenerate from schematic</button>
          <span className="muted small">{cur.text !== null ? "Edited by you; schematic changes no longer update it until you regenerate." : "Follows the schematic: it updates as you wire."}</span>
        </div>
        <textarea className="code-editor" data-testid="sketch-text" spellCheck={false} value={text}
          onChange={(e) => setSketch({ text: e.target.value })} aria-label="Sketch source" />
        <p className="muted small">File name: <code>{sk?.filename}</code>. In the Arduino IDE, choose Tools → Board → Arduino Leonardo.
          {" "}<code>Serial</code> is the native USB port; <code>Serial1</code> is the hardware UART on D0/RX and D1/TX.</p>
      </section>
      <aside className="card" style={{ flex: "0 0 300px" }}>
        <h3>Pins used</h3>
        <table className="kv" data-testid="sketch-pins"><tbody>
          {(bundle?.report.uses ?? []).map((u, i) => (
            <tr key={i}><th><code>{u.label}</code>{u.label !== u.signal ? ` = ${u.signal}` : ""}</th>
              <td>{board?.functions[u.function]} · {design.components.find((c) => c.id === u.component)?.ref}</td></tr>
          ))}
          {!bundle?.report.uses.length && <tr><td className="muted">No peripherals wired to the Leonardo yet.</td></tr>}
        </tbody></table>
        <h3>Examples</h3>
        <ul className="small">
          <li><b>Blink</b>: toggles every LED in the schematic without <code>delay()</code>.</li>
          <li><b>Analog input</b>: reads potentiometers and TMP36 sensors and prints over USB.</li>
          <li><b>I²C</b>: <code>Wire</code> on SDA/D2 and SCL/D3; checks each device's address.</li>
          <li><b>USB HID</b>: a physical button sends exactly one keystroke per press (debounced, no auto-repeat).</li>
        </ul>
      </aside>
    </div>
  );
}
