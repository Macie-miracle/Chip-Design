"""Library catalog (seed records plus user additions) and hardware projects copied from it.

Layout under the data root:
    library/catalog_user.json          brands, products, SKUs and revisions added by users or by publishing
    hwprojects/<id>/project.json        current project state
    hwprojects/<id>/revisions/NNNNNN.json  immutable snapshot per change
    hwprojects/<id>/releases/RNN.zip    released engineering packages (reproducible)

Catalog records are never modified by project edits: a project keeps its own copy of the configuration
and records the exact source revision and package hash it was copied from.
"""
from __future__ import annotations

import copy
import csv
import io
import json
import re
import threading
import zipfile
from pathlib import Path
from typing import Any, Optional

from ..store import StoreError, now_iso, read_json, write_json
from ..schema import new_id
from . import catalog_seed as seed
from .assembly import ASSET_LABELS, TEMPLATES
from .calcs import inputs_hash
from .drawings import to_dxf, to_svg
from .engine import asset_label, availability, build_package, effective_config, h, impacted, to_gltf, validate_config
from .parts import PARTS, part
from .schematics import sheet_svg

ID_RE = re.compile(r"^hwp_[0-9a-f]{10}$")
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,80}$")
SKU_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{1,48}$")
PART_KEYS = ("cpu", "gpu", "memory", "ssd", "display", "battery", "adapter", "cooling", "keyboard", "enclosure",
             "io_left", "io_right", "vram", "gpu-cooler", "cpu-cooler", "power-conn")

# subsystem dependencies for "Selected assembly" copies
SUBSYSTEM_DEPS = {
    "cooling": ["compute", "pcb", "chassis"], "power": ["compute", "memory", "storage", "display"],
    "display": ["chassis"], "chassis": ["pcb"], "compute": ["power", "cooling", "memory", "pcb"],
    "memory": ["compute", "pcb"], "storage": ["pcb", "power"], "io": ["pcb", "chassis"], "input": ["chassis"],
    "pcb": ["chassis"], "mechanical": ["pcb"],
}
SUBSYSTEM_LABELS = {"chassis": "Chassis and enclosure", "display": "Display assembly", "compute": "Processor and graphics",
                    "memory": "Memory", "storage": "Storage", "power": "Power board and battery", "cooling": "Cooling module",
                    "io": "I/O modules", "input": "Keyboard and touchpad", "pcb": "Main board", "mechanical": "Brackets and fasteners"}


class HwError(StoreError):
    pass


def _sku_label(product: dict[str, Any], sku: dict[str, Any]) -> str:
    return f"{product['brand']} {product['model']} · {sku['name']}"


class Catalog:
    def __init__(self, root: Path) -> None:
        self.path = root / "library" / "catalog_user.json"
        self._lock = threading.RLock()

    # ---------- persistence
    def _user(self) -> dict[str, Any]:
        if self.path.exists():
            return read_json(self.path)
        return {"brands": [], "products": [], "sku_additions": {}, "revisions": {}, "sku_revisions": {}, "flagship": {}}

    def _save(self, data: dict[str, Any]) -> None:
        write_json(self.path, data)

    # ---------- reads
    def brands(self) -> list[dict[str, str]]:
        return seed.BRANDS + self._user()["brands"]

    def products(self) -> list[dict[str, Any]]:
        u = self._user()
        out = [copy.deepcopy(p) for p in seed.PRODUCTS] + copy.deepcopy(u["products"])
        for p in out:
            p["skus"] = p["skus"] + copy.deepcopy(u["sku_additions"].get(p["id"], []))
            p["revisions"] = p["revisions"] + copy.deepcopy(u["revisions"].get(p["id"], []))
            for s in p["skus"]:
                hist = u["sku_revisions"].get(p["id"], {}).get(s["id"], [])
                if hist:
                    s.setdefault("history", [])
                    s["history"] = [{"revision": s["revision"], "overrides": s["overrides"], "note": "Original"}] + \
                        [{k: v for k, v in r.items()} for r in hist[:-1]]
                    s["revision"] = hist[-1]["revision"]
                    s["overrides"] = hist[-1]["overrides"]
                    s["revision_note"] = hist[-1].get("note", "")
                    s["lineage"] = hist[-1].get("lineage")
            if p["id"] in u["flagship"]:
                p["flagship_sku"] = u["flagship"][p["id"]]
                p["flagship"] = True
        return out

    def get(self, pid: str) -> dict[str, Any]:
        for p in self.products():
            if p["id"] == pid:
                return p
        raise HwError(f"Library product {pid} does not exist")

    def sku(self, p: dict[str, Any], sid: Optional[str]) -> dict[str, Any]:
        if not p["skus"]:
            raise HwError(f"{p['model']} has no SKUs")
        if not sid:
            return p["skus"][0]
        for s in p["skus"]:
            if s["id"] == sid:
                return s
        raise HwError(f"SKU {sid} does not exist for {p['model']}")

    def sku_config(self, p: dict[str, Any], s: dict[str, Any], rev: Optional[str] = None) -> dict[str, Any]:
        overrides = s["overrides"]
        if rev and rev != s["revision"]:
            hit = next((x for x in s.get("history", []) if x["revision"] == rev), None)
            if not hit:
                raise HwError(f"Revision {rev} of SKU {s['id']} does not exist")
            overrides = hit["overrides"]
        return effective_config(p["base_config"], overrides)

    def summary(self, p: dict[str, Any]) -> dict[str, Any]:
        av = availability(p["template"])
        words = [p["brand"], p["model"], p["family"], p["generation"], p["category"], p["model_code"], p["status"]]
        cpus, gpus, mpns = set(), set(), set()
        for s in p["skus"]:
            words += [s["id"], s["name"], s.get("orderable_sku", ""), s.get("project_sku", ""), s["region"]]
            cfg = effective_config(p["base_config"], s["overrides"])
            for k in PART_KEYS + ("ccd", "iod", "substrate"):
                if isinstance(cfg.get(k), str) and cfg[k] in PARTS:
                    pp = part(cfg[k])
                    mpns.add(pp["mpn"])
                    if k == "cpu":
                        cpus.add(pp["name"])
                    if k == "gpu" and not pp["attrs"].get("placeholder"):
                        gpus.add(pp["name"])
        words += sorted(cpus) + sorted(gpus) + sorted(mpns) + [x["value"] for x in p["key_specs"]]
        words += [ASSET_LABELS[k] for k, v in av.items() if v]
        if p["template"]:
            words += ["Power budget", "Battery runtime", "Thermal sizing", "Mechanical sizing", "BOM and cost",
                      "Memory and data interfaces", "Top view", "Section A-A", "System architecture"]
        return {k: p[k] for k in ("id", "brand", "category", "family", "model", "generation", "release_year", "flagship",
                                  "status", "regions", "template", "model_code", "last_verified", "origin")} | {
            "sku_count": len(p["skus"]), "skus": [{"id": s["id"], "name": s["name"], "region": s["region"],
                                                   "revision": s["revision"]} for s in p["skus"]],
            "cpus": sorted(cpus), "gpus": sorted(gpus), "assets": av,
            "asset_count": sum(av.values()), "search": " ".join(w for w in words if w).lower(),
            "headline": "; ".join(f"{x['label']}: {x['value']}" for x in p["key_specs"][:3]),
        }

    def package(self, pid: str, sid: Optional[str] = None, rev: Optional[str] = None) -> dict[str, Any]:
        p = self.get(pid)
        if not p["template"]:
            raise HwError(f"{p['model']} has no engineering assets yet; reference data is needed")
        s = self.sku(p, sid)
        cfg = self.sku_config(p, s, rev)
        ref = p["skus"][0]
        ref_cost = None
        if ref["id"] != s["id"]:
            ref_cost = build_package(p["template"], self.sku_config(p, ref))["bom"]["total_cost"]
        concept = p["asset_evidence"].get("assembly") == "Concept"
        prod_rev = p["revisions"][-1]["rev"]
        meta = {"title": f"{p['brand']} {p['model']} — engineering drawing set", "product": f"{p['brand']} {p['model']}",
                "sku": s["id"], "drawing_no": f"DWG-{pid[:24].upper()}", "revision": f"{prod_rev}/{rev or s['revision']}",
                "date": p["revisions"][-1]["date"], "evidence": p["asset_evidence"].get("drawings", "Concept"),
                "stamp": "REFERENCE CONCEPT" if concept else ""}
        pkg = build_package(p["template"], cfg, reference_cost=ref_cost, meta=meta)
        pkg["source"] = {"product_id": pid, "sku_id": s["id"], "product_revision": prod_rev,
                         "sku_revision": rev or s["revision"], "label": _sku_label(p, s)}
        pkg["evidence"] = p["asset_evidence"]
        pkg["meta"] = meta
        return pkg

    # ---------- admin
    def add_brand(self, name: str, kind: str) -> dict[str, str]:
        name = name.strip()
        if not name:
            raise HwError("Brand name is required")
        with self._lock:
            u = self._user()
            if any(b["name"].lower() == name.lower() for b in self.brands()):
                raise HwError(f"Brand {name} already exists")
            b = {"name": name, "kind": kind or "Laptop and workstation"}
            u["brands"].append(b)
            self._save(u)
            return b

    def add_product(self, rec: dict[str, Any], origin: str = "user") -> dict[str, Any]:
        rec = dict(rec)
        for k in ("brand", "category", "family", "model"):
            if not str(rec.get(k, "")).strip():
                raise HwError(f"Field {k!r} is required")
        if rec["category"] not in {c["id"] for c in seed.CATEGORIES}:
            raise HwError(f"Unknown category {rec['category']!r}")
        status = rec.get("status", "Released")
        if status not in seed.STATUSES:
            raise HwError(f"Unknown status {status!r}")
        pid = rec.get("id") or re.sub(r"[^a-z0-9]+", "-", f"{rec['brand']}-{rec['model']}-{rec.get('generation', '')}".lower()).strip("-")
        if not SLUG_RE.match(pid):
            raise HwError(f"Invalid product id {pid!r}")
        template = rec.get("template") or None
        if template and template not in TEMPLATES:
            raise HwError(f"Unknown template {template!r}")
        cfg = rec.get("base_config") or {}
        errs = validate_config(template, cfg) if template else []
        if errs:
            raise HwError("; ".join(errs))
        skus = rec.get("skus") or [{"id": f"{pid[:30]}-base", "name": "Base configuration", "region": rec.get("region", "Global")}]
        clean_skus = []
        for i, s in enumerate(skus, 1):
            if not SKU_RE.match(str(s.get("id", ""))):
                raise HwError(f"Invalid SKU id {s.get('id')!r}")
            clean_skus.append({"id": s["id"], "name": s.get("name") or s["id"], "orderable_sku": s.get("orderable_sku", ""),
                               "region": s.get("region", "Global"), "revision": s.get("revision", "A"),
                               "keyboard": s.get("keyboard", "US English"), "overrides": s.get("overrides", {}),
                               "project_sku": s.get("project_sku") or f"LIB-{pid.upper()[:18]}-{i:02d}"})
        with self._lock:
            if any(p["id"] == pid for p in self.products()):
                raise HwError(f"Product {pid} already exists")
            existing = {s["id"] for p in self.products() for s in p["skus"]}
            for s in clean_skus:
                if s["id"] in existing:
                    raise HwError(f"SKU code {s['id']} is already used in the Library")
            year = int(rec.get("release_year") or 2026)
            prod = {
                "id": pid, "brand": rec["brand"].strip(), "category": rec["category"], "family": rec["family"].strip(),
                "model": rec["model"].strip(), "generation": rec.get("generation", ""), "release_year": year,
                "flagship": bool(rec.get("flagship", False)), "model_code": rec.get("model_code", ""), "status": status,
                "regions": sorted({s["region"] for s in clean_skus}), "template": template, "params": {},
                "base_config": cfg, "key_specs": rec.get("key_specs", []), "skus": clean_skus,
                "revisions": rec.get("revisions") or [{"rev": "A", "date": now_iso()[:10], "note": rec.get("note", "Added to the Library"),
                                                       "approval": "Released" if status == "Released" else status}],
                "sources": rec.get("sources", []), "last_verified": rec.get("last_verified"),
                "asset_evidence": rec.get("asset_evidence") or ({"assembly": "Concept", "drawings": "Concept", "schematics": "Concept",
                                                                 "calculations": "Estimated", "bom": "Estimated"} if template else {}),
                "notes": rec.get("notes", ""), "origin": origin, "lineage": rec.get("lineage"),
            }
            u = self._user()
            if not any(b["name"].lower() == prod["brand"].lower() for b in self.brands()):
                u["brands"].append({"name": prod["brand"], "kind": "Internal brand" if origin == "published" else "Added"})
            u["products"].append(prod)
            self._save(u)
            return prod

    def bulk_import(self, payload: str, fmt: str) -> dict[str, Any]:
        recs: list[dict[str, Any]] = []
        if fmt == "json":
            data = json.loads(payload)
            recs = data if isinstance(data, list) else data.get("products", [])
        elif fmt == "csv":
            for row in csv.DictReader(io.StringIO(payload)):
                rec: dict[str, Any] = {k: (v or "").strip() for k, v in row.items() if k}
                rec["flagship"] = rec.get("flagship", "").lower() in ("1", "yes", "true", "y")
                if rec.get("sku_id"):
                    rec["skus"] = [{"id": rec.pop("sku_id"), "name": rec.pop("sku_name", "") or "Base configuration",
                                    "region": rec.pop("region", "Global") or "Global", "orderable_sku": rec.pop("orderable_sku", "")}]
                if rec.get("specs"):
                    rec["key_specs"] = [{"label": a.split("=")[0].strip(), "value": a.split("=", 1)[1].strip(), "evidence": "Estimated"}
                                        for a in rec.pop("specs").split(";") if "=" in a]
                recs.append(rec)
        else:
            raise HwError("Format must be json or csv")
        added, errors = [], []
        for i, r in enumerate(recs, 1):
            try:
                added.append(self.add_product(r)["id"])
            except (HwError, ValueError, KeyError) as e:
                errors.append(f"Row {i}: {e}")
        return {"added": added, "errors": errors}

    # ---------- publishing from projects
    def publish(self, proj: dict[str, Any], mode: str, target_product: Optional[str], target_sku: Optional[str],
                flagship_sku: Optional[str], release: dict[str, Any]) -> dict[str, Any]:
        ident = proj["identity"]
        lineage = {"project": proj["id"], "project_revision": proj["revision"], "release": release["n"],
                   "package_hash": release["package_hash"], "reference": proj.get("source")}
        skus = []
        for v in proj["variants"]:
            skus.append({"id": v["sku_code"], "name": v["name"], "region": v["region"], "keyboard": v.get("keyboard", "US English"),
                         "overrides": effective_config(proj["base_config"], v["overrides"]), "revision": ident["revision"]})
        with self._lock:
            u = self._user()
            if mode == "new_family":
                rec = {"id": re.sub(r"[^a-z0-9]+", "-", f"{ident['brand']}-{ident['model']}-{ident['revision']}".lower()).strip("-"),
                       "brand": ident["brand"], "category": proj["category"], "family": ident["family"], "model": ident["model"],
                       "generation": f"Rev {ident['revision']}", "release_year": int(now_iso()[:4]), "status": "Internal Concept",
                       "template": proj["template"], "base_config": {}, "skus": skus, "flagship": bool(flagship_sku),
                       "asset_evidence": {"assembly": "Concept", "drawings": "Concept", "schematics": "Concept",
                                          "calculations": "Estimated", "bom": "Estimated"},
                       "notes": f"Published from project {proj['name']} (release R{release['n']}).", "lineage": lineage,
                       "revisions": [{"rev": ident["revision"], "date": now_iso()[:10], "note": f"Published release R{release['n']}",
                                      "approval": "Released"}]}
                if any(x["id"] == rec["id"] for x in self.products()):
                    raise HwError(f"The Library already has a product called {ident['brand']} {ident['model']} rev {ident['revision']}. "
                                  "Change the model name in the project identity, or publish as a new revision of that product.")
                prod = self.add_product(rec, origin="published")
                if flagship_sku:
                    u = self._user()
                    u["flagship"][prod["id"]] = flagship_sku
                    self._save(u)
                return {"product_id": prod["id"], "mode": mode}
            if not target_product:
                raise HwError("Choose the Library product to publish into")
            p = self.get(target_product)
            if p["template"] != proj["template"]:
                raise HwError("The target product uses a different assembly template")
            if mode == "new_sku":
                existing = {s["id"] for pp in self.products() for s in pp["skus"]}
                for s in skus:
                    if s["id"] in existing:
                        raise HwError(f"SKU code {s['id']} is already used in the Library")
                    s["overrides"] = {k: v for k, v in s["overrides"].items() if p["base_config"].get(k) != v}
                    s["project_sku"] = s["id"]
                    s["lineage"] = lineage
                u["sku_additions"].setdefault(target_product, []).extend(skus)
            elif mode == "new_revision":
                s0 = self.sku(p, target_sku)
                letters = [s0["revision"]] + [x["revision"] for x in s0.get("history", [])]
                nxt = chr(max(ord(x[0]) for x in letters if x) + 1)
                ov = {k: v for k, v in skus[0]["overrides"].items() if p["base_config"].get(k) != v}
                u["sku_revisions"].setdefault(target_product, {}).setdefault(s0["id"], []).append(
                    {"revision": nxt, "overrides": ov, "note": f"From project {proj['name']} release R{release['n']}", "lineage": lineage,
                     "date": now_iso()[:10]})
                u["revisions"].setdefault(target_product, []).append(
                    {"rev": f"{p['revisions'][-1]['rev']}.{nxt}", "date": now_iso()[:10], "approval": "Released",
                     "note": f"SKU {s0['id']} revision {nxt} published from project {proj['name']}"})
            else:
                raise HwError(f"Unknown publish mode {mode!r}")
            if flagship_sku:
                u["flagship"][target_product] = flagship_sku
            self._save(u)
            return {"product_id": target_product, "mode": mode}


class HwProjects:
    def __init__(self, root: Path, catalog: Catalog) -> None:
        self.dir = root / "hwprojects"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.catalog = catalog
        self._lock = threading.RLock()

    def _pdir(self, hid: str) -> Path:
        if not ID_RE.match(hid):
            raise HwError(f"Invalid hardware project id {hid!r}")
        d = self.dir / hid
        if not d.is_dir():
            raise HwError(f"Hardware project {hid} does not exist")
        return d

    def list(self) -> list[dict[str, Any]]:
        out = []
        for d in sorted(self.dir.iterdir()):
            if (d / "project.json").exists():
                p = read_json(d / "project.json")
                out.append({k: p[k] for k in ("id", "name", "status", "revision", "updated_at", "template", "identity", "scope")}
                           | {"source": p.get("source"), "variants": len(p["variants"]),
                              "open_flags": sum(1 for f in p["flags"] if not f["resolved"])})
        return sorted(out, key=lambda x: x["updated_at"], reverse=True)

    def get(self, hid: str) -> dict[str, Any]:
        return read_json(self._pdir(hid) / "project.json")

    def _write(self, p: dict[str, Any], message: str) -> dict[str, Any]:
        d = self.dir / p["id"]
        p["revision"] = int(p.get("revision", 0)) + 1
        p["updated_at"] = now_iso()
        p["history"].append({"rev": p["revision"], "at": p["updated_at"], "message": message})
        write_json(d / "revisions" / f"{p['revision']:06d}.json", p)
        write_json(d / "project.json", p)
        return p

    # ---------- copy preview / create
    def preview(self, pid: str, sid: Optional[str], scope: str, items: list[str]) -> dict[str, Any]:
        p = self.catalog.get(pid)
        s = self.catalog.sku(p, sid)
        missing: list[str] = []
        if not p["template"]:
            missing.append("No engineering assets exist for this product yet: 3D assembly, drawings, schematics, "
                           "calculations and BOM all need reference data.")
        else:
            for k, ok in availability(p["template"]).items():
                if not ok:
                    missing.append(f"{ASSET_LABELS[k]} — not available for this product; needs reference data")
        if not p.get("last_verified"):
            missing.append("Source specifications have not been verified against the manufacturer's datasheet")
        if p["asset_evidence"].get("schematics") == "Concept" and p["template"]:
            missing.append("Board-level details are unpublished: schematics and layout are Reference Concept")
        pkg = self.catalog.package(pid, s["id"]) if p["template"] else None
        subs = TEMPLATES[p["template"]]["subsystems"] if p["template"] else []
        selected: list[dict[str, str]] = []
        deps: list[dict[str, str]] = []
        if scope == "full":
            selected = [{"id": "product", "label": f"Full product template: {_sku_label(p, s)}"}]
            if pkg:
                selected += [{"id": f"asset:{k}", "label": ASSET_LABELS[k]} for k, ok in availability(p["template"]).items() if ok]
        elif scope == "assembly":
            if not items:
                raise HwError("Choose at least one subsystem to copy")
            for it in items:
                if it not in subs:
                    raise HwError(f"Subsystem {it!r} is not part of this product's assembly")
                selected.append({"id": f"subsystem:{it}", "label": SUBSYSTEM_LABELS.get(it, it)})
            want = set(items)
            for it in items:
                for dep in SUBSYSTEM_DEPS.get(it, []):
                    if dep in want:
                        continue
                    want.add(dep)
                    if dep in subs:
                        deps.append({"id": f"subsystem:{dep}", "label": f"{SUBSYSTEM_LABELS.get(dep, dep)} (interfaces, copied as reference)"})
                    else:
                        missing.append(f"{SUBSYSTEM_LABELS.get(dep, dep)} is needed by {SUBSYSTEM_LABELS.get(it, it)} but this "
                                       f"product has no such subsystem")
        elif scope == "assets":
            if not items:
                raise HwError("Choose at least one asset to copy")
            if not pkg:
                raise HwError("This product has no engineering assets to copy")
            for it in items:
                kind, _, key = it.partition(":")
                if kind == "drawing" and any(v["id"] == key for v in pkg["drawings"]["views"]):
                    v = next(v for v in pkg["drawings"]["views"] if v["id"] == key)
                    selected.append({"id": it, "label": f"Drawing — {v['title']}"})
                    deps.append({"id": "asset:assembly", "label": "3D assembly geometry (drawings are generated from it)"})
                elif kind == "schematic" and pkg["schematics"] and any(sh["id"] == key for sh in pkg["schematics"]["sheets"]):
                    sh = next(sh for sh in pkg["schematics"]["sheets"] if sh["id"] == key)
                    selected.append({"id": it, "label": f"Schematic sheet {key} — {sh['title']}"})
                    for x in sorted({y["designator"] for y in sh["symbols"] if y.get("part")}):
                        deps.append({"id": f"component:{x}", "label": f"Component {x} (symbol, footprint link, BOM entry)"})
                elif kind == "calc" and any(w["id"] == key for w in pkg["calcs"]):
                    w = next(w for w in pkg["calcs"] if w["id"] == key)
                    selected.append({"id": it, "label": f"Calculation — {w['title']}"})
                    for dkey in w["depends"]:
                        deps.append({"id": f"input:{dkey}", "label": f"Input source: {dkey}"})
                elif kind == "bom" and key in pkg["bom"]["sections"]:
                    selected.append({"id": it, "label": f"BOM section — {key}"})
                    for ln in pkg["bom"]["lines"]:
                        if ln["section"] == key:
                            deps.append({"id": f"part:{ln['part']}", "label": f"Part {ln['mpn']} × {ln['qty']}"})
                else:
                    raise HwError(f"Unknown asset {it!r}")
        else:
            raise HwError("Scope must be full, assembly or assets")
        seen, uniq = set(), []
        for d in deps:
            if d["id"] not in seen:
                seen.add(d["id"])
                uniq.append(d)
        return {"source": {"product_id": pid, "sku_id": s["id"], "label": _sku_label(p, s),
                           "product_revision": p["revisions"][-1]["rev"], "sku_revision": s["revision"],
                           "package_hash": pkg["hashes"]["package"] if pkg else None,
                           "config_hash": h(self.catalog.sku_config(p, s)), "catalog_version": seed.CATALOG_VERSION},
                "scope": scope, "selected": selected, "dependencies": uniq, "missing": missing,
                "can_create": bool(p["template"])}

    def create(self, pid: str, sid: Optional[str], scope: str, items: list[str], name: str) -> dict[str, Any]:
        pv = self.preview(pid, sid, scope, items)
        if not pv["can_create"]:
            raise HwError("This product has no engineering assets yet, so there is nothing to copy. Add reference data first.")
        p = self.catalog.get(pid)
        s = self.catalog.sku(p, sid)
        cfg = self.catalog.sku_config(p, s)
        with self._lock:
            hid = new_id("hwp")
            short = hid[4:10].upper()
            ident = {"brand": "Internal", "family": f"{p['family']} derivative", "model": name or f"{p['model']} custom",
                     "revision": "A", "prefix": f"PRJ-{short}"}
            proj = {
                "id": hid, "name": name or f"{p['model']} custom", "created_at": now_iso(), "updated_at": now_iso(),
                "revision": 0, "template": p["template"], "category": p["category"], "identity": ident, "status": "Draft",
                "scope": {"kind": scope, "items": pv["selected"], "dependencies": pv["dependencies"], "missing": pv["missing"]},
                "source": pv["source"], "base_config": cfg,
                "variants": [{"id": "v1", "sku_code": f"{ident['prefix']}-01", "name": "Base SKU", "region": s["region"],
                              "keyboard": s.get("keyboard", "US English"), "overrides": {}}],
                "edits": {"schematic": {}, "calc_overrides": {}}, "reviewed": {}, "baseline": {}, "flags": [],
                "drawing_state": {}, "history": [], "approvals": [], "releases": [], "lineage": [],
            }
            pkg = self._pkg(proj, proj["variants"][0])
            proj["lineage"] = self._lineage(proj, pkg)
            for v in proj["variants"]:
                pk = self._pkg(proj, v)
                proj["baseline"][v["id"]] = pk["asset_hashes"]
                proj["drawing_state"][v["id"]] = {"rev": 1, "geometry": pk["hashes"]["geometry"]}
                for ws in pk["calcs"]:
                    proj["reviewed"][f"{v['id']}:{ws['id']}"] = ws["inputs_hash"]
            (self.dir / hid / "revisions").mkdir(parents=True)
            (self.dir / hid / "releases").mkdir()
            return self._write(proj, f"Copied from {pv['source']['label']} (product rev {pv['source']['product_revision']}, "
                                     f"SKU rev {pv['source']['sku_revision']}, scope {scope})")

    def _lineage(self, proj: dict[str, Any], pkg: dict[str, Any]) -> list[dict[str, str]]:
        src = proj["source"]
        base = f"{src['product_id']}@{src['product_revision']}/{src['sku_id']}@{src['sku_revision']}"
        pre = proj["identity"]["prefix"]
        out = [{"item": f"{pre}-ASM", "label": "Assembly", "source": f"{base}/assembly"}]
        out += [{"item": f"{pre}-DWG-{v['id'].upper()}", "label": v["title"], "source": f"{base}/drawings/{v['id']}"}
                for v in pkg["drawings"]["views"]]
        if pkg["schematics"]:
            out += [{"item": f"{pre}-SCH-{sh['id']}", "label": sh["title"], "source": f"{base}/schematics/{sh['id']}"}
                    for sh in pkg["schematics"]["sheets"]]
        out += [{"item": f"{pre}-CALC-{w['id'].upper()}", "label": w["title"], "source": f"{base}/calculations/{w['id']}"}
                for w in pkg["calcs"]]
        out += [{"item": f"{pre}-BOM-{i + 1:02d}", "label": sec, "source": f"{base}/bom/{sec}"}
                for i, sec in enumerate(pkg["bom"]["sections"])]
        return out

    # ---------- packages
    def variant(self, proj: dict[str, Any], vid: Optional[str]) -> dict[str, Any]:
        vid = vid or proj["variants"][0]["id"]
        for v in proj["variants"]:
            if v["id"] == vid:
                return v
        raise HwError(f"Variant {vid} does not exist")

    def _pkg(self, proj: dict[str, Any], v: dict[str, Any], ref_cost: Optional[float] = None) -> dict[str, Any]:
        cfg = effective_config(proj["base_config"], v["overrides"])
        reviewed = {k.split(":", 1)[1]: hv for k, hv in proj["reviewed"].items() if k.startswith(v["id"] + ":")}
        ident = proj["identity"]
        ds = proj["drawing_state"].get(v["id"], {"rev": 1})
        meta = {"title": f"{ident['brand']} {ident['model']} — engineering drawing set", "product": f"{ident['brand']} {ident['model']}",
                "sku": v["sku_code"], "drawing_no": f"{ident['prefix']}-DWG", "revision": f"{ident['revision']}.{ds['rev']}",
                "date": now_iso()[:10], "evidence": "Concept", "stamp": "" if proj["status"] == "Released" else proj["status"].upper()}
        pkg = build_package(proj["template"], cfg, schematic_edits=proj["edits"]["schematic"],
                            calc_overrides=proj["edits"]["calc_overrides"], reviewed=reviewed or None,
                            reference_cost=ref_cost, meta=meta)
        pkg["meta"] = meta
        return pkg

    def package(self, hid: str, vid: Optional[str] = None) -> dict[str, Any]:
        proj = self.get(hid)
        v = self.variant(proj, vid)
        base_cost = self._pkg(proj, proj["variants"][0])["bom"]["total_cost"] if v is not proj["variants"][0] else None
        pkg = self._pkg(proj, v, base_cost)
        ds = proj["drawing_state"].get(v["id"], {})
        pkg["drawing_status"] = {"rev": ds.get("rev", 1),
                                 "needs_regeneration": ds.get("geometry") != pkg["hashes"]["geometry"]}
        pkg["flags"] = [f for f in proj["flags"] if f["variant"] == v["id"]]
        pkg["variant"] = v
        return pkg

    def _refresh_flags(self, proj: dict[str, Any], reason: str) -> list[dict[str, Any]]:
        new = []
        for v in proj["variants"]:
            pkg = self._pkg(proj, v)
            base = proj["baseline"].get(v["id"], {})
            for key in impacted(base, pkg["asset_hashes"]):
                open_ = next((f for f in proj["flags"] if f["variant"] == v["id"] and f["asset"] == key and not f["resolved"]), None)
                if open_:
                    if reason not in open_["reasons"]:
                        open_["reasons"].append(reason)
                    continue
                f = {"id": f"F{len(proj['flags']) + 1:03d}", "variant": v["id"], "sku_code": v["sku_code"], "asset": key,
                     "label": asset_label(key, pkg), "reasons": [reason], "created_at": now_iso(), "resolved": False}
                proj["flags"].append(f)
                new.append(f)
        return new

    def _touch(self, proj: dict[str, Any]) -> None:
        if proj["status"] in ("In review", "Approved", "Released"):
            proj["approvals"].append({"at": now_iso(), "by": "system", "action": "returned to Draft",
                                      "note": f"Edited while {proj['status']}"})
            proj["status"] = "Draft"

    def update_config(self, hid: str, vid: Optional[str], set_: dict[str, Any], unset: list[str]) -> dict[str, Any]:
        with self._lock:
            proj = self.get(hid)
            v = self.variant(proj, vid) if vid else None
            target = v["overrides"] if v and v is not proj["variants"][0] else proj["base_config"]
            changes = []
            for k, val in set_.items():
                if k in ("placement", "mounts"):
                    if not isinstance(val, dict):
                        raise HwError(f"{k} must be an object")
                    cur = target.setdefault(k, {})
                    for nid, xy in val.items():
                        if xy is None:
                            cur.pop(nid, None)
                        else:
                            cur[nid] = [round(float(xy[0]), 2), round(float(xy[1]), 2)]
                    changes.append(f"moved {', '.join(val)}")
                    continue
                if k in PART_KEYS or k in ("ccd", "iod", "vcache", "substrate", "ihs", "bracket", "backplate", "touchpad"):
                    if val not in PARTS:
                        raise HwError(f"Unknown part {val!r}")
                    old = effective_config(proj["base_config"], v["overrides"] if v else {}).get(k)
                    changes.append(f"{k}: {part(old)['name'] if old in PARTS else old} → {part(val)['name']}")
                elif isinstance(val, (int, float)) and not isinstance(val, bool):
                    if val <= 0 and k not in ("memory_qty", "ssd_qty"):
                        raise HwError(f"{k} must be positive")
                    changes.append(f"{k} → {val}")
                else:
                    raise HwError(f"Unsupported value for {k}")
                target[k] = val
            for k in unset:
                target.pop(k, None)
                changes.append(f"{k} reset to base")
            if not changes:
                raise HwError("Nothing to change")
            reason = "; ".join(changes)
            # validate that the package still builds
            for vv in proj["variants"]:
                try:
                    self._pkg(proj, vv)
                except (KeyError, ValueError, ZeroDivisionError) as e:
                    raise HwError(f"That change makes the design invalid: {e}") from None
            self._touch(proj)
            new = self._refresh_flags(proj, reason)
            p = self._write(proj, reason)
            p["new_flags"] = new
            return p

    def set_identity(self, hid: str, ident: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            proj = self.get(hid)
            for k in ("brand", "family", "model", "revision"):
                if k in ident:
                    val = str(ident[k]).strip()
                    if not val:
                        raise HwError(f"{k} cannot be empty")
                    proj["identity"][k] = val
            if "name" in ident:
                proj["name"] = str(ident["name"]).strip() or proj["name"]
            self._touch(proj)
            return self._write(proj, "Identity updated")

    def _check_sku_code(self, proj: dict[str, Any], code: str, ignore: Optional[str] = None) -> None:
        if not SKU_RE.match(code):
            raise HwError("SKU code must be 2–49 letters, digits, dots, dashes or underscores")
        if any(v["sku_code"] == code and v["id"] != ignore for v in proj["variants"]):
            raise HwError(f"SKU code {code} is already used in this project")
        if any(s["id"] == code or s.get("project_sku") == code for p in self.catalog.products() for s in p["skus"]):
            raise HwError(f"SKU code {code} is already used in the Library")

    def add_variant(self, hid: str, body: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            proj = self.get(hid)
            n = max(int(v["id"][1:]) for v in proj["variants"]) + 1
            code = body.get("sku_code") or f"{proj['identity']['prefix']}-{n:02d}"
            self._check_sku_code(proj, code)
            ov = body.get("overrides", {})
            for k, val in ov.items():
                if k in PART_KEYS and val not in PARTS:
                    raise HwError(f"Unknown part {val!r}")
            v = {"id": f"v{n}", "sku_code": code, "name": body.get("name") or f"SKU {n}", "region": body.get("region", "Global"),
                 "keyboard": body.get("keyboard", "US English"), "overrides": ov}
            proj["variants"].append(v)
            pk = self._pkg(proj, v)
            proj["baseline"][v["id"]] = pk["asset_hashes"]
            proj["drawing_state"][v["id"]] = {"rev": 1, "geometry": pk["hashes"]["geometry"]}
            for ws in pk["calcs"]:
                proj["reviewed"][f"{v['id']}:{ws['id']}"] = ws["inputs_hash"]
            self._touch(proj)
            if ov:
                proj["baseline"][v["id"]] = self._pkg(proj, proj["variants"][0])["asset_hashes"]
                self._refresh_flags(proj, f"New SKU {code} overrides {', '.join(ov)}")
            return self._write(proj, f"Added SKU {code}")

    def update_variant(self, hid: str, vid: str, body: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            proj = self.get(hid)
            v = self.variant(proj, vid)
            if "sku_code" in body and body["sku_code"] != v["sku_code"]:
                self._check_sku_code(proj, body["sku_code"], v["id"])
                v["sku_code"] = body["sku_code"]
            for k in ("name", "region", "keyboard"):
                if k in body:
                    v[k] = str(body[k])
            self._touch(proj)
            return self._write(proj, f"Updated SKU {v['sku_code']}")

    def delete_variant(self, hid: str, vid: str) -> dict[str, Any]:
        with self._lock:
            proj = self.get(hid)
            if vid == proj["variants"][0]["id"]:
                raise HwError("The base SKU cannot be removed")
            v = self.variant(proj, vid)
            proj["variants"].remove(v)
            proj["flags"] = [f for f in proj["flags"] if f["variant"] != vid]
            self._touch(proj)
            return self._write(proj, f"Removed SKU {v['sku_code']}")

    def schematic_edit(self, hid: str, pins: dict[str, str], designators: dict[str, str]) -> dict[str, Any]:
        with self._lock:
            proj = self.get(hid)
            e = proj["edits"]["schematic"]
            e.setdefault("pins", {}).update(pins)
            e.setdefault("designators", {}).update(designators)
            self._touch(proj)
            self._refresh_flags(proj, "Schematic edited: " + ", ".join(list(pins) + list(designators)))
            return self._write(proj, "Schematic edited")

    def calc_override(self, hid: str, ws: str, name: str, value: Optional[float]) -> dict[str, Any]:
        with self._lock:
            proj = self.get(hid)
            o = proj["edits"]["calc_overrides"].setdefault(ws, {})
            if value is None:
                o.pop(name, None)
            else:
                o[name] = float(value)
            self._touch(proj)
            self._refresh_flags(proj, f"Calculation input {ws}.{name} {'reset' if value is None else f'set to {value}'}")
            return self._write(proj, f"Calculation input {ws}.{name} changed")

    def resolve_flag(self, hid: str, fid: str, note: str = "") -> dict[str, Any]:
        with self._lock:
            proj = self.get(hid)
            f = next((x for x in proj["flags"] if x["id"] == fid), None)
            if not f:
                raise HwError(f"Flag {fid} does not exist")
            if f["resolved"]:
                raise HwError(f"Flag {fid} is already resolved")
            v = self.variant(proj, f["variant"])
            pkg = self._pkg(proj, v)
            blocking = [i["message"] for i in pkg["issues"] if i["asset"] == f["asset"] and i["severity"] == "error"]
            if f["asset"] == "fit":
                blocking += [i["message"] for i in pkg["issues"] if i["asset"] == "fit" and i["severity"] == "error"]
            if blocking:
                raise HwError("Fix these first: " + "; ".join(dict.fromkeys(blocking)))
            if f["asset"].startswith("calc:"):
                ws = next(w for w in pkg["calcs"] if w["id"] == f["asset"][5:])
                if ws["missing"]:
                    raise HwError(f"Worksheet has missing inputs: {', '.join(ws['missing'])}")
                proj["reviewed"][f"{v['id']}:{ws['id']}"] = inputs_hash(ws)
            if f["asset"] == "drawings":
                ds = proj["drawing_state"].setdefault(v["id"], {"rev": 1})
                ds["rev"] += 1
                ds["geometry"] = pkg["hashes"]["geometry"]
            proj["baseline"].setdefault(v["id"], {})[f["asset"]] = pkg["asset_hashes"].get(f["asset"])
            f.update(resolved=True, resolved_at=now_iso(), note=note)
            return self._write(proj, f"Resolved {fid}: {f['label']} ({v['sku_code']})")

    def regenerate_drawings(self, hid: str, vid: Optional[str]) -> dict[str, Any]:
        with self._lock:
            proj = self.get(hid)
            v = self.variant(proj, vid)
            pkg = self._pkg(proj, v)
            ds = proj["drawing_state"].setdefault(v["id"], {"rev": 1})
            if ds.get("geometry") == pkg["hashes"]["geometry"]:
                raise HwError("Drawings are already up to date")
            ds["rev"] += 1
            ds["geometry"] = pkg["hashes"]["geometry"]
            for f in proj["flags"]:
                if f["variant"] == v["id"] and f["asset"] == "drawings" and not f["resolved"]:
                    f.update(resolved=True, resolved_at=now_iso(), note=f"Drawings regenerated (rev {ds['rev']})")
            proj["baseline"].setdefault(v["id"], {})["drawings"] = pkg["asset_hashes"]["drawings"]
            return self._write(proj, f"Regenerated drawings for {v['sku_code']} (rev {ds['rev']})")

    def compare(self, hid: str) -> list[dict[str, Any]]:
        proj = self.get(hid)
        base = None
        out = []
        for v in proj["variants"]:
            pkg = self._pkg(proj, v, base)
            if base is None:
                base = pkg["bom"]["total_cost"]
            cfg = pkg["config"]
            out.append({"variant": v["id"], "sku_code": v["sku_code"], "name": v["name"], "region": v["region"],
                        "keyboard": v.get("keyboard", ""), "overrides": v["overrides"],
                        "config": {k: (part(cfg[k])["name"] if isinstance(cfg.get(k), str) and cfg[k] in PARTS else cfg.get(k))
                                   for k in PART_KEYS if k in cfg},
                        **pkg["summary"], "cost_delta_usd": round(pkg["bom"]["total_cost"] - base, 2),
                        "open_flags": sum(1 for f in proj["flags"] if f["variant"] == v["id"] and not f["resolved"])})
        return out

    # ---------- workflow
    def gates(self, proj: dict[str, Any]) -> list[dict[str, Any]]:
        out = []
        for v in proj["variants"]:
            pkg = self._pkg(proj, v)
            open_flags = [f for f in proj["flags"] if f["variant"] == v["id"] and not f["resolved"]]
            ds = proj["drawing_state"].get(v["id"], {})
            out.append({"sku_code": v["sku_code"], "validation": pkg["validation"],
                        "errors": [i["message"] for i in pkg["issues"] if i["severity"] == "error"],
                        "reviews": [i["message"] for i in pkg["issues"] if i["severity"] == "review"],
                        "open_flags": [f"{f['id']} {f['label']}" for f in open_flags],
                        "drawings_current": ds.get("geometry") == pkg["hashes"]["geometry"]})
        return out

    def workflow(self, hid: str, action: str, by: str = "", note: str = "",
                 publish: Optional[dict[str, Any]] = None) -> dict[str, Any]:
        with self._lock:
            proj = self.get(hid)
            st = proj["status"]
            if action == "submit":
                if st != "Draft":
                    raise HwError(f"Only a Draft can be submitted (status is {st})")
                g = self.gates(proj)
                problems = [f"{x['sku_code']}: {m}" for x in g for m in x["errors"] + x["reviews"] + x["open_flags"]] + \
                           [f"{x['sku_code']}: drawings need regeneration" for x in g if not x["drawings_current"]]
                if problems:
                    raise HwError("Resolve before review: " + "; ".join(problems[:12]))
                proj["status"] = "In review"
            elif action == "approve":
                if st != "In review":
                    raise HwError("Only a design in review can be approved")
                if not by.strip():
                    raise HwError("Enter the approver's name")
                proj["status"] = "Approved"
            elif action == "reject":
                if st != "In review":
                    raise HwError("Only a design in review can be sent back")
                proj["status"] = "Draft"
            elif action == "release":
                if st != "Approved":
                    raise HwError("Only an approved design can be released")
                proj["status"] = "Released"
                n = len(proj["releases"]) + 1
                data, manifest = self._export_zip(proj, release_n=n)
                rel = {"n": n, "at": now_iso(), "by": by, "file": f"R{n:02d}.zip", "package_hash": manifest["package_hash"],
                       "sku_codes": [v["sku_code"] for v in proj["variants"]], "identity": dict(proj["identity"]),
                       "project_revision": proj["revision"] + 1}
                (self.dir / hid / "releases").mkdir(exist_ok=True)
                (self.dir / hid / "releases" / rel["file"]).write_bytes(data)
                if publish and publish.get("mode"):
                    rel["published"] = self.catalog.publish(proj, publish["mode"], publish.get("target_product"),
                                                            publish.get("target_sku"), publish.get("flagship_sku"), rel)
                proj["releases"].append(rel)
            else:
                raise HwError(f"Unknown action {action!r}")
            proj["approvals"].append({"at": now_iso(), "by": by or "user", "action": action, "note": note})
            return self._write(proj, f"Workflow: {action}" + (f" by {by}" if by else ""))

    def release_file(self, hid: str, n: int) -> tuple[bytes, str]:
        proj = self.get(hid)
        rel = next((r for r in proj["releases"] if r["n"] == n), None)
        if not rel:
            raise HwError(f"Release R{n} does not exist")
        return (self._pdir(hid) / "releases" / rel["file"]).read_bytes(), rel["file"]

    def _export_zip(self, proj: dict[str, Any], release_n: Optional[int] = None,
                    only: Optional[str] = None) -> tuple[bytes, dict[str, Any]]:
        ident = proj["identity"]
        tag = f"R{release_n:02d}" if release_n else f"WIP-r{proj['revision']}"
        buf = io.BytesIO()
        manifest: dict[str, Any] = {"project": proj["id"], "name": proj["name"], "identity": ident, "release": tag,
                                    "project_revision": proj["revision"], "status": proj["status"], "created_at": now_iso(),
                                    "source": proj["source"], "scope": proj["scope"]["kind"], "skus": []}
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for v in proj["variants"]:
                if only and v["id"] != only:
                    continue
                pkg = self._pkg(proj, v)
                rid = f"{ident['revision']}.{proj['drawing_state'].get(v['id'], {}).get('rev', 1)}"
                pkg["drawings"]["meta"]["revision"] = rid
                pre = f"{v['sku_code']}/"
                z.writestr(pre + "drawings/drawing-set.svg", to_svg(pkg["drawings"]))
                z.writestr(pre + "drawings/drawing-set.dxf", to_dxf(pkg["drawings"]))
                sch_files = []
                if pkg["schematics"]:
                    for sh in pkg["schematics"]["sheets"]:
                        fn = f"schematics/{sh['id']}.svg"
                        z.writestr(pre + fn, sheet_svg(sh, pkg["schematics"]["cross_refs"],
                                                       {"product": f"{ident['brand']} {ident['model']}", "sku": v["sku_code"],
                                                        "revision": rid}, pkg["schematics"]["checks"]))
                        sch_files.append(fn)
                    z.writestr(pre + "schematics/netlist.json", json.dumps(pkg["schematics"]["sheets"], indent=1))
                sio = io.StringIO()
                w = csv.writer(sio)
                w.writerow(["Item", "Section", "Qty", "Name", "Manufacturer", "MPN", "Designators", "Unit cost USD",
                            "Extended USD", "Evidence", "Approved alternatives", "Revision"])
                for ln in pkg["bom"]["lines"]:
                    w.writerow([ln["item"], ln["section"], ln["qty"], ln["name"], ln["manufacturer"], ln["mpn"],
                                " ".join(ln["designators"]), ln["unit_cost"], ln["ext_cost"], ln["evidence"],
                                "; ".join(a["name"] for a in ln["alternatives"]), rid])
                z.writestr(pre + "bom/bom.csv", sio.getvalue())
                z.writestr(pre + "calculations/calculations.json", json.dumps(pkg["calcs"], indent=1))
                z.writestr(pre + "calculations/calculation-notes.md", calc_markdown(pkg["calcs"], v["sku_code"], rid))
                z.writestr(pre + "assembly/assembly.gltf", json.dumps(to_gltf(pkg["assembly"], v["sku_code"])))
                summary = {"sku_code": v["sku_code"], "name": v["name"], "region": v["region"], "keyboard": v.get("keyboard"),
                           "revision": rid, "configuration": pkg["config"],
                           "parts": {k: part(pkg["config"][k])["name"] for k in PART_KEYS
                                     if isinstance(pkg["config"].get(k), str) and pkg["config"][k] in PARTS},
                           "summary": pkg["summary"], "validation": pkg["validation"], "issues": pkg["issues"],
                           "hashes": pkg["hashes"]}
                z.writestr(pre + "configuration-summary.json", json.dumps(summary, indent=1))
                manifest["skus"].append({"sku_code": v["sku_code"], "revision": rid, "package_hash": pkg["hashes"]["package"],
                                         "geometry_hash": pkg["hashes"]["geometry"], "validation": pkg["validation"],
                                         "files": ["drawings/drawing-set.svg", "drawings/drawing-set.dxf", *sch_files,
                                                   "bom/bom.csv", "calculations/calculation-notes.md",
                                                   "calculations/calculations.json", "assembly/assembly.gltf",
                                                   "configuration-summary.json"]})
            manifest["package_hash"] = h([s["package_hash"] for s in manifest["skus"]] + [ident, tag])
            manifest["lineage"] = proj["lineage"]
            manifest["note"] = ("Engineering estimates and Reference Concept geometry. Not for manufacture without "
                                "verification against supplier data.")
            z.writestr("manifest.json", json.dumps(manifest, indent=1))
            z.writestr("README.txt", f"{ident['brand']} {ident['model']} rev {ident['revision']} — {tag}\n"
                                     f"Every file carries revision identifiers listed in manifest.json.\n"
                                     f"Open drawing-set.svg in a browser and print to PDF if a PDF is needed.\n")
        return buf.getvalue(), manifest

    def export(self, hid: str, vid: Optional[str] = None) -> tuple[bytes, str]:
        proj = self.get(hid)
        data, man = self._export_zip(proj, only=vid)
        return data, f"{proj['identity']['prefix']}-{man['release']}.zip"


def calc_markdown(calcs: list[dict[str, Any]], sku: str, rev: str) -> str:
    out = [f"# Calculation notes — {sku} (revision {rev})", "",
           "All results are engineering estimates unless marked otherwise.", ""]
    for ws in calcs:
        out += [f"## {ws['title']} — {ws['status']}", f"_Kind: {ws['kind']}. Inputs hash {ws['inputs_hash']}._", "",
                "| Input | Value | Unit | Source |", "|---|---|---|---|"]
        out += [f"| {i['label']} | {i['value']} | {i['unit']} | {i['link']}{' (overridden)' if i.get('overridden') else ''} |"
                for i in ws["inputs"]]
        out += ["", "| Result | Formula | Value | Unit |", "|---|---|---|---|"]
        out += [f"| {f['label']} | `{f['expr']}` | {f['value']} | {f['unit']} |" for f in ws["formulas"]]
        out += ["", "| Check | Level | Result |", "|---|---|---|"]
        out += [f"| {c['label']} | {c['level']} | {'pass' if c['ok'] else 'FAIL' if c['ok'] is False else 'n/a'} |" for c in ws["checks"]]
        out += ["", "Assumptions: " + " ".join(ws["assumptions"]), ""]
    return "\n".join(out)
