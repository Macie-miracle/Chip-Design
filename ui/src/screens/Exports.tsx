import { useState } from "react";
import { api } from "../api";
import type { Design } from "../types";

/** Downloads use the saved project, so pending edits are saved first. */
export function ExportBar({ pid, design, flush, gerbers = false }: { pid: string; design: Design; flush: () => Promise<void>; gerbers?: boolean }) {
  const [err, setErr] = useState("");
  const go = async (url: string) => {
    setErr("");
    await flush();
    const res = await fetch(url);
    if (!res.ok) {
      const t = await res.text();
      try { setErr(JSON.parse(t).detail); } catch { setErr(t || res.statusText); }
      return;
    }
    const blob = await res.blob();
    const name = /filename="([^"]+)"/.exec(res.headers.get("content-disposition") || "")?.[1] ?? "download";
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = name;
    document.body.appendChild(a);
    a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
  };
  return (
    <span className="exports">
      <button data-testid="export-pdf" onClick={() => go(api.schematicPdfUrl(pid))}>Schematic PDF</button>
      <button data-testid="export-bom" onClick={() => go(api.bomUrl(pid))}>BOM CSV</button>
      {design.board && <button data-testid="export-ino" onClick={() => go(api.sketchUrl(pid))}>Sketch .ino</button>}
      {gerbers && design.pcb && <button data-testid="export-gerbers" onClick={() => go(api.gerberUrl(pid))}>Gerber + drill</button>}
      <a className="button" href={api.exportUrl(pid)} title="Whole project, for backup or sharing">Project archive</a>
      {err && <span className="error small" role="alert">{err}</span>}
    </span>
  );
}
