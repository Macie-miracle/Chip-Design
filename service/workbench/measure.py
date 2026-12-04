"""Measurements on solver output, and min/max-aware display decimation."""
from __future__ import annotations

import bisect
import math
from typing import Any, Optional

from .schema import Measurement

DB3 = 20 * math.log10(math.sqrt(2))  # 3.0103 dB


class MeasureError(ValueError):
    pass


def _interp(x0: float, y0: float, x1: float, y1: float, y: float, log_x: bool = False) -> float:
    if y1 == y0:
        return x0
    t = (y - y0) / (y1 - y0)
    if log_x and x0 > 0 and x1 > 0:
        return 10 ** (math.log10(x0) + t * (math.log10(x1) - math.log10(x0)))
    return x0 + t * (x1 - x0)


def value_at(xs: list[float], ys: list[float], x: float) -> float:
    if x <= xs[0]:
        return ys[0]
    if x >= xs[-1]:
        return ys[-1]
    i = bisect.bisect_left(xs, x)
    x0, x1, y0, y1 = xs[i - 1], xs[i], ys[i - 1], ys[i]
    return y0 + (y1 - y0) * (x - x0) / (x1 - x0) if x1 != x0 else y0


def f_3db(freq: list[float], db: list[float]) -> float:
    ref = db[0]
    target = ref - DB3
    for i in range(1, len(db)):
        if db[i - 1] > target >= db[i]:
            return _interp(freq[i - 1], db[i - 1], freq[i], db[i], target, log_x=True)
    raise MeasureError("The response never falls 3 dB below its first point in the swept range; widen the sweep.")


def f_peak(freq: list[float], mag: list[float]) -> float:
    i = max(range(len(mag)), key=mag.__getitem__)
    if 0 < i < len(mag) - 1:
        # parabolic refinement on log-frequency
        x = [math.log10(freq[j]) for j in (i - 1, i, i + 1)]
        y = [mag[j] for j in (i - 1, i, i + 1)]
        den = (x[0] - x[1]) * (x[0] - x[2]) * (x[1] - x[2])
        a = (x[2] * (y[1] - y[0]) + x[1] * (y[0] - y[2]) + x[0] * (y[2] - y[1])) / den
        b = (x[2] ** 2 * (y[0] - y[1]) + x[1] ** 2 * (y[2] - y[0]) + x[0] ** 2 * (y[1] - y[2])) / den
        if a < 0:
            return 10 ** (-b / (2 * a))
    return freq[i]


def t_fraction(t: list[float], y: list[float], fraction: float, t0: float = 0.0) -> float:
    """Time after t0 at which y first reaches y0 + fraction*(y_final - y0)."""
    y0 = value_at(t, y, t0)
    yf = y[-1]
    if yf == y0:
        raise MeasureError("Signal does not change; cannot measure a step response.")
    target = y0 + fraction * (yf - y0)
    rising = yf > y0
    start = bisect.bisect_left(t, t0)
    for i in range(max(start, 1), len(t)):
        a, b = y[i - 1], y[i]
        if (rising and a < target <= b) or (not rising and a > target >= b):
            return _interp(t[i - 1], a, t[i], b, target) - t0
    raise MeasureError("Signal never reaches the target fraction; extend the stop time.")


def evaluate(m: Measurement, kind: str, cols: dict[str, list[float]], x_name: str, units: dict[str, str]) -> dict[str, Any]:
    res: dict[str, Any] = {"id": m.id, "label": m.label or f"{m.kind} {m.signal}", "kind": m.kind,
                           "signal": m.signal, "value": None, "unit": "", "error": None}
    xs = cols[x_name]
    try:
        if m.kind in ("f_3db", "f_peak"):
            if kind != "ac":
                raise MeasureError(f"{m.kind} needs an AC analysis.")
            key = f"db({m.signal})" if m.kind == "f_3db" else f"mag({m.signal})"
            if key not in cols:
                raise MeasureError(f"Signal {m.signal} is not in the results. Available: {_signals(cols, kind)}")
            res["value"] = f_3db(xs, cols[key]) if m.kind == "f_3db" else f_peak(xs, cols[key])
            res["unit"] = "Hz"
        else:
            key = f"mag({m.signal})" if kind == "ac" else m.signal
            if key not in cols:
                raise MeasureError(f"Signal {m.signal} is not in the results. Available: {_signals(cols, kind)}")
            ys = cols[key]
            if m.kind == "t_fraction":
                if kind != "tran":
                    raise MeasureError("t_fraction needs a transient analysis.")
                res["value"] = t_fraction(xs, ys, m.fraction if m.fraction is not None else 0.632, m.t0 or 0.0)
                res["unit"] = "s"
            elif m.kind == "value_at":
                res["value"] = value_at(xs, ys, m.at or 0.0)
                res["unit"] = units.get(key, "")
            elif m.kind == "max":
                res["value"], res["unit"] = max(ys), units.get(key, "")
            elif m.kind == "min":
                res["value"], res["unit"] = min(ys), units.get(key, "")
            elif m.kind == "final":
                res["value"], res["unit"] = ys[-1], units.get(key, "")
    except MeasureError as e:
        res["error"] = str(e)
    if m.expected is not None:
        res["expected"] = m.expected.model_dump()
        if res["value"] is not None and m.expected.value != 0:
            err = (res["value"] - m.expected.value) / m.expected.value * 100
            res["error_pct"] = err
            res["pass"] = abs(err) <= m.expected.tolerance_pct
        else:
            res["pass"] = False
    return res


def _signals(cols: dict[str, list[float]], kind: str) -> str:
    if kind == "ac":
        return ", ".join(sorted({k[3:-1] for k in cols if k.startswith("db(")}))
    return ", ".join(k for k in cols if k[:2] in ("v(", "i("))


def decimate_minmax(xs: list[float], ys: list[float], max_points: int) -> tuple[list[float], list[float]]:
    """Keep min and max of each bucket so peaks survive (for display only)."""
    n = len(xs)
    if n <= max_points or max_points < 4:
        return xs, ys
    buckets = max_points // 2
    size = n / buckets
    ox: list[float] = []
    oy: list[float] = []
    for b in range(buckets):
        lo, hi = int(b * size), int((b + 1) * size) if b < buckets - 1 else n
        if hi <= lo:
            continue
        seg = range(lo, hi)
        imin = min(seg, key=ys.__getitem__)
        imax = max(seg, key=ys.__getitem__)
        for i in sorted({imin, imax}):
            ox.append(xs[i])
            oy.append(ys[i])
    return ox, oy


def hand_estimate_ok(value: Optional[float]) -> bool:
    return value is not None and math.isfinite(value)
