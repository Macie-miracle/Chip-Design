"""Schematic PDF and BOM CSV export (work for any design, circuit or board-level)."""
from __future__ import annotations

import csv
import io
import math
from datetime import datetime, timezone
from typing import Any, Optional

from ..library import COMPONENT_KINDS, ports_of
from ..schema import Component, Design
from . import leonardo as L
from .parts import KIND_FOOTPRINTS, part

VALUE_KEYS = {"R": "resistance", "C": "capacitance", "L": "inductance"}


# ------------------------------------------------------------------ BOM
def bom_rows(design: Design) -> list[dict[str, Any]]:
    groups: dict[tuple, dict[str, Any]] = {}
    for c in design.components:
        if c.kind in ("GND", "NET"):
            continue
        if c.kind == "U":
            p = part(c.part) or {}
            key = ("U", c.part)
            row = {"value": p.get("value", c.part), "part": p.get("label", c.part), "footprint": p.get("footprint", ""),
                   "mpn": p.get("mpn", ""), "description": p.get("description", "")}
        else:
            val = c.params.get(VALUE_KEYS.get(c.kind, ""), "") or (c.model or "")
            fp = c.params.get("footprint") or (KIND_FOOTPRINTS.get(c.kind, ("", {}))[0] if design.workflow != "circuit" else "")
            key = (c.kind, val, fp)
            row = {"value": val, "part": COMPONENT_KINDS[c.kind]["label"], "footprint": fp, "mpn": "", "description": ""}
        g = groups.setdefault(key, {**row, "refs": []})
        g["refs"].append(c.ref)
    out = []
    for i, g in enumerate(sorted(groups.values(), key=lambda g: (_natural(g["refs"][0]))), 1):
        refs = sorted(g["refs"], key=_natural)
        out.append({"item": i, "qty": len(refs), "references": " ".join(refs), **{k: g[k] for k in ("value", "part", "footprint", "mpn", "description")}})
    return out


def _natural(s: str) -> tuple:
    import re
    m = re.match(r"([A-Za-z]*)(\d*)", s or "")
    return (m.group(1), int(m.group(2) or 0), s) if m else (s, 0, s)


def bom_csv(design: Design) -> str:
    sio = io.StringIO()
    w = csv.writer(sio)
    w.writerow(["Item", "Qty", "References", "Value", "Part", "Footprint", "MPN", "Description"])
    for r in bom_rows(design):
        w.writerow([r["item"], r["qty"], r["references"], r["value"], r["part"], r["footprint"], r["mpn"], r["description"]])
    return sio.getvalue()


# ------------------------------------------------------------------ minimal PDF writer
def _pdf_text(s: str) -> bytes:
    s = s.replace("Ω", "Ohm").replace("−", "-").replace("→", "->").replace("—", "-").replace("–", "-")
    b = s.encode("cp1252", errors="replace")
    return b.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")


class _Page:
    def __init__(self) -> None:
        self.ops: list[bytes] = []

    def line(self, x1: float, y1: float, x2: float, y2: float, w: float = 0.8) -> None:
        self.ops.append(f"{w:.2f} w {x1:.2f} {y1:.2f} m {x2:.2f} {y2:.2f} l S".encode())

    def poly(self, pts: list[tuple[float, float]], w: float = 0.8, close: bool = False, fill: bool = False) -> None:
        if not pts:
            return
        s = f"{w:.2f} w {pts[0][0]:.2f} {pts[0][1]:.2f} m " + " ".join(f"{x:.2f} {y:.2f} l" for x, y in pts[1:])
        s += " h" if close else ""
        s += " B" if fill else " S"
        self.ops.append(s.encode())

    def rect(self, x: float, y: float, w: float, h: float, lw: float = 0.8) -> None:
        self.ops.append(f"{lw:.2f} w {x:.2f} {y:.2f} {w:.2f} {h:.2f} re S".encode())

    def circle(self, cx: float, cy: float, r: float, lw: float = 0.8, fill: bool = False) -> None:
        k = 0.5523 * r
        s = (f"{lw:.2f} w {cx + r:.2f} {cy:.2f} m {cx + r:.2f} {cy + k:.2f} {cx + k:.2f} {cy + r:.2f} {cx:.2f} {cy + r:.2f} c "
             f"{cx - k:.2f} {cy + r:.2f} {cx - r:.2f} {cy + k:.2f} {cx - r:.2f} {cy:.2f} c "
             f"{cx - r:.2f} {cy - k:.2f} {cx - k:.2f} {cy - r:.2f} {cx:.2f} {cy - r:.2f} c "
             f"{cx + k:.2f} {cy - r:.2f} {cx + r:.2f} {cy - k:.2f} {cx + r:.2f} {cy:.2f} c {'B' if fill else 'S'}")
        self.ops.append(s.encode())

    def text(self, x: float, y: float, s: str, size: float = 7, anchor: str = "start", bold: bool = False) -> None:
        width = 0.5 * size * len(s)
        if anchor == "middle":
            x -= width / 2
        elif anchor == "end":
            x -= width
        self.ops.append(b"BT /" + (b"F2" if bold else b"F1") + f" {size:.1f} Tf {x:.2f} {y:.2f} Td (".encode() + _pdf_text(s) + b") Tj ET")

    def gray(self, g: float) -> None:
        self.ops.append(f"{g:.2f} G {g:.2f} g".encode())


def _pdf(pages: list[_Page], w: float, h: float, title: str) -> bytes:
    objs: list[bytes] = []
    kids = []
    objs.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objs.append(b"")  # pages placeholder
    objs.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    objs.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")
    for pg in pages:
        content = b"\n".join(pg.ops)
        objs.append(b"<< /Length " + str(len(content)).encode() + b" >>\nstream\n" + content + b"\nendstream")
        cid = len(objs)
        objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {w:.0f} {h:.0f}] /Contents {cid} 0 R "
                    f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> >>".encode())
        kids.append(len(objs))
    objs[1] = f"<< /Type /Pages /Kids [{' '.join(f'{k} 0 R' for k in kids)}] /Count {len(kids)} >>".encode()
    objs.append(b"<< /Title (" + _pdf_text(title) + b") /Producer (Microelectronics Workbench) >>")
    info = len(objs)
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for i, o in enumerate(objs, 1):
        offsets.append(out.tell())
        out.write(f"{i} 0 obj\n".encode() + o + b"\nendobj\n")
    xref = out.tell()
    out.write(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode())
    for off in offsets:
        out.write(f"{off:010d} 00000 n \n".encode())
    out.write(f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R /Info {info} 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    return out.getvalue()


# ------------------------------------------------------------------ schematic drawing
def _rot(x: float, y: float, r: int) -> tuple[float, float]:
    for _ in range((r % 360) // 90):
        x, y = -y, x
    return x, y


def _value(c: Component) -> str:
    if c.kind == "U":
        return (part(c.part) or {}).get("value", "")
    if c.kind in VALUE_KEYS:
        return c.params.get(VALUE_KEYS[c.kind], "")
    if c.kind in ("V", "I"):
        return f"DC {c.params.get('dc', '')}"
    return c.model or ""


def schematic_pdf(design: Design, revision: Optional[int] = None) -> bytes:
    comps = {c.id: c for c in design.components}
    if not design.components:
        pts = [(0.0, 0.0)]
    else:
        pts = []
        for c in design.components:
            pts.append((c.x, c.y))
            for p in ports_of(c):
                pts.append((c.x + _rot(p["x"], p["y"], c.rotation)[0], c.y + _rot(p["x"], p["y"], c.rotation)[1]))
    minx, maxx = min(p[0] for p in pts) - 8, max(p[0] for p in pts) + 8
    miny, maxy = min(p[1] for p in pts) - 6, max(p[1] for p in pts) + 6
    W, H = 1190.0, 842.0  # A3 landscape, points
    margin, title_h = 30.0, 60.0
    s = min((W - 2 * margin) / max(maxx - minx, 1), (H - 2 * margin - title_h) / max(maxy - miny, 1), 12.0)

    def X(gx: float) -> float:
        return margin + (gx - minx) * s

    def Y(gy: float) -> float:
        return H - margin - (gy - miny) * s

    pg = _Page()
    pg.rect(margin / 2, margin / 2, W - margin, H - margin, 1.2)
    # wires (same L route as the editor: horizontal then vertical)
    def port_xy(cid: str, port: str) -> Optional[tuple[float, float]]:
        c = comps.get(cid)
        if not c:
            return None
        p = next((q for q in ports_of(c) if q["name"] == port), None)
        if not p:
            return None
        dx, dy = _rot(p["x"], p["y"], c.rotation)
        return c.x + dx, c.y + dy

    pg.gray(0.15)
    for w in design.wires:
        a, b = port_xy(w.a.component, w.a.port), port_xy(w.b.component, w.b.port)
        if a and b:
            pg.poly([(X(a[0]), Y(a[1])), (X(b[0]), Y(a[1])), (X(b[0]), Y(b[1]))], 0.9)
    fs = max(4.0, min(8.0, s * 0.75))
    for c in design.components:
        def tr(lx: float, ly: float, c: Component = c) -> tuple[float, float]:
            # local symbol units are grid/10 (the editor draws 10 px per grid unit)
            dx, dy = _rot(lx / 10.0, ly / 10.0, c.rotation)
            return X(c.x + dx), Y(c.y + dy)

        k = c.kind
        if k == "R":
            pg.poly([tr(-30, 0), tr(-15, 0), tr(-12.5, -6), tr(-7.5, 6), tr(-2.5, -6), tr(2.5, 6), tr(7.5, -6), tr(12.5, 6),
                     tr(15, 0), tr(30, 0)])
        elif k == "C":
            pg.poly([tr(-30, 0), tr(-4, 0)]); pg.poly([tr(4, 0), tr(30, 0)])
            pg.poly([tr(-4, -11), tr(-4, 11)], 1.2); pg.poly([tr(4, -11), tr(4, 11)], 1.2)
        elif k == "L":
            pg.poly([tr(-30, 0)] + [tr(-20 + 40 * i / 16, -5 * abs(math.sin(math.pi * i / 4))) for i in range(17)] + [tr(30, 0)])
        elif k in ("D",) or (k == "U" and (part(c.part) or {}).get("body") in ("led", "diode")):
            pg.poly([tr(-30, 0), tr(-8, 0)]); pg.poly([tr(8, 0), tr(30, 0)])
            pg.poly([tr(-8, -9), tr(-8, 9), tr(8, 0)], close=True); pg.poly([tr(8, -9), tr(8, 9)], 1.2)
            if k == "U" and (part(c.part) or {}).get("body") == "led":
                pg.poly([tr(0, -12), tr(6, -18)], 0.6); pg.poly([tr(5, -10), tr(11, -16)], 0.6)
        elif k == "U" and (part(c.part) or {}).get("body") in ("switch", "fuse", "varistor"):
            body = (part(c.part) or {})["body"]
            pg.poly([tr(-30, 0), tr(-10, 0)]); pg.poly([tr(10, 0), tr(30, 0)])
            if body == "switch":
                pg.poly([tr(-10, 0), tr(9, -8)]); pg.circle(*tr(-10, 0), 1.2); pg.circle(*tr(10, 0), 1.2)
            else:
                a, b = tr(-10, -5), tr(10, 5)
                pg.poly([a, (b[0], a[1]), b, (a[0], b[1])], close=True)
                if body == "varistor":
                    pg.poly([tr(-12, 8), tr(-6, 8), tr(8, -8)], 0.6)
        elif k in ("V", "I"):
            pg.poly([tr(0, -30), tr(0, -14)]); pg.poly([tr(0, 14), tr(0, 30)])
            cx, cy = tr(0, 0)
            pg.circle(cx, cy, 1.4 * s)
            pg.text(cx, cy - fs / 3, "+" if k == "V" else "I", fs, "middle")
        elif k == "GND":
            pg.poly([tr(0, 0), tr(0, 8)]); pg.poly([tr(-10, 8), tr(10, 8)]); pg.poly([tr(-6, 12), tr(6, 12)]); pg.poly([tr(-2, 16), tr(2, 16)])
        elif k == "NET":
            x, y = tr(0, 0)
            pg.circle(x, y, 1.2, fill=True)
            pg.text(x + 3, y + 2, c.params.get("name", ""), fs * 0.9)
        elif k in ("Q", "M"):
            x, y = tr(0, 0)
            pg.circle(x, y, 1.8 * s)
            for p in ports_of(c):
                px, py = tr(p["x"] * 10, p["y"] * 10)
                pg.line(px, py, x, y, 0.6)
        elif k == "U":
            ports = ports_of(c)
            pdef = part(c.part) or {}
            lx = [p["x"] for p in ports if p.get("side") in ("left", "right")]
            ly = [p["y"] for p in ports]
            hw = (pdef.get("width", 6)) / 2 if lx else 3
            top = min(ly) - 1 if ly else -2
            bot = max(ly) + 1 if ly else 2
            if any(p.get("side") == "top" for p in ports):
                top = min(p["y"] for p in ports if p.get("side") != "top") - 1 if any(p.get("side") != "top" for p in ports) else -2
            if any(p.get("side") == "bottom" for p in ports):
                bot = max(p["y"] for p in ports if p.get("side") != "bottom") + 1 if any(p.get("side") != "bottom" for p in ports) else 2
            corners = [tr(-hw * 10, top * 10), tr(hw * 10, top * 10), tr(hw * 10, bot * 10), tr(-hw * 10, bot * 10)]
            pg.poly(corners, 1.1, close=True)
            for p in ports:
                px, py = tr(p["x"] * 10, p["y"] * 10)
                side = p.get("side", "left")
                ix = {"left": -hw, "right": hw}.get(side, p["x"])
                iy = {"top": top, "bottom": bot}.get(side, p["y"])
                qx, qy = tr(ix * 10, iy * 10)
                pg.line(px, py, qx, qy, 0.7)
                lab = p.get("label", p["name"])
                if c.part and c.part.startswith("ATMEGA"):
                    lab = f"{p['name']} {lab}"
                if side in ("left", "right"):
                    inward = 1 if (qx > px) else -1
                    pg.text(qx + inward * 2, qy - fs / 3, lab, fs * 0.8, "start" if inward > 0 else "end")
                else:
                    pg.text(qx, qy + (-fs if side == "bottom" else 2), lab, fs * 0.8, "middle")
        # ref and value
        if k not in ("GND", "NET"):
            ports = ports_of(c)
            ys = [_rot(p["x"], p["y"], c.rotation)[1] for p in ports] or [0]
            xs = [_rot(p["x"], p["y"], c.rotation)[0] for p in ports] or [0]
            tx, ty = X(c.x + (min(xs) + max(xs)) / 2), Y(c.y + min(ys) - 1.6)
            pg.text(tx, ty, c.ref, fs, "middle", bold=True)
            pg.text(tx, Y(c.y + max(ys) + 1.2) - fs, _value(c), fs * 0.85, "middle")

    # title block
    pg.gray(0)
    bx, by = W - margin / 2 - 420, margin / 2
    pg.rect(bx, by, 420, title_h, 1.0)
    pg.text(bx + 8, by + title_h - 18, design.name, 13, bold=True)
    sub = f"Revision {revision}" if revision is not None else ""
    sub += f" · {datetime.now(timezone.utc).strftime('%Y-%m-%d')} · schema {design.schema_version} · {len(design.components)} symbols"
    pg.text(bx + 8, by + title_h - 34, sub.strip(" ·"), 8)
    foot = "Generated by Microelectronics Workbench"
    if design.board:
        foot += f" · Arduino Leonardo ({design.board.mode}) · pins {L.PIN_STATUS[0]} · geometry {L.GEOMETRY_STATUS[0]}"
    pg.text(bx + 8, by + 12, foot, 6.5)
    if design.board:
        pg.text(margin, margin / 2 + 6, L.LICENSE, 6)
    return _pdf([pg], W, H, f"{design.name} schematic")
