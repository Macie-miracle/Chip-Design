"""Builds a complete engineering package (assembly, layout checks, BOM, schematics, calculations and
drawings) from a template and an effective configuration, and works out which assets a change
affects by comparing per-asset content hashes."""
from __future__ import annotations

import base64
import hashlib
import json
import struct
from typing import Any

from .assembly import ASSET_LABELS, TEMPLATES, build_assembly
from .calcs import build_calcs
from .drawings import build_drawings
from .parts import PARTS, alternatives, part
from .schematics import build_schematics

SECTION_OF = {
    "cpu": "Compute", "gpu": "Compute", "die": "Compute", "ec": "Compute", "substrate": "Mechanical", "ihs": "Mechanical",
    "memory": "Memory and storage", "vram": "Memory and storage", "ssd": "Memory and storage",
    "battery": "Power", "adapter": "Power", "charger": "Power", "vrm": "Power", "power-conn": "Power",
    "cooling": "Thermal", "gpu-cooler": "Thermal", "cpu-cooler": "Thermal",
    "enclosure": "Mechanical", "fastener": "Mechanical", "bracket": "Mechanical", "backplate": "Mechanical",
    "display": "Display and I/O", "io": "Display and I/O", "keyboard": "Display and I/O", "touchpad": "Display and I/O",
    "speaker": "Display and I/O", "antenna": "Display and I/O", "wireless": "Display and I/O", "connector": "Display and I/O",
    "pcb": "PCB",
}
SECTIONS = ["Compute", "Memory and storage", "Power", "Thermal", "PCB", "Display and I/O", "Mechanical"]


def h(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()[:12]


def effective_config(base: dict[str, Any], *layers: dict[str, Any] | None) -> dict[str, Any]:
    cfg = json.loads(json.dumps(base))
    for layer in layers:
        for k, v in (layer or {}).items():
            if k in ("placement", "mounts") and isinstance(v, dict):
                cfg.setdefault(k, {}).update(v)
            else:
                cfg[k] = v
    return cfg


def validate_config(template: str, cfg: dict[str, Any]) -> list[str]:
    errs = []
    for k, v in cfg.items():
        if isinstance(v, str) and (k in ("cpu", "gpu", "memory", "ssd", "display", "battery", "adapter", "cooling",
                                         "keyboard", "enclosure", "touchpad", "io_left", "io_right", "vram", "gpu-cooler",
                                         "cpu-cooler", "power-conn", "bracket", "backplate", "substrate", "ihs", "ccd",
                                         "iod", "vcache")):
            if v not in PARTS:
                errs.append(f"{k}: unknown part {v!r}")
    return errs


def build_bom(asm: dict[str, Any], cfg: dict[str, Any], schem: dict[str, Any] | None) -> dict[str, Any]:
    by_part: dict[str, dict[str, Any]] = {}
    for n in asm["nodes"]:
        if n["kind"] != "part" or not n.get("part"):
            continue
        pid = n["part"]
        line = by_part.setdefault(pid, {"part": pid, "qty": 0, "node_ids": [], "cfg_key": n.get("cfg_key")})
        line["qty"] += 1
        line["node_ids"].append(n["id"])
    extras = []
    if asm["template"] == "laptop":
        extras.append(cfg["adapter"])
    for pid in extras:
        by_part.setdefault(pid, {"part": pid, "qty": 1, "node_ids": [], "cfg_key": "adapter"})
    des_of: dict[str, list[str]] = {}
    if schem:
        for sh in schem["sheets"]:
            for sym in sh["symbols"]:
                if sym.get("node"):
                    des_of.setdefault(sym["node"], [])
                    if sym["designator"] not in des_of[sym["node"]]:
                        des_of[sym["node"]].append(sym["designator"])
    lines = []
    for pid, ln in by_part.items():
        p = part(pid)
        sec = SECTION_OF.get(p["cls"], "Mechanical")
        des = sorted({d for nid in ln["node_ids"] for d in des_of.get(nid, [])})
        lines.append({**ln, "name": p["name"], "manufacturer": p["manufacturer"], "mpn": p["mpn"], "section": sec,
                      "unit_cost": p["cost_usd"], "ext_cost": round(p["cost_usd"] * ln["qty"], 2),
                      "evidence": p["evidence"], "alternatives": [{"part": a, "name": part(a)["name"]} for a in alternatives(pid)],
                      "designators": des, "source": "Library parts list (planning estimate)",
                      "mass_g": p["mass_g"]})
    lines.sort(key=lambda x: (SECTIONS.index(x["section"]) if x["section"] in SECTIONS else 99, -x["ext_cost"]))
    items: dict[str, int] = {}
    for i, ln in enumerate(lines, 1):
        ln["item"] = i
        for nid in ln["node_ids"]:
            items[nid] = i
    total = round(sum(x["ext_cost"] for x in lines), 2)
    return {"lines": lines, "total_cost": total, "sections": [s for s in SECTIONS if any(l["section"] == s for l in lines)],
            "items": items}


def _ws(calcs: list[dict[str, Any]], wid: str, name: str) -> Any:
    for ws in calcs:
        if ws["id"] == wid:
            for f in ws["formulas"]:
                if f["name"] == name:
                    return f["value"]
    return None


def _input(calcs: list[dict[str, Any]], wid: str, name: str) -> Any:
    for ws in calcs:
        if ws["id"] == wid:
            for i in ws["inputs"]:
                if i["name"] == name:
                    return i["value"]
    return None


def asset_hashes(pkg: dict[str, Any]) -> dict[str, str]:
    asm = pkg["assembly"]
    out = {}
    geo = [(n["id"], n.get("box")) for n in asm["nodes"] if n["kind"] == "part"]
    out["fit"] = h([geo, asm["checks"]["interference"], asm["checks"]["envelope"]])
    placeable = [(n["id"], n["box"][:2], n["box"][3:5]) for n in asm["nodes"] if n.get("placeable")]
    out["layout"] = h([placeable, asm["keepouts"], asm["mounts"]])
    out["drawings"] = h([geo, asm["mounts"]])
    out["bom"] = h([(l["part"], l["qty"]) for l in pkg["bom"]["lines"]])
    if pkg.get("schematics"):
        for sh in pkg["schematics"]["sheets"]:
            out[f"schematic:{sh['id']}"] = h([sh["symbols"], sh["blocks"], sh["links"]])
    for ws in pkg["calcs"]:
        out[f"calc:{ws['id']}"] = ws["inputs_hash"]
    return out


def asset_label(key: str, pkg: dict[str, Any]) -> str:
    if key == "fit":
        return "Heatsink and component fit (interference check)"
    if key == "layout":
        return "PCB layout (placement, keep-outs, mounting points)"
    if key == "drawings":
        return "2D drawings"
    if key == "bom":
        return "BOM"
    if key.startswith("schematic:"):
        sid = key.split(":", 1)[1]
        t = next((s["title"] for s in (pkg.get("schematics") or {}).get("sheets", []) if s["id"] == sid), "")
        return f"Schematic sheet {sid} — {t}"
    if key.startswith("calc:"):
        wid = key.split(":", 1)[1]
        t = next((w["title"] for w in pkg["calcs"] if w["id"] == wid), wid)
        extra = " (adapter sizing)" if wid == "power" else ""
        return f"Calculation — {t}{extra}"
    return key


def build_package(template: str, cfg: dict[str, Any], *, schematic_edits: dict[str, Any] | None = None,
                  calc_overrides: dict[str, Any] | None = None, reviewed: dict[str, str] | None = None,
                  reference_cost: float | None = None, meta: dict[str, Any] | None = None) -> dict[str, Any]:
    meta = meta or {}
    asm = build_assembly(template, cfg)
    schem = build_schematics(template, cfg, asm, schematic_edits)
    bom = build_bom(asm, cfg, schem)
    ctx = {"template": template, "cfg": cfg, "assembly": asm, "bom_cost": bom["total_cost"], "bom_lines": len(bom["lines"]),
           "reference_cost": reference_cost if reference_cost is not None else bom["total_cost"]}
    calcs = build_calcs(ctx, calc_overrides, reviewed)
    geometry_hash = h([[(n["id"], n.get("box")) for n in asm["nodes"]], asm["mounts"]])
    dmeta = {"title": meta.get("title", "Engineering drawing set"), "product": meta.get("product", ""),
             "sku": meta.get("sku", ""), "drawing_no": meta.get("drawing_no", ""), "revision": meta.get("revision", ""),
             "date": meta.get("date", ""), "evidence": meta.get("evidence", "Concept"), "stamp": meta.get("stamp", ""),
             "geometry_hash": geometry_hash}
    drawings = build_drawings(asm, bom["items"], dmeta)
    issues = []
    ch = asm["checks"]
    for x in ch["interference"]:
        issues.append({"severity": "error", "asset": "fit", "message": f"Interference: {x['a_name']} and {x['b_name']} overlap {x['overlap_mm']} mm"})
    for x in ch["envelope"]:
        issues.append({"severity": "error", "asset": "fit", "message": f"{x['name']} is {x['excess_mm']} mm outside the envelope"})
    for x in ch["mounts"]:
        issues.append({"severity": "error", "asset": "layout", "message": x["message"]})
    for x in ch["keepouts"]:
        issues.append({"severity": "warning", "asset": "layout", "message": x["message"]})
    if schem:
        for x in schem["checks"]:
            issues.append({"severity": x["severity"], "asset": f"schematic:{x['sheet']}", "message": x["message"]})
    for ws in calcs:
        if ws["result"] == "Fail":
            failed = [c["label"] for c in ws["checks"] if c["ok"] is False and c["level"] == "required"]
            issues.append({"severity": "error", "asset": f"calc:{ws['id']}", "message": f"{ws['title']}: {'; '.join(failed)}"})
        elif ws["result"] == "Pass with warnings":
            failed = [c["label"] for c in ws["checks"] if c["ok"] is False]
            issues.append({"severity": "warning", "asset": f"calc:{ws['id']}", "message": f"{ws['title']}: {'; '.join(failed)}"})
        if ws["status"] == "Needs Review":
            why = f"missing inputs {', '.join(ws['missing'])}" if ws["missing"] else "inputs changed since last review"
            issues.append({"severity": "review", "asset": f"calc:{ws['id']}", "message": f"{ws['title']} needs review: {why}"})
    errors = sum(1 for i in issues if i["severity"] == "error")
    reviews = sum(1 for i in issues if i["severity"] == "review")
    warns = sum(1 for i in issues if i["severity"] == "warning")
    validation = "Fail" if errors else "Needs Review" if reviews else "Pass with warnings" if warns else "Pass"
    pkg = {
        "template": template, "template_label": TEMPLATES[template]["label"], "config": cfg,
        "assets": TEMPLATES[template]["assets"], "assembly": asm, "bom": bom, "schematics": schem,
        "calcs": calcs, "drawings": drawings, "issues": issues, "validation": validation,
        "hashes": {"config": h({k: v for k, v in cfg.items()}), "geometry": geometry_hash},
        "summary": {
            "sustained_power_w": _ws(calcs, "power", "sustained_w") or _ws(calcs, "power", "load_w")
            or _input(calcs, "power", "board_w") or _ws(calcs, "thermal", "ppt"),
            "peak_power_w": _ws(calcs, "power", "peak_w"),
            "thermal_margin_c": _ws(calcs, "thermal", "margin_c"),
            "mass_kg": round(asm["mass_g"] / 1000, 3), "bom_cost_usd": bom["total_cost"],
            "validation": validation, "errors": errors, "warnings": warns, "reviews": reviews,
        },
    }
    pkg["asset_hashes"] = asset_hashes(pkg)
    pkg["hashes"]["package"] = h(pkg["asset_hashes"])
    return pkg


def impacted(old: dict[str, str], new: dict[str, str]) -> list[str]:
    return sorted(k for k in set(old) | set(new) if old.get(k) != new.get(k))


def availability(template: str | None) -> dict[str, bool]:
    have = TEMPLATES[template]["assets"] if template else []
    return {k: (k in have) for k in ASSET_LABELS}


# ----------------------------------------------------------------------------- glTF
def _cube() -> tuple[bytes, bytes, int]:
    faces = [((1, 0, 0), [(1, 0, 0), (1, 1, 0), (1, 1, 1), (1, 0, 1)]), ((-1, 0, 0), [(0, 0, 0), (0, 0, 1), (0, 1, 1), (0, 1, 0)]),
             ((0, 1, 0), [(0, 1, 0), (0, 1, 1), (1, 1, 1), (1, 1, 0)]), ((0, -1, 0), [(0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1)]),
             ((0, 0, 1), [(0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]), ((0, 0, -1), [(0, 0, 0), (0, 1, 0), (1, 1, 0), (1, 0, 0)])]
    pos, nor, idx = b"", b"", b""
    for fi, (n, vs) in enumerate(faces):
        for v in vs:
            pos += struct.pack("<3f", *v)
            nor += struct.pack("<3f", *n)
        o = fi * 4
        idx += struct.pack("<6H", o, o + 1, o + 2, o, o + 2, o + 3)
    return pos + nor, idx, 24


def to_gltf(asm: dict[str, Any], name: str) -> dict[str, Any]:
    """glTF 2.0 (JSON with embedded buffer): one unit cube mesh per colour, scaled per part. Metres, Y up."""
    vtx, idx, nv = _cube()
    buf = vtx + idx
    colors = sorted({n["color"] for n in asm["nodes"] if n["kind"] == "part"})
    mats = [{"name": c, "pbrMetallicRoughness": {"baseColorFactor": [int(c[1:3], 16) / 255, int(c[3:5], 16) / 255, int(c[5:7], 16) / 255, 1],
                                                   "metallicFactor": 0.2, "roughnessFactor": 0.7}} for c in colors]
    meshes = [{"name": f"box-{i}", "primitives": [{"attributes": {"POSITION": 0, "NORMAL": 1}, "indices": 2, "material": i}]}
              for i in range(len(colors))]
    nodes, children = [], []
    for n in asm["nodes"]:
        if n["kind"] != "part" or min(n["box"][3:6]) <= 0:
            continue
        x, y, z, w, d, hh = (v / 1000 for v in n["box"])
        nodes.append({"name": n["name"], "mesh": colors.index(n["color"]), "translation": [x, z, -y - d], "scale": [w, hh, d],
                      "extras": {"id": n["id"], "part": n.get("part")}})
        children.append(len(nodes) - 1)
    nodes.append({"name": name, "children": children})
    return {
        "asset": {"version": "2.0", "generator": "Microelectronics Workbench Library"},
        "scene": 0, "scenes": [{"nodes": [len(nodes) - 1]}], "nodes": nodes, "meshes": meshes, "materials": mats,
        "buffers": [{"byteLength": len(buf), "uri": "data:application/octet-stream;base64," + base64.b64encode(buf).decode()}],
        "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": nv * 12, "target": 34962},
                        {"buffer": 0, "byteOffset": nv * 12, "byteLength": nv * 12, "target": 34962},
                        {"buffer": 0, "byteOffset": nv * 24, "byteLength": len(idx), "target": 34963}],
        "accessors": [{"bufferView": 0, "componentType": 5126, "count": nv, "type": "VEC3", "min": [0, 0, 0], "max": [1, 1, 1]},
                      {"bufferView": 1, "componentType": 5126, "count": nv, "type": "VEC3"},
                      {"bufferView": 2, "componentType": 5123, "count": 36, "type": "SCALAR"}],
    }
