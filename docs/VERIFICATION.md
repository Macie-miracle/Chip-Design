# Verification report — Phase 1

Environment: Linux x86_64, Python 3.13.18, Node 22.23.5, **ngspice-42** (KLU, built 31 Mar 2024),
Chromium via Playwright. Date: 4 December 2026.

## Summary

| Suite | Executed | Passed | Failed | Skipped |
|---|---|---|---|---|
| Service tests (`pytest`), real ngspice | 56 | 56 | 0 | 0 |
| UI typecheck (`tsc --noEmit`) and production build | 2 | 2 | 0 | 0 |
| Browser end-to-end (`ui/e2e/rc-ui.mjs`) | 12 checks | 12 | 0 | 0 |

The ngspice tests are marked `skipif` when ngspice is missing; none were skipped in this run.

## Master-prompt acceptance tests (§6)

| Test | Status | Evidence |
|---|---|---|
| **RC AC and transient** | ✅ Pass | AC 200 pts/decade, 10 Hz–1 MHz: f_c = **1591.588 Hz** vs 1591.549 (**+0.0024 %**); \|H(f_c)\| = 1/√2 within 0.1 %. Transient, step 100 ns: τ = **99.9927 µs** (**−0.0073 %**); whole curve within 3.1e-8 V of 1−e^(−t/RC). CSV exported, manifest stored with artifact hashes. Reproduced through the UI from a blank project. |
| **Diode I–V** | ✅ Pass | IS = 10 fA, N = 1, RS = 0, no breakdown, 27 °C. Declared range 0.35–0.80 V: max relative error **0.0051 %** (at 0.35 V, from GMIN = 1e-12 S). Below 0.35 V GMIN dominates the relative error, so that range is excluded from the fixture. |
| PN junction TCAD | ⚪ Not run | Phase 2 (DEVSIM) |
| PCB interchange | ⚪ Not run | Phase 2 (KiCad) |
| RISC-V correctness | ⚪ Not run | Phase 3 |
| ASIC implementation | ⚪ Not run | Phase 3 |
| Architecture performance | ⚪ Not run | Phase 4 |
| Physical solver release gate | ⚪ Not applicable | No EM/thermal module shipped |
| **Reliability** | ✅ Pass | Reopen with a fresh store; rerun from manifest gives identical measurements (max relative difference 0); tampered deck rejected; long run (4 M points) cancelled in 0.37 s with status `cancelled`; timeout reported; actionable errors for no ground, bad sweep range, unknown sweep source, bad units, missing/incompatible models, schema-invalid analysis kind (HTTP 422), capacitor-only node (static `no_dc_path` warning plus ngspice `singular matrix` with hint). |

Additional: RLC resonance f₀ = 5032.93 Hz vs 5032.92 (+0.0001 %). Handbook worked examples
reproduced by the calculators (1 GHz setup limit; 0.70 s and 0.55 s CPU runtimes; V_T = 25.85 mV).

## Browser end-to-end checks (`node ui/e2e/rc-ui.mjs`)

```
PASS  Schematic has no errors
PASS  Netlist has R1 in→out, C1 out→0
PASS  AC run succeeded
PASS  Cutoff within 2% of 1.592 kHz  — 1591.588 Hz (0.0024 %)
PASS  Transient run succeeded
PASS  Time constant within 2% of 100 µs  — 99.9927 µs (-0.0073 %)
PASS  Results show measurement table
PASS  CSV export downloads  — time [s],v(n_r1_p) [V],v(out) [V],i(v1) [A]
PASS  Run manifest stored  — ngspice-42, revision 4
PASS  Modified circuit reruns (R1 = 2 kΩ → ~795.8 Hz)  — 795.893 Hz at revision 5 (was 3)
PASS  Project reopens with saved edit
PASS  No uncaught page errors
12 passed, 0 failed
```

Screenshots: [design](screenshots/01-design.png), [AC run](screenshots/02-simulate-ac.png),
[transient results](screenshots/03-results-tran.png), [reports](screenshots/04-reports.png),
[AC comparison](screenshots/05-results-ac.png).

## Engineering Library

`service/tests/test_hw.py`: 12 passed. `ui/e2e/library-ui.mjs`: 21 of 21 checks passed (Chromium, 1400 px and 390 px wide).
Every seed SKU builds with no clashes or envelope violations, and its calculations come out Pass or Pass with warnings.
Details and screenshots: [LIBRARY.md](LIBRARY.md).

## Known limitations found during verification

- Solver processes run as the service user. `rlimit`s and isolated directories are applied, but no
  separate low-privilege account or container is used yet.
- Cancel works only for runs started by the current service process; after a restart a run left in
  `running` stays that way (it is reported, not hidden).
- Only one analysis per run; parameter, temperature and noise sweeps are not implemented.
- The browser test covers Chromium only. Keyboard operation was checked by hand, not automatically.
