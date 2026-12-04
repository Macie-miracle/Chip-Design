"""Acceptance tests from the master prompt, section 6, run against real ngspice."""
import csv
import json
import math

import pytest

from conftest import needs_ngspice
from workbench.examples import K_B, Q_E, diode_iv, rc_lowpass, rlc_bandpass
from workbench.runs import load_columns
from workbench.store import read_json, sha256_file

pytestmark = needs_ngspice

R, C = 1e3, 100e-9
FC = 1 / (2 * math.pi * R * C)
TAU = R * C


def _run(store, runs, design, analysis_id):
    p = store.create_project(design.name, design)
    m = runs.start(p["id"], analysis_id)
    m = runs.wait(p["id"], m["run_id"])
    return p, m, store.run_dir(p["id"], m["run_id"])


def test_rc_ac_cutoff_within_2pct(store, runs, record_property):
    p, m, rdir = _run(store, runs, rc_lowpass(), "ana_ac")
    assert m["status"] == "succeeded", m["diagnostics"]
    fc = m["measurements"][0]["value"]
    err = (fc - FC) / FC
    record_property("fc_hz", fc)
    record_property("fc_err_pct", err * 100)
    print(f"\nRC AC: f_c = {fc:.3f} Hz (expected {FC:.3f}), error {err*100:+.4f} %")
    assert abs(err) < 0.02
    # CSV export exists, has a frequency column and -3 dB point is bracketed
    names, cols = load_columns(rdir)
    assert names[0] == "frequency" and "db(v(out))" in names
    assert len(cols["frequency"]) == 1001  # 5 decades x 200 points/decade + 1
    # magnitude at fc is 1/sqrt(2) (analytic check of the curve, not only of the measurement)
    from workbench.measure import value_at
    assert value_at(cols["frequency"], cols["mag(v(out))"], FC) == pytest.approx(1 / math.sqrt(2), rel=1e-3)


def test_rc_transient_tau_within_2pct(store, runs):
    p, m, rdir = _run(store, runs, rc_lowpass(), "ana_tran")
    assert m["status"] == "succeeded", m["diagnostics"]
    tau = m["measurements"][0]["value"]
    err = (tau - TAU) / TAU
    print(f"\nRC transient: tau = {tau*1e6:.4f} us (expected 100), error {err*100:+.4f} %")
    assert abs(err) < 0.02
    _, cols = load_columns(rdir)
    # whole curve vs analytic 1 - exp(-t/RC) after the 1 ns edge
    worst = max(abs(v - (1 - math.exp(-(t - 0.5e-9) / TAU))) for t, v in zip(cols["time"], cols["v(out)"]) if t > 5e-9)
    print(f"RC transient: max |v - analytic| = {worst:.2e} V")
    assert worst < 2e-3


def test_rc_manifest_and_artifacts(store, runs):
    p, m, rdir = _run(store, runs, rc_lowpass(), "ana_ac")
    man = read_json(rdir / "manifest.json")
    for key in ("design_revision", "inputs", "models", "solver", "settings", "environment", "status", "exit_code",
                "random_seed", "artifacts", "boundaries"):
        assert key in man
    assert man["solver"]["version"].startswith("ngspice-")
    assert man["design_revision"] == 1
    arts = {a["name"]: a for a in man["artifacts"]}
    for name in ("results.csv", "results.raw", "netlist.cir", "input.cir", "design.json", "solver.log", "results.json"):
        assert name in arts
        assert sha256_file(rdir / name) == arts[name]["sha256"]


def test_rc_cached_by_revision_and_settings(store, runs):
    p, m, _ = _run(store, runs, rc_lowpass(), "ana_ac")
    again = runs.start(p["id"], "ana_ac")
    assert again.get("cached") and again["run_id"] == m["run_id"]
    forced = runs.start(p["id"], "ana_ac", force=True)
    assert forced["run_id"] != m["run_id"]
    runs.wait(p["id"], forced["run_id"])


def test_diode_iv_vs_analytic(store, runs):
    p, m, rdir = _run(store, runs, diode_iv(), "ana_dc")
    assert m["status"] == "succeeded", m["diagnostics"]
    _, cols = load_columns(rdir)
    vt = K_B * 300.15 / Q_E
    worst, worst_v = 0.0, None
    for v, i in zip(cols["sweep"], cols["i(v1)"]):
        if 0.35 <= v <= 0.8:  # declared range: GMIN (1e-12 S) negligible, no breakdown/series R in the fixture
            ideal = 1e-14 * (math.exp(v / vt) - 1)
            rel = abs(-i - ideal) / ideal
            if rel > worst:
                worst, worst_v = rel, v
    print(f"\nDiode I-V 0.35-0.80 V: max relative error {worst*100:.4f} % at {worst_v:.3f} V")
    assert worst < 0.01


def test_rlc_resonance(store, runs):
    _, m, _ = _run(store, runs, rlc_bandpass(), "ana_ac")
    meas = m["measurements"][0]
    print(f"\nRLC: f0 = {meas['value']:.2f} Hz, error {meas['error_pct']:+.4f} %")
    assert meas["pass"]
