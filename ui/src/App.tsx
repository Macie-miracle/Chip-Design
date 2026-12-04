import { useCallback, useEffect, useState } from "react";
import { api } from "./api";
import { Inspector, DiagnosticsPanel } from "./components/Inspector";
import { SchematicEditor, type Selection } from "./components/SchematicEditor";
import { Calculators } from "./screens/Calculators";
import { Guide } from "./screens/Guide";
import { Library as HwLibrary } from "./hw/Library";
import { Models } from "./screens/Models";
import { Projects } from "./screens/Projects";
import { Reports } from "./screens/Reports";
import { Results } from "./screens/Results";
import { Simulate } from "./screens/Simulate";
import { useProjectDesign } from "./state";
import type { Capabilities, Diagnostic, Library, Manifest } from "./types";

const SCREENS = ["projects", "design", "models", "simulate", "results", "reports", "calculators", "library", "guide"] as const;
type Screen = (typeof SCREENS)[number];
const LABELS: Record<Screen, string> = {
  projects: "Projects", design: "Design", models: "Models and Libraries", simulate: "Simulate",
  results: "Results", reports: "Reports", calculators: "Calculators", library: "Library", guide: "Quick start",
};

function readHash(): { pid: string | null; screen: Screen } {
  const m = location.hash.match(/^#\/(?:p\/([a-z]+_[0-9a-f]{10})\/)?([a-z]+)?/);
  const screen = (m?.[2] && (SCREENS as readonly string[]).includes(m[2]) ? m[2] : "projects") as Screen;
  return { pid: m?.[1] ?? null, screen };
}

export default function App() {
  const init = readHash();
  const [pid, setPid] = useState<string | null>(init.pid);
  const [screen, setScreen] = useState<Screen>(init.screen);
  const [library, setLibrary] = useState<Library | null>(null);
  const [caps, setCaps] = useState<Capabilities | null>(null);
  const [selection, setSelection] = useState<Selection>(null);
  const [diags, setDiags] = useState<Diagnostic[]>([]);
  const [portNet, setPortNet] = useState<Record<string, string>>({});
  const [vectors, setVectors] = useState<string[]>([]);
  const [netlist, setNetlist] = useState("");
  const [runs, setRuns] = useState<Manifest[]>([]);
  const [selRun, setSelRun] = useState<string | null>(null);
  const [fatal, setFatal] = useState("");
  const d = useProjectDesign(pid);

  useEffect(() => {
    Promise.all([api.library(), api.capabilities()]).then(([l, c]) => { setLibrary(l); setCaps(c); })
      .catch((e) => setFatal(`Cannot reach the solver service: ${e.message}. Start it with "python -m workbench serve".`));
  }, []);

  useEffect(() => {
    // The Library manages its own sub-paths (#/library/...), so leave them alone.
    if (screen === "library") { if (!location.hash.startsWith("#/library")) location.hash = "#/library"; return; }
    location.hash = pid ? `#/p/${pid}/${screen}` : `#/${screen}`;
  }, [pid, screen]);

  const refreshRuns = useCallback(() => { if (pid) api.runs(pid).then(setRuns).catch(() => setRuns([])); }, [pid]);
  useEffect(() => { setRuns([]); setSelRun(null); setSelection(null); refreshRuns(); }, [pid, refreshRuns]);

  // live validation
  useEffect(() => {
    if (!d.design) return;
    const t = setTimeout(() => {
      api.validate(d.design!).then((v) => { setDiags(v.diagnostics); setPortNet(v.port_net); setVectors(v.vectors); setNetlist(v.netlist); })
        .catch((e) => setDiags(e.diagnostics?.length ? e.diagnostics : [{ severity: "error", code: "schema", message: e.message }]));
    }, 250);
    return () => clearTimeout(t);
  }, [d.design]);

  const open = (id: string) => { setPid(id); setScreen("design"); };
  const needsProject = screen !== "projects" && screen !== "calculators" && screen !== "guide" && screen !== "library";

  if (fatal) return <div className="fatal"><h1>Microelectronics Workbench</h1><p className="error">{fatal}</p></div>;
  if (!library) return <div className="fatal">Loading…</div>;

  return (
    <div className="app">
      <header>
        <strong className="brand">Microelectronics Workbench</strong>
        {d.meta && <span className="proj" data-testid="project-name">{d.design?.name ?? d.meta.name}</span>}
        {d.meta && <span className={`save ${d.save.kind}`} data-testid="save-state">{d.save.message}</span>}
        {d.save.kind === "conflict" && <button onClick={() => d.reload()}>Reload</button>}
        <nav role="tablist" aria-label="Screens">
          {SCREENS.map((s) => (
            <button key={s} role="tab" aria-selected={screen === s} className={screen === s ? "on" : ""} data-testid={`tab-${s}`}
              onClick={() => setScreen(s)}>{LABELS[s]}</button>
          ))}
        </nav>
      </header>
      {d.recovery && (
        <div className="banner" role="alert">Unsaved changes from a previous session were found for this project.
          <button onClick={d.acceptRecovery}>Recover them</button><button onClick={d.discardRecovery}>Discard</button></div>
      )}
      <div className="body">
        {pid && d.design && screen !== "library" && (
          <aside className="tree" aria-label="Project tree">
            <h4>{d.design.name}</h4>
            <div className="muted small">Revision {d.revision}</div>
            <h5>Components ({d.design.components.filter((c) => c.kind !== "GND" && c.kind !== "NET").length})</h5>
            <ul>
              {d.design.components.filter((c) => c.kind !== "GND").map((c) => (
                <li key={c.id}><button className={selection?.id === c.id ? "on" : ""} onClick={() => { setSelection({ type: "component", id: c.id }); setScreen("design"); }}>
                  {c.kind === "NET" ? `label ${c.params.name}` : c.ref} <span className="muted">{c.kind !== "NET" ? library.kinds[c.kind].label : ""}</span></button></li>
              ))}
            </ul>
            <h5>Nets</h5>
            <ul>{Array.from(new Set(Object.values(portNet))).sort().map((n) => <li key={n} className="small"><code>{n}</code></li>)}</ul>
            <h5>Analyses</h5>
            <ul>{d.design.analyses.map((a) => <li key={a.id}><button onClick={() => setScreen("simulate")}>{a.name || a.kind}</button></li>)}</ul>
            <h5>Runs ({runs.length})</h5>
            <ul>{runs.slice(0, 8).map((r) => <li key={r.run_id}><button onClick={() => { setSelRun(r.run_id); setScreen("results"); }}><span className={`status ${r.status}`}>●</span> {r.analysis.name || r.analysis_kind}</button></li>)}</ul>
          </aside>
        )}
        <main>
          {needsProject && (!pid || !d.design) ? (
            <div className="screen"><p className="card muted">Open or create a project in <button className="link" onClick={() => setScreen("projects")}>Projects</button> first.</p></div>
          ) : screen === "projects" ? (
            <Projects caps={caps} currentPid={pid} open={open} revision={d.revision} onRestored={() => d.reload()} />
          ) : screen === "design" && d.design ? (
            <div className="design-layout">
              <div className="center">
                <SchematicEditor design={d.design} library={library} update={d.update} undo={d.undo} redo={d.redo}
                  selection={selection} setSelection={setSelection} diagnostics={diags} portNet={portNet} />
                <DiagnosticsPanel diagnostics={diags} onSelect={(id) => setSelection({ type: "component", id })} />
              </div>
              <div className="side">
                <Inspector design={d.design} library={library} selection={selection} update={d.update} portNet={portNet} diagnostics={diags} />
                <details className="netlist-preview"><summary>SPICE netlist preview</summary><pre data-testid="netlist">{netlist}</pre></details>
              </div>
            </div>
          ) : screen === "models" && d.design ? (
            <Models design={d.design} library={library} update={d.update} selection={selection} diagnostics={diags} />
          ) : screen === "simulate" && d.design && pid ? (
            <Simulate pid={pid} design={d.design} update={d.update} flush={d.flush} caps={caps} vectors={vectors}
              onRunFinished={(rid) => { refreshRuns(); setSelRun(rid); }} showResults={(rid) => { setSelRun(rid); setScreen("results"); }} />
          ) : screen === "results" && pid ? (
            <Results pid={pid} runs={runs} selected={selRun} setSelected={setSelRun} />
          ) : screen === "reports" && pid ? (
            <Reports pid={pid} runs={runs} />
          ) : screen === "library" ? (
            <HwLibrary />
          ) : screen === "calculators" ? (
            <Calculators runs={runs} />
          ) : (
            <Guide caps={caps} />
          )}
        </main>
      </div>
    </div>
  );
}
