"""Board-level electrical checks and pin-function assignment.

Works on the schematic connectivity from netlist.build_netlist (so a schematic edit
is reflected immediately) and on the shared pin definition in leonardo.py.

Each issue names the affected component, net and pin label so the UI can link it.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from ..netlist import Diagnostic, Netlist, build_netlist
from ..schema import Component, Design
from . import leonardo as L
from .parts import part

GROUND_NETS = {"0", "GND"}


@dataclass
class Use:
    signal: str
    label: str
    function: str
    component: str          # peripheral (or module, for explicit assignments) component id
    pin: str
    role: str
    net: str
    explicit: bool = False

    def as_dict(self) -> dict[str, Any]:
        return dict(self.__dict__)


@dataclass
class BoardReport:
    diagnostics: list[Diagnostic] = field(default_factory=list)
    uses: list[Use] = field(default_factory=list)
    module: Optional[str] = None
    signal_nets: dict[str, str] = field(default_factory=dict)   # signal id -> net
    label_ports: dict[str, str] = field(default_factory=dict)   # label -> "cid.port" of the module

    def as_dict(self) -> dict[str, Any]:
        return {"diagnostics": [d.as_dict() for d in self.diagnostics], "uses": [u.as_dict() for u in self.uses],
                "module": self.module, "signal_nets": self.signal_nets, "label_ports": self.label_ports}


def _compatible(fns: set[str]) -> bool:
    if len(fns) <= 1:
        return True
    return any(fns <= group for group in L.COMPATIBLE)


def _pin_def(c: Component, port: str) -> Optional[dict[str, Any]]:
    p = part(c.part) if c.kind == "U" else None
    if not p:
        return None
    return next((q for q in p["ports"] if q["name"] == port), None)


def analyze(design: Design, nl: Optional[Netlist] = None) -> BoardReport:
    nl = nl or build_netlist(design)
    rep = BoardReport()
    diag = rep.diagnostics
    comps = {c.id: c for c in design.components}
    nets: dict[str, list[str]] = {}
    for key, net in nl.port_net.items():
        nets.setdefault(net, []).append(key)

    def ref(cid: str) -> str:
        c = comps[cid]
        return c.ref or c.kind

    modules = [c for c in design.components if c.kind == "U" and (part(c.part) or {}).get("category") == "board"]
    module = modules[0] if modules else None
    if len(modules) > 1:
        diag.append(Diagnostic("warning", "several_boards", "More than one Arduino board is placed; checks and the sketch use "
                               f"{modules[0].ref}.", modules[1].id))
    rep.module = module.id if module else None

    # ---- classify every pin on every net
    def is_ground(key: str) -> bool:
        cid, port = key.split(".", 1)
        c = comps[cid]
        if c.kind == "GND":
            return True
        pd = _pin_def(c, port)
        return bool(pd and pd.get("type") == "ground")

    def module_signal(key: str) -> Optional[str]:
        cid, port = key.split(".", 1)
        if not module or cid != module.id:
            return None
        return L.LABEL_TO_SIGNAL.get(port)

    if module:
        for sp in L.symbol_ports():
            k = f"{module.id}.{sp['name']}"
            rep.label_ports[sp["name"]] = k
            if k in nl.port_net:
                rep.signal_nets[sp["signal"]] = nl.port_net[k]

    # ---- power-to-ground shorts and rail-to-rail shorts
    for net, members in nets.items():
        grounds = [m for m in members if is_ground(m)]
        rails = sorted({s for m in members if (s := module_signal(m)) and L.SIGNAL_BY_ID[s]["kind"] == "power"})
        sources = [m for m in members if (pd := _pin_def(comps[m.split(".")[0]], m.split(".", 1)[1])) and pd.get("type") == "power_out"
                   and not module_signal(m)]
        if grounds and (rails or sources):
            what = ", ".join(rails) if rails else ", ".join(f"{ref(m.split('.')[0])}.{m.split('.', 1)[1]}" for m in sources)
            cid = (rails and module.id) or sources[0].split(".")[0]
            diag.append(Diagnostic("error", "power_ground_short", f"Short circuit: {what} is connected to ground on net {net}.",
                                   cid, "Remove the wire that joins the supply to GND.", net=net, pin="/".join(rails) or None))
        if len(rails) > 1:
            diag.append(Diagnostic("error", "rail_short", f"Supply rails {' and '.join(rails)} are wired together on net {net}.",
                                   module.id if module else None, "Each supply pin must stay on its own net.", net=net,
                                   pin="/".join(rails)))
        if net not in GROUND_NETS and len({m.split(".")[0] for m in sources}) > 1:
            diag.append(Diagnostic("warning", "supply_conflict", f"Net {net} has more than one supply output: "
                                   + ", ".join(f"{ref(m.split('.')[0])}.{m.split('.', 1)[1]}" for m in sources) + ".",
                                   sources[0].split(".")[0], "Check that the supplies are meant to be paralleled.", net=net))

    if not module:
        return rep

    # ---- pin-function uses: explicit assignments, then inferred from wired peripherals
    wired: dict[str, set[str]] = {}
    for w in design.wires:
        a, b = f"{w.a.component}.{w.a.port}", f"{w.b.component}.{w.b.port}"
        wired.setdefault(a, set()).add(b)
        wired.setdefault(b, set()).add(a)

    for k, v in module.params.items():
        if k.startswith("fn:") and v:
            lab = k[3:]
            sig = L.LABEL_TO_SIGNAL.get(lab)
            if not sig:
                diag.append(Diagnostic("error", "unknown_pin", f"{module.ref}: {lab} is not a Leonardo pin.", module.id, pin=lab))
                continue
            if v not in L.FUNCTIONS:
                diag.append(Diagnostic("error", "unknown_function", f"{module.ref}: {lab}: unknown function {v!r}.", module.id, pin=lab))
                continue
            rep.uses.append(Use(sig, lab, v, module.id, lab, "assignment", nl.port_net.get(f"{module.id}.{lab}", ""), True))

    def module_labels_on(net: str) -> list[str]:
        return [m.split(".", 1)[1] for m in nets.get(net, []) if m.split(".")[0] == module.id]

    def through_resistor(key: str) -> list[str]:
        """Peripheral pins reached from a module net through one series resistor."""
        out = []
        net = nl.port_net[key]
        for m in nets[net]:
            c = comps[m.split(".")[0]]
            if c.kind == "R":
                other = [x for x in (f"{c.id}.p", f"{c.id}.n") if x != m]
                if other:
                    out += [x for x in nets.get(nl.port_net.get(other[0], ""), []) if x != other[0]]
        return out

    io_nets = {net for lab, k in rep.label_ports.items() if (net := nl.port_net.get(k))
               and L.SIGNAL_BY_ID[L.LABEL_TO_SIGNAL[lab]]["kind"] == "io"}
    for net in sorted(io_nets):
        labels = [lab for lab in module_labels_on(net) if L.SIGNAL_BY_ID[L.LABEL_TO_SIGNAL[lab]]["kind"] == "io"]
        candidates = [m for m in nets[net] if m.split(".")[0] != module.id]
        for k in list(candidates):
            candidates += through_resistor(k)
        seen: set[str] = set()
        for k in candidates:
            if k in seen:
                continue
            seen.add(k)
            cid, port = k.split(".", 1)
            pd = _pin_def(comps[cid], port)
            if not pd or not pd.get("requires"):
                continue
            pdef = part(comps[cid].part) or {}
            direct = [x.split(".", 1)[1] for x in wired.get(k, ()) if x.split(".")[0] == module.id and x.split(".", 1)[1] in labels]
            # A pin wired straight to several board pins drives (or reads) each of them; otherwise pick the best label.
            targets: list[list[str]] = []
            seen_sig: set[str] = set()
            for lab in direct:
                if L.LABEL_TO_SIGNAL[lab] not in seen_sig:
                    seen_sig.add(L.LABEL_TO_SIGNAL[lab])
                    targets.append([lab] + [x for x in labels if x != lab and L.LABEL_TO_SIGNAL[x] == L.LABEL_TO_SIGNAL[lab]])
            if not targets:
                targets = [labels]
            for order in targets:
                chosen = None
                for lab in order:
                    offered = L.SIGNAL_BY_ID[L.LABEL_TO_SIGNAL[lab]]["labels"][lab]
                    fn = next((f for f in pd["requires"] if f in offered), None)
                    if fn:
                        chosen = (lab, fn)
                        break
                if chosen is None:
                    lab = order[0]
                    need = " or ".join(L.FUNCTIONS[f] for f in pd["requires"])
                    diag.append(Diagnostic("error", "function_unsupported",
                                           f"{ref(cid)}.{pd['label']} needs {need}, but {lab} does not offer it.", cid,
                                           _suggest(pd["requires"]), net=net, pin=lab))
                    continue
                lab, fn = chosen
                if order[0] != lab and order[0] in direct:
                    diag.append(Diagnostic("info", "alias_used", f"{ref(cid)}.{pd['label']} is wired to {order[0]}; "
                                           f"the sketch uses its alias {lab} for {L.FUNCTIONS[fn]}.", cid, net=net, pin=lab))
                rep.uses.append(Use(L.LABEL_TO_SIGNAL[lab], lab, fn, cid, port, pdef.get("role", ""), net))

    # ---- conflicts on one signal (aliases included)
    by_signal: dict[str, list[Use]] = {}
    for u in rep.uses:
        by_signal.setdefault(u.signal, []).append(u)
    for sig, uses in sorted(by_signal.items()):
        fns = {u.function for u in uses}
        if not _compatible(fns):
            labels = sorted({u.label for u in uses}, key=lambda x: (len(x), x))
            parts_txt = "; ".join(f"{L.FUNCTIONS[u.function].lower()} via {u.label} ({ref(u.component)})" for u in uses)
            s = L.SIGNAL_BY_ID[sig]
            all_labels = "/".join(s["labels"])
            code = "alias_conflict" if len(labels) > 1 else "function_conflict"
            diag.append(Diagnostic("error", code,
                                   f"Pin conflict on {all_labels} ({s['mcu_port']}): {parts_txt}. One pin cannot do both.",
                                   uses[-1].component, "Move one of the peripherals to a free pin.",
                                   net=rep.signal_nets.get(sig), pin=all_labels))

    # ---- conflicting outputs and shorted I/O
    for net, members in nets.items():
        sigs = sorted({s for m in members if (s := module_signal(m)) and L.SIGNAL_BY_ID[s]["kind"] == "io"})
        out_sigs = sorted({u.signal for u in rep.uses if u.signal in sigs and u.function in L.OUTPUT_FUNCTIONS})
        periph_out = [m for m in members if (pd := _pin_def(comps[m.split(".")[0]], m.split(".", 1)[1]))
                      and pd.get("type") == "output" and m.split(".")[0] != module.id]
        drivers = len(out_sigs) + len(periph_out)
        if drivers > 1:
            names = out_sigs + [f"{ref(m.split('.')[0])}.{m.split('.', 1)[1]}" for m in periph_out]
            diag.append(Diagnostic("error", "output_conflict", f"Conflicting outputs on net {net}: {', '.join(names)} all drive it.",
                                   (periph_out[0].split(".")[0] if periph_out else module.id),
                                   "Only one output may drive a net.", net=net, pin="/".join(out_sigs) or None))
        elif len(sigs) > 1:
            diag.append(Diagnostic("warning", "pins_shorted", f"Pins {' and '.join(sigs)} are wired together on net {net}.",
                                   module.id, "Two I/O pins on one net can fight if either is set as an output.", net=net,
                                   pin="/".join(sigs)))
        if sigs and (net in GROUND_NETS or any(module_signal(m) in ("5V", "3V3", "VIN") for m in members)):
            diag.append(Diagnostic("error" if out_sigs else "warning", "io_on_supply",
                                   f"I/O pin {', '.join(sigs)} is wired straight to a supply or ground (net {net}).",
                                   module.id, "Use a resistor or wire the peripheral pin instead.", net=net, pin="/".join(sigs)))

    # ---- voltage ratings
    rail_of_net: dict[str, float] = {}
    for net, members in nets.items():
        for m in members:
            s = module_signal(m)
            if s and L.SIGNAL_BY_ID[s].get("voltage") is not None and L.SIGNAL_BY_ID[s]["kind"] == "power":
                rail_of_net[net] = L.SIGNAL_BY_ID[s]["voltage"]
    logic_v = L.SPECS["logic_voltage"]
    for c in design.components:
        pdef = part(c.part) if c.kind == "U" else None
        if not pdef or pdef["category"] != "peripheral":
            continue
        r = pdef["ratings"]
        for pin in pdef["ports"]:
            key = f"{c.id}.{pin['name']}"
            net = nl.port_net.get(key)
            if net is None:
                continue
            if pin["type"] == "power_in" and net in rail_of_net:
                v = rail_of_net[net]
                if "vcc_max" in r and v > r["vcc_max"]:
                    diag.append(Diagnostic("error", "voltage_mismatch",
                                           f"{c.ref}.{pin['label']} is rated {r['vcc_max']:g} V maximum but is on the {v:g} V rail (net {net}).",
                                           c.id, "Power it from 3V3, or use a 5 V-tolerant breakout.", net=net, pin=pin["label"]))
                elif "vcc_min" in r and v < r["vcc_min"]:
                    diag.append(Diagnostic("warning", "undervoltage",
                                           f"{c.ref}.{pin['label']} needs at least {r['vcc_min']:g} V but is on the {v:g} V rail (net {net}).",
                                           c.id, "Power it from 5V.", net=net, pin=pin["label"]))
            if pin["type"] == "power_in" and net in GROUND_NETS:
                diag.append(Diagnostic("error", "supply_on_ground", f"{c.ref}.{pin['label']} (supply) is wired to ground.",
                                       c.id, net=net, pin=pin["label"]))
            if pin["type"] == "ground" and net not in GROUND_NETS and len(nets.get(net, [])) > 1:
                diag.append(Diagnostic("warning", "ground_not_ground", f"{c.ref}.{pin['label']} should go to GND but is on net {net}.",
                                       c.id, net=net, pin=pin["label"]))
            if pin["type"] in ("io", "input", "output") and net in io_nets and "logic_max" in r and logic_v > r["logic_max"]:
                diag.append(Diagnostic("error", "voltage_mismatch",
                                       f"{c.ref}.{pin['label']} is rated {r['logic_max']:g} V maximum, but Leonardo I/O is {logic_v:g} V logic "
                                       f"(net {net}).", c.id, "Add a level shifter or use a 5 V-tolerant part.", net=net, pin=pin["label"]))

    # ---- protocol notes
    fns = {u.function for u in rep.uses}
    if ("i2c_sda" in fns) != ("i2c_scl" in fns):
        diag.append(Diagnostic("warning", "i2c_incomplete", "An I²C device has only one of SDA (D2) and SCL (D3) connected.",
                               module.id, pin="SDA/SCL"))
    addrs: dict[int, list[str]] = {}
    for c in design.components:
        pdef = part(c.part) if c.kind == "U" else None
        if pdef and pdef["role"] == "i2c" and "i2c_address" in pdef["ratings"]:
            addrs.setdefault(int(pdef["ratings"]["i2c_address"]), []).append(c.ref)
    for a, refs in addrs.items():
        if len(refs) > 1:
            diag.append(Diagnostic("warning", "i2c_address_clash", f"{', '.join(refs)} share I²C address 0x{a:02X}.", None))
    if fns & {"uart_rx", "uart_tx"}:
        diag.append(Diagnostic("info", "serial1", "D0/D1 are Serial1 (hardware UART). USB Serial stays free for the Serial Monitor.",
                               module.id, pin="D0/D1"))
    return rep


def _suggest(requires: list[str]) -> str:
    opts = []
    for f in requires:
        labs = [lab for s in L.SIGNALS for lab, fn in s["labels"].items() if f in fn]
        if labs:
            opts.append(f"{L.FUNCTIONS[f]}: {', '.join(labs[:10])}")
    return "Pins that offer it — " + "; ".join(opts) if opts else ""
