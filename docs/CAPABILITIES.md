# Implemented-capability matrix

Status: ✅ implemented and tested end to end · ⚪ visible in the UI but unavailable, with reason

## Components and circuits (Phase 1)

| Capability | Status | Dependency | Notes |
|---|---|---|---|
| R, L, C, V (DC/AC/pulse/sine), I (DC/AC), ground, net labels | ✅ | — | |
| Diode, BJT (NPN/PNP), MOSFET (NMOS/PMOS, body tied to source) | ✅ | ngspice models | Built-in generic models; user `.model` cards |
| Ratings fields (power, voltage, current) | ✅ (stored) | — | Not yet checked against operating point |
| Reusable subcircuits, op-amp macro-models | ⚪ | — | Planned: needs hierarchy in the schema |
| DC operating point | ✅ | ngspice | |
| DC sweep | ✅ | ngspice | V or I source |
| AC (dec/oct/lin) | ✅ | ngspice | magnitude, dB, phase, re/im |
| Transient | ✅ | ngspice | step, max step |
| Parameter sweeps, temperature sweeps, noise | ⚪ | ngspice | Single temperature per run supported; sweeps planned |
| Measurements vs hand estimates (f₋₃dB, f_peak, step fraction, value-at, min/max/final) | ✅ | — | pass/fail against tolerance |
| Xyce adapter | ⚪ | Xyce | Phase 4 |

## Platform

| Capability | Status |
|---|---|
| Local project store, atomic writes, revisions, compare and restore revisions | ✅ |
| Duplicate, delete (to trash), export/import archive with SHA-256 checksums | ✅ |
| Autosave, undo/redo, local-draft recovery, conflict detection | ✅ |
| Schematic editor: place, wire, move, rotate, delete, pan, zoom, fit, grid, snap, keyboard | ✅ |
| Live diagnostics: no ground, unconnected terminal, floating island, no DC path, bad units, missing or incompatible model, duplicate refs | ✅ |
| Run, cancel, timeout, rerun, rerun from manifest, result cache | ✅ |
| Results: plots, log axis, cursors A/B with Δ, run overlay comparison, OP table, warnings | ✅ |
| Reports: HTML with plots, assumptions, provenance, manifest; CSV, netlist, deck, raw, log | ✅ |
| Calculator panel (16 calculators) with assumptions, validity, solver comparison | ✅ |
| In-app quick start | ✅ |

## Other workspaces

| Workspace | Status | Needs |
|---|---|---|
| Semiconductor devices | ⚪ Phase 2 | DEVSIM |
| PCB and motherboard | ⚪ Phase 2 | KiCad 8+ interchange |
| Digital chip and SoC | ⚪ Phase 3 | Verilator, Yosys, OpenROAD/OpenSTA, KLayout, open PDK |
| Microprocessor (RV32I) | ⚪ Phase 3 | Verilator, Spike; gem5 for Phase 4 |
| Analog / mixed-signal IC | ⚪ Phase 4 | KLayout, PDK models |
| Chiplets and advanced packages | ⚪ Phase 4 | Thermal / EM solvers |

## Interop

| Format | Direction | Losses |
|---|---|---|
| SPICE netlist (`netlist.cir`) | Export | Schematic geometry is not represented in SPICE |
| ngspice deck (`input.cir`) | Export | — |
| SPICE ASCII raw | Export (as produced) | — |
| CSV results | Export | Full resolution; one column per vector, AC as mag/dB/phase/re/im |
| `.model` cards | Import (paste) | D, NPN, PNP, NMOS, PMOS types only |
| Project archive `.mwb.zip` | Export + import | Lossless; verified by SHA-256 and a round-trip test |
| Library drawing sheet (SVG, DXF R12) | Export | Box-level Reference Concept geometry |
| Library assembly (glTF 2.0) | Export | Boxes per part, no materials beyond colour |
| Library BOM (CSV), release package (ZIP) | Export | — |
| Library catalog (CSV, JSON) | Import | New records start without engineering assets |
| KiCad, Verilog, VCD, GDSII, LEF/DEF, SDC, STEP | — | Scheduled with their phases |
