"""Typed engineering quantities.

Values in a design are stored as the text the user typed ("1k", "100 nF",
"2.5e-3 V") so the original intent is preserved. They are parsed into a
`Quantity` (SI value + unit) for validation and emitted to SPICE in plain
exponent notation, which avoids SPICE's ambiguous "M" (milli) vs "MEG" suffixes.

Prefix rules (case-sensitive, engineering convention, NOT SPICE convention):
    f p n u µ m k M G T, plus "meg"/"Meg"/"MEG" for mega.
So "1M" is one mega here. This is documented in docs/DESIGN_SCHEMA.md.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass

PREFIXES = {
    "f": 1e-15,
    "p": 1e-12,
    "n": 1e-9,
    "u": 1e-6,
    "µ": 1e-6,
    "μ": 1e-6,
    "m": 1e-3,
    "k": 1e3,
    "K": 1e3,
    "M": 1e6,
    "G": 1e9,
    "T": 1e12,
}

# Canonical unit symbols and accepted spellings.
UNIT_ALIASES = {
    "Ω": "Ω", "ohm": "Ω", "Ohm": "Ω", "ohms": "Ω", "R": "Ω",
    "F": "F",
    "H": "H",
    "V": "V",
    "A": "A",
    "Hz": "Hz", "hz": "Hz",
    "s": "s", "sec": "s",
    "W": "W",
    "m": "m", "meter": "m",
    "°C": "°C", "degC": "°C",
    "": "",
}

UNIT_NAMES = {
    "Ω": "resistance",
    "F": "capacitance",
    "H": "inductance",
    "V": "voltage",
    "A": "current",
    "Hz": "frequency",
    "s": "time",
    "W": "power",
    "°C": "temperature",
    "m": "length",
    "": "dimensionless",
}

_NUM = r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?"
_RE = re.compile(rf"^\s*({_NUM})\s*(meg|Meg|MEG|[fpnuµμmkKMGT])?\s*([A-Za-zΩ°]*)\s*$")


class UnitError(ValueError):
    """Raised when a value cannot be parsed or has the wrong unit."""


@dataclass(frozen=True)
class Quantity:
    value: float
    unit: str

    def spice(self) -> str:
        """Unambiguous SPICE token."""
        return format_spice_number(self.value)

    def __str__(self) -> str:  # pragma: no cover - cosmetic
        return f"{format_eng(self.value)}{self.unit}"


def format_spice_number(v: float) -> str:
    if v == 0:
        return "0"
    if float(v).is_integer() and abs(v) < 1e15:
        return str(int(v))
    return f"{v:.12g}"


def format_eng(v: float, digits: int = 4) -> str:
    if v == 0 or not math.isfinite(v):
        return str(v)
    exp3 = int(math.floor(math.log10(abs(v)) / 3) * 3)
    exp3 = max(-15, min(12, exp3))
    sym = {-15: "f", -12: "p", -9: "n", -6: "µ", -3: "m", 0: "", 3: "k", 6: "M", 9: "G", 12: "T"}[exp3]
    return f"{v / 10 ** exp3:.{digits}g} {sym}".rstrip()


def parse_quantity(text: str | float | int, expected_unit: str | None = None) -> Quantity:
    """Parse "100n", "100 nF", "1kΩ", "1e3" into a Quantity.

    expected_unit: canonical unit symbol ("Ω", "F", ...). If given, a unit in the
    text must match it; a bare number is accepted and assigned that unit.
    """
    if isinstance(text, (int, float)):
        if not math.isfinite(float(text)):
            raise UnitError(f"{text!r} is not a finite number")
        return Quantity(float(text), expected_unit or "")
    raw = str(text)
    m = _RE.match(raw)
    if not m:
        raise UnitError(
            f"Cannot read {raw!r} as a number. Use forms like 1k, 100n, 4.7 µF or 1e-6."
        )
    num, prefix, unit = m.group(1), m.group(2), m.group(3)
    # "1K" alone: treat K as kilo (common in schematics). "300 K" with a space
    # and expected kelvin would be ambiguous; temperatures use °C here.
    if prefix is None and unit and unit[0] in PREFIXES and unit not in UNIT_ALIASES:
        # e.g. "100nF" is split by the regex already; this branch handles "kOhm"
        prefix, unit = unit[0], unit[1:]
    if prefix and prefix.lower() == "meg":
        scale = 1e6
    elif prefix:
        scale = PREFIXES[prefix]
    else:
        scale = 1.0
    canon = UNIT_ALIASES.get(unit)
    if canon is None:
        raise UnitError(f"Unknown unit {unit!r} in {raw!r}.")
    if expected_unit is not None:
        if canon == "":
            canon = expected_unit
        elif canon != expected_unit:
            raise UnitError(
                f"{raw!r} has unit {canon}, but a {UNIT_NAMES.get(expected_unit, expected_unit)} "
                f"in {expected_unit or 'no unit'} is expected."
            )
    value = float(num) * scale
    if not math.isfinite(value):
        raise UnitError(f"{raw!r} is not a finite number")
    return Quantity(value, canon)
