import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError } from "./api";
import type { Design, ProjectMeta } from "./types";

export type SaveState = { kind: "idle" | "saving" | "saved" | "error" | "conflict"; message: string };

const draftKey = (pid: string) => `mwb-draft-${pid}`;

/** Current design with undo/redo, debounced autosave and crash recovery. */
export function useProjectDesign(pid: string | null) {
  const [design, setDesign] = useState<Design | null>(null);
  const [meta, setMeta] = useState<ProjectMeta | null>(null);
  const [save, setSave] = useState<SaveState>({ kind: "idle", message: "" });
  const [recovery, setRecovery] = useState<Design | null>(null);
  const past = useRef<Design[]>([]);
  const future = useRef<Design[]>([]);
  const revision = useRef(0);
  const dirty = useRef(false);
  const [, force] = useState(0);

  const load = useCallback(async (id: string) => {
    const r = await api.project(id);
    setDesign(r.design);
    setMeta(r.project);
    revision.current = r.project.revision;
    past.current = [];
    future.current = [];
    dirty.current = false;
    setSave({ kind: "saved", message: `Revision ${r.project.revision}` });
    try {
      const raw = localStorage.getItem(draftKey(id));
      if (raw) {
        const d = JSON.parse(raw) as { base: number; design: Design };
        if (JSON.stringify(d.design) !== JSON.stringify(r.design)) setRecovery(d.design);
        else localStorage.removeItem(draftKey(id));
      } else setRecovery(null);
    } catch {
      setRecovery(null);
    }
  }, []);

  useEffect(() => {
    if (pid) load(pid).catch((e) => setSave({ kind: "error", message: String(e.message || e) }));
    else { setDesign(null); setMeta(null); }
  }, [pid, load]);

  const update = useCallback((fn: (d: Design) => Design) => {
    setDesign((d) => {
      if (!d) return d;
      const next = fn(d);
      if (next === d) return d;
      past.current.push(d);
      if (past.current.length > 200) past.current.shift();
      future.current = [];
      dirty.current = true;
      return next;
    });
  }, []);

  const undo = useCallback(() => {
    setDesign((d) => {
      const prev = past.current.pop();
      if (!d || !prev) return d;
      future.current.push(d);
      dirty.current = true;
      return prev;
    });
    force((n) => n + 1);
  }, []);

  const redo = useCallback(() => {
    setDesign((d) => {
      const next = future.current.pop();
      if (!d || !next) return d;
      past.current.push(d);
      dirty.current = true;
      return next;
    });
    force((n) => n + 1);
  }, []);

  const saveNow = useCallback(async (d: Design, message = "Autosave") => {
    if (!pid) return;
    setSave({ kind: "saving", message: "Saving…" });
    try {
      localStorage.setItem(draftKey(pid), JSON.stringify({ base: revision.current, design: d }));
    } catch { /* storage may be unavailable */ }
    try {
      const r = await api.save(pid, d, revision.current, message);
      revision.current = r.project.revision;
      setMeta(r.project);
      dirty.current = false;
      setSave({ kind: "saved", message: `Saved · revision ${r.project.revision}` });
      try { localStorage.removeItem(draftKey(pid)); } catch { /* ignore */ }
    } catch (e) {
      const err = e as ApiError;
      if (err.status === 409) setSave({ kind: "conflict", message: err.message });
      else setSave({ kind: "error", message: `Not saved: ${err.message}. A local draft is kept for recovery.` });
    }
  }, [pid]);

  // debounced autosave
  useEffect(() => {
    if (!design || !dirty.current) return;
    const t = setTimeout(() => saveNow(design), 600);
    return () => clearTimeout(t);
  }, [design, saveNow]);

  const flush = useCallback(async () => {
    if (design && dirty.current) await saveNow(design, "Saved before run");
  }, [design, saveNow]);

  const acceptRecovery = useCallback(() => {
    if (recovery) update(() => recovery);
    setRecovery(null);
  }, [recovery, update]);

  const discardRecovery = useCallback(() => {
    if (pid) try { localStorage.removeItem(draftKey(pid)); } catch { /* ignore */ }
    setRecovery(null);
  }, [pid]);

  return {
    design, meta, save, update, undo, redo, flush, reload: () => pid && load(pid),
    canUndo: past.current.length > 0, canRedo: future.current.length > 0,
    revision: revision.current, recovery, acceptRecovery, discardRecovery,
  };
}

export type DesignApi = ReturnType<typeof useProjectDesign>;
