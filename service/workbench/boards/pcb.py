"""PCB layout: placed pads, ratsnest, design-rule checks, Gerber/Excellon export and
read-back verification of the exported files against the layout.

Units are millimetres in the board frame (origin lower-left, +y up), the same frame
Gerber uses, so no flip is needed between the layout and the manufacturing files.
"""
from __future__ import annotations

import io
import math
import re
import zipfile
from typing import Any, Optional

from ..netlist import Diagnostic, Netlist, build_netlist
from ..schema import Design, PcbLayout
from . import footprints as FP
from . import leonardo as L
from .parts import KIND_FOOTPRINTS, part

EPS = 1e-3


# ------------------------------------------------------------------ geometry helpers
def _pt_seg_dist(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> float:
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _seg_seg_dist(a: tuple, b: tuple, c: tuple, d: tuple) -> float:
    def ccw(p, q, r):
        return (r[1] - p[1]) * (q[0] - p[0]) - (q[1] - p[1]) * (r[0] - p[0])
    d1, d2, d3, d4 = ccw(c, d, a), ccw(c, d, b), ccw(a, b, c), ccw(a, b, d)
    if ((d1 > 0) != (d2 > 0)) and ((d3 > 0) != (d4 > 0)):
        return 0.0
    return min(_pt_seg_dist(*a, *c, *d), _pt_seg_dist(*b, *c, *d), _pt_seg_dist(*c, *a, *b), _pt_seg_dist(*d, *a, *b))


def point_in_poly(x: float, y: float, poly: list[list[float]]) -> bool:
    inside = False
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside


def dist_to_outline(x: float, y: float, poly: list[list[float]]) -> float:
    n = len(poly)
    return min(_pt_seg_dist(x, y, *poly[i], *poly[(i + 1) % n]) for i in range(n))


def _rect(cx: float, cy: float, w: float, h: float) -> tuple[float, float, float, float]:
    return (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)


def _rect_gap(a: tuple, b: tuple) -> float:
    dx = max(b[0] - a[2], a[0] - b[2], 0.0)
    dy = max(b[1] - a[3], a[1] - b[3], 0.0)
    return math.hypot(dx, dy)


def _pad_gap(p: dict[str, Any], q: dict[str, Any]) -> float:
    if p["shape"] == "circle" and q["shape"] == "circle":
        return max(0.0, math.hypot(p["x"] - q["x"], p["y"] - q["y"]) - p["w"] / 2 - q["w"] / 2)
    return _rect_gap(_rect(p["x"], p["y"], p["w"], p["h"]), _rect(q["x"], q["y"], q["w"], q["h"]))


def _seg_pad_gap(a: tuple, b: tuple, width: float, p: dict[str, Any]) -> float:
    if p["shape"] == "circle":
        return max(0.0, _pt_seg_dist(p["x"], p["y"], *a, *b) - p["w"] / 2 - width / 2)
    x0, y0, x1, y1 = _rect(p["x"], p["y"], p["w"], p["h"])
    if point_in_poly(a[0], a[1], [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]):
        return 0.0
    edges = [((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))]
    return max(0.0, min(_seg_seg_dist(a, b, e[0], e[1]) for e in edges) - width / 2)


# ------------------------------------------------------------------ placement view
def footprint_for(c: Any) -> tuple[Optional[str], dict[str, list[str]]]:
    if c.kind == "U":
        p = part(c.part)
        return (p["footprint"], p["pad_map"]) if p else (None, {})
    if c.kind in KIND_FOOTPRINTS:
        fid, pm = KIND_FOOTPRINTS[c.kind]
        return c.params.get("footprint") or fid, pm
    return None, {}


def placed(design: Design, nl: Optional[Netlist] = None) -> dict[str, Any]:
    """World-space pads, courtyards, silk and holes for every placed footprint."""
    pcb = design.pcb or PcbLayout()
    nl = nl or build_netlist(design)
    comps = {c.id: c for c in design.components}
    pads, items, holes, keepouts = [], [], [], []
    for fpl in pcb.footprints:
        c = comps.get(fpl.component)
        try:
            fp = FP.get(fpl.footprint)
        except KeyError:
            continue
        _, pad_map = footprint_for(c) if c else (None, {})
        pad_port = {pad: port for port, pl in pad_map.items() for pad in pl}
        bottom = fpl.side == "bottom"
        for p in fp["pads"]:
            x, y = FP.transform(p["x"], p["y"], fpl.x, fpl.y, fpl.rotation, bottom)
            w, h = FP.pad_size(p, fpl.rotation)
            port = pad_port.get(p["name"])
            net = nl.port_net.get(f"{fpl.component}.{port}") if port else None
            layers = ["F.Cu", "B.Cu"] if p["drill"] else (["B.Cu"] if bottom else ["F.Cu"])
            pads.append({"component": fpl.component, "ref": c.ref if c else "?", "pad": p["name"], "port": port, "net": net,
                         "x": x, "y": y, "w": w, "h": h, "shape": p["shape"], "drill": p["drill"], "layers": layers})
        cx0, cy0 = FP.transform(fp["courtyard"][0], fp["courtyard"][1], fpl.x, fpl.y, fpl.rotation, bottom)
        cx1, cy1 = FP.transform(fp["courtyard"][2], fp["courtyard"][3], fpl.x, fpl.y, fpl.rotation, bottom)
        silk = []
        for seg in fp["silk"]:
            a = FP.transform(seg[0], seg[1], fpl.x, fpl.y, fpl.rotation, bottom)
            b = FP.transform(seg[2], seg[3], fpl.x, fpl.y, fpl.rotation, bottom)
            silk.append([*a, *b])
        items.append({"component": fpl.component, "ref": c.ref if c else "?", "footprint": fp["id"], "side": fpl.side,
                      "x": fpl.x, "y": fpl.y, "rotation": fpl.rotation, "board_interface": fp["id"] == "LEONARDO-SHIELD",
                      "courtyard": [min(cx0, cx1), min(cy0, cy1), max(cx0, cx1), max(cy0, cy1)], "silk": silk,
                      "height_mm": fp["height_mm"]})
        for hdef in fp["holes"]:
            hx, hy = FP.transform(hdef["x"], hdef["y"], fpl.x, fpl.y, fpl.rotation, bottom)
            holes.append({"x": hx, "y": hy, "drill": hdef["drill"], "label": f"{c.ref if c else ''} mounting hole"})
        for k in fp["keepouts"]:
            a = FP.transform(k["x0"], k["y0"], fpl.x, fpl.y, fpl.rotation, bottom)
            b = FP.transform(k["x1"], k["y1"], fpl.x, fpl.y, fpl.rotation, bottom)
            keepouts.append({"label": k["label"], "rect": [min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])],
                             "owner": fpl.component})
    for h in pcb.holes:
        holes.append({"x": h.x, "y": h.y, "drill": h.drill, "label": h.label})
    return {"pads": pads, "footprints": items, "holes": holes, "keepouts": keepouts, "outline": pcb.outline,
            "tracks": [t.model_dump() for t in pcb.tracks], "rules": pcb.rules.model_dump()}


def ratsnest(view: dict[str, Any]) -> list[dict[str, Any]]:
    """Unrouted connections: minimum spanning tree per net over pad clusters already joined by tracks."""
    by_net: dict[str, list[int]] = {}
    pads = view["pads"]
    for i, p in enumerate(pads):
        if p["net"]:
            by_net.setdefault(p["net"], []).append(i)
    parent = list(range(len(pads)))

    def find(a: int) -> int:
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def union(a: int, b: int) -> None:
        parent[find(a)] = find(b)

    # pads of one footprint that share a port are joined internally (e.g. tact switch 1/2)
    seen: dict[tuple, int] = {}
    for i, p in enumerate(pads):
        if p["port"]:
            k = (p["component"], p["port"])
            if k in seen:
                union(i, seen[k])
            else:
                seen[k] = i
    for t in view["tracks"]:
        touched = []
        for i, p in enumerate(pads):
            if p["net"] != t["net"] or t["layer"] not in p["layers"]:
                continue
            for (x, y) in t["points"]:
                if abs(x - p["x"]) <= p["w"] / 2 + EPS and abs(y - p["y"]) <= p["h"] / 2 + EPS:
                    touched.append(i)
                    break
        for a, b in zip(touched, touched[1:]):
            union(a, b)
    lines = []
    for net, idx in sorted(by_net.items()):
        clusters: dict[int, list[int]] = {}
        for i in idx:
            clusters.setdefault(find(i), []).append(i)
        groups = list(clusters.values())
        if len(groups) < 2:
            continue
        joined = [groups[0]]
        rest = groups[1:]
        while rest:  # Prim over clusters
            best = None
            for gi, g in enumerate(rest):
                for a in (i for jg in joined for i in jg):
                    for b in g:
                        d = math.hypot(pads[a]["x"] - pads[b]["x"], pads[a]["y"] - pads[b]["y"])
                        if best is None or d < best[0]:
                            best = (d, a, b, gi)
            _, a, b, gi = best  # type: ignore[misc]
            lines.append({"net": net, "a": [pads[a]["x"], pads[a]["y"]], "b": [pads[b]["x"], pads[b]["y"]],
                          "from": f"{pads[a]['ref']}.{pads[a]['pad']}", "to": f"{pads[b]['ref']}.{pads[b]['pad']}"})
            joined.append(rest.pop(gi))
    return lines


# ------------------------------------------------------------------ design rules
def drc(design: Design, nl: Optional[Netlist] = None) -> dict[str, Any]:
    nl = nl or build_netlist(design)
    view = placed(design, nl)
    rules = (design.pcb or PcbLayout()).rules
    out: list[Diagnostic] = []
    outline = view["outline"]
    if len(outline) < 3:
        out.append(Diagnostic("error", "no_outline", "The board has no outline.", hint="Set the board outline in the PCB tab."))
        return {"diagnostics": [d.as_dict() for d in out], "view": view, "ratsnest": [], "summary": {}}
    area = 0.5 * abs(sum(outline[i][0] * outline[(i + 1) % len(outline)][1] - outline[(i + 1) % len(outline)][0] * outline[i][1]
                         for i in range(len(outline))))
    if area <= 0:
        out.append(Diagnostic("error", "bad_outline", "The board outline has zero area."))

    placed_ids = {f["component"] for f in view["footprints"]}
    for c in design.components:
        fid, _ = footprint_for(c)
        if fid and c.id not in placed_ids:
            out.append(Diagnostic("warning", "not_placed", f"{c.ref} has no footprint on the PCB.", c.id,
                                  "Use Place unplaced parts in the PCB tab."))
    comps = {c.id: c for c in design.components}
    for fpl in (design.pcb.footprints if design.pcb else []):
        if fpl.component not in comps:
            out.append(Diagnostic("error", "orphan_footprint", f"Footprint {fpl.footprint} belongs to a deleted component.",
                                  hint="Remove it from the PCB."))
        try:
            FP.get(fpl.footprint)
        except KeyError:
            out.append(Diagnostic("error", "unknown_footprint", f"Footprint {fpl.footprint!r} is not in the library.", fpl.component))

    pads = view["pads"]
    # pads inside the outline and away from the edge
    for p in pads:
        ext = max(p["w"], p["h"]) / 2
        if not point_in_poly(p["x"], p["y"], outline):
            out.append(Diagnostic("error", "pad_off_board", f"{p['ref']} pad {p['pad']} is outside the board outline.",
                                  p["component"], net=p["net"]))
        elif dist_to_outline(p["x"], p["y"], outline) - ext < rules.edge_clearance - EPS:
            out.append(Diagnostic("error", "edge_clearance", f"{p['ref']} pad {p['pad']} is closer than {rules.edge_clearance} mm "
                                  "to the board edge.", p["component"], net=p["net"]))
        if p["drill"]:
            if p["drill"] < rules.min_drill - EPS:
                out.append(Diagnostic("error", "min_drill", f"{p['ref']} pad {p['pad']}: drill {p['drill']} mm is below "
                                      f"{rules.min_drill} mm.", p["component"]))
            if (min(p["w"], p["h"]) - p["drill"]) / 2 < rules.min_annular - EPS:
                out.append(Diagnostic("error", "annular_ring", f"{p['ref']} pad {p['pad']}: annular ring below "
                                      f"{rules.min_annular} mm.", p["component"]))
    # pad-to-pad clearance between different nets on a shared layer
    for i in range(len(pads)):
        p = pads[i]
        for j in range(i + 1, len(pads)):
            q = pads[j]
            if p["component"] == q["component"] and p["port"] and p["port"] == q["port"]:
                continue
            if not set(p["layers"]) & set(q["layers"]):
                continue
            if p["net"] and p["net"] == q["net"]:
                continue
            if abs(p["x"] - q["x"]) > 20 or abs(p["y"] - q["y"]) > 20:
                continue
            gap = _pad_gap(p, q)
            if gap < rules.clearance - EPS:
                out.append(Diagnostic("error", "clearance", f"{p['ref']}.{p['pad']} and {q['ref']}.{q['pad']} are {gap:.3f} mm apart "
                                      f"(rule {rules.clearance} mm).", p["component"], net=p["net"] or q["net"]))
    # courtyard overlap (same side), board interface footprints excluded
    fps = [f for f in view["footprints"] if not f["board_interface"]]
    for i in range(len(fps)):
        for j in range(i + 1, len(fps)):
            a, b = fps[i], fps[j]
            if a["side"] != b["side"]:
                continue
            A, B = a["courtyard"], b["courtyard"]
            if A[0] < B[2] - EPS and B[0] < A[2] - EPS and A[1] < B[3] - EPS and B[1] < A[3] - EPS:
                out.append(Diagnostic("error", "courtyard_overlap", f"{a['ref']} and {b['ref']} overlap.", a["component"],
                                      "Move one of them."))
    # holes
    for h in view["holes"]:
        r = h["drill"] / 2
        if not point_in_poly(h["x"], h["y"], outline) or dist_to_outline(h["x"], h["y"], outline) < r + rules.edge_clearance - EPS:
            out.append(Diagnostic("error", "hole_edge", f"{h['label']} at ({h['x']:.2f}, {h['y']:.2f}) mm is too close to or off the edge."))
        for p in pads:
            gap = math.hypot(p["x"] - h["x"], p["y"] - h["y"]) - r - max(p["w"], p["h"]) / 2
            if gap < rules.clearance - EPS:
                out.append(Diagnostic("error", "hole_clearance", f"{p['ref']}.{p['pad']} is too close to the {h['label'].lower()} "
                                      f"({gap:.2f} mm).", p["component"], net=p["net"]))
        for f in fps:
            C = f["courtyard"]
            if _rect_gap(C, (h["x"] - r, h["y"] - r, h["x"] + r, h["y"] + r)) <= 0:
                out.append(Diagnostic("error", "hole_courtyard", f"{f['ref']} sits over the {h['label'].lower()}.", f["component"]))
    # keep-outs (tall parts on the Leonardo under a shield)
    for k in view["keepouts"]:
        for f in fps:
            C = f["courtyard"]
            K = k["rect"]
            if C[0] < K[2] and K[0] < C[2] and C[1] < K[3] and K[1] < C[3] and f["side"] == "bottom":
                out.append(Diagnostic("error", "keepout", f"{f['ref']} is in the keep-out over the {k['label']}.", f["component"]))
    # tracks
    for t in view["tracks"]:
        if t["width"] < rules.track_width - EPS:
            out.append(Diagnostic("warning", "track_width", f"Track on {t['net']} is {t['width']} mm wide (rule {rules.track_width} mm).",
                                  net=t["net"]))
        pts = t["points"]
        for a, b in zip(pts, pts[1:]):
            for pt in (a, b):
                if not point_in_poly(pt[0], pt[1], outline):
                    out.append(Diagnostic("error", "track_off_board", f"Track on {t['net']} leaves the board.", net=t["net"]))
            for p in pads:
                if p["net"] == t["net"] or t["layer"] not in p["layers"]:
                    continue
                gap = _seg_pad_gap(tuple(a), tuple(b), t["width"], p)
                if gap < rules.clearance - EPS:
                    out.append(Diagnostic("error", "track_clearance", f"Track on {t['net']} passes {gap:.3f} mm from "
                                          f"{p['ref']}.{p['pad']} ({p['net'] or 'no net'}).", p["component"], net=t["net"]))
    for i, t in enumerate(view["tracks"]):
        for u in view["tracks"][i + 1:]:
            if t["net"] == u["net"] or t["layer"] != u["layer"]:
                continue
            for a, b in zip(t["points"], t["points"][1:]):
                for c, d in zip(u["points"], u["points"][1:]):
                    gap = _seg_seg_dist(tuple(a), tuple(b), tuple(c), tuple(d)) - t["width"] / 2 - u["width"] / 2
                    if gap < rules.clearance - EPS:
                        out.append(Diagnostic("error", "track_clearance", f"Tracks on {t['net']} and {u['net']} are {max(gap, 0):.3f} mm apart.",
                                              net=t["net"]))
    # shield compatibility: Leonardo headers must stay at the R3 positions for a shield to fit
    std = {f"LEO_{h['id']}": (L.mil_to_mm(h["pins"][0]["x"]), L.mil_to_mm(h["pins"][0]["y"])) for h in L.HEADERS}
    for f in view["footprints"]:
        if f["footprint"] in std:
            sx, sy = std[f["footprint"]]
            if abs(f["x"] - sx) > 0.01 or abs(f["y"] - sy) > 0.01 or f["rotation"] != 0:
                out.append(Diagnostic("warning", "header_moved", f"{f['ref']} is not at the Arduino R3 position "
                                      f"({sx:.2f}, {sy:.2f}) mm; R3 shields will not fit.", f["component"]))
    rats = ratsnest(view)
    if rats:
        nets = sorted({r["net"] for r in rats})
        out.append(Diagnostic("warning", "unrouted", f"{len(rats)} connections on {len(nets)} nets are not routed yet "
                              "(ratsnest shown in the PCB tab).", hint="Draw tracks, or route in a dedicated PCB tool."))
    xs = [p[0] for p in outline]
    ys = [p[1] for p in outline]
    summary = {"width_mm": round(max(xs) - min(xs), 3), "height_mm": round(max(ys) - min(ys), 3), "area_mm2": round(area, 2),
               "footprints": len(view["footprints"]), "pads": len(pads), "holes": len(view["holes"]),
               "tracks": len(view["tracks"]), "unrouted": len(rats),
               "errors": sum(d.severity == "error" for d in out), "warnings": sum(d.severity == "warning" for d in out)}
    return {"diagnostics": [d.as_dict() for d in out], "view": view, "ratsnest": rats, "summary": summary}


# ------------------------------------------------------------------ Gerber / Excellon
def _g(v: float) -> str:
    return str(int(round(v * 1_000_000)))


class _Gerber:
    def __init__(self, function: str, polarity: str = "Positive") -> None:
        self.head = ["%TF.GenerationSoftware,MicroelectronicsWorkbench,Leonardo,1.0*%", f"%TF.FileFunction,{function}*%",
                     f"%TF.FilePolarity,{polarity}*%", "%FSLAX46Y46*%", "%MOMM*%", "%LPD*%"]
        self.ap: dict[tuple, int] = {}
        self.body: list[str] = []
        self.cur: Optional[int] = None

    def aperture(self, shape: str, w: float, h: float) -> int:
        key = (shape, round(w, 4), round(h, 4))
        if key not in self.ap:
            self.ap[key] = 10 + len(self.ap)
        d = self.ap[key]
        if self.cur != d:
            self.body.append(f"D{d}*")
            self.cur = d
        return d

    def flash(self, shape: str, x: float, y: float, w: float, h: float) -> None:
        self.aperture(shape, w, h)
        self.body.append(f"X{_g(x)}Y{_g(y)}D03*")

    def path(self, pts: list[list[float]], width: float) -> None:
        if len(pts) < 2:
            return
        self.aperture("circle", width, width)
        self.body.append(f"X{_g(pts[0][0])}Y{_g(pts[0][1])}D02*")
        for x, y in pts[1:]:
            self.body.append(f"X{_g(x)}Y{_g(y)}D01*")

    def text(self) -> str:
        defs = []
        for (shape, w, h), d in self.ap.items():
            if shape == "circle":
                defs.append(f"%ADD{d}C,{w:.4f}*%")
            elif shape == "rect":
                defs.append(f"%ADD{d}R,{w:.4f}X{h:.4f}*%")
            else:
                defs.append(f"%ADD{d}O,{w:.4f}X{h:.4f}*%")
        return "\n".join(self.head + defs + ["G01*"] + self.body + ["M02*"]) + "\n"


def _shape(p: dict[str, Any]) -> str:
    return {"circle": "circle", "rect": "rect", "oval": "oval"}[p["shape"]]


def manufacturing_files(design: Design, base: str = "board") -> dict[str, str]:
    view = placed(design)
    rules = (design.pcb or PcbLayout()).rules
    m = rules.mask_expansion
    files: dict[str, str] = {}
    layers = {"F.Cu": _Gerber("Copper,L1,Top"), "B.Cu": _Gerber("Copper,L2,Bot"),
              "F.Mask": _Gerber("Soldermask,Top", "Negative"), "B.Mask": _Gerber("Soldermask,Bot", "Negative"),
              "F.SilkS": _Gerber("Legend,Top"), "Edge.Cuts": _Gerber("Profile,NP")}
    for p in view["pads"]:
        for lay in p["layers"]:
            layers[lay].flash(_shape(p), p["x"], p["y"], p["w"], p["h"])
            mask = "F.Mask" if lay == "F.Cu" else "B.Mask"
            layers[mask].flash(_shape(p), p["x"], p["y"], p["w"] + 2 * m, p["h"] + 2 * m)
    for t in view["tracks"]:
        layers[t["layer"]].path(t["points"], t["width"])
    for f in view["footprints"]:
        if f["side"] == "top" and not f["board_interface"]:
            for s in f["silk"]:
                layers["F.SilkS"].path([[s[0], s[1]], [s[2], s[3]]], 0.15)
        elif f["board_interface"]:
            for s in f["silk"]:
                layers["F.SilkS"].path([[s[0], s[1]], [s[2], s[3]]], 0.15)
    ol = view["outline"]
    if ol:
        layers["Edge.Cuts"].path(ol + [ol[0]], 0.1)
    names = {"F.Cu": "F_Cu.gtl", "B.Cu": "B_Cu.gbl", "F.Mask": "F_Mask.gts", "B.Mask": "B_Mask.gbs",
             "F.SilkS": "F_SilkS.gto", "Edge.Cuts": "Edge_Cuts.gm1"}
    for lay, g in layers.items():
        files[f"{base}-{names[lay]}"] = g.text()
    files[f"{base}-PTH.drl"] = _excellon([(p["x"], p["y"], p["drill"]) for p in view["pads"] if p["drill"]], plated=True)
    files[f"{base}-NPTH.drl"] = _excellon([(h["x"], h["y"], h["drill"]) for h in view["holes"]], plated=False)
    return files


def _excellon(hits: list[tuple[float, float, float]], plated: bool) -> str:
    tools: dict[float, int] = {}
    for _, _, d in hits:
        tools.setdefault(round(d, 3), len(tools) + 1)
    lines = ["M48", f"; DRILL file, {'plated' if plated else 'non-plated'} holes, Microelectronics Workbench",
             f"; #@! TF.FileFunction,{'Plated' if plated else 'NonPlated'},1,2,{'PTH' if plated else 'NPTH'}", "FMAT,2", "METRIC"]
    for d, t in tools.items():
        lines.append(f"T{t}C{d:.3f}")
    lines += ["%", "G90", "G05"]
    for d, t in tools.items():
        lines.append(f"T{t}")
        for x, y, dd in hits:
            if round(dd, 3) == d:
                lines.append(f"X{x:.3f}Y{y:.3f}")
    lines.append("M30")
    return "\n".join(lines) + "\n"


def manufacturing_zip(design: Design, base: str = "board") -> bytes:
    files = manufacturing_files(design, base)
    rep = verify_files(design, files)
    bio = io.BytesIO()
    with zipfile.ZipFile(bio, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in files.items():
            z.writestr(name, text)
        lines = [f"{base} manufacturing files (Gerber X2 RS-274X, Excellon)", "Units: millimetres. Origin: board lower-left corner.",
                 f"Board: {rep['board']['width_mm']} x {rep['board']['height_mm']} mm, 2 layers, "
                 f"{(design.pcb or PcbLayout()).thickness_mm} mm.",
                 f"Read-back check against the layout: {'PASS' if rep['ok'] else 'FAIL'}"]
        for row in rep["layers"]:
            lines.append(f"  {row['file']}: expected {row['expected']}, found {row['found']}, mismatches {row['mismatches']}")
        lines.append("Leonardo geometry status: " + L.GEOMETRY_STATUS[1])
        lines.append(L.LICENSE)
        z.writestr("README.txt", "\n".join(lines) + "\n")
    return bio.getvalue()


# ------------------------------------------------------------------ read-back verification
def parse_gerber(text: str) -> dict[str, Any]:
    ap: dict[int, tuple] = {}
    flashes, draws = [], []
    cur = None
    x = y = 0.0
    scale = 1e-6
    for m in re.finditer(r"%FSLAX(\d)(\d)Y\d\d\*%", text):
        scale = 10 ** -int(m.group(2))
    for m in re.finditer(r"%ADD(\d+)([CRO]),([\d.]+)(?:X([\d.]+))?\*%", text):
        shape = {"C": "circle", "R": "rect", "O": "oval"}[m.group(2)]
        w = float(m.group(3))
        h = float(m.group(4)) if m.group(4) else w
        ap[int(m.group(1))] = (shape, w, h)
    body = re.sub(r"%[^%]*%", "", text)
    for stmt in body.split("*"):
        stmt = stmt.strip()
        if not stmt:
            continue
        m = re.fullmatch(r"D(\d+)", stmt)
        if m and int(m.group(1)) >= 10:
            cur = int(m.group(1))
            continue
        m = re.fullmatch(r"(?:X(-?\d+))?(?:Y(-?\d+))?D0([123])", stmt)
        if m:
            nx = int(m.group(1)) * scale if m.group(1) else x
            ny = int(m.group(2)) * scale if m.group(2) else y
            op = m.group(3)
            if op == "3":
                flashes.append((round(nx, 4), round(ny, 4), ap.get(cur)))
            elif op == "1":
                draws.append(((round(x, 4), round(y, 4)), (round(nx, 4), round(ny, 4)), ap.get(cur)))
            x, y = nx, ny
    return {"apertures": ap, "flashes": flashes, "draws": draws}


def parse_excellon(text: str) -> list[tuple[float, float, float]]:
    tools: dict[int, float] = {}
    cur = None
    hits = []
    for line in text.splitlines():
        line = line.strip()
        m = re.fullmatch(r"T(\d+)C([\d.]+)", line)
        if m:
            tools[int(m.group(1))] = float(m.group(2))
            continue
        m = re.fullmatch(r"T(\d+)", line)
        if m:
            cur = int(m.group(1))
            continue
        m = re.fullmatch(r"X(-?[\d.]+)Y(-?[\d.]+)", line)
        if m and cur is not None:
            hits.append((float(m.group(1)), float(m.group(2)), tools[cur]))
    return hits


def verify_files(design: Design, files: dict[str, str]) -> dict[str, Any]:
    """Parse the exported files and compare every flash, drill hit and the outline with the layout."""
    view = placed(design)
    m = (design.pcb or PcbLayout()).rules.mask_expansion
    rows = []

    def find(suffix: str) -> Optional[str]:
        return next((v for k, v in files.items() if k.endswith(suffix)), None)

    def cmp_flashes(fname: str, expected: list[tuple], text: Optional[str]) -> None:
        if text is None:
            rows.append({"file": fname, "expected": len(expected), "found": 0, "mismatches": len(expected), "detail": ["missing file"]})
            return
        got = parse_gerber(text)["flashes"]
        pool = list(got)
        bad = []
        for (x, y, shape, w, h, what) in expected:
            hit = next((g for g in pool if abs(g[0] - x) < EPS and abs(g[1] - y) < EPS and g[2]
                        and g[2][0] == shape and abs(g[2][1] - w) < EPS and abs(g[2][2] - h) < EPS), None)
            if hit:
                pool.remove(hit)
            else:
                bad.append(f"missing {what} at ({x:.3f}, {y:.3f})")
        bad += [f"extra flash at ({g[0]:.3f}, {g[1]:.3f})" for g in pool]
        rows.append({"file": fname, "expected": len(expected), "found": len(got), "mismatches": len(bad), "detail": bad[:20]})

    for lay, suffix in (("F.Cu", "F_Cu.gtl"), ("B.Cu", "B_Cu.gbl")):
        exp = [(p["x"], p["y"], p["shape"], p["w"], p["h"], f"{p['ref']}.{p['pad']}") for p in view["pads"] if lay in p["layers"]]
        cmp_flashes(suffix, exp, find(suffix))
    for lay, suffix in (("F.Cu", "F_Mask.gts"), ("B.Cu", "B_Mask.gbs")):
        exp = [(p["x"], p["y"], p["shape"], round(p["w"] + 2 * m, 4), round(p["h"] + 2 * m, 4), f"mask {p['ref']}.{p['pad']}")
               for p in view["pads"] if lay in p["layers"]]
        cmp_flashes(suffix, exp, find(suffix))
    # tracks
    for lay, suffix in (("F.Cu", "F_Cu.gtl"), ("B.Cu", "B_Cu.gbl")):
        text = find(suffix)
        segs = [(tuple(a), tuple(b), t["width"]) for t in view["tracks"] if t["layer"] == lay for a, b in zip(t["points"], t["points"][1:])]
        got = parse_gerber(text)["draws"] if text else []
        missing = [s for s in segs if not any(abs(g[0][0] - s[0][0]) < EPS and abs(g[0][1] - s[0][1]) < EPS and abs(g[1][0] - s[1][0]) < EPS
                                              and abs(g[1][1] - s[1][1]) < EPS and g[2] and abs(g[2][1] - s[2]) < EPS for g in got)]
        rows.append({"file": f"{suffix} (tracks)", "expected": len(segs), "found": len(got), "mismatches": len(missing) + max(0, len(got) - len(segs)),
                     "detail": [f"missing track segment {s[0]}-{s[1]}" for s in missing][:20]})
    # drills
    for suffix, exp in (("PTH.drl", [(p["x"], p["y"], p["drill"]) for p in view["pads"] if p["drill"]]),
                        ("NPTH.drl", [(h["x"], h["y"], h["drill"]) for h in view["holes"]])):
        text = find(suffix)
        got = parse_excellon(text) if text else []
        pool = list(got)
        bad = []
        for x, y, d in exp:
            hit = next((g for g in pool if abs(g[0] - x) < 0.0006 and abs(g[1] - y) < 0.0006 and abs(g[2] - d) < 0.0006), None)
            if hit:
                pool.remove(hit)
            else:
                bad.append(f"missing {d} mm hole at ({x:.3f}, {y:.3f})")
        bad += [f"extra hole at ({g[0]}, {g[1]})" for g in pool]
        rows.append({"file": suffix, "expected": len(exp), "found": len(got), "mismatches": len(bad), "detail": bad[:20]})
    # outline
    ol = view["outline"]
    text = find("Edge_Cuts.gm1")
    draws = parse_gerber(text)["draws"] if text else []
    verts = [d[0] for d in draws]
    bad = [f"outline vertex {p} not in profile" for p in ol if not any(abs(v[0] - p[0]) < EPS and abs(v[1] - p[1]) < EPS for v in verts)]
    closed = bool(draws) and abs(draws[-1][1][0] - draws[0][0][0]) < EPS and abs(draws[-1][1][1] - draws[0][0][1]) < EPS
    if not closed:
        bad.append("profile is not closed")
    rows.append({"file": "Edge_Cuts.gm1", "expected": len(ol), "found": len(draws), "mismatches": len(bad), "detail": bad})
    xs = [p[0] for p in ol] or [0]
    ys = [p[1] for p in ol] or [0]
    gx = [c for d in draws for c in (d[0][0], d[1][0])] or [0]
    gy = [c for d in draws for c in (d[0][1], d[1][1])] or [0]
    board = {"width_mm": round(max(xs) - min(xs), 3), "height_mm": round(max(ys) - min(ys), 3),
             "gerber_width_mm": round(max(gx) - min(gx), 3), "gerber_height_mm": round(max(gy) - min(gy), 3)}
    ok = all(r["mismatches"] == 0 for r in rows) and abs(board["width_mm"] - board["gerber_width_mm"]) < EPS \
        and abs(board["height_mm"] - board["gerber_height_mm"]) < EPS
    return {"ok": ok, "layers": rows, "board": board}
