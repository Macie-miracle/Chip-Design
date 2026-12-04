import { useEffect, useMemo, useState } from "react";
import { api } from "../api";
import { COLORS, Plot, type Trace } from "../components/Plot";
import type { Manifest, Results as R, Series } from "../types";
import { eng, fmtTime } from "../util";

interface Props {
  pid: string;
  runs: Manifest[];
  selected: string | null;
  setSelected: (rid: string) => void;
}

export function Results({ pid, runs, selected, setSelected }: Props) {
  const [data, setData] = useState<{ manifest: Manifest; results: R | null } | null>(null);
  const [signals, setSignals] = useState<string[]>([]);
  const [series, setSeries] = useState<Series[]>([]);
  const [compareId, setCompareId] = useState<string>("");
  const [cmpSeries, setCmpSeries] = useState<Series[]>([]);
  const [view, setView] = useState<"db" | "ph" | "mag">("db");
  const [cursors, setCursors] = useState<{ a: number | null; b: number | null }>({ a: null, b: null });
  const [xName, setXName] = useState({ name: "", unit: "" });
  const rid = selected ?? runs[0]?.run_id ?? null;

  useEffect(() => {
    if (!rid) return;
    setData(null); setSeries([]); setCursors({ a: null, b: null }); setCompareId(""); setCmpSeries([]);
    api.run(pid, rid).then((d) => {
      setData(d);
      if (d.results) {
        const kind = d.manifest.analysis_kind;
        const pref = kind === "ac" ? d.results.signals.filter((s) => s.startsWith("db(v(")) : d.results.signals.filter((s) => s.startsWith("v("));
        setSignals(pref.length ? pref : d.results.signals.slice(0, 2));
        setView("db");
      }
    });
  }, [pid, rid]);

  const kind = data?.manifest.analysis_kind;
  const available = useMemo(() => {
    if (!data?.results) return [];
    if (kind === "ac") return data.results.signals.filter((s) => s.startsWith(`${view}(`));
    return data.results.signals;
  }, [data, kind, view]);

  useEffect(() => {
    if (kind !== "ac") return;
    setSignals((cur) => {
      const swapped = cur.map((s) => s.replace(/^(db|ph|mag)\(/, `${view}(`)).filter((s) => available.includes(s));
      return swapped.length ? swapped : available.slice(0, 1);
    });
  }, [view, kind, available]);

  useEffect(() => {
    if (!rid || !data?.results || kind === "op" || signals.length === 0) { setSeries([]); return; }
    api.waveform(pid, rid, signals, 2000).then((w) => { setSeries(w.series); setXName({ name: w.x_name, unit: w.x_unit }); });
  }, [pid, rid, signals, data, kind]);

  useEffect(() => {
    if (!compareId || signals.length === 0) { setCmpSeries([]); return; }
    api.waveform(pid, compareId, signals, 2000).then((w) => setCmpSeries(w.series)).catch(() => setCmpSeries([]));
  }, [pid, compareId, signals]);

  if (!runs.length) return <div className="screen"><p className="muted card">No runs yet. Open Simulate and press Run.</p></div>;

  const traces: Trace[] = [
    ...series.map((s, i) => ({ name: s.name, x: s.x, y: s.y, unit: s.unit, color: COLORS[i % COLORS.length] })),
    ...cmpSeries.map((s, i) => ({ name: `${s.name} [${compareId.slice(-4)}]`, x: s.x, y: s.y, unit: s.unit, color: COLORS[i % COLORS.length], dashed: true })),
  ];
  const yUnit = series[0]?.unit ?? "";
  const sameKind = runs.filter((r) => r.analysis_kind === kind && r.run_id !== rid && r.status === "succeeded");
  const m = data?.manifest;

  return (
    <div className="screen results">
      <aside className="card list">
        <h3>Runs</h3>
        <ul>
          {runs.map((r) => (
            <li key={r.run_id}>
              <button className={r.run_id === rid ? "on" : ""} onClick={() => setSelected(r.run_id)}>
                <span className={`status ${r.status}`}>{r.status}</span> {r.analysis.name || r.analysis_kind}
                <div className="muted small">rev {r.design_revision} · {fmtTime(r.created_at)}{r.rerun_of ? " · rerun" : ""}</div>
              </button>
            </li>
          ))}
        </ul>
      </aside>
      <section className="card">
        {!m ? <p>Loading…</p> : (
          <>
            <h2>{m.analysis.name || m.analysis_kind} <span className="tag">{m.display}</span></h2>
            <p className="muted small">Run {m.run_id} · design revision {m.design_revision} · {m.solver.version} · status <span className={`status ${m.status}`}>{m.status}</span>
              {m.duration_s != null && ` · ${m.duration_s.toFixed(3)} s`} · {m.points ?? "?"} points</p>
            {data?.results && kind !== "op" && (
              <>
                <div className="row wrap">
                  {kind === "ac" && (
                    <label>Show<select value={view} onChange={(e) => setView(e.target.value as typeof view)}><option value="db">Magnitude (dB)</option><option value="ph">Phase (deg)</option><option value="mag">Magnitude (linear)</option></select></label>
                  )}
                  <fieldset className="signals"><legend>Signals</legend>
                    {available.map((s) => (
                      <label key={s} className="chk"><input type="checkbox" checked={signals.includes(s)} onChange={(e) => setSignals(e.target.checked ? [...signals, s] : signals.filter((x) => x !== s))} />{s}</label>
                    ))}
                  </fieldset>
                  <label>Compare with run<select value={compareId} onChange={(e) => setCompareId(e.target.value)}>
                    <option value="">none</option>
                    {sameKind.map((r) => <option key={r.run_id} value={r.run_id}>rev {r.design_revision} · {fmtTime(r.created_at)}</option>)}
                  </select></label>
                </div>
                <Plot traces={traces} logX={kind === "ac" && m.analysis.sweep !== "lin"} xLabel={xName.name} xUnit={xName.unit}
                  yLabel={kind === "ac" ? (view === "db" ? "Magnitude (dB)" : view === "ph" ? "Phase (deg)" : "Magnitude") : `Signal (${yUnit})`}
                  cursors={cursors} onCursor={(k, x) => setCursors((c) => ({ ...c, [k]: x }))} />
              </>
            )}
            {kind === "op" && data?.results?.op_values && (
              <table className="table" data-testid="op-table"><thead><tr><th>Quantity</th><th>Value</th></tr></thead>
                <tbody>{Object.entries(data.results.op_values).map(([k, v]) => <tr key={k}><td>{k}</td><td>{eng(v, data.results!.units[k] ?? "", 6)}</td></tr>)}</tbody></table>
            )}
            <h3>Measurements: solver vs hand estimate</h3>
            {m.measurements.length === 0 ? <p className="muted">No measurements defined for this analysis.</p> : (
              <table className="table" data-testid="results-measurements">
                <thead><tr><th>Measurement</th><th>Signal</th><th>Solver result</th><th>Hand estimate</th><th>Error</th><th>Status</th></tr></thead>
                <tbody>{m.measurements.map((x) => (
                  <tr key={x.id}><td>{x.label}</td><td><code>{x.signal}</code></td><td>{x.value != null ? eng(x.value, x.unit, 6) : <span className="error">{x.error}</span>}</td>
                    <td>{x.expected ? <>{eng(x.expected.value, x.unit, 6)} ±{x.expected.tolerance_pct}%<div className="muted small">{x.expected.source}</div></> : "—"}</td>
                    <td>{x.error_pct != null ? `${x.error_pct >= 0 ? "+" : ""}${x.error_pct.toFixed(4)} %` : "—"}</td>
                    <td>{x.expected ? <span className={x.pass ? "badge ok" : "badge error"}>{x.pass ? "PASS" : "FAIL"}</span> : ""}</td></tr>
                ))}</tbody>
              </table>
            )}
            <h3>Warnings and convergence</h3>
            {m.diagnostics.length === 0 ? <p className="muted">No warnings. Exit code {m.exit_code}.</p> :
              <ul className="diag-inline">{m.diagnostics.map((d, i) => <li key={i} className={d.severity}>{d.message} {d.hint && <span className="muted">— {d.hint}</span>}</li>)}</ul>}
          </>
        )}
      </section>
    </div>
  );
}
