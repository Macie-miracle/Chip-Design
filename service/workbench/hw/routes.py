"""HTTP routes for the engineering Library and hardware projects (mounted under /api/hw)."""
from __future__ import annotations

import csv
import io
import json
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, Body, FastAPI, HTTPException
from fastapi.responses import JSONResponse, Response

from . import catalog_seed as seed
from .assembly import ASSET_LABELS, TEMPLATES
from .drawings import to_dxf, to_svg, view_svg
from .engine import to_gltf
from .parts import PARTS_LIST, SWAPPABLE
from .schematics import sheet_svg
from .store import Catalog, HwError, HwProjects, SUBSYSTEM_LABELS


def _files(pkg: dict[str, Any], kind: str, name: str) -> Response:
    if kind == "drawings.svg":
        return Response(to_svg(pkg["drawings"]), media_type="image/svg+xml",
                        headers={"Content-Disposition": f'attachment; filename="{name}-drawings.svg"'})
    if kind == "drawings.dxf":
        return Response(to_dxf(pkg["drawings"]), media_type="application/dxf",
                        headers={"Content-Disposition": f'attachment; filename="{name}-drawings.dxf"'})
    if kind == "assembly.gltf":
        return Response(json.dumps(to_gltf(pkg["assembly"], name)), media_type="model/gltf+json",
                        headers={"Content-Disposition": f'attachment; filename="{name}.gltf"'})
    if kind == "bom.csv":
        sio = io.StringIO()
        w = csv.writer(sio)
        w.writerow(["Item", "Section", "Qty", "Name", "Manufacturer", "MPN", "Designators", "Unit cost USD", "Extended USD", "Evidence"])
        for ln in pkg["bom"]["lines"]:
            w.writerow([ln["item"], ln["section"], ln["qty"], ln["name"], ln["manufacturer"], ln["mpn"],
                        " ".join(ln["designators"]), ln["unit_cost"], ln["ext_cost"], ln["evidence"]])
        return Response(sio.getvalue(), media_type="text/csv",
                        headers={"Content-Disposition": f'attachment; filename="{name}-bom.csv"'})
    raise HTTPException(404, f"Unknown file {kind!r}")


def _svg(pkg: dict[str, Any], kind: str, key: str) -> Response:
    if kind == "drawing":
        v = next((v for v in pkg["drawings"]["views"] if v["id"] == key), None)
        if not v:
            raise HTTPException(404, f"Unknown view {key!r}")
        return Response(view_svg(v), media_type="image/svg+xml")
    if kind == "schematic":
        sc = pkg.get("schematics")
        sh = next((s for s in (sc or {}).get("sheets", []) if s["id"] == key), None)
        if not sh:
            raise HTTPException(404, f"Unknown sheet {key!r}")
        m = pkg.get("meta", {})
        return Response(sheet_svg(sh, sc["cross_refs"], {"product": m.get("product", ""), "sku": m.get("sku", ""),
                                                         "revision": m.get("revision", ""), "stamp": m.get("stamp", "")},
                                  sc["checks"]), media_type="image/svg+xml")
    raise HTTPException(404, "Unknown SVG kind")


def register(app: FastAPI, data_root: Path) -> None:
    catalog = Catalog(data_root)
    projects = HwProjects(data_root, catalog)
    app.state.hw_catalog = catalog
    app.state.hw_projects = projects
    r = APIRouter(prefix="/api/hw")

    @app.exception_handler(HwError)
    async def _hw_err(_: Any, e: HwError) -> JSONResponse:
        return JSONResponse({"detail": str(e)}, status_code=404 if "does not exist" in str(e) else 400)

    # ---------- catalog
    @r.get("/catalog")
    def cat() -> dict[str, Any]:
        return {"version": seed.CATALOG_VERSION, "brands": catalog.brands(), "categories": seed.CATEGORIES,
                "statuses": seed.STATUSES, "evidence": seed.EVIDENCE, "asset_labels": ASSET_LABELS,
                "templates": {k: {"label": v["label"], "assets": v["assets"], "subsystems": v["subsystems"]} for k, v in TEMPLATES.items()},
                "subsystem_labels": SUBSYSTEM_LABELS,
                "products": [catalog.summary(p) for p in catalog.products()]}

    @r.get("/parts")
    def parts() -> dict[str, Any]:
        return {"parts": PARTS_LIST, "swappable": SWAPPABLE}

    @r.get("/catalog/{pid}")
    def product(pid: str) -> dict[str, Any]:
        p = catalog.get(pid)
        return {"product": p, "summary": catalog.summary(p)}

    @r.get("/catalog/{pid}/package")
    def product_pkg(pid: str, sku: Optional[str] = None, rev: Optional[str] = None) -> dict[str, Any]:
        return catalog.package(pid, sku, rev)

    @r.get("/catalog/{pid}/svg/{kind}/{key}")
    def product_svg(pid: str, kind: str, key: str, sku: Optional[str] = None) -> Response:
        return _svg(catalog.package(pid, sku), kind, key)

    @r.get("/catalog/{pid}/file/{kind}")
    def product_file(pid: str, kind: str, sku: Optional[str] = None) -> Response:
        pkg = catalog.package(pid, sku)
        return _files(pkg, kind, pkg["source"]["sku_id"])

    @r.post("/catalog/brands")
    def add_brand(name: str = Body(..., embed=True), kind: str = Body("Laptop and workstation", embed=True)) -> dict[str, Any]:
        return catalog.add_brand(name, kind)

    @r.post("/catalog/products")
    def add_product(rec: dict[str, Any] = Body(...)) -> dict[str, Any]:
        return catalog.add_product(rec)

    @r.post("/catalog/import")
    def bulk(payload: str = Body(..., embed=True), format: str = Body("json", embed=True)) -> dict[str, Any]:
        try:
            return catalog.bulk_import(payload, format)
        except json.JSONDecodeError as e:
            raise HwError(f"Invalid JSON: {e}") from None

    # ---------- copy to project
    @r.post("/copy/preview")
    def preview(product_id: str = Body(..., embed=True), sku_id: Optional[str] = Body(None, embed=True),
                scope: str = Body("full", embed=True), items: list[str] = Body(default_factory=list, embed=True)) -> dict[str, Any]:
        return projects.preview(product_id, sku_id, scope, items)

    @r.get("/projects")
    def plist() -> list[dict[str, Any]]:
        return projects.list()

    @r.post("/projects")
    def pcreate(product_id: str = Body(..., embed=True), sku_id: Optional[str] = Body(None, embed=True),
                scope: str = Body("full", embed=True), items: list[str] = Body(default_factory=list, embed=True),
                name: str = Body("", embed=True)) -> dict[str, Any]:
        return projects.create(product_id, sku_id, scope, items, name)

    @r.get("/projects/{hid}")
    def pget(hid: str) -> dict[str, Any]:
        p = projects.get(hid)
        return p | {"gates": projects.gates(p)}

    @r.get("/projects/{hid}/package")
    def ppkg(hid: str, variant: Optional[str] = None) -> dict[str, Any]:
        return projects.package(hid, variant)

    @r.get("/projects/{hid}/svg/{kind}/{key}")
    def psvg(hid: str, kind: str, key: str, variant: Optional[str] = None) -> Response:
        return _svg(projects.package(hid, variant), kind, key)

    @r.get("/projects/{hid}/file/{kind}")
    def pfile(hid: str, kind: str, variant: Optional[str] = None) -> Response:
        pkg = projects.package(hid, variant)
        return _files(pkg, kind, pkg["variant"]["sku_code"])

    @r.patch("/projects/{hid}/config")
    def pconfig(hid: str, variant: Optional[str] = Body(None, embed=True), set: dict[str, Any] = Body(default_factory=dict, embed=True),
                unset: list[str] = Body(default_factory=list, embed=True)) -> dict[str, Any]:
        return projects.update_config(hid, variant, set, unset)

    @r.put("/projects/{hid}/identity")
    def pident(hid: str, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
        return projects.set_identity(hid, body)

    @r.post("/projects/{hid}/variants")
    def padd(hid: str, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
        return projects.add_variant(hid, body)

    @r.patch("/projects/{hid}/variants/{vid}")
    def pvar(hid: str, vid: str, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
        return projects.update_variant(hid, vid, body)

    @r.delete("/projects/{hid}/variants/{vid}")
    def pdelvar(hid: str, vid: str) -> dict[str, Any]:
        return projects.delete_variant(hid, vid)

    @r.post("/projects/{hid}/schematic")
    def psch(hid: str, pins: dict[str, str] = Body(default_factory=dict, embed=True),
             designators: dict[str, str] = Body(default_factory=dict, embed=True)) -> dict[str, Any]:
        return projects.schematic_edit(hid, pins, designators)

    @r.post("/projects/{hid}/calc")
    def pcalc(hid: str, worksheet: str = Body(..., embed=True), name: str = Body(..., embed=True),
              value: Optional[float] = Body(None, embed=True)) -> dict[str, Any]:
        return projects.calc_override(hid, worksheet, name, value)

    @r.post("/projects/{hid}/flags/{fid}/resolve")
    def presolve(hid: str, fid: str, note: str = Body("", embed=True)) -> dict[str, Any]:
        return projects.resolve_flag(hid, fid, note)

    @r.post("/projects/{hid}/drawings/regenerate")
    def pregen(hid: str, variant: Optional[str] = Body(None, embed=True)) -> dict[str, Any]:
        return projects.regenerate_drawings(hid, variant)

    @r.get("/projects/{hid}/compare")
    def pcompare(hid: str) -> list[dict[str, Any]]:
        return projects.compare(hid)

    @r.post("/projects/{hid}/workflow")
    def pflow(hid: str, action: str = Body(..., embed=True), by: str = Body("", embed=True), note: str = Body("", embed=True),
              publish: Optional[dict[str, Any]] = Body(None, embed=True)) -> dict[str, Any]:
        return projects.workflow(hid, action, by, note, publish)

    @r.get("/projects/{hid}/export")
    def pexport(hid: str, variant: Optional[str] = None) -> Response:
        data, name = projects.export(hid, variant)
        return Response(data, media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{name}"'})

    @r.get("/projects/{hid}/releases/{n}")
    def prelease(hid: str, n: int) -> Response:
        data, name = projects.release_file(hid, n)
        return Response(data, media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{name}"'})

    app.include_router(r)
