# Architecture

## Overview

```mermaid
flowchart LR
  subgraph Browser["TypeScript UI (React + Vite)"]
    P[Projects] --- D[Design: schematic editor<br/>inspector, diagnostics, undo/redo, autosave]
    D --- M[Models & Libraries] --- S[Simulate] --- R[Results: plots, cursors, compare] --- Rep[Reports] --- Calc[Calculators]
  end
  subgraph Service["Python service (FastAPI, local)"]
    API[HTTP API /api/*] --> V[Netlister + validation]
    API --> Store[(Project store<br/>atomic writes, revisions)]
    API --> RM[Run manager<br/>thread pool, cancel, cache]
    RM --> Reg[Adapter registry]
    Reg --> NG[ngspice adapter]
    Reg -.planned.-> X[Xyce, DEVSIM, KiCad, Verilator, Yosys, OpenROAD, KLayout, Spike, gem5]
    RM --> Meas[Measurements, CSV, manifest, report]
  end
  NG -->|"subprocess: ngspice -b input.cir<br/>isolated run dir, rlimits, timeout"| Bin[(ngspice binary)]
  Browser <-->|JSON over HTTP| API
```

- **Numerical work never runs in the UI process.** Each run is an `ngspice -b` subprocess in its own
  directory (`projects/<id>/runs/<run_id>/`) with a scrubbed environment, its own process group,
  `RLIMIT_AS` 2 GB, `RLIMIT_FSIZE` 512 MB, `RLIMIT_CPU`, and a wall-clock timeout. Cancel sends SIGTERM
  then SIGKILL to the group.
- **Local first.** Single user, local store, service bound to 127.0.0.1. Packaging: `pip install` + a
  pre-built UI served by the same process (`python -m workbench serve`). A desktop wrapper (Tauri or
  Electron) can embed this later without changes to the API.
- **Framework choices.** FastAPI + Pydantic v2 (typed, versioned schema with JSON Schema export),
  React 19 + TypeScript 5 + Vite 7 (no UI framework; SVG editor and plots are hand-written to keep
  dependencies auditable). Python stdlib for raw-file parsing, CSV, hashing and archives.

## Code map

| Path | Role |
|---|---|
| `service/workbench/schema.py` | Versioned design schema (`schema_version` 1.0.0), migrations hook, JSON Schema |
| `service/workbench/units.py` | Typed quantities: parse `1k`, `100 nF`, `4.7µF`; unambiguous SPICE emission |
| `service/workbench/library.py` | Component kinds (ports, params, ratings, hotkeys) and built-in models with provenance |
| `service/workbench/netlist.py` | Connectivity (union-find over wires + coincident ports), diagnostics, netlist and ngspice deck |
| `service/workbench/adapters/` | Solver adapter contract, process runner, ngspice adapter, registry and capability matrix |
| `service/workbench/rawfile.py` | SPICE ASCII raw-file parser |
| `service/workbench/runs.py` | Run orchestration, manifest, cache, cancel, rerun-from-manifest, run comparison |
| `service/workbench/measure.py` | f₋₃dB, f_peak, step-fraction time, value-at, min/max decimation |
| `service/workbench/store.py` | Project store, atomic writes, revisions, diff, archive export/import with SHA-256 |
| `service/workbench/calculators.py` | 16 handbook calculators with assumptions and validity ranges |
| `service/workbench/report.py` | Self-contained HTML report with SVG plots |
| `ui/src/components/SchematicEditor.tsx` | Canvas: place, wire, move, rotate, pan/zoom, grid snap, keyboard |
| `ui/src/state.ts` | Undo/redo history, debounced autosave, conflict detection, local-draft recovery |
| `ui/src/screens/*` | Projects, Models, Simulate, Results, Reports, Calculators, Quick start |

## Design schema (circuit domain, v1.0.0)

Full JSON Schema: [`design.schema.json`](design.schema.json). Summary:

```
Design { schema_version, coordinate_frame="schematic-grid", name, workflow="circuit", notes,
         components[], wires[], models[], analyses[] }
Component { id (stable), kind R|C|L|D|Q|M|V|I|GND|NET, ref, x, y (int grid), rotation 0|90|180|270,
            params{name: text-with-units}, ratings{...}, model }
Wire { id, a: {component, port}, b: {component, port} }
ModelDef { name, type D|NPN|PNP|NMOS|PMOS, params, source, version, license, description }
Analysis { id, name, kind op|dc|ac|tran, kind-specific settings, temperature, reltol, timeout_s,
           measurements[] }
Measurement { id, kind f_3db|f_peak|t_fraction|value_at|max|min|final, signal, options,
              expected {value, tolerance_pct, source} }
```

- **Coordinate frame:** integer grid units (UI: 10 px), origin top-left, +y down, rotation clockwise.
  Port offsets are defined per kind in `library.py` and rotated `(x, y) → (−y, x)` per 90°.
- **Units:** values are stored as typed text so user intent survives; they are parsed for validation
  and emitted to SPICE in plain exponent form. Prefixes are engineering (`M` = mega, `m` = milli,
  `meg` also mega) — *not* SPICE's convention — which removes the classic `1M` = 1 mΩ trap.
- **Nets:** ground symbols → node `0`; net labels name nets and join same-named labels; other nets get
  deterministic names `n_<ref>_<port>` from the alphabetically first terminal.
- **Domains stay separate.** Meshes, PCB geometry and HDL will be linked artifacts with their own
  schemas when Phase 2/3 land, not fields on this graph.

## Solver adapter contract

`adapters/base.py`:

| Concern | Implementation |
|---|---|
| Backend version and analyses | `info() → AdapterInfo{available, version, build, analyses, reason, license}` |
| Validate inputs | `netlist.build_netlist` + `analysis_command` produce diagnostics with hints |
| Isolated workspace | one run dir per run; `input.cir`, `netlist.cir`, `design.json` snapshot |
| Run / cancel / limits | `run_process(argv, cwd, log, Limits, cancel_event)` |
| Stream logs | stdout+stderr pumped line by line to `solver.log`; UI polls `/log` |
| Declared artifacts | `results.raw`, `results.csv`, `results.json`, `solver.log` (hashed in manifest) |
| Parse results | `parse_results(raw, kind)` → columns + units |
| Exit status, diagnostics | manifest `exit_code`, `status` (succeeded, failed, cancelled, timeout, partial) and log-derived diagnostics |

The UI enables an action only when `/api/capabilities` reports the adapter available.

## Adapter registry

| Adapter | Domain | Phase | State in this build |
|---|---|---|---|
| ngspice | circuit | 1 | **Available** (op, dc, ac, tran) when on PATH |
| Xyce | circuit | 4 | Disabled: no adapter yet |
| DEVSIM | device | 2 | Disabled |
| KiCad interchange | PCB | 2 | Disabled |
| Verilator, Yosys, OpenROAD/OpenSTA, KLayout | digital | 3 | Disabled |
| Spike | processor | 3 | Disabled |
| gem5 | processor | 4 | Disabled |

## Run manifest

Every run writes `manifest.json` with: design revision; SHA-256 of the design snapshot, netlist and
deck; model cards with source, version, license and hash; solver adapter, version, build date,
compile options and argv; command, temperature, tolerances and resource limits; boundary statement;
random seed (null, since these analyses are deterministic); OS, Python and workbench versions;
timestamps, exit code, status, diagnostics, measurements and hashes of every artifact. **Rerun from
manifest** checks the stored hashes, re-executes the exact deck and compares measurements.

## Performance

- Results are cached by `sha256(deck + solver build + measurement definitions)`; an identical
  request returns the earlier run (`cached: true`), and **Run again** forces a new solve.
- The CSV keeps full resolution. The waveform endpoint returns min/max-bucket decimation (≤ 2000 points)
  so peaks survive in the display.
