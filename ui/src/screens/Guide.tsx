import type { Capabilities } from "../types";

export function Guide({ caps }: { caps: Capabilities | null }) {
  return (
    <div className="screen guide">
      <section className="card">
        <h2>Quick start: design and simulate an RC low-pass filter</h2>
        <ol>
          <li><b>Projects</b> → name it “RC filter” → <b>Create</b>. (Or click <b>Open</b> next to the RC example to skip drawing.)</li>
          <li><b>Design</b>: click <b>Voltage source</b> in the toolbar, then click the canvas. Do the same for a <b>Resistor</b>, a <b>Capacitor</b> and two <b>Ground</b> symbols.</li>
          <li>Wire it: click a terminal dot, then another terminal. Connect V1+ → R1 left, R1 right → C1, C1 other end → ground, V1− → ground. Press <kbd>R</kbd> to rotate a selected part.</li>
          <li>Place a <b>Net label</b> on the R1–C1 junction and rename it <code>out</code> in the inspector, so results are called <code>v(out)</code>.</li>
          <li>Select R1 and set Resistance to <code>1k</code>; select C1 and set Capacitance to <code>100n</code>. Units are checked as you type; problems appear in <b>Diagnostics</b>.</li>
          <li><b>Simulate</b> → <b>+ AC</b>. Set 200 points per decade, 10 Hz to 1meg. Add a measurement: <code>f_3db</code> of <code>v(out)</code>, expected <code>1591.55</code>, tolerance 2 %. Press <b>Run</b>.</li>
          <li>The solver should report about 1.592 kHz. Open <b>Results</b> to see the Bode plot, place cursors, and compare runs. Add a <b>+ TRAN</b> analysis (step 100n, stop 1m) with a <code>t_fraction</code> measurement to check τ = 100 µs.</li>
          <li><b>Reports</b>: download the CSV, run manifest, netlist, and an annotated HTML report. <b>Rerun from manifest</b> reproduces a result bit-for-bit.</li>
          <li>Check the hand estimate in <b>Calculators</b> → RC low-pass, and compare it with your run’s measurement.</li>
        </ol>
        <h3>Keyboard</h3>
        <table className="table small"><tbody>
          <tr><td><kbd>Shift</kbd>+<kbd>R C L V I D Q M G N</kbd></td><td>Place resistor, capacitor, inductor, V source, I source, diode, BJT, MOSFET, ground, net label</td></tr>
          <tr><td><kbd>W</kbd></td><td>Wire mode (click two terminals)</td></tr>
          <tr><td><kbd>R</kbd></td><td>Rotate selected part 90°</td></tr>
          <tr><td>Arrows (<kbd>Shift</kbd> = 5)</td><td>Move selected part</td></tr>
          <tr><td><kbd>Del</kbd></td><td>Delete selection</td></tr>
          <tr><td><kbd>Ctrl</kbd>+<kbd>Z</kbd> / <kbd>Ctrl</kbd>+<kbd>Y</kbd></td><td>Undo / redo</td></tr>
          <tr><td><kbd>+</kbd> <kbd>-</kbd> <kbd>0</kbd></td><td>Zoom in, out, fit</td></tr>
          <tr><td><kbd>Esc</kbd></td><td>Cancel placement or wire, clear selection</td></tr>
        </tbody></table>
        <h3>What the displays mean</h3>
        <ul>
          <li><span className="tag">Circuit simulation output (ngspice)</span> numbers computed by a real ngspice run, stored with a manifest.</li>
          <li><span className="tag">Hand estimate</span> closed-form formulas from the handbook, with assumptions and validity ranges.</li>
          <li>Device fields, PCB geometry, timing reports and architecture counters are not available yet (see below).</li>
        </ul>
      </section>
      <section className="card">
        <h2>Workspaces and solver status</h2>
        <table className="table small">
          <thead><tr><th>Workspace</th><th>Phase</th><th>Status</th></tr></thead>
          <tbody>{caps?.workspaces.map((w) => <tr key={w.id}><td>{w.label}</td><td>{w.phase}</td><td className={w.available ? "ok" : "muted"}>{w.available ? "Available" : w.reason}</td></tr>)}</tbody>
        </table>
        <table className="table small">
          <thead><tr><th>Adapter</th><th>Version</th><th>Status</th></tr></thead>
          <tbody>{caps?.adapters.map((a) => <tr key={a.id}><td>{a.name}</td><td>{a.version}</td><td className={a.available ? "ok" : "muted"}>{a.available ? `Available: ${a.analyses.join(", ")}` : a.reason}</td></tr>)}</tbody>
        </table>
      </section>
    </div>
  );
}
