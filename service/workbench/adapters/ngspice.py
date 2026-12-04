"""ngspice adapter (batch mode, ASCII raw output)."""
from __future__ import annotations

import functools
import math
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from ..rawfile import RawFileError, parse_ascii_raw
from .base import AdapterInfo, SolverAdapter

ANALYSES = ["op", "dc", "ac", "tran"]


@functools.lru_cache(maxsize=4)
def _detect(binary: str) -> AdapterInfo:
    path = shutil.which(binary)
    base = dict(id="ngspice", name="ngspice", domain="circuit", analyses=ANALYSES,
                license="BSD-3-Clause (ngspice core) — see ngspice COPYING", homepage="https://ngspice.sourceforge.io/")
    if not path:
        return AdapterInfo(available=False, reason=(
            "ngspice was not found on PATH. Install it (Debian/Ubuntu: `sudo apt install ngspice`; "
            "macOS: `brew install ngspice`; Windows: download from ngspice.sourceforge.io) or set MWB_NGSPICE."
        ), **base)
    try:
        out = subprocess.run([path, "--version"], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.TimeoutExpired) as e:
        return AdapterInfo(available=False, path=path, reason=f"ngspice failed to report its version: {e}", **base)
    ver = re.search(r"ngspice-(\S+)", out)
    build: dict[str, str] = {}
    m = re.search(r"Creation Date:\s*(.+)", out)
    if m:
        build["creation_date"] = m.group(1).strip()
    m = re.search(r"Compiled with (.+)", out)
    if m:
        build["compiled_with"] = m.group(1).strip()
    return AdapterInfo(available=True, path=path, version=f"ngspice-{ver.group(1)}" if ver else "ngspice-unknown",
                       build=build, **base)


class NgspiceAdapter(SolverAdapter):
    id = "ngspice"
    name = "ngspice"
    domain = "circuit"

    def __init__(self, binary: str | None = None) -> None:
        self.binary = binary or os.environ.get("MWB_NGSPICE", "ngspice")

    def info(self) -> AdapterInfo:
        return _detect(self.binary)

    def argv(self, deck: Path) -> list[str]:
        return [self.info().path or self.binary, "-b", deck.name]

    # ---------- results
    @staticmethod
    def parse_results(raw_path: Path, kind: str) -> dict[str, Any]:
        """Return {x_name, x_unit, columns: {name: [..]}, units: {name: unit}}."""
        if not raw_path.exists() or raw_path.stat().st_size == 0:
            raise RawFileError("ngspice produced no result file.")
        plots = parse_ascii_raw(raw_path.read_text(errors="replace"))
        if not plots:
            raise RawFileError("Result file contains no plots.")
        p = plots[-1]
        names = [n for n, _ in p.variables]
        types = dict(p.variables)
        cols: dict[str, list[float]] = {}
        units: dict[str, str] = {}

        def unit_of(n: str) -> str:
            t = types.get(n, "")
            return {"voltage": "V", "current": "A", "time": "s", "frequency": "Hz"}.get(t, "")

        if kind == "op":
            x_name, x_unit = "point", ""
            cols["point"] = [0.0]
            for j, n in enumerate(names[1:], start=1):
                key = n if n in p.data else f"{n}#{j}"
                cols[n] = p.data[key]
                units[n] = unit_of(n)
        elif p.complex_:
            x_name, x_unit = "frequency", "Hz"
            cols[x_name] = p.data[names[0] + "#re"]
            for n in names[1:]:
                re_, im_ = p.data[n + "#re"], p.data[n + "#im"]
                mag = [math.hypot(a, b) for a, b in zip(re_, im_)]
                cols[f"mag({n})"] = mag
                cols[f"db({n})"] = [20 * math.log10(m) if m > 0 else -400.0 for m in mag]
                cols[f"ph({n})"] = [math.degrees(math.atan2(b, a)) for a, b in zip(re_, im_)]
                cols[f"re({n})"] = re_
                cols[f"im({n})"] = im_
                u = unit_of(n)
                units.update({f"mag({n})": u, f"db({n})": "dB", f"ph({n})": "deg", f"re({n})": u, f"im({n})": u})
        else:
            x_name = names[0]
            x_unit = unit_of(names[0]) or ("V" if kind == "dc" else "")
            if kind == "dc":
                x_name = "sweep"
            cols[x_name] = p.data[names[0]]
            for j, n in enumerate(names[1:], start=1):
                key = n if n in p.data else f"{n}#{j}"
                cols[n] = p.data[key]
                units[n] = unit_of(n)
        units[x_name] = x_unit
        return {"plotname": p.plotname, "x_name": x_name, "x_unit": x_unit, "columns": cols,
                "units": units, "points": p.points}

    @staticmethod
    def interpret_log(log: str) -> list[dict[str, str]]:
        """Turn common ngspice messages into actionable diagnostics."""
        out: list[dict[str, str]] = []
        rules = [
            (r"singular matrix", "error", "singular_matrix",
             "The circuit matrix is singular: a node probably has no DC path to ground (e.g. only capacitors) "
             "or two voltage sources are in parallel. Add a large resistor to ground or fix the topology."),
            (r"timestep too small", "error", "timestep_too_small",
             "Transient did not converge (timestep too small). Smooth source edges, add series resistance, or relax RELTOL."),
            (r"no such vector|vector .* not found", "error", "missing_vector", "A requested output vector does not exist."),
            (r"unknown model|could not find model|unable to find definition of model", "error", "unknown_model",
             "ngspice could not find a model referenced by the netlist."),
            (r"gmin stepping failed|source stepping failed", "error", "op_convergence",
             "The operating point did not converge. Check source values and model parameters."),
            (r"warning", "warning", "solver_warning", ""),
            (r"error", "error", "solver_error", ""),
        ]
        seen: set[str] = set()
        for line in log.splitlines():
            low = line.lower()
            for pat, sev, code, hint in rules:
                if re.search(pat, low):
                    if code in ("solver_warning", "solver_error"):
                        if any(k in low for k in ("note:", "using spice", "no compatibility")):
                            break
                    key = code + (line.strip() if not hint else "")
                    if key not in seen:
                        seen.add(key)
                        out.append({"severity": sev, "code": code, "message": line.strip()[:300], "hint": hint,
                                    "source": "solver_log"})
                    break
        return out[:30]
