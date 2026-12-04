"""Parametric assembly templates.

Each template turns an effective configuration (part ids plus dimensions) into a hierarchical
assembly of true-scale boxes in millimetres. The same geometry feeds the 3D viewer, the 2D
drawings, the layout editor, interference and clearance checks and the mass estimate, so a change
in one place is reflected everywhere.

Coordinates: x = width (left to right), y = depth (front to rear), z = height (bottom up).
Box = [x, y, z, w, d, h] with (x, y, z) the minimum corner.
"""
from __future__ import annotations

import math
from typing import Any, Callable

from .parts import part

COLORS = {
    "chassis": "#9aa3ad", "display": "#3b4a5c", "compute": "#2f6fdb", "memory": "#18a37a", "storage": "#7a5cd6",
    "power": "#e0892b", "cooling": "#c9463d", "io": "#5f6b7a", "mechanical": "#b9a37e", "pcb": "#2e7d4f",
    "input": "#6b7785", "rf": "#a08c2a", "audio": "#8a5a9e",
}

TEMPLATES: dict[str, dict[str, Any]] = {
    "laptop": {"label": "Laptop", "assets": ["assembly", "drawings", "schematics", "calculations", "bom"],
               "subsystems": ["chassis", "pcb", "display", "compute", "memory", "storage", "power", "cooling", "io", "input"]},
    "gpu-card": {"label": "Graphics card", "assets": ["assembly", "drawings", "schematics", "calculations", "bom"],
                 "subsystems": ["pcb", "compute", "memory", "power", "cooling", "io", "mechanical"]},
    "server-board": {"label": "Server board", "assets": ["assembly", "drawings", "schematics", "calculations", "bom"],
                     "subsystems": ["pcb", "compute", "memory", "power", "cooling", "io"]},
    "cpu-package": {"label": "Processor package", "assets": ["assembly", "drawings", "calculations", "bom"],
                    "subsystems": ["compute", "mechanical"]},
}

ASSET_LABELS = {"assembly": "3D assembly", "drawings": "2D drawings", "schematics": "Schematics",
                "calculations": "Calculations", "bom": "BOM"}


class Builder:
    def __init__(self, cfg: dict[str, Any]) -> None:
        self.cfg = cfg
        self.nodes: list[dict[str, Any]] = []
        self.mounts: list[dict[str, Any]] = []
        self.keepouts: list[dict[str, Any]] = []
        self.envelope: list[float] = [0, 0, 0, 0, 0, 0]
        self.board: dict[str, Any] | None = None

    def group(self, nid: str, name: str, parent: str | None, subsystem: str) -> str:
        self.nodes.append({"id": nid, "name": name, "parent": parent, "kind": "group", "subsystem": subsystem})
        return nid

    def add(self, nid: str, name: str, parent: str, subsystem: str, box: list[float], part_id: str | None = None,
            *, explode: float = 0.0, mates: list[str] | None = None, placeable: bool = False,
            mass: float | None = None, cfg_key: str | None = None) -> dict[str, Any]:
        p = part(part_id) if part_id else None
        node = {"id": nid, "name": name, "parent": parent, "kind": "part", "subsystem": subsystem,
                "part": part_id, "box": [round(v, 3) for v in box], "color": COLORS.get(subsystem, "#888"),
                "mass_g": round(mass if mass is not None else (p["mass_g"] if p else 0.0), 2),
                "explode": explode, "mates": mates or [], "placeable": placeable, "cfg_key": cfg_key}
        place = self.cfg.get("placement", {}).get(nid)
        if placeable and place:
            node["box"][0], node["box"][1] = float(place[0]), float(place[1])
            node["moved"] = True
        self.nodes.append(node)
        return node

    def mount(self, mid: str, x: float, y: float, z: float, board: str) -> dict[str, Any]:
        ov = self.cfg.get("mounts", {}).get(mid)
        m = {"id": mid, "x": round(float(ov[0]) if ov else x, 3), "y": round(float(ov[1]) if ov else y, 3),
             "z": z, "board": board, "moved": bool(ov)}
        self.mounts.append(m)
        return m


def _dims(pid: str) -> tuple[float, float, float]:
    w, d, h = part(pid)["dims"]
    return float(w), float(d), float(h)


# ----------------------------------------------------------------------------- laptop
def build_laptop(b: Builder) -> None:
    """Closed-lid laptop. Socketed memory and SSDs sit on the underside of the mainboard (service access
    from the bottom cover); packages, power stages, cold plate and fans sit on the top side."""
    c = b.cfg
    W, D, H, LID = float(c["chassis_w"]), float(c["chassis_d"]), float(c["chassis_h"]), float(c["lid_h"])
    t, deck = 1.0, 1.2
    b.envelope = [0, 0, 0, W, D, H + LID]
    root = b.group("root", "Laptop assembly", None, "chassis")
    ch = b.group("chassis", "Enclosure", root, "chassis")
    enc = part(c["enclosure"])
    b.add("bottom_cover", "Bottom cover", ch, "chassis", [0, 0, 0, W, D, t], c["enclosure"], explode=-30,
          mass=enc["mass_g"] * 0.35, cfg_key="enclosure")
    b.add("deck", "Keyboard deck (C-cover)", ch, "chassis", [0, 0, H - deck, W, D, deck], None, explode=40,
          mass=enc["mass_g"] * 0.30)
    dg = b.group("display_grp", "Display assembly", root, "display")
    dp = part(c["display"])
    b.add("display", "Display module and lid", dg, "display", [0, 0, H, W, D, LID], c["display"], explode=70,
          mass=dp["mass_g"] + enc["mass_g"] * 0.35, cfg_key="display")
    for i, x in enumerate((W * 0.2, W * 0.8)):
        b.add(f"antenna{i + 1}", f"Wi-Fi antenna {i + 1}", dg, "rf", [x - 15, D - 4, H + LID - 1.5, 30, 3, 1],
              "antenna-pifa", explode=70, mates=["display"])
    inp = b.group("input", "Input devices", root, "input")
    kw, kd, kh = _dims(c["keyboard"])
    kw = min(kw, W - 24)
    tw, td, th = _dims(c["touchpad"])
    b.add("touchpad", "Touchpad", inp, "input", [(W - tw) / 2, 8, H - deck - th, tw, td, th], c["touchpad"], explode=30)
    b.add("keyboard", "Keyboard", inp, "input", [(W - kw) / 2, max(D * 0.42, 8 + td + 2), H - deck - kh, kw, kd, kh],
          c["keyboard"], explode=30, cfg_key="keyboard")
    pw = b.group("power", "Power", root, "power")
    bw, bd, bh = _dims(c["battery"])
    b.add("battery", "Battery pack", pw, "power", [(W - bw) / 2, 6, t, bw, bd, bh], c["battery"], explode=-15,
          placeable=True, cfg_key="battery")
    mem = part(c["memory"])
    socketed = mem["attrs"].get("form") == "SO-DIMM"
    mw, md, mh = _dims(c["memory"])
    sw, sd, sh = _dims(c["ssd"])
    standoff = max(sh, mh if socketed else 0.0) + 0.4
    x0, x1 = W * 0.09, W * 0.91
    y0, y1 = 6 + bd + 4, D - 6
    bz = t + standoff
    mb = b.group("mainboard_grp", "Mainboard assembly", root, "pcb")
    board = b.add("mainboard", "Mainboard PCB", mb, "pcb", [x0, y0, bz, x1 - x0, y1 - y0, 1.0], "mainboard-laptop",
                  mass=0.0016 * (x1 - x0) * (y1 - y0) * 1.0 * 1.9 + 20)
    b.board = board
    top = bz + 1.0
    under = t + 0.2
    co = part(c["cooling"])
    nf = int(co["attrs"]["fans"])
    fw, fd, fh = (float(v) for v in co["attrs"]["fan_dims"])
    plate_h = float(co["attrs"].get("plate_h", co["dims"][2]))
    # packages side by side, centred, kept in front of the rear fan strip
    cpu = part(c["cpu"])
    gpu = part(c["gpu"])
    has_gpu = not gpu["attrs"].get("placeholder")
    cw, cd, chh = _dims(c["cpu"])
    gw, gd, gh = _dims(c["gpu"]) if has_gpu else (0.0, 0.0, 0.0)
    gap = 14.0
    total = cw + (gap + gw if has_gpu else 0.0)
    pkg_d = max(cd, gd)
    pkg_cy = min(y0 + (y1 - y0) * 0.45, y1 - fd - 9 - pkg_d / 2)
    cx0 = W / 2 - total / 2
    cp = b.group("compute", "Compute", mb, "compute")
    cpun = b.add("cpu", cpu["name"], cp, "compute", [cx0, pkg_cy - cd / 2, top, cw, cd, chh], c["cpu"],
                 explode=12, placeable=True, cfg_key="cpu")
    pk = [cpun]
    if has_gpu:
        pk.append(b.add("gpu", gpu["name"], cp, "compute", [cx0 + cw + gap, pkg_cy - gd / 2, top, gw, gd, gh],
                        c["gpu"], explode=12, placeable=True, cfg_key="gpu"))
    vy = min(n["box"][1] for n in pk) - 6 - 12
    for n in pk:
        bx = n["box"]
        b.add(f"vrm_{n['id']}", f"Power stages ({n['id'].upper()})", cp, "power",
              [bx[0], vy, top, bx[3], 10, 4.5], "vrm-phase", explode=8, mass=3 * 6, placeable=True)
    mm = b.group("memory_grp", "Memory", mb, "memory")
    mq = int(c.get("memory_qty", 1))
    for i in range(mq):
        if socketed:
            box = [x0 + 8, y0 + 4 + i * (md + 2), under, mw, md, mh]
        else:
            box = [cpun["box"][0] - 8 - mw, cpun["box"][1] + i * (md + 2), top, mw, md, mh]
        b.add(f"mem{i + 1}", f"{mem['name']} #{i + 1}" + (" (underside)" if socketed else ""), mm, "memory", box,
              c["memory"], explode=-10 if socketed else 10, placeable=True, cfg_key="memory")
    st = b.group("storage", "Storage", mb, "storage")
    for i in range(int(c.get("ssd_qty", 1))):
        b.add(f"ssd{i + 1}", f"SSD {i + 1} (underside)", st, "storage",
              [x1 - 8 - sw - i * (sw + 4), y0 + 4, under, sw, sd, sh], c["ssd"], explode=-10, placeable=True,
              cfg_key="ssd")
    b.add("wifi", "Wi-Fi module", st, "rf", [x0 + 8, y0 + 2, top, 22, 30, 2.4], "wifi7-2230", explode=10,
          placeable=True)
    b.add("ec", "Embedded controller", cp, "compute", [x0 + 36, y0 + 4, top, 10, 10, 1.2], "ec-generic",
          explode=8, placeable=True)
    b.add("charger", "Charger IC", pw, "power", [x1 - 20, y0 + 4, top, 5, 5, 0.9], "charger-generic", explode=8,
          placeable=True)
    cg = b.group("cooling_grp", "Cooling module", root, "cooling")
    px0 = min(n["box"][0] for n in pk) - 6
    px1 = max(n["box"][0] + n["box"][3] for n in pk) + 6
    py0 = min(n["box"][1] for n in pk) - 6
    py1 = max(n["box"][1] + n["box"][4] for n in pk) + 6
    pz = top + max(n["box"][5] for n in pk)
    fan_mass = 35.0
    b.add("coldplate", "Cold plate and heat pipes", cg, "cooling", [px0, py0, pz, px1 - px0, py1 - py0, plate_h],
          c["cooling"], explode=25, mass=co["mass_g"] - nf * fan_mass, cfg_key="cooling")
    fy = y1 - fd - 2
    for i, fx in enumerate([x0 + 8, x1 - 8 - fw, W / 2 - fw / 2][:nf]):
        b.add(f"fan{i + 1}", f"Fan {i + 1}", cg, "cooling", [fx, fy, top, fw, fd, fh], None, explode=25,
              mass=fan_mass, cfg_key="cooling")
    io = b.group("io", "I/O", root, "io")
    for side, key in (("left", "io_left"), ("right", "io_right")):
        iw, idp, ih = _dims(c[key])
        x = 1.5 if side == "left" else W - 1.5 - iw
        b.add(f"io_{side}", f"I/O board ({side})", io, "io", [x, y0 + (y1 - y0) * 0.30, t + 0.5, iw, idp, ih],
              c[key], cfg_key=key)
    au = b.group("audio", "Audio", root, "audio")
    for i, x in enumerate((2, x1 + 2)):
        b.add(f"spk{i + 1}", f"Speaker {'LR'[i]}", au, "audio", [x, y0 + 4, t, x0 - 4, 20, 6], "spk-2w", explode=-10)
    fg = b.group("fasteners", "Fasteners", root, "mechanical")
    ym = (y0 + y1) / 2
    pts = [(x0 + 3, y0 + 3), (x1 - 3, y0 + 3), (x0 + 3, y1 - 3), (x1 - 3, y1 - 3), (x0 + 3, ym), (x1 - 3, ym)]
    for i, (mx, my) in enumerate(pts):
        m = b.mount(f"MH{i + 1}", mx, my, bz, "mainboard")
        b.add(f"screw{i + 1}", f"Screw MH{i + 1}", fg, "mechanical", [m["x"] - 1, m["y"] - 1, t, 2, 2, bz + 1.0 - t],
              "screw-m2x3", explode=-20, mates=["mainboard", "bottom_cover"])
        b.keepouts.append({"id": f"KO-MH{i + 1}", "kind": "mount", "x": m["x"] - 3, "y": m["y"] - 3, "w": 6, "h": 6})
    b.keepouts.append({"id": "KO-FANS", "kind": "airflow", "layer": "top", "z": top, "x": x0 + 8, "y": fy,
                      "w": x1 - x0 - 16, "h": fd + 2})


# ----------------------------------------------------------------------------- graphics card
def build_gpu_card(b: Builder) -> None:
    c = b.cfg
    L, Hc, PL, slots = float(c["card_l"]), float(c["card_h"]), float(c["pcb_l"]), int(c["slots"])
    T = slots * 20.32
    b.envelope = [0, 0, 0, L + 2, Hc, T]
    root = b.group("root", "Graphics card assembly", None, "pcb")
    mech = b.group("mech", "Mechanical", root, "mechanical")
    b.add("bracket", "I/O bracket", mech, "io", [0, 0, 0, 2, Hc, T], c["bracket"], explode=-20)
    b.add("backplate", "Backplate", mech, "mechanical", [4, 6, 0, L - 6, Hc - 8, 1.8], c["backplate"], explode=-25)
    pz = 3.3
    pcb_h = Hc - 14
    b.board = b.add("pcb", "Graphics-card PCB", root, "pcb", [4, 0, pz, PL, pcb_h, 1.6], "pcb-gpu-14l",
                    mass=0.0016 * PL * pcb_h * 1.6 * 1.9 + 30)
    top = pz + 1.6
    g = part(c["gpu"])
    gw, gd, gh = _dims(c["gpu"])
    gx, gy = 4 + PL * 0.42, pcb_h * 0.52
    cp = b.group("compute", "GPU", root, "compute")
    gn = b.add("gpu", g["name"], cp, "compute", [gx - gw / 2, gy - gd / 2, top, gw, gd, gh], c["gpu"], explode=15,
               placeable=True, cfg_key="gpu")
    mg = b.group("vram_grp", "Graphics memory", root, "memory")
    n = int(c["vram_qty"])
    front = min(n, 16)
    vw, vd, vh = _dims(c["vram"])
    gb = gn["box"]
    slots_xy = []
    per = max(1, math.ceil(front / 4))
    for side in range(4):
        for k in range(per):
            f = (k + 0.5) / per
            if side == 0:
                slots_xy.append((gb[0] + f * gb[3] - vw / 2, gb[1] - 4 - vd, vw, vd))
            elif side == 1:
                slots_xy.append((gb[0] + f * gb[3] - vw / 2, gb[1] + gb[4] + 4, vw, vd))
            elif side == 2:  # rotated 90° on the left and right sides
                slots_xy.append((gb[0] - 4 - vd, gb[1] + f * gb[4] - vw / 2, vd, vw))
            else:
                slots_xy.append((gb[0] + gb[3] + 4, gb[1] + f * gb[4] - vw / 2, vd, vw))
    for i in range(n):
        x, y, w_, d_ = slots_xy[i % len(slots_xy)]
        back = i >= front
        b.add(f"vram{i + 1}", f"Memory device {i + 1}{' (rear)' if back else ''}", mg, "memory",
              [x, y, pz - vh - 0.05 if back else top, w_, d_, vh], c["vram"], explode=-6 if back else 10,
              cfg_key="vram")
    pw = b.group("power", "Power delivery", root, "power")
    phases = int(c["vrm_phases"])
    vx0 = gb[0] + gb[3] + 4 + vd + 6
    rows = 8
    for i in range(phases):
        col, row = divmod(i, rows)
        b.add(f"vrm{i + 1}", f"Power stage {i + 1}", pw, "power", [vx0 + col * 9.5, 8 + row * 11.5, top, 8, 10, 5],
              "vrm-phase", explode=8)
    co = part(c["gpu-cooler"])
    nf = int(co["attrs"]["fans"])
    fw, fd, fh = (float(v) for v in co["attrs"]["fan_dims"])
    fan_x = [4 + (L - 4) * (i + 0.5) / nf - fw / 2 for i in range(nf)]
    cw_, cd_, chh = _dims(c["power-conn"])
    cx = 4 + PL - cw_ - 6
    for cand in [cx] + [fx + fw + 4 for fx in fan_x] + [fx - cw_ - 4 for fx in fan_x]:
        if 14 <= cand <= 4 + PL - cw_ - 4 and all(cand + cw_ <= fx or cand >= fx + fw for fx in fan_x):
            cx = cand
            break
    b.add("pwr_conn", part(c["power-conn"])["name"], pw, "power", [cx, pcb_h - cd_, top, cw_, cd_, chh],
          c["power-conn"], explode=8, mates=["cooler"], cfg_key="power-conn")
    cg = b.group("cooling_grp", "Cooler", root, "cooling")
    cz = top + 5.5
    _, _, fh_ = _dims(c["gpu-cooler"])
    cooler = b.add("cooler", co["name"], cg, "cooling", [4, 2, cz, L - 4, Hc - 4, fh_], c["gpu-cooler"], explode=35,
                   mass=co["mass_g"] - nf * 60, cfg_key="gpu-cooler")
    for i, fx in enumerate(fan_x):
        b.add(f"fan{i + 1}", f"Fan {i + 1}", cg, "cooling", [fx, (Hc - fd) / 2, cz + fh_ - fh, fw, fd, fh], None,
              explode=45, mass=60, mates=["cooler"], cfg_key="gpu-cooler")
    del cooler
    fg = b.group("fasteners", "Fasteners", root, "mechanical")
    for i, (mx, my) in enumerate([(gb[0] - 10, gb[1] - 10), (gb[0] + gb[3] + 10, gb[1] - 10),
                                  (gb[0] - 10, gb[1] + gb[4] + 10), (gb[0] + gb[3] + 10, gb[1] + gb[4] + 10)]):
        m = b.mount(f"MH{i + 1}", mx, my, pz, "pcb")
        b.add(f"screw{i + 1}", f"Spring screw MH{i + 1}", fg, "mechanical", [m["x"] - 1.25, m["y"] - 1.25, 0, 2.5, 2.5, 5],
              "screw-m25x5", explode=-30, mates=["pcb", "backplate", "cooler"])
        b.keepouts.append({"id": f"KO-MH{i + 1}", "kind": "mount", "x": m["x"] - 3.5, "y": m["y"] - 3.5, "w": 7, "h": 7})
    b.keepouts.append({"id": "KO-PCIE", "kind": "edge", "x": 4 + 20, "y": 0, "w": 89, "h": 6})


# ----------------------------------------------------------------------------- server board
def build_server_board(b: Builder) -> None:
    c = b.cfg
    W, D, CH = float(c["board_w"]), float(c["board_d"]), float(c["chassis_h"])
    b.envelope = [0, 0, 0, W, D, CH - 4]
    root = b.group("root", "Server board assembly", None, "pcb")
    b.board = b.add("board", "Mainboard PCB", root, "pcb", [0, 0, 0, W, D, 2.4], "pcb-server-16l",
                    mass=0.0016 * W * D * 2.4 * 1.9)
    top = 2.4
    n = int(c["cpu_qty"])
    per_side = int(c["dimms_per_cpu"]) // 2
    pitch, gap = 7.6, 4.0
    sw, sd, sh = _dims(c["cpu"])
    seg = per_side * pitch * 2 + sw + 2 * gap
    total = seg * n
    x = (W - total) / 2
    cy = D * 0.45
    cp = b.group("compute", "Processors", root, "compute")
    mg = b.group("memory_grp", "Memory", root, "memory")
    cg = b.group("cooling_grp", "Heatsinks", root, "cooling")
    pw = b.group("power", "Power delivery", root, "power")
    hw_, hd, hh = _dims(c["cpu-cooler"])
    k = 0
    for s in range(n):
        left = x + per_side * pitch
        sx = left + gap
        cpun = b.add(f"cpu{s + 1}", f"CPU{s + 1} {part(c['cpu'])['name']}", cp, "compute",
                     [sx, cy - sd / 2, top, sw, sd, sh], c["cpu"], explode=15, cfg_key="cpu")
        b.add(f"hs{s + 1}", f"Heatsink CPU{s + 1}", cg, "cooling",
              [sx + sw / 2 - hw_ / 2, cy - hd / 2, top + sh, hw_, hd, hh], c["cpu-cooler"], explode=50,
              cfg_key="cpu-cooler")
        for side in (0, 1):
            for j in range(per_side):
                if side == 0:
                    dx = left - (j + 1) * pitch + 0.3
                else:
                    dx = sx + sw + gap + j * pitch + 0.3
                k += 1
                b.add(f"slot{k}", f"DIMM slot {k}", mg, "memory", [dx, cy - 70, top, 7, 140, 8], "dimm-slot", explode=0)
                b.add(f"dimm{k}", f"{part(c['memory'])['name']} #{k}", mg, "memory", [dx + 0.5, cy - 66.7, top + 2, 6, 133.35, 31],
                      c["memory"], explode=30, mates=[f"slot{k}"], cfg_key="memory")
        for p in range(int(c["vrm_phases"])):
            b.add(f"vrm{s + 1}_{p + 1}", f"CPU{s + 1} power stage {p + 1}", pw, "power",
                  [sx + (p % 8) * 9, cy - sd / 2 - 16 - (p // 8) * 12, top, 8, 10, 5], "vrm-phase", explode=8)
        x += seg
        del cpun
    io = b.group("io", "Expansion", root, "io")
    for i in range(int(c["pcie_slots"])):
        b.add(f"pcie{i + 1}", f"PCIe x16 slot {i + 1}", io, "io", [10 + i * (W - 20) / max(1, int(c["pcie_slots"])), D - 22, top, 89, 8, 11],
              "pcie-x16-slot", explode=0)
    fg = b.group("fasteners", "Fasteners", root, "mechanical")
    for i, (mx, my) in enumerate([(6, 6), (W - 6, 6), (6, D - 6), (W - 6, D - 6), (W / 2, 6), (W / 2, D - 6)]):
        m = b.mount(f"MH{i + 1}", mx, my, 0, "board")
        b.add(f"screw{i + 1}", f"Screw MH{i + 1}", fg, "mechanical", [m["x"] - 1.25, m["y"] - 1.25, -2, 2.5, 2.5, 5],
              "screw-m25x5", explode=-15, mates=["board"])
        b.keepouts.append({"id": f"KO-MH{i + 1}", "kind": "mount", "x": m["x"] - 4, "y": m["y"] - 4, "w": 8, "h": 8})


# ----------------------------------------------------------------------------- processor package
def build_cpu_package(b: Builder) -> None:
    c = b.cfg
    b.envelope = [0, 0, 0, 40, 40, 6.0]
    root = b.group("root", "Processor package", None, "compute")
    b.board = b.add("substrate", "Package substrate", root, "mechanical", [0, 0, 0, 40, 40, 1.2], c["substrate"])
    dg = b.group("dies", "Dies", root, "compute")
    vz = 1.2
    b.add("vcache", "3D V-Cache die", dg, "memory", [7, 8, vz, 10, 7, 0.3], c["vcache"], explode=4, cfg_key="vcache")
    for i in range(int(c["ccd_qty"])):
        z = vz + (0.3 if i == 0 else 0.0)
        b.add(f"ccd{i + 1}", f"CCD {i + 1}", dg, "compute", [7, 8 + i * 15, z, 10, 7, 0.8], c["ccd"], explode=6,
              placeable=True, cfg_key="ccd")
    b.add("iod", "I/O die", dg, "compute", [22, 15, vz, 12.5, 10, 0.8], c["iod"], explode=6, placeable=True,
          cfg_key="iod")
    b.add("ihs", "Integrated heat spreader", root, "mechanical", [0, 0, 2.4, 40, 40, 2.4], c["ihs"], explode=12)


BUILDERS: dict[str, Callable[[Builder], None]] = {
    "laptop": build_laptop, "gpu-card": build_gpu_card, "server-board": build_server_board,
    "cpu-package": build_cpu_package,
}


# ----------------------------------------------------------------------------- checks
def _overlap(a: list[float], b: list[float]) -> list[float] | None:
    lo = [max(a[i], b[i]) for i in range(3)]
    hi = [min(a[i] + a[i + 3], b[i] + b[i + 3]) for i in range(3)]
    d = [hi[i] - lo[i] for i in range(3)]
    if min(d) <= 0.01:
        return None
    return d


def _gap(a: list[float], b: list[float]) -> float:
    """Euclidean clearance between two boxes (0 if touching/overlapping)."""
    s = 0.0
    for i in range(3):
        d = max(b[i] - (a[i] + a[i + 3]), a[i] - (b[i] + b[i + 3]), 0.0)
        s += d * d
    return math.sqrt(s)


def interference(nodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    parts_ = [n for n in nodes if n["kind"] == "part" and n["box"][3] > 0 and n["box"][4] > 0 and n["box"][5] > 0]
    out = []
    for i, a in enumerate(parts_):
        for b in parts_[i + 1:]:
            if b["id"] in a["mates"] or a["id"] in b["mates"]:
                continue
            d = _overlap(a["box"], b["box"])
            if d:
                out.append({"a": a["id"], "b": b["id"], "a_name": a["name"], "b_name": b["name"],
                            "overlap_mm": [round(v, 2) for v in d], "volume_mm3": round(d[0] * d[1] * d[2], 1)})
    return out


def envelope_violations(nodes: list[dict[str, Any]], env: list[float]) -> list[dict[str, Any]]:
    out = []
    for n in nodes:
        if n["kind"] != "part" or n["id"].startswith("screw") or n["id"] == "bracket":
            continue
        bx = n["box"]
        excess = max(env[0] - bx[0], env[1] - bx[1], env[2] - bx[2],
                     bx[0] + bx[3] - (env[0] + env[3]), bx[1] + bx[4] - (env[1] + env[4]),
                     bx[2] + bx[5] - (env[2] + env[5]))
        if excess > 0.01:
            out.append({"node": n["id"], "name": n["name"], "excess_mm": round(excess, 2)})
    return out


def clearances(nodes: list[dict[str, Any]], focus: list[str], env: list[float]) -> list[dict[str, Any]]:
    """For each focus part: headroom above it, and the nearest part it does not touch (service gap)."""
    byid = {n["id"]: n for n in nodes if n["kind"] == "part"}
    out = []
    for fid in focus:
        f = byid.get(fid)
        if not f:
            continue
        fb = f["box"]
        head = env[2] + env[5] - (fb[2] + fb[5])
        head_who = "enclosure envelope"
        best, who = math.inf, None
        for n in byid.values():
            if n["id"] == fid or n["id"] in f["mates"] or fid in n["mates"]:
                continue
            nb = n["box"]
            xy = nb[0] < fb[0] + fb[3] and nb[0] + nb[3] > fb[0] and nb[1] < fb[1] + fb[4] and nb[1] + nb[4] > fb[1]
            if xy and nb[2] >= fb[2] + fb[5] - 0.01:
                g = nb[2] - (fb[2] + fb[5])
                if g < head:
                    head, head_who = g, n["name"]
            g = _gap(fb, nb)
            if 0.01 < g < best:
                best, who = g, n
        out.append({"node": fid, "name": f["name"], "headroom_mm": round(head, 2), "above": head_who,
                    "nearest": who["id"] if who else None, "nearest_name": who["name"] if who else "",
                    "clearance_mm": round(best, 2) if who else None})
    return out


def mount_conflicts(b: Builder) -> list[dict[str, Any]]:
    out = []
    board = b.board
    for m in b.mounts:
        if board:
            bx = board["box"]
            if not (bx[0] + 1.5 <= m["x"] <= bx[0] + bx[3] - 1.5 and bx[1] + 1.5 <= m["y"] <= bx[1] + bx[4] - 1.5):
                out.append({"mount": m["id"], "message": f"{m['id']} is outside the board outline"})
                continue
        for n in b.nodes:
            if n["kind"] != "part" or n["id"] in (board or {}).get("id", "") or n["id"].startswith("screw"):
                continue
            if n.get("parent") in ("chassis", "display_grp", "input", "mech") or n["id"] in ("pcb", "board", "mainboard", "cooler", "backplate"):
                continue
            bx = n["box"]
            if bx[0] - 2.5 < m["x"] < bx[0] + bx[3] + 2.5 and bx[1] - 2.5 < m["y"] < bx[1] + bx[4] + 2.5 and \
                    bx[2] <= (m["z"] + 4):
                out.append({"mount": m["id"], "node": n["id"],
                            "message": f"{m['id']} is within 2.5 mm of {n['name']}"})
    return out


def keepout_violations(b: Builder) -> list[dict[str, Any]]:
    out = []
    for n in b.nodes:
        if n["kind"] != "part" or not n.get("placeable"):
            continue
        bx = n["box"]
        for k in b.keepouts:
            if k.get("layer") == "top" and bx[2] < k["z"] - 0.01:
                continue
            if bx[0] < k["x"] + k["w"] and bx[0] + bx[3] > k["x"] and bx[1] < k["y"] + k["h"] and bx[1] + bx[4] > k["y"]:
                out.append({"node": n["id"], "keepout": k["id"], "message": f"{n['name']} enters keep-out {k['id']}"})
        if b.board and n.get("parent") not in ("power",) and n["id"] != "battery":
            bb = b.board["box"]
            if bx[0] < bb[0] or bx[1] < bb[1] or bx[0] + bx[3] > bb[0] + bb[3] or bx[1] + bx[4] > bb[1] + bb[4]:
                out.append({"node": n["id"], "keepout": "board-outline",
                            "message": f"{n['name']} extends past the board outline"})
    return out


def build_assembly(template: str, cfg: dict[str, Any]) -> dict[str, Any]:
    b = Builder(cfg)
    BUILDERS[template](b)
    nodes = b.nodes
    parts_ = [n for n in nodes if n["kind"] == "part"]
    xs = [n["box"][0] for n in parts_] + [n["box"][0] + n["box"][3] for n in parts_]
    ys = [n["box"][1] for n in parts_] + [n["box"][1] + n["box"][4] for n in parts_]
    zs = [n["box"][2] for n in parts_] + [n["box"][2] + n["box"][5] for n in parts_]
    focus = [n["id"] for n in parts_ if n["subsystem"] in ("cooling", "io") or n["id"] in ("battery", "pwr_conn")]
    return {
        "template": template, "nodes": nodes, "mounts": b.mounts, "keepouts": b.keepouts,
        "envelope": b.envelope, "board": b.board["id"] if b.board else None,
        "extents": [min(xs), min(ys), min(zs), max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs)],
        "mass_g": round(sum(n["mass_g"] for n in parts_), 1),
        "checks": {
            "interference": interference(nodes),
            "envelope": envelope_violations(nodes, b.envelope),
            "clearance": clearances(nodes, focus, b.envelope),
            "mounts": mount_conflicts(b),
            "keepouts": keepout_violations(b),
        },
    }
