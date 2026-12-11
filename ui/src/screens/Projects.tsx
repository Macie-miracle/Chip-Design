import { useEffect, useState } from "react";
import { api } from "../api";
import type { Capabilities, ProjectMeta } from "../types";
import { fmtTime } from "../util";

interface Props {
  caps: Capabilities | null;
  currentPid: string | null;
  open: (pid: string) => void;
  revision: number;
  onRestored: () => void;
}

export function Projects({ caps, currentPid, open, revision, onRestored }: Props) {
  const [list, setList] = useState<ProjectMeta[]>([]);
  const [examples, setExamples] = useState<{ id: string; description: string }[]>([]);
  const [name, setName] = useState("My circuit");
  const [workflow, setWorkflow] = useState("circuit");
  const [error, setError] = useState("");
  const [revs, setRevs] = useState<{ revision: number; saved_at: string; message: string }[]>([]);
  const [cmp, setCmp] = useState<{ a: number; b: number; diff: Record<string, unknown> | null }>({ a: 1, b: 1, diff: null });

  const refresh = () => api.projects().then(setList).catch((e) => setError(e.message));
  useEffect(() => { refresh(); api.examples().then(setExamples); }, []);
  useEffect(() => {
    if (currentPid) api.revisions(currentPid).then((r) => { setRevs(r); if (r.length) setCmp({ a: Math.max(1, r.length - 1), b: r.length, diff: null }); });
  }, [currentPid, revision]);

  const [boards, setBoards] = useState<{ id: string; name: string; sku: string; templates: { id: string; description: string }[] }[]>([]);
  const [boardId, setBoardId] = useState("leonardo");
  const [boardName, setBoardName] = useState("");
  useEffect(() => { api.boards().then(setBoards).catch(() => setBoards([])); }, []);
  const createFromTemplate = async (template: string) => {
    setError("");
    try {
      const p = await api.createProject(boardName, undefined, template);
      await refresh();
      open(p.id);
    } catch (e) { setError((e as Error).message); }
  };

  const create = async (example?: string) => {
    setError("");
    try {
      const p = await api.createProject(example ? "" : name, example);
      await refresh();
      open(p.id);
    } catch (e) { setError((e as Error).message); }
  };

  const ws = caps?.workspaces ?? [];
  return (
    <div className="screen projects">
      <section className="card">
        <h2>New project</h2>
        <div className="row">
          <label>Name<input data-testid="new-name" value={name} onChange={(e) => setName(e.target.value)} /></label>
          <label>Workflow
            <select value={workflow} onChange={(e) => setWorkflow(e.target.value)} data-testid="new-workflow">
              {ws.map((w) => <option key={w.id} value={w.id} disabled={!w.available}>{w.label}{w.available ? "" : ` — Phase ${w.phase}, unavailable`}</option>)}
            </select>
          </label>
          <button className="primary" data-testid="new-project" onClick={() => create()} disabled={!ws.find((w) => w.id === workflow)?.available}>Create</button>
        </div>
        <ul className="ws-list">
          {ws.filter((w) => !w.available).map((w) => <li key={w.id} className="muted small"><b>{w.label}</b>: {w.reason}</li>)}
        </ul>
        <h3>New board project</h3>
        <div className="row">
          <label>Board
            <select value={boardId} onChange={(e) => setBoardId(e.target.value)} data-testid="board-picker">
              {boards.map((b) => <option key={b.id} value={b.id}>{b.name} ({b.sku})</option>)}
            </select>
          </label>
          <label>Project name (optional)<input value={boardName} placeholder="Leonardo project" onChange={(e) => setBoardName(e.target.value)} data-testid="board-name" /></label>
        </div>
        <div className="board-new">
          {(boards.find((b) => b.id === boardId)?.templates ?? []).map((t) => (
            <div key={t.id} className="opt">
              <h4>{t.id === "leonardo_module" ? "Arduino Leonardo module" : "Leonardo-compatible PCB"}</h4>
              <p className="small muted">{t.description}</p>
              <button className="primary" data-testid={`template-${t.id}`} onClick={() => createFromTemplate(t.id)}>Create</button>
            </div>
          ))}
        </div>
        <h3>Open an example</h3>
        <ul className="examples">
          {examples.map((x) => (
            <li key={x.id}><button data-testid={`example-${x.id}`} onClick={() => create(x.id)}>Open</button> {x.description}</li>
          ))}
        </ul>
        <h3>Import project archive</h3>
        <input type="file" accept=".zip" aria-label="Import project archive" onChange={async (e) => {
          const f = e.target.files?.[0];
          if (!f) return;
          try { const p = await api.importArchive(f); await refresh(); open(p.id); } catch (err) { setError((err as Error).message); }
        }} />
        {error && <p className="error">{error}</p>}
      </section>
      <section className="card">
        <h2>Projects</h2>
        <table className="table">
          <thead><tr><th>Name</th><th>Revision</th><th>Updated</th><th /></tr></thead>
          <tbody>
            {list.map((p) => (
              <tr key={p.id} className={p.id === currentPid ? "current" : ""}>
                <td><button className="link" onClick={() => open(p.id)}>{p.name}</button></td>
                <td>{p.revision}</td>
                <td>{fmtTime(p.updated_at)}</td>
                <td className="actions">
                  <button onClick={() => open(p.id)}>Open</button>
                  <button onClick={async () => { await api.duplicate(p.id); refresh(); }}>Duplicate</button>
                  <a className="button" href={api.exportUrl(p.id)}>Export archive</a>
                  <button onClick={async () => { await api.remove(p.id); refresh(); }} title="Moves the project to the store's trash folder">Delete</button>
                </td>
              </tr>
            ))}
            {list.length === 0 && <tr><td colSpan={4} className="muted">No projects yet. Create one or open an example.</td></tr>}
          </tbody>
        </table>
      </section>
      {currentPid && (
        <section className="card">
          <h2>Revisions of the open project</h2>
          <div className="row">
            <label>Compare<select value={cmp.a} onChange={(e) => setCmp({ ...cmp, a: +e.target.value, diff: null })}>{revs.map((r) => <option key={r.revision}>{r.revision}</option>)}</select></label>
            <label>with<select value={cmp.b} onChange={(e) => setCmp({ ...cmp, b: +e.target.value, diff: null })}>{revs.map((r) => <option key={r.revision}>{r.revision}</option>)}</select></label>
            <button onClick={async () => setCmp({ ...cmp, diff: await api.diff(currentPid, cmp.a, cmp.b) })}>Compare revisions</button>
          </div>
          {cmp.diff && <pre className="diff">{JSON.stringify(cmp.diff, null, 2)}</pre>}
          <table className="table">
            <thead><tr><th>Rev</th><th>Saved</th><th>Message</th><th /></tr></thead>
            <tbody>{[...revs].reverse().slice(0, 30).map((r) => (
              <tr key={r.revision}><td>{r.revision}</td><td>{fmtTime(r.saved_at)}</td><td>{r.message}</td>
                <td><button onClick={async () => { await api.restore(currentPid, r.revision); onRestored(); }}>Restore</button></td></tr>
            ))}</tbody>
          </table>
        </section>
      )}
    </div>
  );
}
