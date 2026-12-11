// Mirrors service/workbench/schema.py (schema_version 1.1.0).
export type Kind = "R" | "C" | "L" | "D" | "Q" | "M" | "V" | "I" | "GND" | "NET" | "U";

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
  part?: string | null;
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
export type Workflow = "circuit" | "arduino_module" | "arduino_pcb";
export interface PcbFootprint { component: string; footprint: string; x: number; y: number; rotation: 0 | 90 | 180 | 270; side: "top" | "bottom"; locked: boolean }
export interface PcbTrack { id: string; net: string; layer: "F.Cu" | "B.Cu"; width: number; points: number[][] }
export interface PcbRules { clearance: number; track_width: number; edge_clearance: number; min_drill: number; min_annular: number; mask_expansion: number }
export interface PcbHole { x: number; y: number; drill: number; label: string }
export interface PcbLayout { units: "mm"; outline: number[][]; holes: PcbHole[]; footprints: PcbFootprint[]; tracks: PcbTrack[]; rules: PcbRules; thickness_mm: number }
export interface Design {
  schema_version: string; coordinate_frame: string; name: string; workflow: Workflow;
  board?: { board: "leonardo"; mode: "module" | "pcb" } | null;
  pcb?: PcbLayout | null;
  sketch?: { example: "auto" | "blink" | "analog" | "i2c" | "hid"; text: string | null } | null;
  components: Component[]; wires: Wire[]; models: ModelDef[]; analyses: Analysis[]; notes: string;
}
export interface ProjectMeta {
  id: string; name: string; description: string; created_at: string; updated_at: string;
  revision: number; example?: string | null;
}
export interface Diagnostic { severity: "error" | "warning" | "info"; code: string; message: string; component?: string | null; hint?: string; net?: string | null; pin?: string | null }
export interface PortSpec { name: string; x: number; y: number; side?: string; type?: string; label?: string; requires?: string[]; signal?: string | null }
export interface ParamSpec { name: string; unit: string; default: string; label: string; required: boolean }
export interface KindSpec {
  label: string; prefix: string | null; ports: PortSpec[]; hotkey: string; params: ParamSpec[];
  ratings: ParamSpec[]; model_type?: string[]; default_model?: string; notes?: string;
}
export interface PartSpec {
  id: string; label: string; prefix: string; category: "board" | "peripheral" | "ic" | "connector" | "passive";
  ports: PortSpec[]; footprint: string; pad_map: Record<string, string[]>; width: number; value: string; description: string;
  ratings: Record<string, number>; role: string; groups: string[][]; mpn: string; source: string; body: string; board?: string;
}
export interface Library { version: string; kinds: Record<Kind, KindSpec>; models: Record<string, ModelDef>; parts: Record<string, PartSpec> }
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

// ---- board-level (Arduino Leonardo)
export interface BoardSignal {
  id: string; mcu_port: string; mcu_pin: number | null; arduino: number | null; labels: Record<string, string[]>;
  categories: string[]; notes: string; adc_channel: string; timer: string; kind: "io" | "power" | "ground" | "control"; voltage?: number | null;
}
export interface BoardPad { label: string | null; x: number; y: number; pin: number; pad: string; header: string; signal: string | null }
export interface BoardDef {
  id: string; name: string; sku: string; specs: Record<string, string | number>; functions: Record<string, string>;
  categories: string[]; signals: BoardSignal[]; label_to_signal: Record<string, string>; pwm_pins: number[];
  headers: { id: string; name: string; pins: BoardPad[] }[]; pads: BoardPad[]; outline_mil: number[][];
  mounting_holes_mil: number[][]; features: { id: string; kind: string; label: string; x: number; y: number; w: number; h: number; signal?: string }[];
  keepouts_mil: { label: string; x: number; y: number; w: number; h: number }[];
  status: Record<string, [string, string]>; sources: { title: string; url: string }[]; license: string; serial: Record<string, string>;
}
export interface PinUse { signal: string; label: string; function: string; component: string; pin: string; role: string; net: string; explicit: boolean }
export interface PlacedPad { component: string; ref: string; pad: string; port: string | null; net: string | null; x: number; y: number; w: number; h: number; shape: string; drill: number | null; layers: string[] }
export interface PlacedFootprint { component: string; ref: string; footprint: string; side: string; x: number; y: number; rotation: number; board_interface: boolean; courtyard: number[]; silk: number[][]; height_mm: number }
export interface PcbView { pads: PlacedPad[]; footprints: PlacedFootprint[]; holes: { x: number; y: number; drill: number; label: string }[]; keepouts: { label: string; rect: number[]; owner: string }[]; outline: number[][]; tracks: PcbTrack[]; rules: PcbRules }
export interface BoardBundle {
  report: { diagnostics: Diagnostic[]; uses: PinUse[]; module: string | null; signal_nets: Record<string, string>; label_ports: Record<string, string> };
  port_net: Record<string, string>;
  pcb?: { diagnostics: Diagnostic[]; view: PcbView; ratsnest: { net: string; a: number[]; b: number[]; from: string; to: string }[]; summary: Record<string, number> };
  sketch?: { example: string; examples: Record<string, string>; generated: string; text: string; edited: boolean; filename: string; pins: { label: string; expr: string; function: string; component: string; signal: string }[] };
}
export interface Highlight { signal?: string | null; net?: string | null; source?: string }
