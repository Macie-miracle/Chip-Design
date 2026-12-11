"""PCB footprints (millimetres, +y up, origin at the footprint anchor, rotation CCW).

Pad shapes: "rect", "circle", "oval". A pad with ``drill`` is plated through-hole and
appears on both copper layers; otherwise it is an SMD pad on the footprint's side.
``holes`` are non-plated (mounting) holes. ``keepouts`` are areas where nothing may be
placed. Sizes follow common IPC-7351 nominal land patterns.
"""
from __future__ import annotations

import math
from functools import lru_cache
from typing import Any

from . import leonardo as L


def _pad(name: str, x: float, y: float, w: float, h: float, shape: str = "rect", drill: float | None = None) -> dict[str, Any]:
    return {"name": str(name), "x": round(x, 4), "y": round(y, 4), "w": w, "h": h, "shape": shape, "drill": drill}


def _box(x0: float, y0: float, x1: float, y1: float) -> list[list[float]]:
    return [[x0, y0, x1, y0], [x1, y0, x1, y1], [x1, y1, x0, y1], [x0, y1, x0, y0]]


def _fp(fid: str, label: str, pads: list[dict[str, Any]], court: tuple[float, float, float, float],
        silk: list[list[float]] | None = None, holes: list[dict[str, Any]] | None = None,
        keepouts: list[dict[str, Any]] | None = None, height_mm: float = 1.0) -> dict[str, Any]:
    return {"id": fid, "label": label, "pads": pads, "courtyard": list(court),
            "silk": silk if silk is not None else _box(*court), "holes": holes or [], "keepouts": keepouts or [],
            "height_mm": height_mm}


def _two(fid: str, label: str, dx: float, w: float, h: float, cx: float, cy: float, height: float = 0.6) -> dict[str, Any]:
    return _fp(fid, label, [_pad("1", -dx, 0, w, h), _pad("2", dx, 0, w, h)], (-cx, -cy, cx, cy), height_mm=height)


def _header(fid: str, label: str, n: int, rows: int = 1) -> dict[str, Any]:
    p = 2.54
    pads = []
    i = 1
    for k in range(n):
        for r in range(rows):
            pads.append(_pad(str(i), k * p, -r * p, 1.7, 1.7, "rect" if i == 1 else "circle", 1.0))
            i += 1
    return _fp(fid, label, pads, (-1.4, -(rows - 1) * p - 1.4, (n - 1) * p + 1.4, 1.4), height_mm=8.5)


def _leo_header(h: dict[str, Any]) -> dict[str, Any]:
    """Footprint of one Leonardo header, anchored at its pin 1 (positions from leonardo.HEADERS)."""
    x0, y0 = h["pins"][0]["x"], h["pins"][0]["y"]
    pads = [_pad(str(p["pin"]), L.mil_to_mm(p["x"] - x0), L.mil_to_mm(p["y"] - y0), 1.7, 1.7,
                 "rect" if p["pin"] == 1 else "circle", 1.0) for p in h["pins"]]
    xs = [q["x"] for q in pads]
    ys = [q["y"] for q in pads]
    return _fp(f"LEO_{h['id']}", f"Leonardo {h['name']}", pads,
               (min(xs) - 1.4, min(ys) - 1.4, max(xs) + 1.4, max(ys) + 1.4), height_mm=8.5)


def _tqfp44() -> dict[str, Any]:
    pads = []
    e, c = 0.8, 5.7
    for i in range(11):
        off = 4.0 - i * e
        pads.append(_pad(str(1 + i), -c, off, 1.5, 0.55))         # left, top to bottom
        pads.append(_pad(str(12 + i), -off, -c, 0.55, 1.5))       # bottom, left to right
        pads.append(_pad(str(23 + i), c, -off, 1.5, 0.55))        # right, bottom to top
        pads.append(_pad(str(34 + i), off, c, 0.55, 1.5))         # top, right to left
    pads.sort(key=lambda p: int(p["name"]))
    silk = _box(-5, -5, 5, 5) + [[-5.6, 5.0, -5.0, 5.6]]
    return _fp("TQFP-44", "TQFP-44 10x10 mm, 0.8 mm pitch", pads, (-6.75, -6.75, 6.75, 6.75), silk, height_mm=1.2)


def _soic8() -> dict[str, Any]:
    ys = [1.905, 0.635, -0.635, -1.905]
    pads = [_pad(str(i + 1), -2.7, y, 1.55, 0.6) for i, y in enumerate(ys)]
    pads += [_pad(str(5 + i), 2.7, y, 1.55, 0.6) for i, y in enumerate(reversed(ys))]
    return _fp("SOIC-8", "SOIC-8 3.9 mm", pads, (-3.75, -2.75, 3.75, 2.75), height_mm=1.75)


def _sot223() -> dict[str, Any]:
    pads = [_pad("1", -2.3, -3.15, 0.95, 2.0), _pad("2", 0, -3.15, 0.95, 2.0), _pad("3", 2.3, -3.15, 0.95, 2.0),
            _pad("4", 0, 3.15, 3.25, 2.0)]
    return _fp("SOT-223", "SOT-223", pads, (-3.6, -4.45, 3.6, 4.45), height_mm=1.8)


def _sot23() -> dict[str, Any]:
    pads = [_pad("1", -0.95, -1.0, 0.6, 0.9), _pad("2", 0.95, -1.0, 0.6, 0.9), _pad("3", 0, 1.0, 0.6, 0.9)]
    return _fp("SOT-23", "SOT-23", pads, (-1.7, -1.75, 1.7, 1.75), height_mm=1.1)


def _sot23_5() -> dict[str, Any]:
    pads = [_pad("1", -0.95, -1.1, 0.6, 1.0), _pad("2", 0, -1.1, 0.6, 1.0), _pad("3", 0.95, -1.1, 0.6, 1.0),
            _pad("4", 0.95, 1.1, 0.6, 1.0), _pad("5", -0.95, 1.1, 0.6, 1.0)]
    return _fp("SOT-23-5", "SOT-23-5", pads, (-1.75, -1.9, 1.75, 1.9), height_mm=1.1)


def _xtal3225() -> dict[str, Any]:
    pads = [_pad("1", -1.1, -0.8, 1.4, 1.15), _pad("2", 1.1, -0.8, 1.4, 1.15),
            _pad("3", 1.1, 0.8, 1.4, 1.15), _pad("4", -1.1, 0.8, 1.4, 1.15)]
    return _fp("XTAL-3225", "Crystal 3.2x2.5 mm, 4 pad", pads, (-2.2, -1.75, 2.2, 1.75), height_mm=0.8)


def _usb_micro_b() -> dict[str, Any]:
    # Receptacle opening faces -x after placement rotation 90; here the opening faces +y.
    pads = [_pad(str(i + 1), -1.3 + 0.65 * i, 2.675, 0.4, 1.35) for i in range(5)]
    pads += [_pad("S1", -3.1, 2.55, 2.1, 1.6), _pad("S2", 3.1, 2.55, 2.1, 1.6),
             _pad("S3", -1.2, 0.0, 1.9, 1.9), _pad("S4", 1.2, 0.0, 1.9, 1.9)]
    return _fp("USB-MICRO-B", "USB micro-B receptacle, SMD", pads, (-4.4, -1.6, 4.4, 3.7), height_mm=2.9)


def _dc_jack() -> dict[str, Any]:
    pads = [_pad("1", 0, 0, 3.0, 3.0, "circle", 1.6), _pad("2", -6.0, 0, 3.0, 3.0, "circle", 1.6),
            _pad("3", -3.0, 4.7, 3.0, 3.0, "circle", 1.6)]
    return _fp("DC-JACK-THT", "2.1 mm DC barrel jack, through-hole", pads, (-14.2, -4.6, 1.7, 6.3), height_mm=11.0)


def _tact() -> dict[str, Any]:
    pads = [_pad("1", -3.25, 2.25, 2.0, 2.0, "circle", 1.0), _pad("2", 3.25, 2.25, 2.0, 2.0, "circle", 1.0),
            _pad("3", -3.25, -2.25, 2.0, 2.0, "circle", 1.0), _pad("4", 3.25, -2.25, 2.0, 2.0, "circle", 1.0)]
    return _fp("SW-TACT-6MM", "6 mm tactile switch, through-hole", pads, (-4.5, -3.6, 4.5, 3.6), height_mm=5.0)


def _inline(fid: str, label: str, n: int, pitch: float, court: tuple[float, float, float, float], h: float) -> dict[str, Any]:
    x0 = -(n - 1) * pitch / 2
    pads = [_pad(str(i + 1), x0 + i * pitch, 0, 1.8, 1.8, "rect" if i == 0 else "circle", 1.0) for i in range(n)]
    return _fp(fid, label, pads, court, height_mm=h)


def _leonardo_shield() -> dict[str, Any]:
    """Carrier/shield footprint: every Leonardo header position, holes and keep-outs, anchored at the
    board's lower-left corner."""
    pads = []
    for p in L.pads():
        pads.append(_pad(p["pad"], L.mil_to_mm(p["x"]), L.mil_to_mm(p["y"]), 1.7, 1.7,
                         "rect" if p["pin"] == 1 else "circle", 1.0))
    holes = [{"x": L.mil_to_mm(x), "y": L.mil_to_mm(y), "drill": round(d * L.MIL, 3), "keepout": 3.2}
             for x, y, d in L.MOUNTING_HOLES_MIL]
    keep = [{"label": k["label"], "x0": L.mil_to_mm(k["x"]), "y0": L.mil_to_mm(k["y"]),
             "x1": L.mil_to_mm(k["x"] + k["w"]), "y1": L.mil_to_mm(k["y"] + k["h"])} for k in L.KEEPOUTS_MIL]
    silk = []
    for h in L.HEADERS:
        xs = [L.mil_to_mm(q["x"]) for q in h["pins"]]
        ys = [L.mil_to_mm(q["y"]) for q in h["pins"]]
        silk += _box(min(xs) - 1.27, min(ys) - 1.27, max(xs) + 1.27, max(ys) + 1.27)
    w, hgt = L.mil_to_mm(2700), L.mil_to_mm(2100)
    return _fp("LEONARDO-SHIELD", "Arduino Leonardo (R3) shield / carrier interface", pads, (0, 0, w, hgt), silk,
               holes, keep, height_mm=0)


@lru_cache(maxsize=None)
def _all() -> dict[str, dict[str, Any]]:
    fps = [
        _two("R_0603", "Resistor 0603", 0.75, 0.8, 0.9, 1.5, 0.75),
        _two("C_0603", "Capacitor 0603", 0.75, 0.8, 0.9, 1.5, 0.75),
        _two("C_1206", "Capacitor 1206", 1.5, 1.15, 1.8, 2.35, 1.2, 1.6),
        _two("CP_1206", "Polarised capacitor 1206", 1.5, 1.15, 1.8, 2.35, 1.2, 1.6),
        _two("F_1206", "Polyfuse 1206", 1.5, 1.15, 1.8, 2.35, 1.2, 1.0),
        _two("LED_0805", "LED 0805 (pad 1 cathode)", 0.95, 1.0, 1.25, 1.75, 1.0),
        _two("VAR_0603", "Varistor 0603", 0.75, 0.8, 0.9, 1.5, 0.75),
        _two("SMA", "Diode SMA (DO-214AC), pad 1 cathode", 2.0, 2.5, 1.7, 3.5, 1.6, 2.3),
        _tqfp44(), _soic8(), _sot223(), _sot23(), _sot23_5(), _xtal3225(), _usb_micro_b(), _dc_jack(), _tact(),
        _header("HDR-1x3", "Pin header 1x3, 2.54 mm", 3), _header("HDR-1x4", "Pin header 1x4, 2.54 mm", 4),
        _header("HDR-2x3", "Pin header 2x3, 2.54 mm", 3, 2),
        _inline("POT-3", "Trimmer potentiometer, 3 pin", 3, 2.54, (-5.0, -5.0, 5.0, 5.0), 6.0),
        _inline("TO-92", "TO-92 inline, 2.54 mm", 3, 2.54, (-3.8, -2.6, 3.8, 2.6), 5.0),
        _leonardo_shield(),
    ]
    fps += [_leo_header(h) for h in L.HEADERS]
    return {f["id"]: f for f in fps}


def get(fid: str) -> dict[str, Any]:
    fps = _all()
    if fid not in fps:
        raise KeyError(f"Unknown footprint {fid!r}")
    return fps[fid]


def all_footprints() -> dict[str, dict[str, Any]]:
    return _all()


def transform(x: float, y: float, fx: float, fy: float, rot: int, bottom: bool = False) -> tuple[float, float]:
    """Footprint-local (x, y) to board coordinates. rot is CCW degrees (multiple of 90)."""
    if bottom:
        x = -x
    a = math.radians(rot)
    ca, sa = round(math.cos(a)), round(math.sin(a))
    return round(fx + x * ca - y * sa, 4), round(fy + x * sa + y * ca, 4)


def pad_size(p: dict[str, Any], rot: int) -> tuple[float, float]:
    return (p["h"], p["w"]) if rot % 180 == 90 else (p["w"], p["h"])
