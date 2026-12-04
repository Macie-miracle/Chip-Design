import { useState } from "react";
import type { Design, Diagnostic, Library, ModelDef } from "../types";
import type { Selection } from "../components/SchematicEditor";

interface Props {
  design: Design;
  library: Library;
  update: (fn: (d: Design) => Design) => void;
  selection: Selection;
  diagnostics: Diagnostic[];
}

/** Parse ".model NAME TYPE(K=V K=V)" into a ModelDef. */
export function parseModelCard(text: string): ModelDef {
  const m = text.trim().replace(/\s+/g, " ").match(/^\.model\s+([A-Za-z_][\w.\-]*)\s+([A-Za-z]+)\s*\(?([^)]*)\)?\s*$/i);
  if (!m) throw new Error("Expected: .model NAME TYPE(PARAM=value ...)");
  const type = m[2].toUpperCase();
  if (!["D", "NPN", "PNP", "NMOS", "PMOS"].includes(type)) throw new Error(`Model type ${type} is not supported yet (D, NPN, PNP, NMOS, PMOS).`);
  const params: Record<string, string> = {};
  for (const kv of m[3].split(/[\s,]+/).filter(Boolean)) {
    const [k, v] = kv.split("=");
    if (!k || v === undefined || !/^[+-]?[\d.]+(e[+-]?\d+)?[a-z]*$/i.test(v)) throw new Error(`Cannot read parameter ${kv}`);
    params[k.toUpperCase()] = v;
  }
  return { name: m[1], type, params, source: "User-entered", version: "1", license: "User supplied", description: "" };
}

export function Models({ design, library, update, selection, diagnostics }: Props) {
  const [q, setQ] = useState("");
  const [card, setCard] = useState(".model MYDIODE D(IS=2e-14 N=1.05 RS=0.5)");
  const [err, setErr] = useState("");
  const sel = selection?.type === "component" ? design.components.find((c) => c.id === selection.id) : null;
  const selSpec = sel ? library.kinds[sel.kind] : null;
  const all = [
    ...design.models.map((m) => ({ ...m, origin: "project" as const })),
    ...Object.values(library.models).map((m) => ({ ...m, origin: "built-in" as const })),
  ].filter((m) => `${m.name} ${m.type} ${m.description} ${m.source}`.toLowerCase().includes(q.toLowerCase()));
  const modelDiags = diagnostics.filter((d) => d.code === "missing_model" || d.code === "incompatible_model");
  const users = design.components.filter((c) => library.kinds[c.kind].model_type);

  return (
    <div className="screen models">
      <section className="card">
        <h2>Models and libraries</h2>
        <div className="row">
          <label>Search<input value={q} onChange={(e) => setQ(e.target.value)} placeholder="name, type, source" /></label>
          <span className="muted small">Library v{library.version}. Built-in models are generic educational parameter sets, not vendor models.</span>
        </div>
        <table className="table">
          <thead><tr><th>Name</th><th>Type</th><th>Origin</th><th>Source · version · license</th><th>Parameters</th><th /></tr></thead>
          <tbody>
            {all.map((m) => {
              const compatible = !!(selSpec?.model_type?.includes(m.type.toUpperCase()));
              return (
                <tr key={`${m.origin}-${m.name}`}>
                  <td><b>{m.name}</b><div className="muted small">{m.description}</div></td>
                  <td>{m.type}</td><td>{m.origin}</td>
                  <td className="small">{m.source} · v{m.version} · {m.license}</td>
                  <td className="small"><code>{Object.entries(m.params).map(([k, v]) => `${k}=${v}`).join(" ")}</code></td>
                  <td>
                    {sel && <button disabled={!compatible} title={compatible ? "" : `${sel.ref} needs ${selSpec?.model_type?.join("/") ?? "no model"}`}
                      onClick={() => update((d) => ({ ...d, components: d.components.map((c) => (c.id === sel.id ? { ...c, model: m.name } : c)) }))}>
                      Assign to {sel.ref}</button>}
                    {m.origin === "project" && <button onClick={() => update((d) => ({ ...d, models: d.models.filter((x) => x.name !== m.name) }))}>Remove</button>}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
        {!sel && <p className="muted small">Select a diode, BJT or MOSFET in the Design screen to assign models from here.</p>}
      </section>
      <section className="card">
        <h3>Add a SPICE model card</h3>
        <textarea rows={2} value={card} onChange={(e) => setCard(e.target.value)} aria-label="SPICE model card" />
        <button onClick={() => {
          try {
            const m = parseModelCard(card);
            if (library.models[m.name]) throw new Error(`${m.name} clashes with a built-in model name.`);
            update((d) => ({ ...d, models: [...d.models.filter((x) => x.name !== m.name), m] }));
            setErr("");
          } catch (e) { setErr((e as Error).message); }
        }}>Add to project</button>
        {err && <p className="error">{err}</p>}
        <p className="muted small">Respect the redistribution terms of vendor models: keep their license text in the description.</p>
      </section>
      <section className="card">
        <h3>Dependency check</h3>
        <table className="table">
          <thead><tr><th>Part</th><th>Model</th><th>Status</th></tr></thead>
          <tbody>
            {users.map((c) => {
              const d = modelDiags.find((x) => x.component === c.id);
              return <tr key={c.id}><td>{c.ref}</td><td>{c.model}</td><td className={d ? "error" : "ok"}>{d ? d.message : "OK"}</td></tr>;
            })}
            {users.length === 0 && <tr><td colSpan={3} className="muted">No parts in this design need a model (passive circuit).</td></tr>}
          </tbody>
        </table>
      </section>
    </div>
  );
}
