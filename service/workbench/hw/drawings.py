"""2D drawings generated from the 3D assembly: orthographic views, a section, an exploded view and a
detail view, with dimensions, tolerances, mounting-hole coordinates, part balloons and a title block.
Views are returned as simple primitives (millimetres, y up) that the UI renders as SVG; the same
primitives are written to SVG and DXF files for export."""
from __future__ import annotations

import html
from typing import Any

GENERAL_TOL = "±0.20 mm unless noted"
# covers drawn as outlines so the parts inside stay visible
OUTLINE = {"display", "deck", "bottom_cover", "cooler", "backplate", "ihs"}


def _leaves(asm: dict[str, Any]) -> list[dict[str, Any]]:
    return [n for n in asm["nodes"] if n["kind"] == "part" and min(n["box"][3:6]) > 0]


def _proj(b: list[float], view: str, ext: list[float]) -> tuple[float, float, float, float]:
    x, y, z, w, d, h = b
    X0, Y0, Z0, EW, ED, EH = ext
    if view == "top":
        return x, y, w, d
    if view == "bottom":
        return X0 + EW - (x - X0) - w, y, w, d
    if view == "front":
        return x, z, w, h
    if view == "rear":
        return X0 + EW - (x - X0) - w, z, w, h
    if view == "left":
        return Y0 + ED - (y - Y0) - d, z, d, h
    if view == "right":
        return y, z, d, h
    raise ValueError(view)


_DEPTH = {"top": lambda b: b[2] + b[5], "bottom": lambda b: -b[2], "front": lambda b: -b[1],
          "rear": lambda b: b[1] + b[4], "left": lambda b: -b[0], "right": lambda b: b[0] + b[3]}

VIEW_TITLES = {"top": "Top view", "bottom": "Bottom view", "front": "Front elevation", "rear": "Rear elevation",
               "left": "Left side elevation", "right": "Right side elevation"}


def _bounds(prims: list[dict[str, Any]]) -> list[float]:
    us, vs = [], []
    for p in prims:
        if p["t"] == "rect":
            us += [p["u"], p["u"] + p["w"]]
            vs += [p["v"], p["v"] + p["h"]]
        elif p["t"] == "circle":
            us += [p["cx"] - p["r"], p["cx"] + p["r"]]
            vs += [p["cy"] - p["r"], p["cy"] + p["r"]]
    if not us:
        return [0, 0, 1, 1]
    return [min(us), min(vs), max(us), max(vs)]


def _with_dims(prims: list[dict[str, Any]], horiz: str, vert: str) -> list[float]:
    b = _bounds(prims)
    w, h = b[2] - b[0], b[3] - b[1]
    gap = max(6.0, 0.06 * max(w, h))
    prims.append({"t": "dim", "x1": b[0], "y1": b[1], "x2": b[2], "y2": b[1], "off": -gap, "dir": "h",
                  "text": f"{w:.1f} ±0.5 ({horiz})"})
    prims.append({"t": "dim", "x1": b[0], "y1": b[1], "x2": b[0], "y2": b[3], "off": -gap, "dir": "v",
                  "text": f"{h:.1f} ±0.3 ({vert})"})
    return [b[0] - 2.2 * gap, b[1] - 2.2 * gap, b[2] + gap, b[3] + gap]


def build_drawings(asm: dict[str, Any], items: dict[str, int], meta: dict[str, Any]) -> dict[str, Any]:
    leaves = _leaves(asm)
    ext = asm["extents"]
    views: list[dict[str, Any]] = []
    for v in ("top", "bottom", "front", "rear", "left", "right"):
        prims: list[dict[str, Any]] = []
        for n in sorted(leaves, key=lambda n: _DEPTH[v](n["box"])):
            if n["id"].startswith("screw") and v not in ("top", "bottom"):
                continue
            u, vv, w, h = _proj(n["box"], v, ext)
            prims.append({"t": "rect", "u": u, "v": vv, "w": w, "h": h, "node": n["id"], "sub": n["subsystem"],
                          "outline": n["id"] in OUTLINE})
        if v in ("top", "bottom"):
            for m in asm["mounts"]:
                cx = m["x"] if v == "top" else ext[0] + ext[3] - (m["x"] - ext[0])
                prims.append({"t": "circle", "cx": cx, "cy": m["y"], "r": 1.1, "label": m["id"], "mount": m["id"]})
        if v == "top":
            for n in leaves:
                if n["id"] in items and n["box"][3] * n["box"][4] > 150 and not n["id"].startswith("screw"):
                    u, vv, w, h = _proj(n["box"], v, ext)
                    prims.append({"t": "balloon", "x": u + w / 2, "y": vv + h / 2, "text": str(items[n["id"]]), "node": n["id"]})
        horiz, vert = {"top": ("X", "Y"), "bottom": ("X", "Y"), "front": ("X", "Z"), "rear": ("X", "Z"),
                       "left": ("Y", "Z"), "right": ("Y", "Z")}[v]
        box = _with_dims(prims, horiz, vert)
        views.append({"id": v, "title": VIEW_TITLES[v], "kind": "orthographic", "box": box, "prims": prims})
    # section A-A through the middle of the main board (or the assembly)
    board = next((n for n in leaves if n["id"] == asm.get("board")), None)
    yc = (board["box"][1] + board["box"][4] / 2) if board else ext[1] + ext[4] / 2
    sec = []
    for n in sorted(leaves, key=lambda n: -n["box"][1]):
        b = n["box"]
        if b[1] <= yc <= b[1] + b[4]:
            sec.append({"t": "rect", "u": b[0], "v": b[2], "w": b[3], "h": b[5], "node": n["id"], "sub": n["subsystem"], "hatch": True})
    box = _with_dims(sec, "X", "Z")
    views.append({"id": "section", "title": f"Section A-A (Y = {yc:.1f} mm)", "kind": "section", "box": box, "prims": sec,
                  "cut": {"y": yc}})
    # exploded front elevation
    exp = []
    for n in sorted(leaves, key=lambda n: -n["box"][1]):
        if n["id"].startswith("screw"):
            continue
        b = n["box"]
        exp.append({"t": "rect", "u": b[0], "v": b[2] + float(n.get("explode", 0)) * 1.5, "w": b[3], "h": b[5],
                    "node": n["id"], "sub": n["subsystem"]})
    bb = _bounds(exp)
    views.append({"id": "exploded", "title": "Exploded elevation", "kind": "exploded",
                  "box": [bb[0] - 8, bb[1] - 8, bb[2] + 8, bb[3] + 8], "prims": exp})
    # detail around the first mounting hole, scale 4:1
    if asm["mounts"]:
        m = asm["mounts"][0]
        r = 12.0
        det = []
        for n in sorted(leaves, key=lambda n: n["box"][2] + n["box"][5]):
            b = n["box"]
            if n["id"] in OUTLINE or b[2] > m["z"] + 6:
                continue
            if b[0] < m["x"] + r and b[0] + b[3] > m["x"] - r and b[1] < m["y"] + r and b[1] + b[4] > m["y"] - r:
                det.append({"t": "rect", "u": b[0], "v": b[1], "w": b[3], "h": b[4], "node": n["id"], "sub": n["subsystem"]})
        det.append({"t": "circle", "cx": m["x"], "cy": m["y"], "r": 1.1, "label": f"{m['id']} Ø2.2 +0.1/0", "mount": m["id"]})
        det.append({"t": "dim", "x1": m["x"] - 1.1, "y1": m["y"] - 6, "x2": m["x"] + 1.1, "y2": m["y"] - 6, "off": 0, "dir": "h",
                    "text": "Ø2.2 +0.1/0"})
        views.append({"id": "detail", "title": f"Detail B — {m['id']} (scale 4:1)", "kind": "detail", "scale": 4,
                      "box": [m["x"] - r, m["y"] - r, m["x"] + r, m["y"] + r], "prims": det})
    board_origin = board["box"][:2] if board else [0.0, 0.0]
    holes = [{"id": m["id"], "x": m["x"], "y": m["y"], "x_board": round(m["x"] - board_origin[0], 3),
              "y_board": round(m["y"] - board_origin[1], 3), "dia": 2.2, "tol": "+0.1/0", "moved": m.get("moved", False)}
             for m in asm["mounts"]]
    return {"views": views, "mount_holes": holes, "general_tolerance": GENERAL_TOL, "meta": meta,
            "units": "mm", "projection": "Third-angle"}


# ----------------------------------------------------------------------------- export
FILL = {"chassis": "#e8eaed", "display": "#d7dde6", "compute": "#cfe0ff", "memory": "#cdeee2", "storage": "#e3dbfa",
        "power": "#fde3c8", "cooling": "#f8d4d1", "io": "#e1e4e8", "mechanical": "#efe6d6", "pcb": "#d4ecdc",
        "input": "#e4e7ea", "rf": "#efe8c4", "audio": "#eadcf0"}


def view_svg(v: dict[str, Any], px: float = 520.0) -> str:
    """One drawing view as a standalone SVG (UI preview). Shapes carry data-node for selection."""
    e = html.escape
    bx = v["box"]
    w, hgt = bx[2] - bx[0], bx[3] - bx[1]
    s = px / max(w, hgt)
    W, H = w * s + 20, hgt * s + 20
    return _svg_body(v, 10, 10, s, W, H, standalone=True)


def _svg_body(v: dict[str, Any], ox: float, oy: float, s: float, W: float, H: float, standalone: bool = False) -> str:
    e = html.escape
    bx = v["box"]
    hgt = bx[3] - bx[1]
    tx = lambda u: ox + (u - bx[0]) * s  # noqa: E731
    ty = lambda vv: oy + (hgt - (vv - bx[1])) * s  # noqa: E731
    fs = max(2.8, 9.0 / max(s, 0.01) * s) if standalone else 4.0
    vw, vh = (bx[2] - bx[0]) * s, hgt * s
    cid = f"clip-{v['id']}-{int(ox)}-{int(oy)}"
    parts = []
    if standalone:
        parts.append(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W:.1f} {H:.1f}" class="dwg" '
                     f'font-family="Helvetica, Arial, sans-serif">'
                     '<defs><pattern id="hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
                     '<line x1="0" y1="0" x2="0" y2="6" stroke="#555" stroke-width="1"/></pattern></defs>'
                     f'<rect width="{W:.1f}" height="{H:.1f}" fill="#fff"/>')
        fs = 10.0
    sw = 0.8 if standalone else 0.25
    parts.append(f'<clipPath id="{cid}"><rect x="{ox:.2f}" y="{oy:.2f}" width="{vw:.2f}" height="{vh:.2f}"/></clipPath>'
                 f'<g clip-path="url(#{cid})">')
    for p in v["prims"]:
        if p["t"] == "rect":
            fill = "url(#hatch)" if p.get("hatch") else "none" if p.get("outline") else FILL.get(p.get("sub", ""), "#eee")
            dash = ' stroke-dasharray="4 2"' if p.get("outline") else ""
            parts.append(f'<rect{dash} data-node="{e(p.get("node", ""))}" x="{tx(p["u"]):.2f}" y="{ty(p["v"] + p["h"]):.2f}" '
                         f'width="{max(p["w"] * s, 0.3):.2f}" height="{max(p["h"] * s, 0.3):.2f}" fill="{fill}" stroke="#222" stroke-width="{sw}"/>')
        elif p["t"] == "circle":
            parts.append(f'<circle data-mount="{e(p.get("mount", ""))}" cx="{tx(p["cx"]):.2f}" cy="{ty(p["cy"]):.2f}" '
                         f'r="{max(1.2 if standalone else 0.6, p["r"] * s):.2f}" fill="none" stroke="#c00" stroke-width="{sw * 1.2}"/>')
        elif p["t"] == "balloon":
            r = fs * 0.9
            parts.append(f'<g data-node="{e(p.get("node", ""))}"><circle cx="{tx(p["x"]):.2f}" cy="{ty(p["y"]):.2f}" r="{r:.1f}" fill="#fff" '
                         f'stroke="#000" stroke-width="{sw}"/><text x="{tx(p["x"]):.2f}" y="{ty(p["y"]) + fs * 0.35:.2f}" '
                         f'font-size="{fs:.1f}" text-anchor="middle">{e(p["text"])}</text></g>')
        elif p["t"] == "dim":
            if p["dir"] == "h":
                y = ty(p["y1"]) - p["off"] * s
                parts.append(f'<line x1="{tx(p["x1"]):.2f}" y1="{y:.2f}" x2="{tx(p["x2"]):.2f}" y2="{y:.2f}" stroke="#036" stroke-width="{sw}"/>'
                             f'<text x="{(tx(p["x1"]) + tx(p["x2"])) / 2:.2f}" y="{y - fs * 0.4:.2f}" font-size="{fs:.1f}" text-anchor="middle" fill="#036">{e(p["text"])}</text>')
            else:
                x = tx(p["x1"]) + p["off"] * s
                parts.append(f'<line x1="{x:.2f}" y1="{ty(p["y1"]):.2f}" x2="{x:.2f}" y2="{ty(p["y2"]):.2f}" stroke="#036" stroke-width="{sw}"/>'
                             f'<text transform="translate({x - fs * 0.4:.2f},{(ty(p["y1"]) + ty(p["y2"])) / 2:.2f}) rotate(-90)" font-size="{fs:.1f}" text-anchor="middle" fill="#036">{e(p["text"])}</text>')
    parts.append("</g>")
    if standalone:
        parts.append("</svg>")
    return "".join(parts)


def _layout(views: list[dict[str, Any]], cell: float = 260.0, cols: int = 3) -> tuple[list[tuple], float, float]:
    ortho = [v for v in views if v["kind"] != "detail"]
    big = max(max(v["box"][2] - v["box"][0], v["box"][3] - v["box"][1]) for v in ortho)
    s = (cell - 30) / big
    out = []
    for i, v in enumerate(views):
        col, row = i % cols, i // cols
        scale = s
        if v["kind"] == "detail":
            scale = (cell - 60) / (v["box"][2] - v["box"][0])
        out.append((v, col * cell, row * cell, scale))
    rows = (len(views) + cols - 1) // cols
    return out, cols * cell, rows * cell + 70


def to_svg(dw: dict[str, Any]) -> str:
    placed, W, H = _layout(dw["views"])
    e = html.escape
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}mm" height="{H}mm" viewBox="0 0 {W} {H}" '
             f'font-family="Helvetica, Arial, sans-serif">', f'<rect width="{W}" height="{H}" fill="#fff"/>',
             '<defs><pattern id="hatch" width="2" height="2" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
             '<line x1="0" y1="0" x2="0" y2="2" stroke="#555" stroke-width="0.3"/></pattern></defs>']
    for v, ox, oy, s in placed:
        parts.append(f'<text x="{ox + 10}" y="{oy + 12}" font-size="6" font-weight="bold">{e(v["title"])}</text>')
        parts.append(_svg_body(v, ox + 15, oy + 20, s, W, H))
    m = dw["meta"]
    ty0 = H - 64
    parts.append(f'<rect x="{W - 300}" y="{ty0}" width="295" height="60" fill="#fff" stroke="#000" stroke-width="0.5"/>')
    lines = [f"{m.get('title', '')}", f"Product: {m.get('product', '')}   SKU: {m.get('sku', '')}",
             f"Drawing: {m.get('drawing_no', '')}   Revision: {m.get('revision', '')}   Date: {m.get('date', '')}",
             f"Units: mm   {dw['projection']} projection   General tolerance {dw['general_tolerance']}",
             f"Evidence: {m.get('evidence', '')}   Geometry {m.get('geometry_hash', '')}"]
    for i, ln in enumerate(lines):
        parts.append(f'<text x="{W - 295}" y="{ty0 + 11 + i * 10}" font-size="{6 if i == 0 else 4.6}">{e(ln)}</text>')
    if m.get("stamp"):
        parts.append(f'<text x="20" y="{H - 20}" font-size="14" fill="#c00" opacity="0.6" font-weight="bold">{e(m["stamp"])}</text>')
    # mounting-hole table
    parts.append(f'<text x="20" y="{ty0 + 4}" font-size="5" font-weight="bold">Mounting holes (board origin)</text>')
    for i, h in enumerate(dw["mount_holes"][:8]):
        parts.append(f'<text x="20" y="{ty0 + 12 + i * 5.5}" font-size="4">{e(h["id"])}: X {h["x_board"]:.2f}  Y {h["y_board"]:.2f}  Ø{h["dia"]} {e(h["tol"])}</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def to_dxf(dw: dict[str, Any]) -> str:
    """AutoCAD R12 ASCII DXF, 1:1 millimetres, one view per grid cell."""
    out = ["0", "SECTION", "2", "HEADER", "9", "$INSUNITS", "70", "4", "0", "ENDSEC", "0", "SECTION", "2", "ENTITIES"]

    def line(x1, y1, x2, y2, layer="0"):
        out.extend(["0", "LINE", "8", layer, "10", f"{x1:.3f}", "20", f"{y1:.3f}", "11", f"{x2:.3f}", "21", f"{y2:.3f}"])

    def text(x, y, s, hgt=2.5, layer="TEXT"):
        out.extend(["0", "TEXT", "8", layer, "10", f"{x:.3f}", "20", f"{y:.3f}", "40", f"{hgt}", "1", s.replace("\n", " ")])

    ox = 0.0
    for v in dw["views"]:
        bx = v["box"]
        dx, dy = ox - bx[0], -bx[1]
        text(ox, bx[3] - bx[1] + 6, v["title"], 4)
        for p in v["prims"]:
            if p["t"] == "rect":
                x, y, w, h = p["u"] + dx, p["v"] + dy, p["w"], p["h"]
                lay = "SECTION" if p.get("hatch") else (p.get("sub") or "0").upper()
                line(x, y, x + w, y, lay)
                line(x + w, y, x + w, y + h, lay)
                line(x + w, y + h, x, y + h, lay)
                line(x, y + h, x, y, lay)
            elif p["t"] == "circle":
                out.extend(["0", "CIRCLE", "8", "HOLES", "10", f"{p['cx'] + dx:.3f}", "20", f"{p['cy'] + dy:.3f}", "40", f"{p['r']:.3f}"])
            elif p["t"] == "dim":
                off = p["off"]
                if p["dir"] == "h":
                    y = p["y1"] + dy + off
                    line(p["x1"] + dx, y, p["x2"] + dx, y, "DIM")
                    text((p["x1"] + p["x2"]) / 2 + dx, y + 1, p["text"], 2.5, "DIM")
                else:
                    x = p["x1"] + dx + off
                    line(x, p["y1"] + dy, x, p["y2"] + dy, "DIM")
                    text(x - 4, (p["y1"] + p["y2"]) / 2 + dy, p["text"], 2.5, "DIM")
            elif p["t"] == "balloon":
                text(p["x"] + dx, p["y"] + dy, p["text"], 3, "BALLOON")
        ox += (bx[2] - bx[0]) + 40
    m = dw["meta"]
    text(0, -30, f"{m.get('title', '')} | {m.get('product', '')} | SKU {m.get('sku', '')} | Rev {m.get('revision', '')} | {dw['general_tolerance']}", 3)
    out.extend(["0", "ENDSEC", "0", "EOF"])
    return "\n".join(out) + "\n"
