import type { BoardBundle, BoardDef, Capabilities, Calculator, Design, Diagnostic, Library, Manifest, ProjectMeta, Results, Series } from "./types";

export class ApiError extends Error {
  constructor(message: string, public status: number, public diagnostics: Diagnostic[] = []) {
    super(message);
  }
}

async function req<T>(method: string, url: string, body?: unknown): Promise<T> {
  const res = await fetch(url, {
    method,
    headers: body !== undefined ? { "Content-Type": "application/json" } : undefined,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  const ct = res.headers.get("content-type") || "";
  const data = ct.includes("json") ? await res.json() : await res.text();
  if (!res.ok) {
    const detail = typeof data === "object" && data ? (data as { detail?: unknown }).detail : data;
    const msg = typeof detail === "string" ? detail : JSON.stringify(detail);
    throw new ApiError(msg || res.statusText, res.status, (data as { diagnostics?: Diagnostic[] })?.diagnostics || []);
  }
  return data as T;
}

export const api = {
  capabilities: () => req<Capabilities>("GET", "/api/capabilities"),
  library: () => req<Library>("GET", "/api/library"),
  examples: () => req<{ id: string; description: string }[]>("GET", "/api/examples"),
  projects: () => req<ProjectMeta[]>("GET", "/api/projects"),
  createProject: (name: string, example?: string, template?: string) => req<ProjectMeta>("POST", "/api/projects", { name, example, template }),
  boards: () => req<{ id: string; name: string; sku: string; templates: { id: string; description: string }[] }[]>("GET", "/api/boards"),
  board: (id: string) => req<BoardDef>("GET", `/api/boards/${id}`),
  analyzeBoard: (design: Design) => req<BoardBundle>("POST", "/api/board/analyze", { design }),
  placeUnplaced: (design: Design) => req<{ placed: number; design: Design }>("POST", "/api/board/place-unplaced", { design }),
  verifyPcb: (pid: string) => req<{ ok: boolean; board: Record<string, number>; files: string[]; layers: { file: string; expected: number; found: number; mismatches: number; detail: string[] }[] }>("GET", `/api/projects/${pid}/pcb/verify`),
  schematicPdfUrl: (pid: string) => `/api/projects/${pid}/schematic.pdf`,
  bomUrl: (pid: string) => `/api/projects/${pid}/bom.csv`,
  sketchUrl: (pid: string) => `/api/projects/${pid}/sketch.ino`,
  gerberUrl: (pid: string) => `/api/projects/${pid}/pcb/manufacturing.zip`,
  project: (pid: string) => req<{ project: ProjectMeta; design: Design }>("GET", `/api/projects/${pid}`),
  save: (pid: string, design: Design, base_revision: number, message = "Saved") =>
    req<{ project: ProjectMeta; design: Design }>("PUT", `/api/projects/${pid}/design`, { design, base_revision, message }),
  duplicate: (pid: string) => req<ProjectMeta>("POST", `/api/projects/${pid}/duplicate`),
  remove: (pid: string) => req<{ ok: boolean }>("DELETE", `/api/projects/${pid}`),
  revisions: (pid: string) => req<{ revision: number; saved_at: string; message: string }[]>("GET", `/api/projects/${pid}/revisions`),
  diff: (pid: string, a: number, b: number) => req<Record<string, unknown>>("GET", `/api/projects/${pid}/revisions/diff?a=${a}&b=${b}`),
  restore: (pid: string, rev: number) => req<{ project: ProjectMeta; design: Design }>("POST", `/api/projects/${pid}/restore/${rev}`),
  validate: (design: Design, analysis_id?: string) =>
    req<{ ok: boolean; diagnostics: Diagnostic[]; netlist: string; nodes: string[]; vectors: string[]; command: string | null; port_net: Record<string, string> }>(
      "POST", "/api/validate", { design, analysis_id }),
  runs: (pid: string) => req<Manifest[]>("GET", `/api/projects/${pid}/runs`),
  startRun: (pid: string, analysis_id: string, force = false) => req<Manifest>("POST", `/api/projects/${pid}/runs`, { analysis_id, force }),
  run: (pid: string, rid: string) => req<{ manifest: Manifest; results: Results | null }>("GET", `/api/projects/${pid}/runs/${rid}`),
  cancel: (pid: string, rid: string) => req<Manifest>("POST", `/api/projects/${pid}/runs/${rid}/cancel`),
  rerun: (pid: string, rid: string) => req<Manifest>("POST", `/api/projects/${pid}/runs/${rid}/rerun`),
  compare: (pid: string, a: string, b: string) => req<{ rows: { label: string; a: number; b: number; rel_diff: number }[]; max_rel_diff: number; reproduced: boolean; same_inputs: boolean }>("GET", `/api/projects/${pid}/runs/${a}/compare/${b}`),
  log: (pid: string, rid: string) => req<string>("GET", `/api/projects/${pid}/runs/${rid}/log`),
  waveform: (pid: string, rid: string, signals: string[], max_points = 2000) =>
    req<{ x_name: string; x_unit: string; series: Series[] }>("GET",
      `/api/projects/${pid}/runs/${rid}/waveform?signals=${encodeURIComponent(signals.join(","))}&max_points=${max_points}`),
  artifactUrl: (pid: string, rid: string, name: string) => `/api/projects/${pid}/runs/${rid}/artifact/${name}`,
  reportUrl: (pid: string, rid: string) => `/api/projects/${pid}/runs/${rid}/report`,
  exportUrl: (pid: string) => `/api/projects/${pid}/export`,
  importArchive: async (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    const res = await fetch("/api/projects/import", { method: "POST", body: fd });
    const data = await res.json();
    if (!res.ok) throw new ApiError(data.detail || res.statusText, res.status);
    return data as ProjectMeta;
  },
  calculators: () => req<Calculator[]>("GET", "/api/calculators"),
  compute: (id: string, values: Record<string, string>) =>
    req<{ ok: boolean; errors?: string[]; results?: Record<string, number>; units?: Record<string, string>; assumptions?: string; validity?: string }>(
      "POST", `/api/calculators/${id}`, values),
};
