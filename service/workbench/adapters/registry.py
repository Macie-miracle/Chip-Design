"""Solver adapter registry and workspace capability matrix."""
from __future__ import annotations

import shutil
from typing import Any

from .base import AdapterInfo
from .ngspice import NgspiceAdapter

NGSPICE = NgspiceAdapter()


def _planned(id_: str, name: str, domain: str, binary: str | None, phase: int, analyses: list[str],
             homepage: str) -> AdapterInfo:
    path = shutil.which(binary) if binary else None
    if path:
        reason = (f"{name} was found at {path}, but its adapter is planned for Phase {phase} and has not "
                  f"passed an end-to-end run yet, so it stays disabled.")
    else:
        reason = f"{name} adapter is planned for Phase {phase}. {name} is not installed on this machine."
    return AdapterInfo(id=id_, name=name, domain=domain, available=False, path=path or "",
                       reason=reason, analyses=analyses, homepage=homepage)


def adapters() -> list[AdapterInfo]:
    return [
        NGSPICE.info(),
        _planned("xyce", "Xyce", "circuit", "Xyce", 4, ["op", "dc", "ac", "tran"], "https://xyce.sandia.gov/"),
        _planned("devsim", "DEVSIM", "device", None, 2, ["poisson", "drift-diffusion", "iv"], "https://devsim.org/"),
        _planned("kicad", "KiCad interchange", "pcb", "kicad-cli", 2, ["import", "export"], "https://www.kicad.org/"),
        _planned("verilator", "Verilator", "digital", "verilator", 3, ["rtl-sim"], "https://www.veripool.org/verilator/"),
        _planned("yosys", "Yosys", "digital", "yosys", 3, ["synthesis"], "https://yosyshq.net/yosys/"),
        _planned("openroad", "OpenROAD/OpenSTA", "digital", "openroad", 3, ["pnr", "sta"], "https://theopenroadproject.org/"),
        _planned("klayout", "KLayout", "layout", "klayout", 3, ["gds-view", "drc"], "https://www.klayout.de/"),
        _planned("spike", "Spike", "processor", "spike", 3, ["isa-sim"], "https://github.com/riscv-software-src/riscv-isa-sim"),
        _planned("gem5", "gem5", "processor", "gem5.opt", 4, ["arch-sim"], "https://www.gem5.org/"),
    ]


WORKSPACES: list[dict[str, Any]] = [
    {"id": "circuit", "label": "Components and circuits", "phase": 1, "adapters": ["ngspice"]},
    {"id": "device", "label": "Semiconductor devices", "phase": 2, "adapters": ["devsim"]},
    {"id": "pcb", "label": "PCB and motherboard", "phase": 2, "adapters": ["kicad"]},
    {"id": "digital", "label": "Digital chip and SoC", "phase": 3, "adapters": ["verilator", "yosys", "openroad", "klayout"]},
    {"id": "processor", "label": "Microprocessor (RV32I)", "phase": 3, "adapters": ["verilator", "spike", "gem5"]},
    {"id": "analog_ic", "label": "Analog and mixed-signal IC", "phase": 4, "adapters": ["klayout"]},
    {"id": "chiplet", "label": "Chiplets and advanced packages", "phase": 4, "adapters": []},
]


def capabilities() -> dict[str, Any]:
    ads = adapters()
    by_id = {a.id: a for a in ads}
    ws = []
    for w in WORKSPACES:
        enabled = w["id"] == "circuit" and by_id["ngspice"].available
        if enabled:
            reason = ""
        elif w["id"] == "circuit":
            reason = by_id["ngspice"].reason
        else:
            reason = f"Planned for Phase {w['phase']}. Not enabled until a real end-to-end run passes."
        ws.append({**w, "available": enabled, "reason": reason})
    return {"adapters": [a.as_dict() for a in ads], "workspaces": ws}
