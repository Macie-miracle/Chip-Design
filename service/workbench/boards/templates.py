"""Project templates: Arduino Leonardo module project and Leonardo-compatible PCB."""
from __future__ import annotations

from typing import Any, Optional

from ..schema import (BoardSettings, Component, Design, PcbFootprint, PcbHole, PcbLayout, PortRef, Sketch, Wire,
                      new_id)
from . import leonardo as L
from .parts import part

TEMPLATES = {
    "leonardo_module": "Arduino Leonardo module: wire sensors, displays and buttons to a ready-made Leonardo; "
                       "PCB view gives a shield/carrier footprint.",
    "leonardo_pcb": "Leonardo-compatible PCB: editable ATmega32U4 reference design (16 MHz, USB, power, reset, ICSP, "
                    "R3 headers) on the Leonardo outline.",
}


def outline_mm() -> list[list[float]]:
    return [[L.mil_to_mm(x), L.mil_to_mm(y)] for x, y in L.OUTLINE_MIL]


def _u(pid: str, ref: str, x: int, y: int, rotation: int = 0, **params: str) -> Component:
    return Component(id=new_id("cmp"), kind="U", part=pid, ref=ref, x=x, y=y, rotation=rotation, params=dict(params))


def leonardo_module(name: str = "Leonardo project") -> Design:
    mod = _u("ARDUINO_LEONARDO", "A1", 0, 0)
    pcb = PcbLayout(outline=outline_mm(), footprints=[PcbFootprint(component=mod.id, footprint="LEONARDO-SHIELD", locked=True)])
    return Design(name=name, workflow="arduino_module", board=BoardSettings(board="leonardo", mode="module"),
                  components=[mod], pcb=pcb, sketch=Sketch(),
                  notes="Arduino Leonardo module project. Wire peripherals to the board's header pins; the PCB tab is a "
                        "shield/carrier board on the Leonardo outline. " + L.LICENSE)


# ------------------------------------------------------------------ helpers for building module projects
def add_part(d: Design, pid: str, ref: str, x: int, y: int) -> Component:
    c = _u(pid, ref, x, y)
    d.components.append(c)
    return c


def wire(d: Design, a: Component, ap: str, b: Component, bp: str) -> None:
    d.wires.append(Wire(id=new_id("wir"), a=PortRef(component=a.id, port=ap), b=PortRef(component=b.id, port=bp)))


def add_resistor(d: Design, ref: str, x: int, y: int, value: str) -> Component:
    c = Component(id=new_id("cmp"), kind="R", ref=ref, x=x, y=y, params={"resistance": value, "footprint": "R_0603"})
    d.components.append(c)
    return c


# ------------------------------------------------------------------ reference design
def _net_name(sig: str) -> str:
    return {"5V": "P5V", "3V3": "P3V3"}.get(sig, sig)


class _Builder:
    def __init__(self, d: Design) -> None:
        self.d = d

    def label(self, x: int, y: int, net: str) -> None:
        self.d.components.append(Component(id=new_id("net"), kind="NET", x=x, y=y, params={"name": net}))

    def part(self, pid: str, ref: str, x: int, y: int, nets: dict[str, str], rotation: int = 0) -> Component:
        c = _u(pid, ref, x, y, rotation)
        self.d.components.append(c)
        pdef = part(pid)
        assert pdef
        for p in pdef["ports"]:
            net = nets.get(p["name"])
            if net:
                px, py = p["x"], p["y"]
                for _ in range(rotation // 90):
                    px, py = -py, px
                self.label(x + px, y + py, net)
        return c

    def two(self, kind: str, ref: str, x: int, y: int, value: str, a: str, b: str, footprint: str) -> Component:
        key = {"R": "resistance", "C": "capacitance"}[kind]
        c = Component(id=new_id("cmp"), kind=kind, ref=ref, x=x, y=y, params={key: value, "footprint": footprint})
        self.d.components.append(c)
        self.label(x - 3, y, a)
        self.label(x + 3, y, b)
        return c


def leonardo_pcb(name: str = "Leonardo-compatible board") -> Design:
    d = Design(name=name, workflow="arduino_pcb", board=BoardSettings(board="leonardo", mode="pcb"), sketch=Sketch(),
               notes="Leonardo-compatible ATmega32U4 board based on Arduino's open Leonardo Rev3 reference design "
                     f"(CC BY-SA 4.0). {L.SCHEMATIC_STATUS[1]} {L.GEOMETRY_STATUS[1]}")
    b = _Builder(d)
    GND = "GND"
    # MCU: every I/O pin goes to the net of its Leonardo signal, straight from the shared pin definition.
    mcu_nets: dict[str, str] = {}
    for s in L.SIGNALS:
        mcu_nets[str(s["mcu_pin"])] = _net_name(s["id"])
    mcu_nets.update({"2": "P5V", "14": "P5V", "34": "P5V", "24": "P5V", "44": "P5V", "5": GND, "15": GND, "23": GND, "35": GND,
                     "43": GND, "3": "UDM", "4": "UDP", "6": "UCAP", "7": "USBVCC", "8": "RXLED", "22": "TXLED",
                     "13": "RESET", "16": "XTAL2", "17": "XTAL1", "33": "HWB", "42": "AREF"})
    comps: dict[str, Component] = {}
    comps["U1"] = b.part("ATMEGA32U4_AU", "U1", 0, 0, mcu_nets)
    # clock
    comps["Y1"] = b.part("XTAL_16MHZ", "Y1", -40, -30, {"1": "XTAL1", "3": "XTAL2", "GND": GND})
    b.two("C", "C1", -50, -22, "22p", "XTAL1", GND, "C_0603")
    b.two("C", "C2", -30, -22, "22p", "XTAL2", GND, "C_0603")
    # decoupling
    b.two("C", "C3", -50, -12, "100n", "P5V", GND, "C_0603")
    b.two("C", "C4", -50, -6, "100n", "P5V", GND, "C_0603")
    b.two("C", "C5", -50, 0, "100n", "P5V", GND, "C_0603")
    b.two("C", "C6", -50, 6, "100n", "P5V", GND, "C_0603")
    b.two("C", "C7", -50, 12, "1u", "UCAP", GND, "C_0603")
    b.two("C", "C8", -50, 18, "100n", "AREF", GND, "C_0603")
    # reset and HWB
    b.two("R", "R1", -36, -6, "10k", "RESET", "P5V", "R_0603")
    comps["SW1"] = b.part("PUSHBUTTON", "SW1", -36, 0, {"1": "RESET", "2": GND})
    b.two("R", "R2", -36, 6, "10k", "HWB", GND, "R_0603")
    # USB
    comps["J1"] = b.part("USB_MICRO_B", "J1", -90, -30, {"VBUS": "USB_VBUS", "D-": "USB_DM", "D+": "USB_DP", "GND": GND, "SHIELD": GND})
    comps["F1"] = b.part("POLYFUSE_500MA", "F1", -70, -40, {"1": "USB_VBUS", "2": "USBVCC"})
    b.two("R", "R3", -70, -32, "22", "USB_DM", "UDM", "R_0603")
    b.two("R", "R4", -70, -26, "22", "USB_DP", "UDP", "R_0603")
    comps["Z1"] = b.part("VARISTOR_05", "Z1", -70, -18, {"1": "USB_DM", "2": GND})
    comps["Z2"] = b.part("VARISTOR_05", "Z2", -70, -12, {"1": "USB_DP", "2": GND})
    # external power
    comps["J2"] = b.part("DC_JACK", "J2", -90, 10, {"1": "JACK_IN", "2": GND, "3": GND})
    comps["D1"] = b.part("DIODE_M7", "D1", -70, 6, {"A": "JACK_IN", "K": "VIN"})
    comps["U2"] = b.part("NCP1117_5V", "U2", -70, 18, {"IN": "VIN", "GND": GND, "OUT": "P5V"})
    b.two("C", "C9", -90, 26, "47u", "VIN", GND, "CP_1206")
    b.two("C", "C10", -60, 30, "47u", "P5V", GND, "CP_1206")
    comps["U3"] = b.part("LP2985_33", "U3", -70, 40, {"IN": "P5V", "EN": "P5V", "GND": GND, "BYP": "BYP", "OUT": "P3V3"})
    b.two("C", "C11", -90, 40, "1u", "P5V", GND, "C_0603")
    b.two("C", "C12", -55, 46, "10n", "BYP", GND, "C_0603")
    b.two("C", "C13", -55, 40, "1u", "P3V3", GND, "C_0603")
    # automatic USB / external power selection and L LED buffer
    comps["U4"] = b.part("LMV358", "U4", 40, 40, {"IN1+": "VIN_DIV", "IN1-": "P3V3", "OUT1": "GATE_CMD", "V+": "P5V", "V-": GND,
                                                  "IN2+": "D13", "IN2-": "LED_L_DRV", "OUT2": "LED_L_DRV"})
    b.two("R", "R5", 20, 34, "10k", "VIN", "VIN_DIV", "R_0603")
    b.two("R", "R6", 20, 40, "10k", "VIN_DIV", GND, "R_0603")
    b.two("C", "C14", 20, 46, "100n", "P5V", GND, "C_0603")
    comps["T1"] = b.part("FDN340P", "T1", 64, 40, {"G": "GATE_CMD", "S": "P5V", "D": "USBVCC"})
    # LEDs (TX/RX are active-low, driven by the MCU)
    b.two("R", "R7", 20, 54, "1k", "LED_L_DRV", "L_A", "R_0603")
    comps["LED_L"] = b.part("LED", "LED1", 34, 54, {"a": "L_A", "k": GND})
    b.two("R", "R8", 20, 60, "1k", "P5V", "TX_A", "R_0603")
    comps["LED_TX"] = b.part("LED", "LED2", 34, 60, {"a": "TX_A", "k": "TXLED"})
    b.two("R", "R9", 20, 66, "1k", "P5V", "RX_A", "R_0603")
    comps["LED_RX"] = b.part("LED", "LED3", 34, 66, {"a": "RX_A", "k": "RXLED"})
    b.two("R", "R10", 20, 72, "1k", "P5V", "ON_A", "R_0603")
    comps["LED_ON"] = b.part("LED", "LED4", 34, 72, {"a": "ON_A", "k": GND})
    # headers at the R3 positions; each pin takes the net of its signal (SDA/SCL positions join D2/D3)
    hx = 60
    for i, h in enumerate(L.HEADERS):
        nets = {}
        for p in h["pins"]:
            if p["label"]:
                nets[str(p["pin"])] = _net_name(L.LABEL_TO_SIGNAL[p["label"]])
        ref = f"J{3 + i}"
        comps[ref] = b.part(f"LEO_{h['id']}", ref, hx + 20 * (i % 3), -30 + 30 * (i // 3), nets)

    for c in d.components:
        if c.kind == "U" and c.part and c.part.startswith("LEO_"):
            c.params["note"] = "Keep at the R3 position for shield compatibility."
    d.pcb = _reference_layout(d)
    return d


# PCB placement (mm, board frame). Headers sit at the R3 positions from leonardo.HEADERS.
_PLACEMENT: dict[str, tuple[float, float, int]] = {
    "U1": (38.0, 26.0, 0), "Y1": (27.0, 26.0, 0), "C1": (27.0, 30.0, 0), "C2": (27.0, 22.0, 0),
    "C3": (38.0, 35.5, 0), "C4": (47.5, 28.5, 90), "C5": (38.0, 16.5, 0), "C6": (47.5, 23.5, 90),
    "C7": (29.5, 34.5, 0), "C8": (33.0, 16.5, 0),
    "R1": (14.0, 46.0, 0), "SW1": (6.0, 47.5, 0), "R2": (34.0, 35.5, 0),
    "J1": (4.2, 37.6, 90), "F1": (12.5, 42.0, 0), "R3": (10.5, 38.8, 0), "R4": (10.5, 36.4, 0),
    "Z1": (14.5, 38.8, 0), "Z2": (14.5, 36.4, 0),
    "J2": (9.5, 7.0, 0), "D1": (20.0, 10.5, 0), "U2": (20.0, 18.0, 0), "C9": (12.0, 18.0, 90), "C10": (26.5, 17.5, 90),
    "U3": (50.0, 12.0, 0), "C11": (46.5, 12.0, 90), "C12": (50.0, 8.0, 0), "C13": (53.5, 12.0, 90),
    "U4": (50.0, 40.0, 0), "R5": (50.0, 45.5, 0), "R6": (54.0, 45.5, 0), "C14": (46.0, 36.0, 0), "T1": (56.0, 40.0, 0),
    "R7": (34.5, 46.0, 0), "LED1": (30.0, 46.0, 0), "R8": (34.5, 43.5, 0), "LED2": (30.0, 43.5, 0),
    "R9": (34.5, 41.0, 0), "LED3": (30.0, 41.0, 0), "R10": (60.0, 46.5, 0), "LED4": (60.0, 44.0, 0),
}


def _reference_layout(d: Design) -> PcbLayout:
    from .pcb import footprint_for
    fps = []
    for c in d.components:
        fid, _ = footprint_for(c)
        if not fid:
            continue
        if c.kind == "U" and c.part and c.part.startswith("LEO_"):
            h = next(h for h in L.HEADERS if f"LEO_{h['id']}" == c.part)
            x, y, r = L.mil_to_mm(h["pins"][0]["x"]), L.mil_to_mm(h["pins"][0]["y"]), 0
        else:
            x, y, r = _PLACEMENT[c.ref]
        fps.append(PcbFootprint(component=c.id, footprint=fid, x=x, y=y, rotation=r))
    holes = [PcbHole(x=L.mil_to_mm(x), y=L.mil_to_mm(y), drill=round(dd * L.MIL, 3)) for x, y, dd in L.MOUNTING_HOLES_MIL]
    return PcbLayout(outline=outline_mm(), footprints=fps, holes=holes)


def place_unplaced(d: Design) -> int:
    """Put footprints for components that have none in a free column beside the board."""
    from .pcb import footprint_for
    if d.pcb is None:
        d.pcb = PcbLayout(outline=outline_mm())
    have = {f.component for f in d.pcb.footprints}
    xs = [p[0] for p in d.pcb.outline] or [0]
    ys = [p[1] for p in d.pcb.outline] or [0]
    x, y = (min(xs) + 6, min(ys) + 6) if d.workflow == "arduino_module" else (max(xs) + 10, max(ys) - 5)
    n = 0
    for c in d.components:
        fid, _ = footprint_for(c)
        if not fid or c.id in have:
            continue
        if d.workflow == "arduino_module":
            # shields: drop parts in the middle of the board, in a row; the user arranges them.
            d.pcb.footprints.append(PcbFootprint(component=c.id, footprint=fid, x=round(20 + 9 * (n % 5), 2),
                                                 y=round(18 + 12 * (n // 5), 2)))
        else:
            d.pcb.footprints.append(PcbFootprint(component=c.id, footprint=fid, x=x, y=round(y - 8 * n, 2)))
        n += 1
    return n


def make(template: str, name: Optional[str] = None) -> Design:
    if template == "leonardo_module":
        return leonardo_module(name or "Leonardo project")
    if template == "leonardo_pcb":
        return leonardo_pcb(name or "Leonardo-compatible board")
    raise KeyError(template)


def list_templates() -> list[dict[str, Any]]:
    return [{"id": k, "description": v, "board": "leonardo"} for k, v in TEMPLATES.items()]
