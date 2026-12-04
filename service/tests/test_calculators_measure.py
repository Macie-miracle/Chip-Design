import math

import pytest

from workbench.calculators import compute, list_calculators
from workbench.measure import decimate_minmax, f_3db, t_fraction


def test_rc_calculator_matches_handbook():
    r = compute("rc", {"r": "1k", "c": "100n"})
    assert r["ok"] and r["kind"] == "hand_estimate"
    assert r["results"]["fc"] == pytest.approx(1591.549, rel=1e-6)
    assert r["results"]["tau"] == pytest.approx(100e-6)


def test_handbook_worked_examples():
    # Handbook p.9: 800 ps logic + 80 ps CQ + 70 ps setup + 50 ps margin -> 1 GHz
    t = compute("timing", {"tcq": "80p", "tlogic": "800p", "tsu": "70p", "unc": "50p"})
    assert t["results"]["fmax"] == pytest.approx(1e9)
    # 500 M instructions, CPI 1.4 at 1 GHz -> 0.70 s; CPI 1.1 -> 0.55 s
    assert compute("cpu", {"n": "500e6", "cpi": "1.4", "f": "1G"})["results"]["t"] == pytest.approx(0.70)
    assert compute("cpu", {"n": "500e6", "cpi": "1.1", "f": "1G"})["results"]["t"] == pytest.approx(0.55)
    # V_T at 300 K ~ 25.85 mV
    assert compute("diode", {"t": "26.85"})["results"]["vt"] == pytest.approx(0.02585, abs=1e-5)


def test_every_calculator_has_assumptions_and_runs_with_defaults():
    cs = list_calculators()
    assert len(cs) >= 16
    for c in cs:
        assert c["assumptions"] and c["validity"] and c["formula"]
        r = compute(c["id"], {})
        assert r["ok"], (c["id"], r)


def test_calculator_unit_error():
    r = compute("rc", {"r": "1kF"})
    assert not r["ok"] and "Ω" in r["errors"][0]


def test_measure_primitives():
    f = [10 ** (k / 100) for k in range(0, 601)]
    db = [20 * math.log10(1 / math.sqrt(1 + (x / 1000) ** 2)) for x in f]
    assert f_3db(f, db) == pytest.approx(1000, rel=1e-4)
    t = [k * 1e-6 for k in range(2001)]
    y = [1 - math.exp(-x / 1e-4) for x in t]
    assert t_fraction(t, y, 1 - math.exp(-1)) == pytest.approx(1e-4, rel=1e-3)


def test_decimation_preserves_extremes():
    xs = list(range(100000))
    ys = [0.0] * 100000
    ys[54321] = 5.0
    ys[777] = -3.0
    dx, dy = decimate_minmax(xs, ys, 1000)
    assert len(dx) <= 1000 and max(dy) == 5.0 and min(dy) == -3.0
