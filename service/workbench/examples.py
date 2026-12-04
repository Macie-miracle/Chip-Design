"""Example projects with reproducible inputs and expected measurements."""
from __future__ import annotations

import math
from typing import Callable

from .schema import Analysis, Component, Design, Expected, Measurement, PortRef, Wire

K_B = 1.380649e-23
Q_E = 1.602176634e-19


def _c(id_: str, kind: str, ref: str, x: int, y: int, rot: int = 0, model: str | None = None, **params: str) -> Component:
    return Component(id=id_, kind=kind, ref=ref, x=x, y=y, rotation=rot, params=params, model=model)


def _w(id_: str, a: str, b: str) -> Wire:
    ac, ap = a.split(".")
    bc, bp = b.split(".")
    return Wire(id=id_, a=PortRef(component=ac, port=ap), b=PortRef(component=bc, port=bp))


def rc_lowpass() -> Design:
    r, c = 1e3, 100e-9
    fc = 1 / (2 * math.pi * r * c)
    tau = r * c
    return Design(
        name="RC low-pass filter",
        notes=("1 kΩ / 100 nF single-pole RC. Hand estimates: f_c = 1/(2πRC) = 1591.55 Hz, τ = RC = 100 µs. "
               "Acceptance: solver results within 2 %."),
        components=[
            _c("cmp_v1", "V", "V1", 0, 0, dc="0", ac_mag="1", waveform="pulse", v1="0", v2="1", delay="0",
               rise="1n", fall="1n", width="1", period="2"),
            _c("cmp_r1", "R", "R1", 4, -6, resistance="1k"),
            _c("cmp_c1", "C", "C1", 10, 0, 90, capacitance="100n"),
            _c("cmp_g1", "GND", "", 0, 6),
            _c("cmp_g2", "GND", "", 10, 6),
            _c("cmp_lin", "NET", "", 1, -6, name="in"),
            _c("cmp_lout", "NET", "", 7, -6, name="out"),
        ],
        wires=[
            _w("wir_1", "cmp_v1.p", "cmp_r1.p"),
            _w("wir_2", "cmp_r1.n", "cmp_c1.p"),
            _w("wir_3", "cmp_v1.n", "cmp_g1.g"),
            _w("wir_4", "cmp_c1.n", "cmp_g2.g"),
        ],
        analyses=[
            Analysis(id="ana_ac", name="AC sweep", kind="ac", sweep="dec", points=200, fstart="10", fstop="1meg",
                     measurements=[Measurement(id="mea_fc", kind="f_3db", signal="v(out)", label="Cutoff frequency (−3 dB)",
                                               expected=Expected(value=fc, tolerance_pct=2.0, source="Hand estimate f_c = 1/(2πRC)"))]),
            Analysis(id="ana_tran", name="Step response", kind="tran", tstep="100n", tstop="1m", tmax="100n",
                     measurements=[Measurement(id="mea_tau", kind="t_fraction", signal="v(out)", fraction=1 - math.exp(-1), t0=0.0,
                                               label="Time constant (63.2 % of step)",
                                               expected=Expected(value=tau, tolerance_pct=2.0, source="Hand estimate τ = RC"))]),
            Analysis(id="ana_op", name="Operating point", kind="op"),
        ],
    )


def diode_iv() -> Design:
    is_, n = 1e-14, 1.0
    vt = K_B * 300.15 / Q_E
    i06 = is_ * (math.exp(0.6 / (n * vt)) - 1)
    return Design(
        name="Diode I–V (ideal exponential)",
        notes=("D_GENERIC: IS = 10 fA, N = 1, RS = 0, no breakdown, 27 °C. Analytic fixture "
               "I = IS·(exp(V/(N·V_T)) − 1), V_T = k·300.15 K/q. Source current i(v1) = −I_D. "
               "ngspice adds GMIN = 1e-12 S across the junction; its effect is below 1e-12 A."),
        components=[
            _c("cmp_v1", "V", "V1", 0, 0, dc="0", ac_mag="", waveform="none"),
            _c("cmp_d1", "D", "D1", 4, -6, model="D_GENERIC"),
            _c("cmp_g1", "GND", "", 0, 6),
            _c("cmp_g2", "GND", "", 10, 6),
            _c("cmp_la", "NET", "", 1, -6, name="anode"),
        ],
        wires=[_w("wir_1", "cmp_v1.p", "cmp_d1.a"), _w("wir_2", "cmp_d1.k", "cmp_g2.g"), _w("wir_3", "cmp_v1.n", "cmp_g1.g")],
        analyses=[
            Analysis(id="ana_dc", name="Forward I–V", kind="dc", source="V1", start="0", stop="0.8", step="1m",
                     measurements=[Measurement(id="mea_i06", kind="value_at", signal="i(v1)", at=0.6, label="Source current at 0.6 V",
                                               expected=Expected(value=-i06, tolerance_pct=1.0, source="Analytic −IS·(exp(V/V_T)−1)"))]),
        ],
    )


def rlc_bandpass() -> Design:
    l, c = 1e-3, 1e-6
    f0 = 1 / (2 * math.pi * math.sqrt(l * c))
    return Design(
        name="Series RLC band-pass",
        notes="10 Ω, 1 mH, 1 µF. Output across R peaks at f₀ = 1/(2π√LC) = 5032.9 Hz; Q = ω₀L/R = 3.16.",
        components=[
            _c("cmp_v1", "V", "V1", 0, 0, dc="0", ac_mag="1", waveform="none"),
            _c("cmp_l1", "L", "L1", 4, -6, inductance="1m"),
            _c("cmp_c1", "C", "C1", 12, -6, capacitance="1u"),
            _c("cmp_r1", "R", "R1", 18, 0, 90, resistance="10"),
            _c("cmp_g1", "GND", "", 0, 6),
            _c("cmp_g2", "GND", "", 18, 6),
            _c("cmp_lout", "NET", "", 18, -3, name="out"),
        ],
        wires=[_w("wir_1", "cmp_v1.p", "cmp_l1.p"), _w("wir_2", "cmp_l1.n", "cmp_c1.p"), _w("wir_3", "cmp_c1.n", "cmp_r1.p"),
               _w("wir_4", "cmp_r1.n", "cmp_g2.g"), _w("wir_5", "cmp_v1.n", "cmp_g1.g")],
        analyses=[
            Analysis(id="ana_ac", name="AC sweep", kind="ac", sweep="dec", points=400, fstart="100", fstop="100k",
                     measurements=[Measurement(id="mea_f0", kind="f_peak", signal="v(out)", label="Resonant frequency",
                                               expected=Expected(value=f0, tolerance_pct=2.0, source="Hand estimate f₀ = 1/(2π√LC)"))]),
        ],
    )


EXAMPLES: dict[str, tuple[str, Callable[[], Design]]] = {
    "rc_lowpass": ("RC low-pass filter — 1 kΩ / 100 nF, AC and step response (acceptance test)", rc_lowpass),
    "diode_iv": ("Diode I–V — ideal exponential diode vs analytic curve", diode_iv),
    "rlc_bandpass": ("Series RLC band-pass — resonance at 5.03 kHz", rlc_bandpass),
}
