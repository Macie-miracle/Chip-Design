"""Reliability acceptance: reopen, rerun from manifest, cancel, actionable errors."""
import time

import pytest

from conftest import needs_ngspice
from workbench.examples import rc_lowpass
from workbench.runs import RunError, RunManager, compare_runs
from workbench.schema import Analysis
from workbench.store import ProjectStore

pytestmark = needs_ngspice


def test_reopen_and_rerun_from_manifest(tmp_path):
    s1 = ProjectStore(tmp_path)
    r1 = RunManager(s1)
    p = s1.create_project("RC", rc_lowpass())
    first = r1.wait(p["id"], r1.start(p["id"], "ana_tran")["run_id"])
    # "restart the app": fresh store + manager on the same directory
    s2 = ProjectStore(tmp_path)
    r2 = RunManager(s2)
    reopened = s2.get_project(p["id"])
    assert reopened["design"]["components"][1]["params"]["resistance"] == "1k"
    assert r2.list_runs(p["id"])[0]["run_id"] == first["run_id"]
    again = r2.wait(p["id"], r2.rerun_from_manifest(p["id"], first["run_id"])["run_id"])
    assert again["rerun_of"] == first["run_id"]
    cmp = compare_runs(first, again)
    print(f"\nRerun from manifest: max relative difference {cmp['max_rel_diff']:.3e}")
    assert cmp["same_inputs"] and cmp["reproduced"]


def test_rerun_detects_tampered_deck(store, runs):
    p = store.create_project("RC", rc_lowpass())
    m = runs.wait(p["id"], runs.start(p["id"], "ana_ac")["run_id"])
    deck = store.run_dir(p["id"], m["run_id"]) / "input.cir"
    deck.write_text(deck.read_text().replace("1000", "2000"))
    with pytest.raises(RunError, match="does not match"):
        runs.rerun_from_manifest(p["id"], m["run_id"])


def _long_design():
    d = rc_lowpass()
    d.analyses.append(Analysis(id="ana_long", kind="tran", name="Long", tstep="1n", tstop="4m", tmax="1n", timeout_s=120))
    return d


def test_cancel_long_run(store, runs):
    p = store.create_project("Long", _long_design())
    m = runs.start(p["id"], "ana_long")
    t0 = time.monotonic()
    while runs.get_run(p["id"], m["run_id"])["status"] != "running":
        time.sleep(0.02)
        assert time.monotonic() - t0 < 10
    time.sleep(0.3)
    runs.cancel(p["id"], m["run_id"])
    final = runs.wait(p["id"], m["run_id"], timeout=15)
    print(f"\nCancel: status={final['status']} after {time.monotonic() - t0:.2f} s")
    assert final["status"] == "cancelled"
    assert final["finished_at"]


def test_timeout_is_reported(store, runs):
    d = _long_design()
    d.analyses[-1].timeout_s = 0.5
    p = store.create_project("Long", d)
    final = runs.wait(p["id"], runs.start(p["id"], "ana_long")["run_id"], timeout=20)
    assert final["status"] == "timeout"
    assert any(x["code"] == "timeout" for x in final["diagnostics"])


def test_actionable_errors(store, runs):
    d = rc_lowpass()
    d.components = [c for c in d.components if c.kind != "GND"]
    p = store.create_project("Broken", d)
    with pytest.raises(RunError) as e:
        runs.start(p["id"], "ana_ac")
    assert any(x["code"] == "no_ground" and x["hint"] for x in e.value.diagnostics)

    d = rc_lowpass()
    d.analyses[0].fstop = "1"  # below fstart
    p = store.create_project("BadSweep", d)
    with pytest.raises(RunError) as e:
        runs.start(p["id"], "ana_ac")
    assert any(x["code"] == "bad_range" for x in e.value.diagnostics)

    d = rc_lowpass()
    d.analyses.append(Analysis(id="ana_dc", kind="dc", source="V9", start="0", stop="1", step="0.1"))
    p = store.create_project("BadSrc", d)
    with pytest.raises(RunError) as e:
        runs.start(p["id"], "ana_dc")
    assert any(x["code"] == "bad_source" and "V1" in x["hint"] for x in e.value.diagnostics)


def test_solver_error_is_surfaced(store, runs):
    """A capacitor-only node: topology is connected, but SPICE has no DC path -> singular matrix."""
    from workbench.schema import Component, PortRef, Wire
    d = rc_lowpass()
    # replace R1 by a capacitor so node 'out' and 'in' ... in is driven; make a cap-only island to ground
    d.components.append(Component(id="cmp_cx", kind="C", ref="C9", x=30, y=-6, params={"capacitance": "1n"}))
    d.components.append(Component(id="cmp_cy", kind="C", ref="C8", x=40, y=0, rotation=90, params={"capacitance": "1n"}))
    d.components.append(Component(id="cmp_gx", kind="GND", x=40, y=6))
    d.wires += [Wire(id="w1", a=PortRef(component="cmp_r1", port="n"), b=PortRef(component="cmp_cx", port="p")),
                Wire(id="w2", a=PortRef(component="cmp_cx", port="n"), b=PortRef(component="cmp_cy", port="p")),
                Wire(id="w3", a=PortRef(component="cmp_cy", port="n"), b=PortRef(component="cmp_gx", port="g"))]
    p = store.create_project("CapIsland", d)
    final = runs.wait(p["id"], runs.start(p["id"], "ana_op")["run_id"])
    print(f"\nCap-only node: status={final['status']}, codes={[x['code'] for x in final['diagnostics']]}")
    codes = {x["code"]: x for x in final["diagnostics"]}
    # caught before the run by the static DC-path check ...
    assert codes["no_dc_path"]["severity"] == "warning"
    # ... and ngspice's own complaint is surfaced with a hint, not hidden
    assert "singular_matrix" in codes and codes["singular_matrix"]["hint"]
    if final["status"] == "succeeded":
        assert "op_fallback" in codes
    assert final["exit_code"] is not None
