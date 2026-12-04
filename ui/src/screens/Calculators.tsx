import { useEffect, useState } from "react";
import { api } from "../api";
import type { Calculator, Manifest } from "../types";
import { eng } from "../util";

type Result = Awaited<ReturnType<typeof api.compute>>;

export function Calculators({ runs }: { runs: Manifest[] }) {
  const [calcs, setCalcs] = useState<Calculator[]>([]);
  const [sel, setSel] = useState("rc");
  const [vals, setVals] = useState<Record<string, string>>({});
  const [res, setRes] = useState<Result | null>(null);
  const [cmpOut, setCmpOut] = useState("");
  const [cmpMeas, setCmpMeas] = useState("");

  useEffect(() => { api.calculators().then(setCalcs); }, []);
  const c = calcs.find((x) => x.id === sel);
  useEffect(() => {
    if (!c) return;
    const v: Record<string, string> = {};
    c.inputs.forEach((i) => (v[i.name] = i.default));
    setVals(v); setRes(null); setCmpOut(Object.keys(c.outputs)[0] ?? "");
  }, [c]);

  const measurements = runs.filter((r) => r.status === "succeeded").flatMap((r) =>
    r.measurements.filter((m) => m.value != null).map((m) => ({ key: `${r.run_id}:${m.id}`, label: `${m.label} = ${eng(m.value, m.unit, 6)} (rev ${r.design_revision})`, value: m.value!, unit: m.unit })));
  const chosen = measurements.find((m) => m.key === cmpMeas);
  const handVal = res?.results?.[cmpOut];
  const cats = [...new Set(calcs.map((x) => x.category))];

  return (
    <div className="screen calcs">
      <aside className="card list">
        <h3>Calculators</h3>
        {cats.map((cat) => (
          <div key={cat}><div className="muted small">{cat}</div>
            <ul>{calcs.filter((x) => x.category === cat).map((x) => <li key={x.id}><button className={x.id === sel ? "on" : ""} onClick={() => setSel(x.id)}>{x.name}</button></li>)}</ul></div>
        ))}
      </aside>
      {c && (
        <section className="card">
          <h2>{c.name} <span className="tag">Hand estimate</span></h2>
          <p className="formula">{c.formula}</p>
          <form onSubmit={async (e) => { e.preventDefault(); setRes(await api.compute(c.id, vals)); }}>
            <div className="row wrap">
              {c.inputs.map((i) => (
                <label key={i.name}>{i.label}{i.unit ? ` (${i.unit})` : ""}
                  <input value={vals[i.name] ?? ""} onChange={(e) => setVals({ ...vals, [i.name]: e.target.value })} /></label>
              ))}
            </div>
            <button className="primary" type="submit">Calculate</button>
          </form>
          {res && !res.ok && <ul className="error">{res.errors?.map((e) => <li key={e}>{e}</li>)}</ul>}
          {res?.ok && res.results && (
            <table className="table">
              <tbody>{Object.entries(res.results).map(([k, v]) => (
                <tr key={k}><td>{k}</td><td><b>{k === "region" ? ["cutoff", "linear (triode)", "saturation"][v] : eng(v, res.units?.[k] ?? "", 5)}</b></td></tr>
              ))}</tbody>
            </table>
          )}
          <p><b>Assumptions:</b> {c.assumptions}</p>
          <p><b>Validity:</b> {c.validity}</p>
          {c.solver_compare && <p className="muted small">Compare with: {c.solver_compare}.</p>}
          <h3>Compare hand estimate with a solver result</h3>
          <div className="row wrap">
            <label>Hand estimate output<select value={cmpOut} onChange={(e) => setCmpOut(e.target.value)}>{Object.keys(c.outputs).map((o) => <option key={o}>{o}</option>)}</select></label>
            <label>Solver measurement<select value={cmpMeas} onChange={(e) => setCmpMeas(e.target.value)}><option value="">choose…</option>{measurements.map((m) => <option key={m.key} value={m.key}>{m.label}</option>)}</select></label>
          </div>
          {chosen && handVal != null && (
            <p>Hand estimate {eng(handVal, c.outputs[cmpOut], 6)} vs solver {eng(chosen.value, chosen.unit, 6)}: difference{" "}
              <b>{(((chosen.value - handVal) / handVal) * 100).toFixed(4)} %</b>{c.outputs[cmpOut] !== chosen.unit && <span className="error"> (units differ: {c.outputs[cmpOut]} vs {chosen.unit})</span>}</p>
          )}
          {!res && <p className="muted small">Calculate first, then pick a measurement from a finished run.</p>}
        </section>
      )}
    </div>
  );
}
