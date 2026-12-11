"""HTTP API (FastAPI). Numerical work runs in solver subprocesses, never in the UI."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Optional

from fastapi import Body, FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ValidationError

from . import __version__
from .adapters.registry import capabilities
from .calculators import compute, list_calculators
from .examples import EXAMPLES
from .hw.routes import register as register_hw
from .library import library_payload
from .measure import decimate_minmax
from .netlist import assign_refs
from .report import render_report
from .runs import RunError, RunManager, compare_runs, load_columns
from .schema import Analysis, Design, design_json_schema, load_design
from .store import ConflictError, ProjectStore, StoreError, diff_designs, read_json


class CreateProject(BaseModel):
    name: str = "Untitled circuit"
    example: Optional[str] = None
    template: Optional[str] = None   # board templates, e.g. "leonardo_module", "leonardo_pcb"
    description: str = ""


class SaveDesign(BaseModel):
    design: dict[str, Any]
    base_revision: Optional[int] = None
    message: str = "Saved"


class StartRun(BaseModel):
    analysis_id: str
    force: bool = False


def create_app(data_dir: Optional[str] = None, static_dir: Optional[str] = None) -> FastAPI:
    store = ProjectStore(data_dir)
    runs = RunManager(store)
    app = FastAPI(title="Microelectronics Workbench", version=__version__)
    app.state.store = store
    app.state.runs = runs

    @app.exception_handler(StoreError)
    async def _store_err(_: Request, e: StoreError) -> JSONResponse:
        code = 409 if isinstance(e, ConflictError) else 404 if "does not exist" in str(e) else 400
        return JSONResponse({"detail": str(e)}, status_code=code)

    @app.exception_handler(RunError)
    async def _run_err(_: Request, e: RunError) -> JSONResponse:
        return JSONResponse({"detail": str(e), "diagnostics": e.diagnostics}, status_code=422)

    @app.exception_handler(ValidationError)
    async def _val_err(_: Request, e: ValidationError) -> JSONResponse:
        return JSONResponse({"detail": "Design does not match the schema.",
                             "diagnostics": [{"severity": "error", "code": "schema",
                                              "message": f"{'.'.join(map(str, x['loc']))}: {x['msg']}", "hint": ""}
                                             for x in e.errors()]}, status_code=422)

    # ---------- meta
    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {"ok": True, "version": __version__, "data_dir": str(store.root)}

    @app.get("/api/capabilities")
    def caps() -> dict[str, Any]:
        return capabilities()

    @app.get("/api/library")
    def library() -> dict[str, Any]:
        return library_payload()

    @app.get("/api/schema")
    def schema() -> dict[str, Any]:
        return design_json_schema()

    @app.get("/api/examples")
    def examples() -> list[dict[str, str]]:
        return [{"id": k, "description": v[0]} for k, v in EXAMPLES.items()]

    # ---------- projects
    @app.get("/api/projects")
    def projects() -> list[dict[str, Any]]:
        return store.list_projects()

    @app.post("/api/projects")
    def create(body: CreateProject) -> dict[str, Any]:
        design = None
        if body.template:
            from .boards.templates import TEMPLATES, make
            if body.template not in TEMPLATES:
                raise HTTPException(404, f"Unknown template {body.template!r}")
            name = body.name if body.name and body.name != "Untitled circuit" else None
            design = make(body.template, name)
            assign_refs(design)
            return store.create_project(design.name, design, body.description or TEMPLATES[body.template],
                                        example=body.template)
        if body.example:
            if body.example not in EXAMPLES:
                raise HTTPException(404, f"Unknown example {body.example!r}")
            design = EXAMPLES[body.example][1]()
            name = body.name if body.name and body.name != "Untitled circuit" else design.name
            return store.create_project(name, design, body.description or design.notes, example=body.example)
        return store.create_project(body.name, None, body.description)

    @app.get("/api/projects/{pid}")
    def get_project(pid: str) -> dict[str, Any]:
        return store.get_project(pid)

    @app.put("/api/projects/{pid}/design")
    def save(pid: str, body: SaveDesign) -> dict[str, Any]:
        design = load_design(body.design)
        assign_refs(design)
        meta = store.save_design(pid, design, body.base_revision, body.message)
        return {"project": meta, "design": design.model_dump()}

    @app.post("/api/projects/{pid}/rename")
    def rename(pid: str, name: str = Body(..., embed=True)) -> dict[str, Any]:
        return store.rename_project(pid, name)

    @app.post("/api/projects/{pid}/duplicate")
    def duplicate(pid: str) -> dict[str, Any]:
        return store.duplicate_project(pid)

    @app.delete("/api/projects/{pid}")
    def delete(pid: str) -> dict[str, bool]:
        store.delete_project(pid)
        return {"ok": True}

    @app.get("/api/projects/{pid}/revisions")
    def revisions(pid: str) -> list[dict[str, Any]]:
        return store.list_revisions(pid)

    @app.get("/api/projects/{pid}/revisions/diff")
    def rev_diff(pid: str, a: int, b: int) -> dict[str, Any]:
        da, _ = store.get_design(pid, a)
        db, _ = store.get_design(pid, b)
        return diff_designs(da, db)

    @app.post("/api/projects/{pid}/restore/{rev}")
    def restore(pid: str, rev: int) -> dict[str, Any]:
        d, _ = store.get_design(pid, rev)
        meta = store.save_design(pid, d, None, f"Restored revision {rev}")
        return {"project": meta, "design": d.model_dump()}

    @app.get("/api/projects/{pid}/export")
    def export(pid: str, include_runs: bool = True) -> Response:
        data = store.export_archive(pid, include_runs)
        name = read_json(store.project_dir(pid) / "project.json")["name"]
        safe = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in name)[:60] or pid
        return Response(data, media_type="application/zip",
                        headers={"Content-Disposition": f'attachment; filename="{safe}.mwb.zip"'})

    @app.post("/api/projects/import")
    async def import_(file: UploadFile = File(...)) -> dict[str, Any]:
        data = await file.read()
        return store.import_archive(data)

    # ---------- validation / netlist
    @app.post("/api/validate")
    def validate(design: dict[str, Any] = Body(..., embed=True), analysis_id: Optional[str] = Body(None, embed=True)) -> dict[str, Any]:
        d = load_design(design)
        assign_refs(d)
        a = next((x for x in d.analyses if x.id == analysis_id), None) if analysis_id else None
        return runs.validate(d, a)

    @app.get("/api/projects/{pid}/netlist", response_class=PlainTextResponse)
    def netlist(pid: str) -> str:
        d, _ = store.get_design(pid)
        assign_refs(d)
        return runs.validate(d)["netlist"]

    # ---------- runs
    @app.get("/api/projects/{pid}/runs")
    def list_runs(pid: str) -> list[dict[str, Any]]:
        return runs.list_runs(pid)

    @app.post("/api/projects/{pid}/runs")
    def start(pid: str, body: StartRun) -> dict[str, Any]:
        return runs.start(pid, body.analysis_id, body.force)

    @app.get("/api/projects/{pid}/runs/{rid}")
    def get_run(pid: str, rid: str) -> dict[str, Any]:
        man = runs.get_run(pid, rid)
        rdir = store.run_dir(pid, rid)
        res = read_json(rdir / "results.json") if (rdir / "results.json").exists() else None
        return {"manifest": man, "results": res}

    @app.post("/api/projects/{pid}/runs/{rid}/cancel")
    def cancel(pid: str, rid: str) -> dict[str, Any]:
        return runs.cancel(pid, rid)

    @app.post("/api/projects/{pid}/runs/{rid}/rerun")
    def rerun(pid: str, rid: str) -> dict[str, Any]:
        return runs.rerun_from_manifest(pid, rid)

    @app.get("/api/projects/{pid}/runs/{rid}/compare/{other}")
    def compare(pid: str, rid: str, other: str) -> dict[str, Any]:
        return compare_runs(runs.get_run(pid, rid), runs.get_run(pid, other))

    @app.get("/api/projects/{pid}/runs/{rid}/log", response_class=PlainTextResponse)
    def log(pid: str, rid: str, offset: int = 0) -> str:
        p = store.run_dir(pid, rid) / "solver.log"
        if not p.exists():
            return ""
        with open(p, encoding="utf-8", errors="replace") as f:
            f.seek(max(0, offset))
            return f.read(1 << 20)

    @app.get("/api/projects/{pid}/runs/{rid}/waveform")
    def waveform(pid: str, rid: str, signals: str = Query(""), max_points: int = 2000) -> dict[str, Any]:
        rdir = store.run_dir(pid, rid)
        res = read_json(rdir / "results.json")
        _, cols = load_columns(rdir)
        xs = cols[res["x_name"]]
        wanted = [s for s in signals.split(",") if s] or res["signals"]
        out = []
        for s in wanted:
            if s not in cols:
                raise HTTPException(404, f"Signal {s!r} not in results")
            dx, dy = decimate_minmax(xs, cols[s], max(4, min(max_points, 20000)))
            out.append({"name": s, "unit": res["units"].get(s, ""), "x": dx, "y": dy, "full_points": len(xs)})
        return {"x_name": res["x_name"], "x_unit": res["x_unit"], "series": out}

    ARTIFACTS = {"csv": ("results.csv", "text/csv"), "manifest": ("manifest.json", "application/json"),
                 "netlist": ("netlist.cir", "text/plain"), "deck": ("input.cir", "text/plain"),
                 "raw": ("results.raw", "text/plain"), "log": ("solver.log", "text/plain"),
                 "design": ("design.json", "application/json")}

    @app.get("/api/projects/{pid}/runs/{rid}/artifact/{name}")
    def artifact(pid: str, rid: str, name: str) -> FileResponse:
        if name not in ARTIFACTS:
            raise HTTPException(404, "Unknown artifact")
        fname, mime = ARTIFACTS[name]
        p = store.run_dir(pid, rid) / fname
        if not p.exists():
            raise HTTPException(404, f"{fname} was not produced by this run")
        return FileResponse(p, media_type=mime, filename=f"{rid}-{fname}")

    @app.get("/api/projects/{pid}/runs/{rid}/report", response_class=HTMLResponse)
    def report(pid: str, rid: str) -> str:
        return render_report(store.run_dir(pid, rid))

    # ---------- calculators
    @app.get("/api/calculators")
    def calcs() -> list[dict[str, Any]]:
        return list_calculators()

    @app.post("/api/calculators/{cid}")
    def calc(cid: str, values: dict[str, str] = Body(default_factory=dict)) -> dict[str, Any]:
        try:
            return compute(cid, values)
        except KeyError:
            raise HTTPException(404, f"Unknown calculator {cid!r}")

    # ---------- board-level design (Arduino Leonardo): boards, checks, PCB, sketch, exports
    from .boards.routes import register as register_boards
    register_boards(app)

    # ---------- engineering Library (flagships and SKUs) and hardware projects
    register_hw(app, store.root)

    # ---------- static UI
    sd = Path(static_dir) if static_dir else Path(__file__).resolve().parents[2] / "ui" / "dist"
    if sd.is_dir():
        app.mount("/", StaticFiles(directory=sd, html=True), name="ui")
    else:
        @app.get("/")
        def no_ui() -> HTMLResponse:
            return HTMLResponse("<p>UI not built. Run <code>npm run build</code> in ui/, or use the Vite dev server.</p>")

    return app


app = create_app(os.environ.get("MWB_DATA"), os.environ.get("MWB_STATIC"))
