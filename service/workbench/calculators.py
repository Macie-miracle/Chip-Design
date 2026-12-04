"""Engineering calculator panel (hand estimates).

Formulas follow the Semiconductor and Computer Engineering Handbook (Dec 2026),
section 4. Each calculator states its assumptions and validity range, and each
result is labelled as a hand estimate, never as a solver result.
"""
from __future__ import annotations

import math
from typing import Any, Callable

from .units import UnitError, parse_quantity

K_B = 1.380649e-23
Q_E = 1.602176634e-19
EPS0 = 8.8541878128e-12


def _inp(name: str, label: str, unit: str, default: str) -> dict[str, str]:
    return {"name": name, "label": label, "unit": unit, "default": default}


Calc = dict[str, Any]
CALCS: list[Calc] = []


def calc(id_: str, name: str, category: str, formula: str, inputs: list[dict[str, str]], outputs: dict[str, str],
         assumptions: str, validity: str, solver_compare: str | None = None) -> Callable[[Callable[..., dict[str, float]]], Callable[..., dict[str, float]]]:
    def deco(fn: Callable[..., dict[str, float]]) -> Callable[..., dict[str, float]]:
        CALCS.append({"id": id_, "name": name, "category": category, "formula": formula, "inputs": inputs,
                      "outputs": outputs, "assumptions": assumptions, "validity": validity,
                      "solver_compare": solver_compare, "fn": fn})
        return fn
    return deco


@calc("ohm", "Ohm's law", "Circuits", "V = I·R,  P = V·I",
      [_inp("v", "Voltage", "V", "5"), _inp("r", "Resistance", "Ω", "1k")],
      {"i": "A", "p": "W"}, "Linear, time-invariant resistor at constant temperature.", "R > 0")
def _ohm(v: float, r: float) -> dict[str, float]:
    if r <= 0:
        raise ValueError("R must be > 0")
    i = v / r
    return {"i": i, "p": v * i}


@calc("rc", "RC low-pass: cutoff and time constant", "Circuits", "τ = R·C,  f_c = 1/(2πRC)",
      [_inp("r", "Resistance", "Ω", "1k"), _inp("c", "Capacitance", "F", "100n")],
      {"tau": "s", "fc": "Hz", "t_rise_10_90": "s"},
      "Single-pole RC driven by an ideal source with an unloaded output.", "R, C > 0; ideal components.",
      solver_compare="f_3db / t_fraction measurements of an AC or transient run")
def _rc(r: float, c: float) -> dict[str, float]:
    tau = r * c
    return {"tau": tau, "fc": 1 / (2 * math.pi * tau), "t_rise_10_90": tau * math.log(9)}


@calc("rlc", "Series RLC resonance", "Circuits", "f₀ = 1/(2π√(LC)),  Q = ω₀L/R",
      [_inp("r", "Resistance", "Ω", "10"), _inp("l", "Inductance", "H", "1m"), _inp("c", "Capacitance", "F", "1u")],
      {"f0": "Hz", "q": "", "bw": "Hz"}, "Ideal lumped series RLC; Q from series resistance only.", "R, L, C > 0",
      solver_compare="f_peak measurement of an AC run")
def _rlc(r: float, l: float, c: float) -> dict[str, float]:
    f0 = 1 / (2 * math.pi * math.sqrt(l * c))
    q = 2 * math.pi * f0 * l / r
    return {"f0": f0, "q": q, "bw": f0 / q}


@calc("diode", "Diode first estimate", "Devices", "I_D = I_S[exp(V_D/(ηV_T)) − 1],  r_d ≈ ηV_T/I_D",
      [_inp("is_", "Saturation current I_S", "A", "10f"), _inp("eta", "Ideality η", "", "1"),
       _inp("vd", "Diode voltage V_D", "V", "0.6"), _inp("t", "Temperature", "°C", "27")],
      {"vt": "V", "id": "A", "rd": "Ω"}, "Ideal Shockley diode: no series resistance, high injection or breakdown.",
      "Forward bias up to where series resistance matters (≈ mA range for small diodes).",
      solver_compare="DC sweep of a diode with the same IS and N")
def _diode(is_: float, eta: float, vd: float, t: float) -> dict[str, float]:
    vt = K_B * (t + 273.15) / Q_E
    i = is_ * (math.exp(vd / (eta * vt)) - 1)
    return {"vt": vt, "id": i, "rd": eta * vt / i if i > 0 else math.inf}


@calc("mosfet", "Long-channel MOSFET (NMOS)", "Devices",
      "K_n = μ_n C′_ox W/L;  sat: I_D = K_n V_OV²/2·(1+λV_DS);  lin: I_D = K_n(V_OV V_DS − V_DS²/2)",
      [_inp("kp", "μ_n·C′_ox (KP)", "", "110e-6"), _inp("w", "W", "m", "10u"), _inp("l", "L", "m", "1u"),
       _inp("vgs", "V_GS", "V", "1.5"), _inp("vth", "V_TH", "V", "0.7"), _inp("vds", "V_DS", "V", "2"),
       _inp("lam", "λ", "", "0.04")],
      {"vov": "V", "id": "A", "gm": "S", "region": ""},
      "First-order long-channel square law, strong inversion, body effect ignored.",
      "V_OV > 0 and L well above the technology minimum; not valid for short-channel or subthreshold.")
def _mos(kp: float, w: float, l: float, vgs: float, vth: float, vds: float, lam: float) -> dict[str, float]:
    kn = kp * w / l
    vov = vgs - vth
    if vov <= 0:
        return {"vov": vov, "id": 0.0, "gm": 0.0, "region": 0}
    if vds >= vov:
        i = kn * vov ** 2 / 2 * (1 + lam * vds)
        return {"vov": vov, "id": i, "gm": 2 * i / vov, "region": 2}
    i = kn * (vov * vds - vds ** 2 / 2)
    return {"vov": vov, "id": i, "gm": kn * vds, "region": 1}


@calc("buck", "Buck converter ripple", "Power",
      "D ≈ V_out/V_in;  ΔI_L ≈ (V_in − V_out)D/(L f_s);  ΔV ≈ ΔI_L/(8 f_s C) + ESR·ΔI_L",
      [_inp("vin", "V_in", "V", "12"), _inp("vout", "V_out", "V", "1.2"), _inp("l", "L", "H", "1u"),
       _inp("fs", "f_s", "Hz", "500k"), _inp("c", "C_out", "F", "200u"), _inp("esr", "ESR", "Ω", "2m")],
      {"d": "", "di": "A", "dv": "V"}, "Ideal continuous conduction, lossless switches, steady state.",
      "Load current > ΔI_L/2 (CCM).")
def _buck(vin: float, vout: float, l: float, fs: float, c: float, esr: float) -> dict[str, float]:
    d = vout / vin
    di = (vin - vout) * d / (l * fs)
    return {"d": d, "di": di, "dv": di / (8 * fs * c) + esr * di}


@calc("tj", "Junction temperature", "Thermal", "T_j ≈ T_a + P·θ_JA",
      [_inp("ta", "Ambient T_a", "°C", "25"), _inp("p", "Power loss", "W", "2"), _inp("theta", "θ_JA (°C/W)", "", "40")],
      {"tj": "°C"}, "Steady state; θ_JA matched to the actual board and airflow.", "Not valid for transients.")
def _tj(ta: float, p: float, theta: float) -> dict[str, float]:
    return {"tj": ta + p * theta}


@calc("sheet", "Sheet and trace resistance", "Interconnect", "R_sheet = ρ/t;  R = R_sheet·ℓ/w",
      [_inp("rho", "Resistivity ρ (Ω·m)", "", "1.68e-8"), _inp("t", "Thickness t", "m", "35u"),
       _inp("len", "Length ℓ", "m", "50m"), _inp("w", "Width w", "m", "0.2m")],
      {"rs": "Ω", "r": "Ω"}, "Uniform conductor, DC, no skin effect. Default ρ is copper at 20 °C (1 oz = 35 µm).",
      "DC or frequencies where skin depth ≫ t.")
def _sheet(rho: float, t: float, len: float, w: float) -> dict[str, float]:  # noqa: A002
    rs = rho / t
    return {"rs": rs, "r": rs * len / w}


@calc("tline", "Transmission line", "Interconnect",
      "Z₀ ≈ √(L′/C′);  v_p ≈ 1/√(L′C′);  t_flight = ℓ/v_p;  Γ = (Z_L − Z₀)/(Z_L + Z₀)",
      [_inp("lp", "L′ (H/m)", "", "330n"), _inp("cp", "C′ (F/m)", "", "130p"), _inp("len", "Length", "m", "0.1"),
       _inp("zl", "Load Z_L", "Ω", "50")],
      {"z0": "Ω", "vp": "m/s", "tf": "s", "gamma": ""}, "Lossless TEM line; per-unit-length L′, C′ known.",
      "Losses and dispersion ignored. Microstrip geometry → L′, C′ needs a field solver or IPC-2141 estimate.")
def _tline(lp: float, cp: float, len: float, zl: float) -> dict[str, float]:  # noqa: A002
    z0 = math.sqrt(lp / cp)
    vp = 1 / math.sqrt(lp * cp)
    return {"z0": z0, "vp": vp, "tf": len / vp, "gamma": (zl - z0) / (zl + z0)}


@calc("irdrop", "IR drop and target impedance", "Power integrity", "ΔV = I·R;  Z_target ≈ ΔV_allowed/ΔI",
      [_inp("i", "Current", "A", "20"), _inp("r", "Path resistance", "Ω", "0.5m"),
       _inp("dv", "Allowed ripple", "V", "30m"), _inp("di", "Load step ΔI", "A", "10")],
      {"drop": "V", "ztarget": "Ω"}, "DC resistance only for the drop; flat target impedance.", "Lumped estimate.")
def _ir(i: float, r: float, dv: float, di: float) -> dict[str, float]:
    return {"drop": i * r, "ztarget": dv / di}


@calc("cmos", "CMOS switching power", "Digital", "P_dyn = α C_L V_DD² f;  E = C_L V_DD²",
      [_inp("alpha", "Activity α", "", "0.1"), _inp("c", "Switched C_L", "F", "1n"), _inp("vdd", "V_DD", "V", "0.8"),
       _inp("f", "Clock f", "Hz", "2G"), _inp("ileak", "Leakage", "A", "50m")],
      {"pdyn": "W", "pleak": "W", "ptotal": "W"}, "α counts 0→1 transitions per cycle. Short-circuit power excluded.",
      "Full-swing logic.")
def _cmos(alpha: float, c: float, vdd: float, f: float, ileak: float) -> dict[str, float]:
    pd = alpha * c * vdd ** 2 * f
    pl = vdd * ileak
    return {"pdyn": pd, "pleak": pl, "ptotal": pd + pl}


@calc("timing", "Setup / hold check", "Digital",
      "T_clk ≥ t_CQ,max + t_logic,max + t_setup + U;  t_CQ,min + t_logic,min ≥ t_hold + U",
      [_inp("tcq", "t_CQ (max)", "s", "80p"), _inp("tlogic", "t_logic (max)", "s", "800p"), _inp("tsu", "t_setup", "s", "70p"),
       _inp("unc", "Margin U", "s", "50p"), _inp("tcqmin", "t_CQ (min)", "s", "60p"), _inp("tlmin", "t_logic (min)", "s", "40p"),
       _inp("th", "t_hold", "s", "30p")],
      {"tclk_min": "s", "fmax": "Hz", "hold_slack": "s"}, "Single-cycle path, same clock edge, nominal zero skew.",
      "Ignores clock skew, jitter and OCV unless folded into U.")
def _timing(tcq: float, tlogic: float, tsu: float, unc: float, tcqmin: float, tlmin: float, th: float) -> dict[str, float]:
    t = tcq + tlogic + tsu + unc
    return {"tclk_min": t, "fmax": 1 / t, "hold_slack": tcqmin + tlmin - (th + unc)}


@calc("cpu", "CPU runtime", "Processor", "T = N·CPI/f;  IPC = 1/CPI",
      [_inp("n", "Instructions", "", "500e6"), _inp("cpi", "CPI", "", "1.4"), _inp("f", "Clock", "Hz", "1G")],
      {"t": "s", "ipc": ""}, "Fixed average CPI for the workload.", "Same instruction count across configurations.")
def _cpu(n: float, cpi: float, f: float) -> dict[str, float]:
    return {"t": n * cpi / f, "ipc": 1 / cpi}


@calc("amat", "Cache AMAT (two level)", "Processor", "AMAT = t_L1 + m_L1(t_L2 + m_L2,local·t_mem)",
      [_inp("tl1", "t_L1 (cycles)", "", "1"), _inp("ml1", "L1 miss rate", "", "0.05"), _inp("tl2", "t_L2 (cycles)", "", "12"),
       _inp("ml2", "L2 local miss rate", "", "0.2"), _inp("tmem", "t_mem (cycles)", "", "200")],
      {"amat": "cycles"}, "L2 miss rate is conditional on an L2 access; no overlap of misses.", "Blocking caches.")
def _amat(tl1: float, ml1: float, tl2: float, ml2: float, tmem: float) -> dict[str, float]:
    return {"amat": tl1 + ml1 * (tl2 + ml2 * tmem)}


@calc("membw", "Memory bandwidth", "Processor", "BW = channels × (bits/8) × transfers/s",
      [_inp("ch", "Channels", "", "2"), _inp("bits", "Bits per channel", "", "64"), _inp("mts", "Transfers per second", "", "6400e6")],
      {"bw": "B/s"}, "Peak theoretical bandwidth; no refresh, turnaround or protocol overhead.", "Upper bound.")
def _membw(ch: float, bits: float, mts: float) -> dict[str, float]:
    return {"bw": ch * bits / 8 * mts}


@calc("yield", "Die yield and cost (Poisson)", "Manufacturing", "Y ≈ exp(−A·D₀);  N_good = N_gross·Y;  C_die = C_wafer/N_good",
      [_inp("a", "Die area (cm²)", "", "1"), _inp("d0", "Defect density D₀ (/cm²)", "", "0.1"),
       _inp("ngross", "Gross dies per wafer", "", "600"), _inp("cw", "Wafer cost", "", "10000")],
      {"y": "", "ngood": "", "cdie": ""}, "Independent, uniform fatal defects. Packaging and test costs excluded.",
      "Poisson model; clustered defects need negative-binomial.")
def _yield(a: float, d0: float, ngross: float, cw: float) -> dict[str, float]:
    y = math.exp(-a * d0)
    ng = ngross * y
    return {"y": y, "ngood": ng, "cdie": cw / ng if ng else math.inf}


def list_calculators() -> list[dict[str, Any]]:
    return [{k: v for k, v in c.items() if k != "fn"} for c in CALCS]


def compute(calc_id: str, values: dict[str, str]) -> dict[str, Any]:
    c = next((c for c in CALCS if c["id"] == calc_id), None)
    if c is None:
        raise KeyError(calc_id)
    args: dict[str, float] = {}
    errors: list[str] = []
    for i in c["inputs"]:
        raw = values.get(i["name"], i["default"])
        try:
            args[i["name"]] = parse_quantity(raw, i["unit"] if i["unit"] else "").value
        except UnitError as e:
            errors.append(f"{i['label']}: {e}")
    if errors:
        return {"ok": False, "errors": errors}
    try:
        out = c["fn"](**args)
    except (ValueError, ZeroDivisionError) as e:
        return {"ok": False, "errors": [str(e)]}
    return {"ok": True, "kind": "hand_estimate", "results": out, "units": c["outputs"],
            "assumptions": c["assumptions"], "validity": c["validity"], "formula": c["formula"], "inputs": args}
