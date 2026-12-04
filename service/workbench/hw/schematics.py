"""Multi-sheet reference schematics.

Sheets connect pins through named nets (net labels), the usual style for multi-sheet designs; a net
that appears on several sheets gets cross-sheet references. Every symbol is linked to its assembly
node (and through it to the BOM line) where one exists.

For commercial products these sheets are "Reference Concept": they show a plausible system
architecture built from the configuration, not the manufacturer's board design.
"""
from __future__ import annotations

import re
from typing import Any

from .parts import part

# expected-net patterns for connector pins (pin function -> regex the net name must match)
EXPECT = {
    "FAN_PWM": r"PWM", "FAN_TACH": r"TACH", "FAN_PWR": r"^\+5V$|^\+12V$|^12V$", "GND": r"^GND$",
    "VBAT": r"^VBAT$", "SMB_CLK": r"SMB.*CLK|CLK", "SMB_DAT": r"SMB.*DAT|DAT", "BAT_ID": r"BAT_ID",
    "VIN": r"^VIN$", "ADP_ID": r"ADP_ID", "THERM": r"THERM", "12V": r"^12V$", "SENSE": r"SENSE",
}


class Sheets:
    def __init__(self) -> None:
        self.sheets: list[dict[str, Any]] = []
        self.cur: dict[str, Any] | None = None

    def sheet(self, sid: str, title: str, template: str) -> None:
        self.cur = {"id": sid, "title": title, "template": template, "symbols": [], "blocks": [], "links": []}
        self.sheets.append(self.cur)

    def sym(self, des: str, unit: str, name: str, pins: list[tuple], node: str | None = None,
            part_id: str | None = None, connector: bool = False) -> None:
        assert self.cur is not None
        self.cur["symbols"].append({
            "designator": des, "unit": unit, "ref": des + unit, "name": name, "node": node, "part": part_id,
            "connector": connector,
            "pins": [{"num": str(p[0]), "name": p[1], "net": p[2], "type": p[3] if len(p) > 3 else "passive",
                      "expect": p[4] if len(p) > 4 else None} for p in pins]})

    def block(self, bid: str, label: str, node: str | None = None, des: str = "") -> None:
        assert self.cur is not None
        self.cur["blocks"].append({"id": bid, "label": label, "node": node, "designator": des})

    def link(self, a: str, b: str, label: str) -> None:
        assert self.cur is not None
        self.cur["links"].append({"a": a, "b": b, "label": label})


def _laptop(cfg: dict[str, Any], asm: dict[str, Any]) -> list[dict[str, Any]]:
    cpu, gpu, mem = part(cfg["cpu"]), part(cfg["gpu"]), part(cfg["memory"])
    has_gpu = not gpu["attrs"].get("placeholder")
    mq, sq = int(cfg.get("memory_qty", 1)), int(cfg.get("ssd_qty", 1))
    socketed = mem["attrs"].get("form") == "SO-DIMM"
    fans = [n for n in asm["nodes"] if n["id"].startswith("fan")]
    s = Sheets()
    s.sheet("S1", "System architecture", "System architecture and board interconnects")
    s.block("cpu", cpu["name"], "cpu", "U1")
    if has_gpu:
        s.block("gpu", gpu["name"], "gpu", "U2")
        s.link("cpu", "gpu", f"PCIe x{min(gpu['attrs']['lanes'], cpu['attrs']['gpu_lanes'])}")
    s.block("mem", f"{mq} × {mem['name']}", "mem1", "J1" if socketed else "U30")
    s.link("cpu", "mem", f"{mem['attrs']['mem_type']} {mem['attrs']['mts']} MT/s")
    s.block("ssd", f"{sq} × SSD", "ssd1", "J3")
    s.link("cpu", "ssd", "PCIe x4")
    s.block("ec", "Embedded controller", "ec", "U5")
    s.link("cpu", "ec", "eSPI")
    s.block("pwr", "Charger and battery", "battery", "U6")
    s.link("ec", "pwr", "SMBus")
    s.block("disp", "Display (eDP)", "display", "J6")
    s.link("gpu" if has_gpu else "cpu", "disp", "eDP")
    s.block("io", "USB4 / HDMI / Wi-Fi", "io_right", "J8")
    s.link("cpu", "io", "USB4, PCIe")
    s.block("therm", "Fans and sensors", "fan1", "J11")
    s.link("ec", "therm", "PWM / tach")

    s.sheet("S2", "Power", "Power input, battery charging, protection and voltage regulation")
    s.sym("J5", "", "DC-in connector", [(1, "VIN", "VIN", "power_out", "VIN"), (2, "VIN", "VIN", "power_out", "VIN"),
                                         (3, "GND", "GND", "power_out", "GND"), (4, "ADP_ID", "ADP_ID", "output", "ADP_ID")],
          None, cfg["adapter"], connector=True)
    s.sym("U6", "", "Battery charger", [(1, "VIN", "VIN", "power_in"), (2, "VSYS", "VSYS", "power_out"),
                                        (3, "VBAT", "VBAT", "bidir"), (4, "SCL", "SMB_CLK", "input"),
                                        (5, "SDA", "SMB_DAT", "bidir"), (6, "ACOK", "ACOK", "output"),
                                        (7, "ADP_ID", "ADP_ID", "input"), (8, "GND", "GND", "power_in")], "charger", "charger-generic")
    s.sym("J4", "", "Battery connector", [(1, "VBAT+", "VBAT", "power_out", "VBAT"), (2, "VBAT+", "VBAT", "power_out", "VBAT"),
                                          (3, "SMB_CLK", "SMB_CLK", "bidir", "SMB_CLK"), (4, "SMB_DAT", "SMB_DAT", "bidir", "SMB_DAT"),
                                          (5, "BAT_ID", "BAT_ID", "output", "BAT_ID"), (6, "GND", "GND", "power_in", "GND"),
                                          (7, "GND", "GND", "power_in", "GND")], "battery", cfg["battery"], connector=True)
    s.sym("R1", "", "Battery ID pull-up", [(1, "1", "BAT_ID", "passive"), (2, "2", "+3V3", "passive")])
    s.sym("PU1", "", "CPU core regulator", [(1, "VIN", "VSYS", "power_in"), (2, "VOUT", "VCC_CPU", "power_out"),
                                             (3, "EN", "PWR_EN", "input"), (4, "PG", "VCORE_PG", "output"),
                                             (5, "GND", "GND", "power_in")], "vrm_cpu", "vrm-phase")
    if has_gpu:
        s.sym("PU2", "", "GPU core regulator", [(1, "VIN", "VSYS", "power_in"), (2, "VOUT", "NVVDD", "power_out"),
                                                (3, "EN", "PWR_EN_GPU", "input"), (4, "GND", "GND", "power_in")], "vrm_gpu", "vrm-phase")
    s.sym("PU3", "", "5 V / 3.3 V system regulator", [(1, "VIN", "VSYS", "power_in"), (2, "5V", "+5V", "power_out"),
                                                      (3, "3V3", "+3V3", "power_out"), (4, "GND", "GND", "power_in")])
    s.sym("U1", "B", f"{cpu['name']} (power)", [(1, "VCC", "VCC_CPU", "power_in"), (2, "VCCIO", "+3V3", "power_in"),
                                                (3, "PG_IN", "VCORE_PG", "input"), (4, "GND", "GND", "power_in")], "cpu", cfg["cpu"])
    if has_gpu:
        s.sym("U2", "B", f"{gpu['name']} (power)", [(1, "NVVDD", "NVVDD", "power_in"), (2, "GND", "GND", "power_in")],
              "gpu", cfg["gpu"])

    s.sheet("S3", "Processor, graphics, memory and storage", "CPU or SoC, GPU, memory, storage and embedded controller")
    cpins = [(1, "PEG", "PCIE_GPU" if has_gpu else "", "bidir"), (2, "DDR_A", "DDR_A", "bidir"),
             (3, "DDR_B", "DDR_B" if mq > 1 else "", "bidir"), (4, "PCIE_SSD1", "PCIE_SSD1", "bidir"),
             (5, "ESPI", "ESPI", "bidir"), (6, "EDP", "" if has_gpu else "EDP", "output")]
    if sq > 1:
        cpins.append((7, "PCIE_SSD2", "PCIE_SSD2", "bidir"))
    s.sym("U1", "A", cpu["name"], cpins, "cpu", cfg["cpu"])
    for p in s.cur["symbols"][-1]["pins"]:
        if p["net"] == "":
            p["nc"] = True
    if has_gpu:
        s.sym("U2", "A", gpu["name"], [(1, "PEX", "PCIE_GPU", "bidir"), (2, "EDP", "EDP", "output"),
                                       (3, "HDMI", "HDMI_OUT", "output"), (4, "EN", "PWR_EN_GPU", "input")], "gpu", cfg["gpu"])
    for i in range(mq):
        bus = "DDR_A" if i % 2 == 0 else "DDR_B"
        if socketed:
            s.sym(f"J{1 + i}" if i < 2 else f"J{20 + i}", "", f"SO-DIMM socket {i + 1}",
                  [(1, "DQ", bus, "bidir"), (2, "VDD", "+1V1", "power_in"), (3, "GND", "GND", "power_in")],
                  f"mem{i + 1}", cfg["memory"], connector=True)
        else:
            s.sym(f"U{30 + i}", "", mem["name"], [(1, "DQ", bus, "bidir"), (2, "VDD", "+1V1", "power_in"),
                                                 (3, "GND", "GND", "power_in")], f"mem{i + 1}", cfg["memory"])
    s.sym("PU4", "", "Memory regulator 1.1 V", [(1, "VIN", "VSYS", "power_in"), (2, "VOUT", "+1V1", "power_out"),
                                                (3, "GND", "GND", "power_in")])
    for i in range(sq):
        s.sym(f"J{3 + i * 10}", "", f"M.2 2280 socket (SSD {i + 1})", [(1, "PERp/n", f"PCIE_SSD{i + 1}", "bidir"),
                                                                     (2, "3.3V", "+3V3", "power_in"), (3, "GND", "GND", "power_in")],
              f"ssd{i + 1}", cfg["ssd"], connector=True)
    ecp = [(1, "ESPI", "ESPI", "bidir"), (2, "SMB_CLK", "SMB_CLK", "output"), (3, "SMB_DAT", "SMB_DAT", "bidir"),
           (4, "ACOK", "ACOK", "input"), (5, "PWR_EN", "PWR_EN", "output"), (6, "PWR_EN_GPU", "PWR_EN_GPU" if has_gpu else "", "output"),
           (7, "THERM1", "THERM1", "input"), (8, "THERM2", "THERM2", "input"), (9, "KSI/KSO", "KB_MATRIX", "bidir"),
           (10, "VCC", "+3V3", "power_in"), (11, "GND", "GND", "power_in")]
    for i, _ in enumerate(fans):
        ecp += [(12 + 2 * i, f"FAN{i + 1}_PWM", f"FAN{i + 1}_PWM", "output"), (13 + 2 * i, f"FAN{i + 1}_TACH", f"FAN{i + 1}_TACH", "input")]
    s.sym("U5", "", "Embedded controller", ecp, "ec", "ec-generic")
    for p in s.cur["symbols"][-1]["pins"]:
        if p["net"] == "":
            p["nc"] = True

    s.sheet("S4", "I/O interfaces", "USB, PCIe, display, networking and other I/O")
    s.sym("U1", "C", f"{cpu['name']} (I/O)", [(1, "USB4_0", "USB4_0", "bidir"), (2, "USB4_1", "USB4_1", "bidir"),
                                              (3, "PCIE_WLAN", "PCIE_WLAN", "bidir")], "cpu", cfg["cpu"])
    s.sym("J6", "", "eDP display connector", [(1, "EDP", "EDP", "input"), (2, "VDD", "+3V3", "power_in"),
                                              (3, "BL_PWR", "VSYS", "power_in"), (4, "GND", "GND", "power_in")],
          "display", cfg["display"], connector=True)
    s.sym("J7", "", "M.2 2230 Wi-Fi socket", [(1, "PCIE", "PCIE_WLAN", "bidir"), (2, "3.3V", "+3V3", "power_in"),
                                              (3, "GND", "GND", "power_in")], "wifi", "wifi7-2230", connector=True)
    s.sym("J8", "", "USB-C / Thunderbolt port 1", [(1, "SS", "USB4_0", "bidir"), (2, "VBUS", "+5V", "power_in"),
                                                   (3, "GND", "GND", "power_in")], "io_right", cfg["io_right"], connector=True)
    s.sym("J9", "", "USB-C / Thunderbolt port 2", [(1, "SS", "USB4_1", "bidir"), (2, "VBUS", "+5V", "power_in"),
                                                   (3, "GND", "GND", "power_in")], "io_right", cfg["io_right"], connector=True)
    if has_gpu:
        s.sym("J10", "", "HDMI 2.1 connector", [(1, "TMDS", "HDMI_OUT", "input"), (2, "5V", "+5V", "power_in"),
                                                (3, "GND", "GND", "power_in")], "io_right", cfg["io_right"], connector=True)
    s.sym("J14", "", "Keyboard connector", [(1, "MATRIX", "KB_MATRIX", "bidir"), (2, "LED", "+5V", "power_in"),
                                            (3, "GND", "GND", "power_in")], "keyboard", cfg["keyboard"], connector=True)

    s.sheet("S5", "Thermal", "Fan control, thermal sensors and cooling protection")
    for i, f in enumerate(fans):
        s.sym(f"J{11 + i if i < 2 else 15}", "", f"Fan {i + 1} connector",
              [(1, "+5V", "+5V", "power_in", "FAN_PWR"), (2, "TACH", f"FAN{i + 1}_TACH", "output", "FAN_TACH"),
               (3, "PWM", f"FAN{i + 1}_PWM", "input", "FAN_PWM"), (4, "GND", "GND", "power_in", "GND")],
              f["id"], cfg["cooling"], connector=True)
    for i, node in enumerate(("cpu", "gpu" if has_gpu else "cpu")):
        s.sym(f"RT{i + 1}", "", f"NTC thermistor near {node.upper()}", [(1, "1", f"THERM{i + 1}", "passive", "THERM"),
                                                                       (2, "2", "GND", "passive", "GND")], node)
    s.sym("R2", "", "Thermistor bias", [(1, "1", "THERM1", "passive"), (2, "2", "+3V3", "passive")])
    s.sym("R3", "", "Thermistor bias", [(1, "1", "THERM2", "passive"), (2, "2", "+3V3", "passive")])
    return s.sheets


def _gpu_card(cfg: dict[str, Any], asm: dict[str, Any]) -> list[dict[str, Any]]:
    g, conn = part(cfg["gpu"]), part(cfg["power-conn"])
    n = int(cfg["vram_qty"])
    fans = [x for x in asm["nodes"] if x["id"].startswith("fan")]
    s = Sheets()
    s.sheet("S1", "System architecture", "System architecture and board interconnects")
    s.block("gpu", g["name"], "gpu", "U1")
    s.block("vram", f"{n} × {part(cfg['vram'])['name']}", "vram1", "U2")
    s.link("gpu", "vram", f"{g['attrs']['bus_bits']}-bit {g['attrs']['vram_type']}")
    s.block("edge", "PCIe x16 edge connector", "pcb", "P1")
    s.link("gpu", "edge", f"PCIe Gen{g['attrs'].get('pcie_gen', 4)} x16")
    s.block("pwr", conn["name"], "pwr_conn", "J1")
    s.block("vrm", f"{cfg['vrm_phases']}-phase core regulator", "vrm1", "PU1")
    s.link("pwr", "vrm", "12 V")
    s.link("vrm", "gpu", "NVVDD")
    s.block("out", "Display outputs", "bracket", "J2")
    s.link("gpu", "out", "DP / HDMI")
    s.sheet("S2", "Power", "Power input, protection and voltage regulation")
    if "12V-2x6" in conn["name"]:
        pins = [(i + 1, "12V", "12V", "power_out", "12V") for i in range(6)] + \
               [(i + 7, "GND", "GND", "power_out", "GND") for i in range(6)] + \
               [(13, "SENSE0", "SENSE0", "output", "SENSE"), (14, "SENSE1", "SENSE1", "output", "SENSE")]
    else:
        k = 2 if "2 ×" in conn["name"] else 3
        pins = []
        for c in range(k):
            pins += [(c * 8 + i + 1, "12V", "12V", "power_out", "12V") for i in range(3)]
            pins += [(c * 8 + i + 4, "GND", "GND", "power_out", "GND") for i in range(5)]
    s.sym("J1", "", conn["name"], pins, "pwr_conn", cfg["power-conn"], connector=True)
    s.sym("P1", "A", "PCIe edge (power)", [(1, "12V", "12V", "power_out"), (2, "3V3", "+3V3", "power_out"),
                                           (3, "GND", "GND", "power_out")], "pcb", connector=True)
    sense = "12V-2x6" in conn["name"]
    s.sym("PU1", "", f"Core regulator ({cfg['vrm_phases']} phases)", [(1, "VIN", "12V", "power_in"), (2, "VOUT", "NVVDD", "power_out"),
                                                                      (3, "SENSE", "SENSE0" if sense else "", "input"), (4, "GND", "GND", "power_in")],
          "vrm1", "vrm-phase")
    for p in s.cur["symbols"][-1]["pins"]:
        if not p["net"]:
            p["nc"] = True
    s.sym("PU2", "", "Memory regulator", [(1, "VIN", "12V", "power_in"), (2, "VOUT", "FBVDD", "power_out"), (3, "GND", "GND", "power_in")])
    if sense:
        s.sym("R1", "", "SENSE1 strap", [(1, "1", "SENSE1", "passive"), (2, "2", "GND", "passive")])
    s.sym("U1", "B", f"{g['name']} (power)", [(1, "NVVDD", "NVVDD", "power_in"), (2, "FBVDD", "FBVDD", "power_in"),
                                              (3, "3V3", "+3V3", "power_in"), (4, "GND", "GND", "power_in")], "gpu", cfg["gpu"])
    s.sheet("S3", "GPU and graphics memory", "GPU and memory")
    chans = [f"FB{chr(65 + i)}" for i in range(max(1, g["attrs"]["bus_bits"] // 32))]
    s.sym("U1", "A", g["name"], [(1, "PEX", "PCIE_X16", "bidir")] + [(i + 2, ch, ch, "bidir") for i, ch in enumerate(chans)],
          "gpu", cfg["gpu"])
    s.sym("P1", "B", "PCIe edge (signals)", [(1, "PEX", "PCIE_X16", "bidir")], "pcb", connector=True)
    for i in range(n):
        s.sym(f"U{2 + i}", "", part(cfg["vram"])["name"], [(1, "DQ", chans[i % len(chans)], "bidir"),
                                                           (2, "VDD", "FBVDD", "power_in"), (3, "GND", "GND", "power_in")],
              f"vram{i + 1}", cfg["vram"])
    s.sheet("S4", "I/O and thermal", "Display, fan control and thermal sensors")
    s.sym("U1", "C", f"{g['name']} (I/O)", [(1, "DP0", "DP0", "output"), (2, "DP1", "DP1", "output"), (3, "DP2", "DP2", "output"),
                                            (4, "HDMI", "HDMI0", "output"), (5, "FAN_PWM", "FAN_PWM", "output"),
                                            (6, "FAN_TACH", "FAN_TACH", "input"), (7, "THERM", "THERM1", "input")], "gpu", cfg["gpu"])
    for i, net in enumerate(["DP0", "DP1", "DP2", "HDMI0"]):
        s.sym(f"J{2 + i}", "", f"{'DisplayPort' if i < 3 else 'HDMI'} connector", [(1, "ML", net, "input"), (2, "GND", "GND", "power_in")],
              "bracket", cfg["bracket"], connector=True)
    s.sym("J6", "", f"Fan connector ({len(fans)} fans)", [(1, "12V", "12V", "power_in", "FAN_PWR"), (2, "TACH", "FAN_TACH", "output", "FAN_TACH"),
                                                         (3, "PWM", "FAN_PWM", "input", "FAN_PWM"), (4, "GND", "GND", "power_in", "GND")],
          fans[0]["id"] if fans else None, cfg["gpu-cooler"], connector=True)
    s.sym("RT1", "", "Board thermistor", [(1, "1", "THERM1", "passive", "THERM"), (2, "2", "GND", "passive", "GND")], "pcb")
    s.sym("R2", "", "Thermistor bias", [(1, "1", "THERM1", "passive"), (2, "2", "+3V3", "passive")])
    return s.sheets


def _server(cfg: dict[str, Any], asm: dict[str, Any]) -> list[dict[str, Any]]:
    cpu, mem = part(cfg["cpu"]), part(cfg["memory"])
    s = Sheets()
    s.sheet("S1", "System architecture", "System architecture and board interconnects")
    for i in range(int(cfg["cpu_qty"])):
        s.block(f"cpu{i + 1}", f"CPU{i + 1} {cpu['name']}", f"cpu{i + 1}", f"U{i + 1}")
        s.block(f"mem{i + 1}", f"{cfg['dimms_per_cpu']} × {mem['name']}", f"dimm{i * int(cfg['dimms_per_cpu']) + 1}", "")
        s.link(f"cpu{i + 1}", f"mem{i + 1}", "12 × DDR5 channels")
    if int(cfg["cpu_qty"]) > 1:
        s.link("cpu1", "cpu2", "xGMI (socket-to-socket)")
    s.block("pcie", f"{cfg['pcie_slots']} × PCIe x16 slots", "pcie1", "J1")
    s.link("cpu1", "pcie", "PCIe Gen5")
    s.block("bmc", "BMC and management", None, "U9")
    s.link("cpu1", "bmc", "eSPI / LPC")
    return s.sheets


BUILD = {"laptop": _laptop, "gpu-card": _gpu_card, "server-board": _server}


def apply_edits(sheets: list[dict[str, Any]], edits: dict[str, Any]) -> None:
    """edits: {"pins": {"S5/J11/2": "NETNAME" | "NC"}, "designators": {"S3/U5": "U7"}}"""
    pins = edits.get("pins", {})
    des = edits.get("designators", {})
    for sh in sheets:
        for sym in sh["symbols"]:
            key = f"{sh['id']}/{sym['ref']}"
            if key in des:
                sym["designator"] = des[key]
                sym["ref"] = des[key] + sym["unit"]
                sym["edited"] = True
            for p in sym["pins"]:
                pk = f"{key}/{p['num']}"
                if pk in pins:
                    v = pins[pk]
                    p["nc"] = v == "NC"
                    p["net"] = "" if v == "NC" else v
                    p["edited"] = True


def check(sheets: list[dict[str, Any]], cfg: dict[str, Any], template: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    seen: dict[str, str] = {}
    nets: dict[str, list[tuple[str, str, dict[str, Any]]]] = {}
    for sh in sheets:
        for sym in sh["symbols"]:
            r = sym["ref"]
            if r in seen:
                out.append({"severity": "error", "code": "duplicate-designator", "sheet": sh["id"], "ref": r,
                            "message": f"Designator {r} is used on {seen[r]} and {sh['id']}"})
            seen.setdefault(r, sh["id"])
            for p in sym["pins"]:
                if not p["net"]:
                    if not p.get("nc"):
                        out.append({"severity": "error", "code": "unconnected-pin", "sheet": sh["id"], "ref": r,
                                    "message": f"{r} pin {p['num']} ({p['name']}) is not connected"})
                    continue
                nets.setdefault(p["net"], []).append((sh["id"], r, p))
                if p.get("expect") and p["expect"] in EXPECT and not re.search(EXPECT[p["expect"]], p["net"]):
                    out.append({"severity": "error", "code": "pin-mismatch", "sheet": sh["id"], "ref": r,
                                "message": f"{r} pin {p['num']} expects {p['expect']} but is on net {p['net']}"})
    for net, conns in nets.items():
        if len(conns) == 1:
            sh, r, p = conns[0]
            out.append({"severity": "warning", "code": "single-connection", "sheet": sh, "ref": r,
                        "message": f"Net {net} has only one connection ({r} pin {p['num']})"})
        types = {c[2]["type"] for c in conns}
        if "power_in" in types and "power_out" not in types:
            sh, r, _ = conns[0]
            out.append({"severity": "warning", "code": "undriven-power", "sheet": sh, "ref": r,
                        "message": f"Power net {net} has loads but no source on these sheets"})
    # interface compatibility drawn from the configuration
    if template == "laptop":
        cpu, mem, gpu = part(cfg["cpu"]), part(cfg["memory"]), part(cfg["gpu"])
        if mem["attrs"]["mem_type"] not in cpu["attrs"]["mem_types"]:
            out.append({"severity": "error", "code": "interface", "sheet": "S3", "ref": "U1A",
                        "message": f"{cpu['name']} does not support {mem['attrs']['mem_type']} memory"})
        if not gpu["attrs"].get("placeholder") and gpu["attrs"]["lanes"] > cpu["attrs"]["gpu_lanes"]:
            out.append({"severity": "warning", "code": "interface", "sheet": "S3", "ref": "U2A",
                        "message": f"GPU needs x{gpu['attrs']['lanes']} but the CPU provides x{cpu['attrs']['gpu_lanes']}; link runs narrower"})
    if template == "gpu-card":
        g, v = part(cfg["gpu"]), part(cfg["vram"])
        if g["attrs"]["vram_type"] not in v["name"]:
            out.append({"severity": "error", "code": "interface", "sheet": "S3", "ref": "U1A",
                        "message": f"{g['name']} uses {g['attrs']['vram_type']} but the memory devices are {v['name']}"})
    return out


def cross_refs(sheets: list[dict[str, Any]]) -> dict[str, list[str]]:
    where: dict[str, set[str]] = {}
    for sh in sheets:
        for sym in sh["symbols"]:
            for p in sym["pins"]:
                if p["net"]:
                    where.setdefault(p["net"], set()).add(sh["id"])
    return {n: sorted(s) for n, s in where.items() if len(s) > 1}


def build_schematics(template: str, cfg: dict[str, Any], asm: dict[str, Any],
                     edits: dict[str, Any] | None = None) -> dict[str, Any] | None:
    if template not in BUILD:
        return None
    sheets = BUILD[template](cfg, asm)
    if edits:
        apply_edits(sheets, edits)
    return {"sheets": sheets, "checks": check(sheets, cfg, template), "cross_refs": cross_refs(sheets)}


# ----------------------------------------------------------------------------- SVG rendering
def sheet_svg(sh: dict[str, Any], cross: dict[str, list[str]], meta: dict[str, Any] | None = None,
              issues: list[dict[str, Any]] | None = None) -> str:
    """One schematic sheet as SVG. Elements carry data-node / data-ref attributes so the UI can
    highlight and select them."""
    import html as _h
    e = _h.escape
    meta = meta or {}
    bad_refs = {i["ref"] for i in (issues or []) if i.get("sheet") == sh["id"]}
    out: list[str] = []
    if sh["blocks"]:
        cols = 3
        bw, bh, gx, gy = 190, 46, 70, 54
        pos = {}
        for i, b in enumerate(sh["blocks"]):
            c, r = i % cols, i // cols
            x, y = 30 + c * (bw + gx), 60 + r * (bh + gy)
            pos[b["id"]] = (x, y)
        for ln in sh["links"]:
            if ln["a"] in pos and ln["b"] in pos:
                (x1, y1), (x2, y2) = pos[ln["a"]], pos[ln["b"]]
                ax, ay, bx, by = x1 + bw / 2, y1 + bh / 2, x2 + bw / 2, y2 + bh / 2
                out.append(f'<line x1="{ax}" y1="{ay}" x2="{bx}" y2="{by}" class="wire"/>'
                           f'<text x="{(ax + bx) / 2 + 4}" y="{(ay + by) / 2 - 4}" class="lbl">{e(ln["label"])}</text>')
        for b in sh["blocks"]:
            x, y = pos[b["id"]]
            out.append(f'<g class="sym" data-node="{e(b["node"] or "")}" data-ref="{e(b["designator"])}">'
                       f'<rect x="{x}" y="{y}" width="{bw}" height="{bh}" rx="6" class="box"/>'
                       f'<text x="{x + 8}" y="{y + 18}" class="ref">{e(b["designator"])}</text>'
                       f'<text x="{x + 8}" y="{y + 34}" class="name">{e(b["label"][:34])}</text></g>')
        width = 30 + cols * (bw + gx)
        height = 60 + ((len(sh["blocks"]) + cols - 1) // cols) * (bh + gy) + 40
    else:
        cols = 3
        cw, x0, y0 = 330, 30, 60
        col_h = [y0] * cols
        for sym in sh["symbols"]:
            c = col_h.index(min(col_h))
            x, y = x0 + c * cw, col_h[c]
            hgt = 30 + 16 * len(sym["pins"])
            cls = "box bad" if sym["ref"] in bad_refs else "box"
            out.append(f'<g class="sym" data-node="{e(sym.get("node") or "")}" data-ref="{e(sym["ref"])}">'
                       f'<rect x="{x}" y="{y}" width="150" height="{hgt}" class="{cls}"/>'
                       f'<text x="{x + 6}" y="{y + 14}" class="ref">{e(sym["ref"])}</text>'
                       f'<text x="{x + 6}" y="{y + 26}" class="name">{e(sym["name"][:28])}</text>')
            for i, p in enumerate(sym["pins"]):
                py = y + 40 + i * 16
                out.append(f'<line x1="{x + 150}" y1="{py}" x2="{x + 166}" y2="{py}" class="pin"/>'
                           f'<text x="{x + 144}" y="{py + 4}" class="pn" text-anchor="end">{e(p["num"])} {e(p["name"])}</text>')
                if p["net"]:
                    refs = cross.get(p["net"], [])
                    xr = [r for r in refs if r != sh["id"]]
                    tag = f' ⟶ {",".join(xr)}' if xr else ""
                    out.append(f'<text x="{x + 170}" y="{py + 4}" class="net" data-net="{e(p["net"])}">{e(p["net"])}{e(tag)}</text>')
                elif p.get("nc"):
                    out.append(f'<text x="{x + 170}" y="{py + 4}" class="nc">✕ NC</text>')
                else:
                    out.append(f'<text x="{x + 170}" y="{py + 4}" class="err">unconnected</text>')
            out.append("</g>")
            col_h[c] = y + hgt + 24
        width = x0 + cols * cw
        height = max(col_h) + 40
    title = f'{sh["id"]} — {sh["title"]}'
    stamp = meta.get("stamp", "")
    head = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height + 40}" width="{width}" height="{height + 40}" '
            f'font-family="Helvetica, Arial, sans-serif" class="schem">'
            '<style>.box{fill:#fff;stroke:#1d2733;stroke-width:1.2}.box.bad{stroke:#c62828;stroke-width:2.5}'
            '.wire{stroke:#127a5a;stroke-width:1.5}.pin{stroke:#1d2733}.ref{font-size:12px;font-weight:bold}'
            '.name{font-size:10px;fill:#444}.pn{font-size:9px;fill:#333}.net{font-size:9.5px;fill:#127a5a;font-weight:600}'
            '.nc{font-size:9px;fill:#888}.err{font-size:9px;fill:#c62828;font-weight:bold}.lbl{font-size:10px;fill:#127a5a}'
            '.ttl{font-size:15px;font-weight:bold}.meta{font-size:10px;fill:#555}.stamp{font-size:13px;fill:#c62828;font-weight:bold}</style>'
            f'<rect width="{width}" height="{height + 40}" fill="#fff"/>'
            f'<text x="30" y="28" class="ttl">{e(title)}</text>'
            f'<text x="30" y="44" class="meta">{e(sh["template"])}</text>'
            + (f'<text x="{width - 30}" y="28" class="stamp" text-anchor="end">{e(stamp)}</text>' if stamp else ""))
    foot = (f'<text x="30" y="{height + 24}" class="meta">{e(meta.get("product", ""))}  ·  SKU {e(meta.get("sku", ""))}  ·  '
            f'Revision {e(meta.get("revision", ""))}</text></svg>')
    return head + "".join(out) + foot
