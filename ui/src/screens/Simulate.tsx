import { useEffect, useRef, useState } from "react";
import { api, ApiError } from "../api";
import type { Analysis, Capabilities, Design, Diagnostic, Manifest, Measurement } from "../types";
import { eng, newId } from "../util";
import { parseQ } from "../units";

interface Props {
  pid: string;
  design: Design;
  update: (fn: (d: Design) => Design) => void;
  flush: () => Promise<void>;
  caps: Capabilities | null;
  vectors: string[];
  onRunFinished: (rid: string) => void;
  showResults: (rid: string) => void;
}

const TERMINAL = ["succeeded", "failed", "cancelled", "partial", "timeout"];

function defaults(kind: Analysis["kind"], design: Design): Analysis {
  const src = design.components.find((c) => c.kind === "V" || c.kind === "I")?.ref ?? "V1";
  const base: Analysis = { id: newId("ana"), name: "", kind, sweep: "dec", temperature: "27", timeout_s: 60, measurements: [] };
  if (kind === "ac") return { ...base, name: "AC sweep", points: 100, fstart: "10", fstop: "1meg" };
  if (kind === "tran") return { ...base, name: "Transient", tstep: "1u", tstop: "1m" };
  if (kind === "dc") return { ...base, name: "DC sweep", source: src, start: "0", stop: "5", step: "0.05" };
  return { ...base, name: "Operating point" };
}

export function estimate(a: Analysis, nvec: number): { points: number; bytes: number } | null {
  try {
    let pts = 1;
    if (a.kind === "ac") {
      const f0 = parseQ(a.fstart!), f1 = parseQ(a.fstop!), n = a.points || 0;
      pts = a.sweep === "lin" ? n : Math.ceil((a.sweep === "dec" ? Math.log10(f1 / f0) : Math.log2(f1 / f0)) * n) + 1;
    } else if (a.kind === "tran") {
      const st = Math.min(parseQ(a.tstep!), a.tmax ? parseQ(a.tmax) : Infinity);
      pts = Math.ceil(parseQ(a.tstop!) / st) + 1;
    } else if (a.kind === "dc") {
      pts = Math.floor(Math.abs(parseQ(a.stop!) - parseQ(a.start!)) / parseQ(a.step!)) + 1;
    }
    const cols = a.kind === "ac" ? 1 + nvec * 5 : 1 + nvec;
    return { points: pts, bytes: pts * cols * 22 };
  } catch {
    return null;
  }
}

export function Simulate({ pid, design, update, flush, caps, vectors, onRunFinished, showResults }: Props) {
  const [selId, setSelId] = useState<string | null>(design.analyses[0]?.id ?? null);
  const [run, setRun] = useState<Manifest | null>(null);
  const [log, setLog] = useState("");
  const [error, setError] = useState<{ message: string; diagnostics: Diagnostic[] } | null>(null);
  const timer = useRef<number | null>(null);
  const a = design.analyses.find((x) => x.id === selId) ?? null;
  const ngspice = caps?.adapters.find((x) => x.id === "ngspice");
  const xyce = caps?.adapters.find((x) => x.id === "xyce");

  useEffect(() => () => { if (timer.current) window.clearInterval(timer.current); }, []);

  const setA = (patch: Partial<Analysis>) => update((d) => ({ ...d, analyses: d.analyses.map((x) => (x.id === selId ? { ...x, ...patch } : x)) }));
  const setM = (mid: string, patch: Partial<Measurement>) => setA({ measurements: a!.measurements.map((m) => (m.id === mid ? { ...m, ...patch } : m)) });

  const poll = (rid: string) => {
    if (timer.current) window.clearInterval(timer.current);
    timer.current = window.setInterval(async () => {
      try {
        const [r, l] = await Promise.all([api.run(pid, rid), api.log(pid, rid)]);
        setRun(r.manifest);
        setLog(l);
        if (TERMINAL.includes(r.manifest.status)) {
          window.clearInterval(timer.current!);
          timer.current = null;
          onRunFinished(rid);
        }
      } catch { /* keep polling */ }
    }, 250);
  };

  const start = async (force: boolean) => {
    if (!a) return;
    setError(null); setLog(""); setRun(null);
    try {
      await flush();
      const m = await api.startRun(pid, a.id, force);
      setRun(m);
      if (m.cached) { setLog("Result reused from cache (same design revision, solver build and settings). Use “Run again” to force a new solve."); onRunFinished(m.run_id); }
      else poll(m.run_id);
    } catch (e) {
      const err = e as ApiError;
      setError({ message: err.message, diagnostics: err.diagnostics });
    }
  };

  const rerun = async () => {
    if (!run) return;
    setError(null); setLog("");
    try { const m = await api.rerun(pid, run.run_id); setRun(m); poll(m.run_id); }
    catch (e) { setError({ message: (e as Error).message, diagnostics: [] }); }
  };

  const est = a ? estimate(a, vectors.length || 2) : null;
  const sources = design.components.filter((c) => c.kind === "V" || c.kind === "I").map((c) => c.ref);
  const signalOptions = vectors.length ? vectors : ["v(out)"];
  const active = run && !TERMINAL.includes(run.status);

  return (
    <div className="screen simulate">
      <aside className="card list">
        <h3>Analyses</h3>
        <ul>
          {design.analyses.map((x) => (
            <li key={x.id}><button className={x.id === selId ? "on" : ""} onClick={() => setSelId(x.id)} data-testid={`analysis-${x.kind}`}>{x.name || x.kind} <span className="muted">({x.kind})</span></button></li>
          ))}
        </ul>
        <div className="addrow">
          {(["op", "dc", "ac", "tran"] as const).map((k) => (
            <button key={k} data-testid={`add-${k}`} onClick={() => { const n = defaults(k, design); update((d) => ({ ...d, analyses: [...d.analyses, n] })); setSelId(n.id); }}>+ {k.toUpperCase()}</button>
          ))}
        </div>
      </aside>
      <section className="card">
        {!a ? <p className="muted">Add an analysis to begin.</p> : (
          <>
            <div className="row">
              <label>Name<input value={a.name} onChange={(e) => setA({ name: e.target.value })} /></label>
              <label>Solver
                <select value="ngspice" onChange={() => undefined}>
                  <option value="ngspice" disabled={!ngspice?.available}>{ngspice?.version || "ngspice"}{ngspice?.available ? "" : " (unavailable)"}</option>
                  <option value="xyce" disabled>Xyce (unavailable)</option>
                </select>
              </label>
              <button className="danger small" onClick={() => { update((d) => ({ ...d, analyses: d.analyses.filter((x) => x.id !== a.id) })); setSelId(null); }}>Remove analysis</button>
            </div>
            {!ngspice?.available && <p className="error">{ngspice?.reason}</p>}
            {xyce && <p className="muted small">Xyce: {xyce.reason}</p>}
            {a.kind === "dc" && (
              <div className="row">
                <label>Sweep source<select value={a.source ?? ""} onChange={(e) => setA({ source: e.target.value })}>{sources.map((s) => <option key={s}>{s}</option>)}</select></label>
                <label>Start<input value={a.start ?? ""} onChange={(e) => setA({ start: e.target.value })} /></label>
                <label>Stop<input value={a.stop ?? ""} onChange={(e) => setA({ stop: e.target.value })} /></label>
                <label>Step<input value={a.step ?? ""} onChange={(e) => setA({ step: e.target.value })} /></label>
              </div>
            )}
            {a.kind === "ac" && (
              <div className="row">
                <label>Sweep<select value={a.sweep} onChange={(e) => setA({ sweep: e.target.value as Analysis["sweep"] })}><option value="dec">per decade</option><option value="oct">per octave</option><option value="lin">linear</option></select></label>
                <label>Points<input data-testid="ac-points" type="number" value={a.points ?? ""} onChange={(e) => setA({ points: parseInt(e.target.value || "0", 10) })} /></label>
                <label>Start (Hz)<input data-testid="ac-fstart" value={a.fstart ?? ""} onChange={(e) => setA({ fstart: e.target.value })} /></label>
                <label>Stop (Hz)<input data-testid="ac-fstop" value={a.fstop ?? ""} onChange={(e) => setA({ fstop: e.target.value })} /></label>
              </div>
            )}
            {a.kind === "tran" && (
              <div className="row">
                <label>Time step (s)<input data-testid="tran-tstep" value={a.tstep ?? ""} onChange={(e) => setA({ tstep: e.target.value })} /></label>
                <label>Stop time (s)<input data-testid="tran-tstop" value={a.tstop ?? ""} onChange={(e) => setA({ tstop: e.target.value })} /></label>
                <label>Max internal step (s)<input data-testid="tran-tmax" value={a.tmax ?? ""} placeholder="auto" onChange={(e) => setA({ tmax: e.target.value })} /></label>
              </div>
            )}
            <details>
              <summary>Tolerances, temperature and limits</summary>
              <div className="row">
                <label>Temperature (°C)<input value={a.temperature} onChange={(e) => setA({ temperature: e.target.value })} /></label>
                <label>RELTOL<input value={a.reltol ?? ""} placeholder="1e-3 (default)" onChange={(e) => setA({ reltol: e.target.value ? Number(e.target.value) : null })} /></label>
                <label>Timeout (s)<input type="number" value={a.timeout_s} onChange={(e) => setA({ timeout_s: Number(e.target.value) || 60 })} /></label>
              </div>
            </details>
            <h4>Measurements</h4>
            <table className="table small">
              <thead><tr><th>Label</th><th>Kind</th><th>Signal</th><th>Option</th><th>Expected (hand estimate)</th><th>Tol %</th><th /></tr></thead>
              <tbody>
                {a.measurements.map((m, idx) => (
                  <tr key={m.id}>
                    <td><input value={m.label} onChange={(e) => setM(m.id, { label: e.target.value })} /></td>
                    <td><select value={m.kind} onChange={(e) => setM(m.id, { kind: e.target.value as Measurement["kind"] })}>
                      {(a.kind === "ac" ? ["f_3db", "f_peak", "max", "min", "value_at"] : a.kind === "tran" ? ["t_fraction", "max", "min", "final", "value_at"] : ["value_at", "max", "min", "final"]).map((k) => <option key={k}>{k}</option>)}
                    </select></td>
                    <td><select data-testid={`meas-signal-${idx}`} value={m.signal} onChange={(e) => setM(m.id, { signal: e.target.value })}>
                      {[...new Set([m.signal, ...signalOptions])].map((s) => <option key={s}>{s}</option>)}
                    </select></td>
                    <td>{m.kind === "t_fraction" ? <input title="fraction of the step" value={m.fraction ?? 0.632} onChange={(e) => setM(m.id, { fraction: Number(e.target.value) })} />
                      : m.kind === "value_at" ? <input title="x position" value={m.at ?? 0} onChange={(e) => setM(m.id, { at: Number(e.target.value) })} /> : null}</td>
                    <td><input data-testid={`meas-expected-${idx}`} value={m.expected?.value ?? ""} placeholder="none" onChange={(e) => setM(m.id, { expected: e.target.value === "" ? null : { value: Number(e.target.value), tolerance_pct: m.expected?.tolerance_pct ?? 2, source: m.expected?.source || "User hand estimate" } })} /></td>
                    <td><input value={m.expected?.tolerance_pct ?? ""} disabled={!m.expected} onChange={(e) => m.expected && setM(m.id, { expected: { ...m.expected, tolerance_pct: Number(e.target.value) } })} /></td>
                    <td><button onClick={() => setA({ measurements: a.measurements.filter((x) => x.id !== m.id) })}>✕</button></td>
                  </tr>
                ))}
              </tbody>
            </table>
            {a.kind !== "op" && (
              <button data-testid="add-measurement" onClick={() => setA({ measurements: [...a.measurements, {
                id: newId("mea"), kind: a.kind === "ac" ? "f_3db" : a.kind === "tran" ? "t_fraction" : "value_at",
                signal: signalOptions.find((s) => s.startsWith("v(")) ?? signalOptions[0], label: "", fraction: a.kind === "tran" ? 1 - Math.exp(-1) : null, t0: 0,
              }] })}>+ Measurement</button>
            )}
            <div className="runbar">
              <span className="muted small">Estimate: {est ? `${est.points.toLocaleString()} points, ~${eng(est.bytes, "B", 2)} CSV` : "fix settings to estimate"} · limit {a.timeout_s} s, 2 GB memory</span>
              <button className="primary" data-testid="run-btn" disabled={!ngspice?.available || !!active} onClick={() => start(false)}>Run</button>
              <button onClick={() => start(true)} disabled={!ngspice?.available || !!active} title="Ignore the result cache">Run again</button>
              <button data-testid="cancel-btn" disabled={!active} onClick={() => run && api.cancel(pid, run.run_id)}>Cancel</button>
              <button disabled={!run || !!active} onClick={rerun} title="Re-execute the stored input deck from the manifest">Rerun from manifest</button>
            </div>
          </>
        )}
        {error && (
          <div className="error-box" data-testid="run-error">
            <b>{error.message}</b>
            <ul>{error.diagnostics.map((d, i) => <li key={i}>{d.message} {d.hint && <span className="muted">— {d.hint}</span>}</li>)}</ul>
          </div>
        )}
        {run && (
          <div className="run-status" data-testid="run-status">
            <p>Run <code>{run.run_id}</code> · revision {run.design_revision} · <span className={`status ${run.status}`} data-testid="run-state">{run.status}</span>
              {run.duration_s != null && ` · ${run.duration_s.toFixed(3)} s`} {run.cached && <span className="badge">cached</span>}
              {TERMINAL.includes(run.status) && <button className="link" onClick={() => showResults(run.run_id)} data-testid="view-results">View results →</button>}</p>
            {run.measurements.length > 0 && (
              <table className="table small" data-testid="run-measurements">
                <thead><tr><th>Measurement</th><th>Solver</th><th>Hand estimate</th><th>Error</th><th /></tr></thead>
                <tbody>{run.measurements.map((m) => (
                  <tr key={m.id}><td>{m.label}</td><td data-testid={`meas-${m.id}`}>{m.value != null ? eng(m.value, m.unit, 6) : m.error}</td>
                    <td>{m.expected ? `${eng(m.expected.value, m.unit, 6)} ±${m.expected.tolerance_pct}%` : "—"}</td>
                    <td>{m.error_pct != null ? `${m.error_pct.toFixed(4)} %` : "—"}</td>
                    <td>{m.expected ? <span className={m.pass ? "badge ok" : "badge error"}>{m.pass ? "PASS" : "FAIL"}</span> : null}</td></tr>
                ))}</tbody>
              </table>
            )}
            {run.diagnostics.length > 0 && <ul className="diag-inline">{run.diagnostics.map((d, i) => <li key={i} className={d.severity}>{d.message} {d.hint}</li>)}</ul>}
            <details open={!!active}><summary>Solver log</summary><pre className="log">{log || "…"}</pre></details>
          </div>
        )}
      </section>
    </div>
  );
}
