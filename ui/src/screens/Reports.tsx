import { useState } from "react";
import { api } from "../api";
import type { Manifest } from "../types";
import { fmtTime } from "../util";

export function Reports({ pid, runs }: { pid: string; runs: Manifest[] }) {
  const [rid, setRid] = useState(runs[0]?.run_id ?? "");
  const [cmp, setCmp] = useState<Awaited<ReturnType<typeof api.compare>> | null>(null);
  const run = runs.find((r) => r.run_id === rid);
  const original = run?.rerun_of ? runs.find((r) => r.run_id === run.rerun_of) : null;
  return (
    <div className="screen reports">
      <section className="card">
        <h2>Reports and exports</h2>
        <label>Run<select value={rid} onChange={(e) => { setRid(e.target.value); setCmp(null); }}>
          {runs.map((r) => <option key={r.run_id} value={r.run_id}>{r.analysis.name || r.analysis_kind} · rev {r.design_revision} · {r.status} · {fmtTime(r.created_at)}</option>)}
        </select></label>
        {run && (
          <>
            <ul className="exports">
              <li><a className="button primary" href={api.reportUrl(pid, rid)} target="_blank" rel="noreferrer">Open annotated report (HTML)</a> — plots, measurements vs hand estimates, assumptions, model provenance, manifest. Print to PDF from the browser.</li>
              <li><a className="button" data-testid="csv-link" href={api.artifactUrl(pid, rid, "csv")}>Results CSV</a> full-resolution data</li>
              <li><a className="button" href={api.artifactUrl(pid, rid, "manifest")}>Run manifest (JSON)</a> reproducibility record</li>
              <li><a className="button" href={api.artifactUrl(pid, rid, "netlist")}>SPICE netlist</a> <a className="button" href={api.artifactUrl(pid, rid, "deck")}>ngspice input deck</a> <a className="button" href={api.artifactUrl(pid, rid, "raw")}>Raw output</a> <a className="button" href={api.artifactUrl(pid, rid, "log")}>Solver log</a></li>
              <li><a className="button" href={api.exportUrl(pid)}>Project archive (.zip with SHA256SUMS)</a></li>
            </ul>
            <h3>Validation status</h3>
            <p>{run.measurements.filter((m) => m.expected).length === 0 ? "No acceptance measurements on this run." :
              `${run.measurements.filter((m) => m.pass).length} of ${run.measurements.filter((m) => m.expected).length} measurements within tolerance.`}</p>
            <h3>Artifacts</h3>
            <table className="table small"><thead><tr><th>File</th><th>Bytes</th><th>SHA-256</th></tr></thead>
              <tbody>{run.artifacts.map((a) => <tr key={a.name}><td>{a.name}</td><td>{a.bytes}</td><td><code>{a.sha256.slice(0, 16)}…</code></td></tr>)}</tbody></table>
            {original && (
              <>
                <h3>Reproduction check</h3>
                <button onClick={async () => setCmp(await api.compare(pid, original.run_id, run.run_id))}>Compare with original run</button>
                {cmp && <p className={cmp.reproduced ? "ok" : "error"}>{cmp.reproduced ? "Reproduced" : "Not identical"}: same inputs {String(cmp.same_inputs)}, max relative difference {cmp.max_rel_diff.toExponential(2)}</p>}
              </>
            )}
          </>
        )}
        {!runs.length && <p className="muted">Run an analysis first.</p>}
      </section>
    </div>
  );
}
