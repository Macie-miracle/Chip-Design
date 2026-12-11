"""Schematic -> connectivity -> SPICE netlist, with actionable diagnostics."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Optional

from .library import BUILTIN_MODELS, COMPONENT_KINDS, ports_of, prefix_of
from .schema import Analysis, Component, Design, ModelDef
from .units import UnitError, format_spice_number, parse_quantity


@dataclass
class Diagnostic:
    severity: str  # "error" | "warning" | "info"
    code: str
    message: str
    component: Optional[str] = None  # component id
    hint: str = ""
    net: Optional[str] = None        # board-level checks: affected net
    pin: Optional[str] = None        # board-level checks: affected pin label(s), e.g. "D4/A6"

    def as_dict(self) -> dict[str, Any]:
        return {k: v for k, v in self.__dict__.items() if v is not None or k in ("component",)}


@dataclass
class Netlist:
    text: str = ""
    nodes: list[str] = field(default_factory=list)       # non-ground node names
    branches: list[str] = field(default_factory=list)    # element names with branch currents
    elements: dict[str, str] = field(default_factory=dict)  # component id -> SPICE element name
    port_net: dict[str, str] = field(default_factory=dict)  # "cid.port" -> net
    models_used: list[dict[str, Any]] = field(default_factory=list)
    diagnostics: list[Diagnostic] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not any(d.severity == "error" for d in self.diagnostics)

    def vectors(self) -> list[str]:
        return [f"v({n})" for n in self.nodes] + [f"i({b})" for b in self.branches]


def port_position(c: Component, port: dict[str, Any]) -> tuple[int, int]:
    x, y = port["x"], port["y"]
    r = c.rotation % 360
    for _ in range(r // 90):
        x, y = -y, x  # 90° clockwise in a y-down frame
    return c.x + x, c.y + y


def _sanitize_node(name: str) -> str:
    s = re.sub(r"[^a-z0-9_]", "_", name.strip().lower())
    if s in ("", "gnd", "0"):
        return "0"
    if s[0].isdigit():
        s = "n" + s
    return s


def _board_signal(c: Component, port: str) -> Optional[str]:
    """Signal id when the port belongs to a board module (e.g. Leonardo SDA -> D2)."""
    if c.kind != "U":
        return None
    from .boards.parts import part
    p = part(c.part)
    if not p or p["category"] != "board":
        return None
    pin = next((q for q in p["ports"] if q["name"] == port), None)
    return pin.get("signal") if pin else None


class _UF:
    def __init__(self) -> None:
        self.p: dict[str, str] = {}

    def find(self, a: str) -> str:
        self.p.setdefault(a, a)
        while self.p[a] != a:
            self.p[a] = self.p[self.p[a]]
            a = self.p[a]
        return a

    def union(self, a: str, b: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.p[max(ra, rb)] = min(ra, rb)


def assign_refs(design: Design) -> None:
    """Fill empty refs with the next free index per prefix (in place)."""
    used = {c.ref for c in design.components if c.ref}
    for c in design.components:
        prefix = prefix_of(c)
        if c.ref or prefix is None:
            continue
        i = 1
        while f"{prefix}{i}" in used:
            i += 1
        c.ref = f"{prefix}{i}"
        used.add(c.ref)


def _model_lookup(design: Design, name: str) -> Optional[dict[str, Any]]:
    for m in design.models:
        if m.name == name:
            return m.model_dump()
    return BUILTIN_MODELS.get(name)


def model_card(m: dict[str, Any]) -> str:
    params = " ".join(f"{k}={v}" for k, v in m["params"].items() if str(v) != "")
    return f".model {m['name']} {m['type']}({params})"


def build_netlist(design: Design) -> Netlist:
    nl = Netlist()
    diag = nl.diagnostics
    comps = {c.id: c for c in design.components}

    # ---- duplicate ids/refs
    refs: dict[str, str] = {}
    for c in design.components:
        if c.kind in ("GND", "NET"):
            continue
        if not c.ref:
            diag.append(Diagnostic("error", "missing_ref", f"A {c.kind} has no reference designator.", c.id))
        elif c.ref.upper() in refs:
            diag.append(Diagnostic("error", "duplicate_ref", f"Reference {c.ref} is used twice.", c.id,
                                   "Rename one of them in the inspector."))
        refs[c.ref.upper()] = c.id

    # ---- connectivity
    uf = _UF()
    pos_map: dict[tuple[int, int], str] = {}
    for c in design.components:
        for p in ports_of(c):
            key = f"{c.id}.{p['name']}"
            uf.find(key)
            xy = port_position(c, p)
            if xy in pos_map:
                uf.union(key, pos_map[xy])
            else:
                pos_map[xy] = key
    from .boards.parts import part as _part
    for c in design.components:
        if c.kind != "U":
            continue
        pdef = _part(c.part)
        if pdef is None:
            diag.append(Diagnostic("error", "unknown_part", f"{c.ref or 'U'}: part {c.part!r} is not in the parts library.", c.id))
            continue
        for group in pdef["groups"]:  # aliases: several labels, one electrical signal
            for name in group[1:]:
                uf.union(f"{c.id}.{group[0]}", f"{c.id}.{name}")
    for w in design.wires:
        bad = False
        for end in (w.a, w.b):
            c = comps.get(end.component)
            if c is None or end.port not in {p["name"] for p in ports_of(c)}:
                diag.append(Diagnostic("error", "dangling_wire",
                                       f"Wire {w.id} refers to a missing port {end.component}.{end.port}.",
                                       hint="Delete the wire and redraw it."))
                bad = True
        if not bad:
            uf.union(f"{w.a.component}.{w.a.port}", f"{w.b.component}.{w.b.port}")

    groups: dict[str, list[str]] = {}
    for key in list(uf.p):
        groups.setdefault(uf.find(key), []).append(key)

    def ref_of(key: str) -> str:
        cid, port = key.split(".", 1)
        c = comps[cid]
        return f"{c.ref or c.kind}.{port}"

    net_of_group: dict[str, str] = {}
    used_names: set[str] = set()
    for root, members in sorted(groups.items(), key=lambda kv: sorted(ref_of(m) for m in kv[1])[0]):
        kinds = [comps[m.split(".")[0]] for m in members]
        if any(c.kind == "GND" for c in kinds):
            name = "0"
        else:
            labels = sorted({_sanitize_node(c.params.get("name", "")) for c in kinds if c.kind == "NET"})
            labels = [l for l in labels if l]
            if "0" in labels:
                name = "0"
            elif labels:
                name = labels[0]
                if len(labels) > 1:
                    diag.append(Diagnostic("warning", "label_conflict",
                                           f"Net has several labels {labels}; using '{name}'."))
            else:
                board_sigs = sorted({_board_signal(comps[m.split(".")[0]], m.split(".", 1)[1]) for m in members} - {None})
                if board_sigs:
                    name = board_sigs[0] if board_sigs[0] not in used_names else _sanitize_node("n_" + board_sigs[0])
                else:
                    first = sorted(ref_of(m) for m in members)[0]
                    name = _sanitize_node("n_" + first.replace(".", "_"))
        net_of_group[root] = name
        used_names.add(name)
    # Same label on separate groups means they are the same net (that's what labels are for).
    for key in uf.p:
        nl.port_net[key] = net_of_group[uf.find(key)]

    # ---- unconnected ports
    net_members: dict[str, list[str]] = {}
    for key, net in nl.port_net.items():
        net_members.setdefault(net, []).append(key)
    board_level = design.workflow != "circuit"
    for net, members in net_members.items():
        real = [m for m in members if comps[m.split(".")[0]].kind not in ("GND", "NET")]
        if net != "0" and len(real) == 1:
            c = comps[real[0].split(".")[0]]
            if c.kind == "U":
                pdef = _part(c.part)
                pin = next((p for p in (pdef or {}).get("ports", []) if p["name"] == real[0].split(".", 1)[1]), None)
                # Unused board, header and IC pins are normal; an unwired peripheral pin is worth a warning.
                if pdef and pdef["category"] == "peripheral" and pin and pin.get("type") != "nc":
                    diag.append(Diagnostic("warning", "unconnected_pin", f"{ref_of(real[0])} is not connected.", c.id,
                                           "Wire it to the board, or delete the part."))
                continue
            diag.append(Diagnostic("error", "unconnected_port",
                                   f"{ref_of(real[0])} is not connected to anything.", c.id,
                                   "Draw a wire from this terminal (W) or delete the component."))

    has_ground = any(c.kind == "GND" for c in design.components) or "0" in net_members
    if not has_ground and not board_level:
        diag.append(Diagnostic("error", "no_ground", "The circuit has no ground.",
                               hint="Place a Ground symbol (G) and connect it; SPICE needs reference node 0."))

    # ---- elements
    lines: list[str] = [f"* {design.name}", "* generated by Microelectronics Workbench (schematic-grid)"]
    models: dict[str, dict[str, Any]] = {}
    real_comps = [c for c in design.components if c.kind not in ("GND", "NET", "U")]
    if not real_comps and not board_level:
        diag.append(Diagnostic("error", "empty", "The schematic has no components.",
                               hint="Place parts from the toolbar, or open the RC example."))

    for c in sorted(real_comps, key=lambda c: c.ref):
        kind = COMPONENT_KINDS[c.kind]
        prefix = kind["prefix"]
        name = c.ref if c.ref.upper().startswith(prefix) else f"{prefix}{c.ref}"
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", name or "x"):
            diag.append(Diagnostic("error", "bad_ref", f"Reference {c.ref!r} has characters SPICE cannot use.", c.id))
            continue
        nl.elements[c.id] = name
        nodes = [nl.port_net.get(f"{c.id}.{p['name']}", "?") for p in kind["ports"]]

        def q(pname: str, required: bool = True) -> Optional[str]:
            spec = next(p for p in kind["params"] if p["name"] == pname)
            raw = c.params.get(pname, spec["default"] if required else "")
            if raw is None or str(raw).strip() == "":
                if required:
                    diag.append(Diagnostic("error", "missing_value", f"{c.ref}: {spec['label']} is empty.", c.id))
                return None
            try:
                unit = spec["unit"] if spec["unit"] not in ("text",) else None
                qty = parse_quantity(raw, unit if unit is not None else "")
                return qty.spice()
            except UnitError as e:
                diag.append(Diagnostic("error", "bad_unit", f"{c.ref}: {spec['label']}: {e}", c.id))
                return None

        line: Optional[str] = None
        if c.kind in ("R", "C", "L"):
            pname = {"R": "resistance", "C": "capacitance", "L": "inductance"}[c.kind]
            val = q(pname)
            if val is not None:
                if float(val) <= 0:
                    diag.append(Diagnostic("error", "nonpositive", f"{c.ref}: value must be greater than zero.", c.id))
                line = f"{name} {nodes[0]} {nodes[1]} {val}"
                if c.kind in ("C", "L"):
                    ic = q("ic", required=False)
                    if ic is not None:
                        line += f" IC={ic}"
            if c.kind == "L":
                nl.branches.append(name.lower())
        elif c.kind in ("D", "Q", "M"):
            mname = c.model or kind.get("default_model")
            m = _model_lookup(design, mname) if mname else None
            if m is None:
                diag.append(Diagnostic("error", "missing_model", f"{c.ref}: model {mname!r} is not in the library.", c.id,
                                       "Assign a model in Models and Libraries, or add a .model card."))
            elif m["type"].upper() not in kind["model_type"]:
                diag.append(Diagnostic("error", "incompatible_model",
                                       f"{c.ref}: model {mname} is type {m['type']}, but a {c.kind} needs {'/'.join(kind['model_type'])}.",
                                       c.id, "Pick a compatible model."))
            else:
                models[m["name"]] = m
            if c.kind == "M":
                w, l_ = q("w"), q("l")
                line = f"{name} {nodes[0]} {nodes[1]} {nodes[2]} {nodes[2]} {mname} W={w} L={l_}"
            else:
                line = f"{name} {' '.join(nodes)} {mname}"
        elif c.kind in ("V", "I"):
            dc = q("dc")
            acm = q("ac_mag", required=False)
            line = f"{name} {nodes[0]} {nodes[1]} DC {dc}"
            if acm is not None:
                line += f" AC {acm}"
            if c.kind == "V":
                wf = (c.params.get("waveform") or "none").strip().lower()
                if wf == "pulse":
                    vals = [q(k) for k in ("v1", "v2", "delay", "rise", "fall", "width", "period")]
                    if None not in vals:
                        line += f" PULSE({' '.join(vals)})"  # type: ignore[arg-type]
                elif wf == "sin":
                    vals = [q(k) for k in ("v1", "v2", "freq", "delay")]
                    if None not in vals:
                        line += f" SIN({' '.join(vals)})"  # type: ignore[arg-type]
                elif wf not in ("none", ""):
                    diag.append(Diagnostic("error", "bad_waveform", f"{c.ref}: waveform must be none, pulse or sin.", c.id))
                nl.branches.append(name.lower())
        if line:
            lines.append(line)

    for m in models.values():
        lines.append(model_card(m))
        nl.models_used.append({k: m.get(k) for k in ("name", "type", "source", "version", "license", "params")})

    # ---- DC path to ground (topological); board-level designs are checked by boards.checks instead
    if has_ground and nl.ok and not board_level:
        adj: dict[str, set[str]] = {}
        for c in real_comps:
            ns = {nl.port_net[f"{c.id}.{p['name']}"] for p in COMPONENT_KINDS[c.kind]["ports"]}
            for a in ns:
                adj.setdefault(a, set()).update(ns)
        seen, stack = {"0"}, ["0"]
        while stack:
            for nb in adj.get(stack.pop(), ()):
                if nb not in seen:
                    seen.add(nb)
                    stack.append(nb)
        for n in sorted(set(adj) - seen):
            diag.append(Diagnostic("error", "floating_net", f"Net {n} has no path to ground.",
                                   hint="Connect this part of the circuit to ground."))
        # DC path: capacitors and current sources do not conduct DC.
        dc_adj: dict[str, set[str]] = {}
        for c in real_comps:
            if c.kind in ("C", "I"):
                continue
            ns = {nl.port_net[f"{c.id}.{p['name']}"] for p in COMPONENT_KINDS[c.kind]["ports"]}
            for a in ns:
                dc_adj.setdefault(a, set()).update(ns)
        seen_dc, stack = {"0"}, ["0"]
        while stack:
            for nb in dc_adj.get(stack.pop(), ()):
                if nb not in seen_dc:
                    seen_dc.add(nb)
                    stack.append(nb)
        for n in sorted(seen - seen_dc):
            diag.append(Diagnostic("warning", "no_dc_path",
                                   f"Net {n} has no DC path to ground (only capacitors or current sources).",
                                   hint="The DC operating point is ill-defined there; add a large resistor (e.g. 1 GΩ) to ground."))

    nl.nodes = sorted(n for n in set(nl.port_net.values()) if n != "0" and n in {nl.port_net[f"{c.id}.{p['name']}"] for c in real_comps for p in COMPONENT_KINDS[c.kind]["ports"]})
    lines.append(".end")
    nl.text = "\n".join(lines) + "\n"
    return nl


def analysis_command(design: Design, nl: Netlist, a: Analysis) -> tuple[Optional[str], list[Diagnostic]]:
    """Return the ngspice control command for an analysis, or diagnostics."""
    d: list[Diagnostic] = []

    def val(field_name: str, unit: str, label: str, positive: bool = True) -> Optional[float]:
        raw = getattr(a, field_name)
        if raw is None or str(raw).strip() == "":
            d.append(Diagnostic("error", "missing_setting", f"{a.name or a.kind}: {label} is required."))
            return None
        try:
            v = parse_quantity(raw, unit).value
        except UnitError as e:
            d.append(Diagnostic("error", "bad_unit", f"{a.name or a.kind}: {label}: {e}"))
            return None
        if positive and v <= 0:
            d.append(Diagnostic("error", "nonpositive", f"{a.name or a.kind}: {label} must be greater than zero."))
            return None
        return v

    f = format_spice_number
    if a.kind == "op":
        return "op", d
    if a.kind == "dc":
        src = (a.source or "").strip()
        names = {v.lower(): v for v in nl.elements.values() if v[0].upper() in "VI"}
        if src.lower() not in names:
            d.append(Diagnostic("error", "bad_source", f"DC sweep source {src!r} is not a V or I source in the schematic.",
                                hint=f"Choose one of: {', '.join(names.values()) or 'none placed'}."))
            return None, d
        unit = "V" if src[0].upper() == "V" else "A"
        start, stop = val("start", unit, "Start", False), val("stop", unit, "Stop", False)
        step = val("step", unit, "Step")
        if None in (start, stop, step):
            return None, d
        if abs(stop - start) / step > 1e6:  # type: ignore[operator]
            d.append(Diagnostic("error", "too_many_points", "DC sweep would exceed 1,000,000 points."))
            return None, d
        return f"dc {names[src.lower()]} {f(start)} {f(stop)} {f(step)}", d
    if a.kind == "ac":
        fs, fe = val("fstart", "Hz", "Start frequency"), val("fstop", "Hz", "Stop frequency")
        pts = a.points or 0
        if pts <= 0:
            d.append(Diagnostic("error", "bad_points", "AC: points must be a positive integer."))
        if fs is not None and fe is not None and fe <= fs:
            d.append(Diagnostic("error", "bad_range", "AC: stop frequency must be above start frequency."))
        if d:
            return None, d
        return f"ac {a.sweep} {pts} {f(fs)} {f(fe)}", d  # type: ignore[arg-type]
    if a.kind == "tran":
        ts, te = val("tstep", "s", "Time step"), val("tstop", "s", "Stop time")
        tm = val("tmax", "s", "Max step") if a.tmax not in (None, "") else None
        if ts is not None and te is not None:
            if te <= ts:
                d.append(Diagnostic("error", "bad_range", "Transient: stop time must exceed the time step."))
            elif te / ts > 5e6:
                d.append(Diagnostic("error", "too_many_points", "Transient: more than 5,000,000 output points; increase the step."))
        if d:
            return None, d
        cmd = f"tran {f(ts)} {f(te)}"  # type: ignore[arg-type]
        if tm is not None:
            cmd += f" 0 {f(tm)}"
        return cmd, d
    d.append(Diagnostic("error", "unsupported_analysis", f"Analysis {a.kind!r} is not supported by this adapter."))
    return None, d


def run_deck(design: Design, nl: Netlist, a: Analysis, cmd: str, raw_name: str = "results.raw") -> str:
    body = nl.text.rsplit(".end", 1)[0].rstrip("\n")
    opts = []
    if a.reltol:
        opts.append(f".options reltol={a.reltol}")
    temp = parse_quantity(a.temperature or "27", "°C").value
    opts.append(f".temp {format_spice_number(temp)}")
    vecs = " ".join(nl.vectors())
    return (
        f"{body}\n" + "\n".join(opts) + "\n"
        ".control\n"
        "set filetype=ascii\n"
        f"{cmd}\n"
        f"write {raw_name} {vecs}\n"
        ".endc\n"
        ".end\n"
    )
