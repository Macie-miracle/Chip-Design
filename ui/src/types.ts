// Mirrors service/workbench/schema.py (schema_version 1.0.0).
export type Kind = "R" | "C" | "L" | "D" | "Q" | "M" | "V" | "I" | "GND" | "NET";

export interface Component {
  id: string;
  kind: Kind;
  ref: string;
  x: number;
  y: number;
  rotation: 0 | 90 | 180 | 270;
  params: Record<string, string>;
  ratings: Record<string, string>;
  model: string | null;
}
export interface PortRef { component: string; port: string }
export interface Wire { id: string; a: PortRef; b: PortRef }
export interface ModelDef {
  name: string; type: string; params: Record<string, string>;
  source: string; version: string; license: string; description: string;
}
export interface Expected { value: number; tolerance_pct: number; source: string }
export interface Measurement {
  id: string;
  kind: "f_3db" | "f_peak" | "t_fraction" | "value_at" | "max" | "min" | "final";
  signal: string;
  fraction?: number | null;
  t0?: number | null;
  at?: number | null;
  label: string;
  expected?: Expected | null;
}
export interface Analysis {
  id: string; name: string; kind: "op" | "dc" | "ac" | "tran";
  source?: string | null; start?: string | null; stop?: string | null; step?: string | null;
  sweep: "dec" | "oct" | "lin"; points?: number | null; fstart?: string | null; fstop?: string | null;
  tstep?: string | null; tstop?: string | null; tmax?: string | null;
  temperature: string; reltol?: number | null; timeout_s: number;
  measurements: Measurement[];
}
export interface Design {
  schema_version: string; coordinate_frame: string; name: string; workflow: "circuit";
  components: Component[]; wires: Wire[]; models: ModelDef[]; analyses: Analysis[]; notes: string;
}
export interface ProjectMeta {
  id: string; name: string; description: string; created_at: string; updated_at: string;
  revision: number; example?: string | null;
}
export interface Diagnostic { severity: "error" | "warning" | "info"; code: string; message: string; component?: string | null; hint?: string }
export interface PortSpec { name: string; x: number; y: number }
export interface ParamSpec { name: string; unit: string; default: string; label: string; required: boolean }
export interface KindSpec {
  label: string; prefix: string | null; ports: PortSpec[]; hotkey: string; params: ParamSpec[];
  ratings: ParamSpec[]; model_type?: string[]; default_model?: string; notes?: string;
}
export interface Library { version: string; kinds: Record<Kind, KindSpec>; models: Record<string, ModelDef> }
export interface MeasurementResult {
  id: string; label: string; kind: string; signal: string; value: number | null; unit: string; error: string | null;
  expected?: Expected; error_pct?: number; pass?: boolean;
}
export interface Manifest {
  run_id: string; project_id: string; design_revision: number; status: string; rerun_of: string | null;
  created_at: string; started_at: string | null; finished_at: string | null; duration_s: number | null;
  analysis: Analysis; analysis_kind: string; solver: { adapter: string; version: string; build: Record<string, string> };
  inputs: Record<string, string>; exit_code: number | null; diagnostics: Diagnostic[];
  measurements: MeasurementResult[]; cached?: boolean; display: string; points?: number;
  artifacts: { name: string; bytes: number; sha256: string }[];
}
export interface Results {
  plotname: string; x_name: string; x_unit: string; points: number; signals: string[];
  units: Record<string, string>; measurements: MeasurementResult[]; op_values: Record<string, number> | null;
}
export interface Series { name: string; unit: string; x: number[]; y: number[]; full_points: number }
export interface Adapter { id: string; name: string; domain: string; available: boolean; version: string; reason: string; analyses: string[]; build: Record<string, string> }
export interface Workspace { id: string; label: string; phase: number; available: boolean; reason: string }
export interface Capabilities { adapters: Adapter[]; workspaces: Workspace[] }
export interface CalcInput { name: string; label: string; unit: string; default: string }
export interface Calculator {
  id: string; name: string; category: string; formula: string; inputs: CalcInput[];
  outputs: Record<string, string>; assumptions: string; validity: string; solver_compare: string | null;
}
