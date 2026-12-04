"""Versioned design schema (circuit domain).

Coordinate frame: "schematic-grid" — integer grid units (UI draws 1 unit = 10 px),
origin top-left, +x right, +y down. Rotation is clockwise in degrees.

Kept intentionally small: Phase 1 only has the circuit domain. Device meshes,
PCB geometry and HDL will be separate linked artifacts, not fields here.
"""
from __future__ import annotations

import re
import uuid
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

SCHEMA_VERSION = "1.0.0"
COORDINATE_FRAME = "schematic-grid"


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Component(Strict):
    id: str
    kind: Literal["R", "C", "L", "D", "Q", "M", "V", "I", "GND", "NET"]
    ref: str = ""
    x: int = 0
    y: int = 0
    rotation: Literal[0, 90, 180, 270] = 0
    params: dict[str, str] = Field(default_factory=dict)
    ratings: dict[str, str] = Field(default_factory=dict)
    model: Optional[str] = None


class PortRef(Strict):
    component: str
    port: str


class Wire(Strict):
    id: str
    a: PortRef
    b: PortRef


class ModelDef(Strict):
    """A user-entered or imported SPICE .model card."""
    name: str
    type: str
    params: dict[str, str] = Field(default_factory=dict)
    source: str = "User-entered"
    version: str = "1"
    license: str = "User supplied"
    description: str = ""

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.\-]*", v):
            raise ValueError("Model names may contain letters, digits, _ . - and must not start with a digit")
        return v


class Expected(Strict):
    value: float
    tolerance_pct: float = 2.0
    source: str = ""


class Measurement(Strict):
    id: str
    kind: Literal["f_3db", "f_peak", "t_fraction", "value_at", "max", "min", "final"]
    signal: str
    fraction: Optional[float] = None   # t_fraction: e.g. 0.632 for one time constant
    t0: Optional[float] = None         # t_fraction: time of the step edge
    at: Optional[float] = None         # value_at: x position
    label: str = ""
    expected: Optional[Expected] = None


class Analysis(Strict):
    id: str
    name: str = ""
    kind: Literal["op", "dc", "ac", "tran"]
    # dc
    source: Optional[str] = None
    start: Optional[str] = None
    stop: Optional[str] = None
    step: Optional[str] = None
    # ac
    sweep: Literal["dec", "oct", "lin"] = "dec"
    points: Optional[int] = None
    fstart: Optional[str] = None
    fstop: Optional[str] = None
    # tran
    tstep: Optional[str] = None
    tstop: Optional[str] = None
    tmax: Optional[str] = None
    # options
    temperature: str = "27"
    reltol: Optional[float] = None
    timeout_s: float = 60.0
    measurements: list[Measurement] = Field(default_factory=list)


class Design(Strict):
    schema_version: str = SCHEMA_VERSION
    coordinate_frame: str = COORDINATE_FRAME
    name: str = "Untitled"
    workflow: Literal["circuit"] = "circuit"
    components: list[Component] = Field(default_factory=list)
    wires: list[Wire] = Field(default_factory=list)
    models: list[ModelDef] = Field(default_factory=list)
    analyses: list[Analysis] = Field(default_factory=list)
    notes: str = ""


MIGRATIONS: dict[str, Any] = {
    # "0.9.0": migrate_0_9_to_1_0,  — add entries as the schema evolves.
}


def load_design(data: dict[str, Any]) -> Design:
    """Validate and migrate a design dict to the current schema."""
    version = data.get("schema_version", SCHEMA_VERSION)
    while version != SCHEMA_VERSION:
        fn = MIGRATIONS.get(version)
        if fn is None:
            raise ValueError(
                f"Design schema {version} is not supported by this build (current {SCHEMA_VERSION})."
            )
        data = fn(data)
        version = data["schema_version"]
    return Design.model_validate(data)


def design_json_schema() -> dict[str, Any]:
    return Design.model_json_schema()
