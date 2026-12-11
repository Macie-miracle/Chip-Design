"""HTTP routes for board-level design: boards, live checks, PCB, sketch and exports."""
from __future__ import annotations

import io
import re
import zipfile
from typing import Any, Optional

from fastapi import Body, FastAPI, HTTPException
from fastapi.responses import PlainTextResponse, Response

from ..netlist import assign_refs, build_netlist
from ..schema import Design, load_design
from . import exports, leonardo, pcb, sketch, templates
from .checks import analyze
from .footprints import all_footprints


def _safe(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]+", "_", name).strip("_")[:60] or "project"


def board_bundle(d: Design, revision: Optional[int] = None) -> dict[str, Any]:
    """Everything the board view, PCB view and firmware tab need, from one connectivity pass."""
    assign_refs(d)
    nl = build_netlist(d)
    rep = analyze(d, nl)
    out: dict[str, Any] = {"report": rep.as_dict(), "port_net": nl.port_net}
    if d.pcb is not None:
        out["pcb"] = pcb.drc(d, nl)
    if d.board is not None:
        out["sketch"] = sketch.sketch_payload(d, revision)
    return out


def register(app: FastAPI) -> None:
    store = app.state.store

    @app.get("/api/boards")
    def boards() -> list[dict[str, Any]]:
        return [{"id": leonardo.BOARD_ID, "name": "Arduino Leonardo", "sku": "A000057",
                 "templates": templates.list_templates()}]

    @app.get("/api/boards/leonardo")
    def board() -> dict[str, Any]:
        return leonardo.payload()

    @app.get("/api/footprints")
    def fps() -> dict[str, Any]:
        return all_footprints()

    @app.post("/api/board/analyze")
    def analyze_(design: dict[str, Any] = Body(..., embed=True)) -> dict[str, Any]:
        return board_bundle(load_design(design))

    @app.post("/api/board/place-unplaced")
    def place(design: dict[str, Any] = Body(..., embed=True)) -> dict[str, Any]:
        d = load_design(design)
        assign_refs(d)
        n = templates.place_unplaced(d)
        return {"placed": n, "design": d.model_dump()}

    def _get(pid: str) -> tuple[Design, int]:
        d, meta = store.get_design(pid)
        assign_refs(d)
        return d, meta

    @app.get("/api/projects/{pid}/board")
    def proj_board(pid: str) -> dict[str, Any]:
        d, meta = _get(pid)
        return board_bundle(d, meta)

    @app.get("/api/projects/{pid}/sketch.ino", response_class=PlainTextResponse)
    def ino(pid: str) -> Response:
        d, meta = _get(pid)
        if d.board is None:
            raise HTTPException(400, "This project has no Arduino board.")
        sp = sketch.sketch_payload(d, meta)
        return Response(sp["text"], media_type="text/plain; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{sp["filename"]}"'})

    @app.get("/api/projects/{pid}/schematic.pdf")
    def pdf(pid: str) -> Response:
        d, meta = _get(pid)
        return Response(exports.schematic_pdf(d, meta), media_type="application/pdf",
                        headers={"Content-Disposition": f'attachment; filename="{_safe(d.name)}-schematic.pdf"'})

    @app.get("/api/projects/{pid}/bom.csv")
    def bom(pid: str) -> Response:
        d, _ = _get(pid)
        return Response(exports.bom_csv(d), media_type="text/csv",
                        headers={"Content-Disposition": f'attachment; filename="{_safe(d.name)}-bom.csv"'})

    @app.get("/api/projects/{pid}/pcb/manufacturing.zip")
    def gerbers(pid: str) -> Response:
        d, _ = _get(pid)
        if d.pcb is None:
            raise HTTPException(400, "This project has no PCB layout.")
        res = pcb.drc(d)
        errors = [x for x in res["diagnostics"] if x["severity"] == "error"]
        if errors:
            raise HTTPException(422, f"Fix {len(errors)} DRC error(s) before exporting manufacturing files: {errors[0]['message']}")
        return Response(pcb.manufacturing_zip(d, _safe(d.name)), media_type="application/zip",
                        headers={"Content-Disposition": f'attachment; filename="{_safe(d.name)}-gerbers.zip"'})

    @app.get("/api/projects/{pid}/pcb/verify")
    def verify(pid: str) -> dict[str, Any]:
        d, _ = _get(pid)
        if d.pcb is None:
            raise HTTPException(400, "This project has no PCB layout.")
        data = pcb.manufacturing_zip(d, _safe(d.name))
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            files = {n: z.read(n).decode() for n in z.namelist() if not n.endswith(".txt")}
        rep = pcb.verify_files(d, files)
        rep["files"] = sorted(files)
        return rep
