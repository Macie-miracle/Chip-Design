# Microelectronics Design and Simulation Workbench

One engineering workbench for circuits, semiconductor devices, PCBs, ICs, chiplets and processors.
This release implements **Phase 1 — Circuit MVP**: local projects, a schematic editor, model
assignment, real **ngspice** DC / AC / transient / operating-point runs, plots with cursors, CSV export,
run manifests, rerun-from-manifest, an engineering calculator panel and annotated reports.
Phases 2–4 (DEVSIM, KiCad, Verilator/Yosys/OpenROAD, RV32I/Spike, gem5, packaging) appear in the UI
as visibly unavailable, with the missing dependency explained.

**New: Engineering Library.** A Library tab for laptops, CPUs, GPUs, accelerators, server boards and racks:
browse 29 products and 36 SKUs across 12 brands, then inspect true-scale 3D assemblies, 2D drawings, schematics,
calculations and BOMs. Copy a product, assembly or asset into a project, customize it with live impact flags,
and take it through approval to a release package. See [docs/LIBRARY.md](docs/LIBRARY.md).

**New: Arduino Leonardo design.** Start from a ready-made Leonardo module (wire sensors, displays and buttons to its
headers; the PCB tab gives a shield footprint) or from an editable ATmega32U4 reference design on the Leonardo outline.
An interactive board view, live wiring checks (shorts, output conflicts, D4/A6-style alias conflicts, voltage
mismatches), an editable generated `.ino` sketch, a built-in PCB editor with DRC, and Gerber/drill export verified
against the layout. See [docs/ARDUINO_LEONARDO.md](docs/ARDUINO_LEONARDO.md).

![Schematic editor](docs/screenshots/01-design.png)

![Arduino Leonardo board view](docs/screenshots/leo-02-board-sda.png)

![Engineering Library product page](docs/screenshots/lib-product.png)

## Run it in your web browser

[![Open in GitHub Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/Macie-miracle/Chip-Design?quickstart=1)

Click the button and sign in to GitHub. A cloud machine is created with ngspice installed, the UI is built,
and the workbench opens in a new browser tab on port 8765 (first start takes about 3–5 minutes; later starts
under a minute). Simulations are real ngspice runs on that machine. If the tab does not open by itself, open
the **Ports** panel and click the globe icon next to port 8765. Codespaces usage counts against your GitHub
account's free monthly allowance; stop the codespace when you are done.


## Browser edition (no install, no server)

`scripts/build_web.sh` builds a static copy of the whole workbench that runs inside the browser: the Python
service runs in [Pyodide](https://pyodide.org/) and ngspice 45.2 runs as WebAssembly
([eecircuit-engine](https://github.com/eelab-dev/EEcircuit-engine), MIT). Serve `build/web` from any static web
host. Projects are kept in the browser's IndexedDB. Simulation results match the native ngspice-42 build exactly
on the RC and diode acceptance decks, and the three browser suites pass against it
(`E2E_IN_PAGE=1 node e2e/rc-ui.mjs http://host/path`, likewise `library-ui.mjs` and `leonardo-ui.mjs`).
Differences from the server: a run cannot be cancelled mid-solve, and the first visit downloads about 27 MB.
See [web/](web/) for how API requests are answered in the page.

## Acceptance evidence (RC, 1 kΩ / 100 nF, real ngspice-42)

| Quantity | Hand estimate | Solver | Error | Gate |
|---|---|---|---|---|
| Cutoff f_c | 1591.549 Hz | 1591.588 Hz | +0.0024 % | ±2 % ✅ |
| Time constant τ | 100 µs | 99.9927 µs | −0.0073 % | ±2 % ✅ |

The same numbers are reproduced by a browser test that draws the circuit from a blank project
through the UI. Full results: [docs/VERIFICATION.md](docs/VERIFICATION.md).

## Install and launch (local)

Requirements: Python ≥ 3.10, Node ≥ 18 (to build the UI), ngspice ≥ 38 on `PATH`.

```bash
# 1. ngspice
sudo apt install ngspice          # Debian/Ubuntu   (macOS: brew install ngspice)

# 2. service
cd service
python -m venv .venv && . .venv/bin/activate
pip install -e ".[test]"

# 3. UI (built once; the service then serves it)
cd ../ui && npm ci && npm run build

# 4. run
cd ../service && python -m workbench serve --open     # http://127.0.0.1:8765
python -m workbench doctor                            # solver availability report
```

Development with hot reload: `scripts/dev.sh` (service on :8765, Vite on :5173 proxying `/api`).
Projects are stored in `~/.microelectronics-workbench` (override with `--data` or `MWB_DATA`).

## Tests

```bash
scripts/test.sh            # pytest (incl. real-ngspice acceptance, Library and Leonardo workflows) + typecheck + browser e2e (circuit, Library, Leonardo)
```

## Documentation

- [Arduino Leonardo design: board view, checks, sketch, PCB](docs/ARDUINO_LEONARDO.md)
- [Engineering Library: catalog, Copy to Project, impact flags, release](docs/LIBRARY.md)
- [Architecture, design schema and solver-adapter registry](docs/ARCHITECTURE.md)
- [Implemented-capability matrix and interop](docs/CAPABILITIES.md)
- [Verification report](docs/VERIFICATION.md)
- [Release checklist and roadmap](docs/ROADMAP.md)
- [Dependency and license inventory](docs/LICENSES.md)
- [Model import recipes](docs/MODELS.md)
- In-app **Quick start** tab: circuit design and simulation tutorial

## Examples

| Example | Inputs | Expected measurement |
|---|---|---|
| `rc_lowpass` | 1 kΩ, 100 nF, 1 V step / 1 V AC | f_c = 1591.55 Hz, τ = 100 µs (±2 %) |
| `diode_iv` | D_GENERIC (IS = 10 fA, N = 1), 0–0.8 V | i(V1) at 0.6 V = −118.7 µA (±1 %); curve within 0.01 % of analytic over 0.35–0.8 V |
| `rlc_bandpass` | 10 Ω, 1 mH, 1 µF | f₀ = 5032.9 Hz (±2 %) |

Design files are in [`examples/`](examples); open them from **Projects → Open an example**.

Domain formulas follow the *Semiconductor and Computer Engineering Handbook* (December 2026), §4.
License: MIT.
