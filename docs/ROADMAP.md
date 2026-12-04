# Release checklist and roadmap

## Release checklist (each release)

- [ ] `scripts/test.sh` green: pytest (real solvers), typecheck, build, browser e2e
- [ ] Every enabled analysis has a numerical benchmark in `tests/` and a row in VERIFICATION.md
- [ ] `python -m workbench doctor` output recorded in the verification report
- [ ] Capability matrix and adapter registry match `/api/capabilities`
- [ ] Schema version bumped with a migration if `Design` changed; old example files still load
- [ ] Dependency and license inventory updated; no vendor models or PDK files redistributed
- [ ] Quick start tutorial walked through by hand on a clean data directory

## Roadmap

| Phase | Deliverable | Exit criterion |
|---|---|---|
| **1 ✅** | Circuit MVP (this release) | RC assembled and modified in the UI, real ngspice runs |
| **L1 ✅** | Engineering Library: catalog, product tabs, Copy to Project, customization with impact flags, variants, approval and release ([LIBRARY.md](LIBRARY.md)) | All seven prompt acceptance workflows pass in `test_hw.py` and `library-ui.mjs` |
| L2 | STEP and native PDF export, verified specifications with source links, accelerator and rack templates, user roles for approval and flagship designation | STEP opens in FreeCAD; specs show Manufacturer-verified with a dated source |
| 1.x | Parameter/temperature sweeps, noise, subcircuits and op-amp macro-models, rating checks against the OP, waveform VCD export | Benchmarks for each analysis |
| 2 | DEVSIM PN-junction tutorial (Poisson + drift-diffusion), cross-section field plots, I–V; KiCad board import, stack-up inspector, 3D assembly view | Device bias run returns fields and I–V; board round-trip preserves outline, layers, placement |
| 3 | Verilator runner + VCD reader, RV32I demo vs Spike, Yosys/OpenROAD flow on an open PDK (e.g. SKY130 / GF180) | Register comparisons pass; timing and physical artifacts emitted |
| 4 | Verified SI/PI or thermal solve, gem5 cache experiments, analog IC and 3D-package extensions, Xyce adapter | Each analysis has a benchmark, backend and documented boundary conditions |

Shared interfaces stay small until Phase 2 introduces a second domain (meshes) that proves the need for
broader abstractions.
