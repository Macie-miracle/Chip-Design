"""Component and model library.

This is the single source of truth for component kinds. The UI fetches it from
/api/library and draws symbols from `kind`; ports are given in schematic grid
units relative to the component origin, before rotation.
"""
from __future__ import annotations

from typing import Any

LIBRARY_VERSION = "1.0.0"


def _p(name: str, unit: str, default: str, label: str, required: bool = True) -> dict[str, Any]:
    return {"name": name, "unit": unit, "default": default, "label": label, "required": required}


TWO_TERM_H = [{"name": "p", "x": -3, "y": 0}, {"name": "n", "x": 3, "y": 0}]
TWO_TERM_V = [{"name": "p", "x": 0, "y": -3}, {"name": "n", "x": 0, "y": 3}]

COMPONENT_KINDS: dict[str, dict[str, Any]] = {
    "R": {
        "label": "Resistor", "prefix": "R", "ports": TWO_TERM_H, "hotkey": "r",
        "params": [_p("resistance", "Ω", "1k", "Resistance")],
        "ratings": [_p("power_rating", "W", "0.25", "Power rating", False)],
    },
    "C": {
        "label": "Capacitor", "prefix": "C", "ports": TWO_TERM_H, "hotkey": "c",
        "params": [_p("capacitance", "F", "100n", "Capacitance"),
                   _p("ic", "V", "", "Initial voltage", False)],
        "ratings": [_p("voltage_rating", "V", "50", "Voltage rating", False)],
    },
    "L": {
        "label": "Inductor", "prefix": "L", "ports": TWO_TERM_H, "hotkey": "l",
        "params": [_p("inductance", "H", "1m", "Inductance"),
                   _p("ic", "A", "", "Initial current", False)],
        "ratings": [_p("current_rating", "A", "1", "Current rating", False)],
    },
    "D": {
        "label": "Diode", "prefix": "D", "ports": [{"name": "a", "x": -3, "y": 0}, {"name": "k", "x": 3, "y": 0}],
        "hotkey": "d", "params": [], "model_type": ["D"], "default_model": "D_GENERIC",
        "ratings": [_p("reverse_voltage_rating", "V", "75", "Reverse voltage rating", False)],
    },
    "Q": {
        "label": "BJT", "prefix": "Q", "hotkey": "q",
        "ports": [{"name": "c", "x": 1, "y": -3}, {"name": "b", "x": -3, "y": 0}, {"name": "e", "x": 1, "y": 3}],
        "params": [], "model_type": ["NPN", "PNP"], "default_model": "NPN_GENERIC", "ratings": [],
    },
    "M": {
        "label": "MOSFET", "prefix": "M", "hotkey": "m",
        "ports": [{"name": "d", "x": 1, "y": -3}, {"name": "g", "x": -3, "y": 0}, {"name": "s", "x": 1, "y": 3}],
        "params": [_p("w", "m", "10u", "Channel width W"), _p("l", "m", "1u", "Channel length L")],
        "model_type": ["NMOS", "PMOS"], "default_model": "NMOS_L1", "ratings": [],
        "notes": "Body terminal is tied to the source.",
    },
    "V": {
        "label": "Voltage source", "prefix": "V", "ports": TWO_TERM_V, "hotkey": "v",
        "params": [
            _p("dc", "V", "0", "DC value"),
            _p("ac_mag", "V", "1", "AC magnitude", False),
            _p("waveform", "", "pulse", "Transient waveform (none, pulse, sin)", False),
            _p("v1", "V", "0", "Pulse low / sine offset", False),
            _p("v2", "V", "1", "Pulse high / sine amplitude", False),
            _p("delay", "s", "0", "Delay", False),
            _p("rise", "s", "1n", "Rise time", False),
            _p("fall", "s", "1n", "Fall time", False),
            _p("width", "s", "1", "Pulse width", False),
            _p("period", "s", "2", "Pulse period", False),
            _p("freq", "Hz", "1k", "Sine frequency", False),
        ],
        "ratings": [],
    },
    "I": {
        "label": "Current source", "prefix": "I", "ports": TWO_TERM_V, "hotkey": "i",
        "params": [_p("dc", "A", "1m", "DC value"), _p("ac_mag", "A", "0", "AC magnitude", False)],
        "ratings": [],
    },
    "GND": {
        "label": "Ground", "prefix": None, "ports": [{"name": "g", "x": 0, "y": 0}], "hotkey": "g",
        "params": [], "ratings": [],
    },
    "NET": {
        "label": "Net label", "prefix": None, "ports": [{"name": "t", "x": 0, "y": 0}], "hotkey": "n",
        "params": [_p("name", "text", "out", "Net name")], "ratings": [],
    },
    "U": {
        "label": "Part", "prefix": "U", "ports": [], "hotkey": "u", "params": [], "ratings": [],
        "notes": "Multi-pin part from the board-level parts library (Arduino module, ICs, connectors, peripherals).",
    },
}

# Built-in models. Educational, generic parameter sets: NOT vendor models.
BUILTIN_MODELS: dict[str, dict[str, Any]] = {
    "D_GENERIC": {
        "name": "D_GENERIC", "type": "D",
        "params": {"IS": "1e-14", "N": "1", "RS": "0", "CJO": "0", "TT": "0"},
        "source": "Workbench built-in", "version": "1.0.0", "license": "Public domain (MIT repo)",
        "description": "Ideal-exponential diode: IS=10 fA, N=1, no series resistance, no breakdown. Used by the diode I–V fixture.",
    },
    "D_SMALLSIGNAL": {
        "name": "D_SMALLSIGNAL", "type": "D",
        "params": {"IS": "2.5e-9", "N": "1.75", "RS": "0.6", "CJO": "4e-12", "TT": "6e-9", "BV": "100", "IBV": "1e-4"},
        "source": "Workbench built-in", "version": "1.0.0", "license": "Public domain (MIT repo)",
        "description": "Generic small-signal silicon diode with series resistance, junction capacitance and breakdown. Representative, not a specific part.",
    },
    "NPN_GENERIC": {
        "name": "NPN_GENERIC", "type": "NPN",
        "params": {"IS": "1e-14", "BF": "100", "VAF": "100", "CJE": "8e-12", "CJC": "3e-12", "TF": "4e-10"},
        "source": "Workbench built-in", "version": "1.0.0", "license": "Public domain (MIT repo)",
        "description": "Gummel–Poon NPN with generic small-signal parameters.",
    },
    "PNP_GENERIC": {
        "name": "PNP_GENERIC", "type": "PNP",
        "params": {"IS": "1e-14", "BF": "100", "VAF": "100", "CJE": "8e-12", "CJC": "3e-12", "TF": "4e-10"},
        "source": "Workbench built-in", "version": "1.0.0", "license": "Public domain (MIT repo)",
        "description": "Gummel–Poon PNP with generic small-signal parameters.",
    },
    "NMOS_L1": {
        "name": "NMOS_L1", "type": "NMOS",
        "params": {"LEVEL": "1", "VTO": "0.7", "KP": "110e-6", "LAMBDA": "0.04", "GAMMA": "0.4", "PHI": "0.65"},
        "source": "Workbench built-in", "version": "1.0.0", "license": "Public domain (MIT repo)",
        "description": "Shichman–Hodges level-1 long-channel NMOS. Matches the handbook's first-order square-law equations; not a foundry PDK.",
    },
    "PMOS_L1": {
        "name": "PMOS_L1", "type": "PMOS",
        "params": {"LEVEL": "1", "VTO": "-0.7", "KP": "50e-6", "LAMBDA": "0.05", "GAMMA": "0.4", "PHI": "0.65"},
        "source": "Workbench built-in", "version": "1.0.0", "license": "Public domain (MIT repo)",
        "description": "Shichman–Hodges level-1 long-channel PMOS; not a foundry PDK.",
    },
}

MODEL_TYPES = {"D", "NPN", "PNP", "NMOS", "PMOS"}


def ports_of(c: Any) -> list[dict[str, Any]]:
    """Ports of a component: from its kind, or from its part for kind "U"."""
    if c.kind == "U":
        from .boards.parts import part
        p = part(c.part)
        return p["ports"] if p else []
    return COMPONENT_KINDS[c.kind]["ports"]


def prefix_of(c: Any) -> Any:
    if c.kind == "U":
        from .boards.parts import part
        p = part(c.part)
        return p["prefix"] if p else "U"
    return COMPONENT_KINDS[c.kind]["prefix"]


def library_payload() -> dict[str, Any]:
    from .boards.parts import parts_payload
    return {"version": LIBRARY_VERSION, "kinds": COMPONENT_KINDS, "models": BUILTIN_MODELS,
            "parts": parts_payload()["parts"]}
