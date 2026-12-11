"""Run orchestration: validation -> isolated workspace -> solver -> results -> manifest."""
from __future__ import annotations

import csv
import io
import json
import platform
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Optional

from . import __version__
from .adapters.base import Limits, run_process
from .adapters.registry import NGSPICE
from .measure import evaluate
from .netlist import analysis_command, assign_refs, build_netlist, run_deck
from .rawfile import RawFileError
from .schema import Analysis, Design, new_id
from .store import (ProjectStore, StoreError, atomic_write, canonical_json, now_iso, read_json,
                    sha256_bytes, sha256_file, write_json)

MANIFEST_VERSION = "1.0"
TERMINAL = {"succeeded", "failed", "cancelled", "partial", "timeout"}


class RunError(ValueError):
    def __init__(self, message: str, diagnostics: Optional[list[dict[str, Any]]] = None) -> None:
        super().__init__(message)
        self.diagnostics = diagnostics or []


class RunManager:
    def __init__(self, store: ProjectStore, max_workers: int = 2, limits: Optional[Limits] = None) -> None:
        self.store = store
        self.pool = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="solver")
        self.cancels: dict[str, threading.Event] = {}
        self.limits = limits or Limits()
        self._lock = threading.Lock()

    # ---------- validation (also used by the UI for live diagnostics)
    def validate(self, design: Design, analysis: Optional[Analysis] = None) -> dict[str, Any]:
        nl = build_netlist(design)
        diags = [d.as_dict() for d in nl.diagnostics]
        if design.workflow != "circuit":
            from .boards.checks import analyze
            diags += [d.as_dict() for d in analyze(design, nl).diagnostics]
        cmd = None
        if analysis is not None and nl.ok:
            cmd, ad = analysis_command(design, nl, analysis)
            diags += [d.as_dict() for d in ad]
        return {"ok": not any(d["severity"] == "error" for d in diags), "diagnostics": diags,
                "netlist": nl.text, "nodes": nl.nodes, "branches": nl.branches, "command": cmd,
                "port_net": nl.port_net, "vectors": nl.vectors()}

    # ---------- start
    def start(self, pid: str, analysis_id: str, force: bool = False, revision: Optional[int] = None) -> dict[str, Any]:
        info = NGSPICE.info()
        if not info.available:
            raise RunError(info.reason)
        design, rev = self.store.get_design(pid, revision)
        assign_refs(design)
        analysis = next((a for a in design.analyses if a.id == analysis_id), None)
        if analysis is None:
            raise RunError(f"Analysis {analysis_id!r} does not exist in revision {rev}.")
        nl = build_netlist(design)
        diags = [d.as_dict() for d in nl.diagnostics]
        if not nl.ok:
            raise RunError("The schematic has errors; fix them before simulating.", diags)
        cmd, ad = analysis_command(design, nl, analysis)
        diags += [d.as_dict() for d in ad]
        if cmd is None:
            raise RunError("The analysis settings are invalid.", diags)
        deck = run_deck(design, nl, analysis, cmd)
        cache_key = sha256_bytes((deck + "\n" + info.version + json.dumps(info.build, sort_keys=True) +
                                  canonical_json([m.model_dump() for m in analysis.measurements]).decode()).encode())
        if not force:
            for r in self.list_runs(pid):
                if r.get("cache_key") == cache_key and r.get("status") == "succeeded":
                    return {**r, "cached": True}
        return self._launch(pid, rev, design, analysis, nl, cmd, deck, cache_key, diags, info)

    def _launch(self, pid: str, rev: int, design: Design, analysis: Analysis, nl: Any, cmd: str, deck: str,
                cache_key: str, diags: list[dict[str, Any]], info: Any, rerun_of: Optional[str] = None) -> dict[str, Any]:
        rid = new_id("run")
        rdir = self.store.project_dir(pid) / "runs" / rid
        rdir.mkdir(parents=True)
        design_data = design.model_dump()
        write_json(rdir / "design.json", design_data)
        atomic_write(rdir / "netlist.cir", nl.text)
        atomic_write(rdir / "input.cir", deck)
        meta = read_json(self.store.project_dir(pid) / "project.json")
        limits = Limits(timeout_s=min(analysis.timeout_s, 3600), memory_bytes=self.limits.memory_bytes,
                        file_bytes=self.limits.file_bytes)
        manifest: dict[str, Any] = {
            "manifest_version": MANIFEST_VERSION,
            "run_id": rid, "project_id": pid, "project_name": meta.get("name"),
            "design_revision": rev, "status": "queued", "rerun_of": rerun_of,
            "created_at": now_iso(), "started_at": None, "finished_at": None, "duration_s": None,
            "analysis": analysis.model_dump(), "analysis_kind": analysis.kind,
            "solver": {"adapter": "ngspice", "version": info.version, "path": info.path, "build": info.build,
                       "argv": ["ngspice", "-b", "input.cir"]},
            "inputs": {"design_sha256": sha256_bytes(canonical_json(design_data)),
                       "netlist_sha256": sha256_bytes(nl.text.encode()),
                       "deck_sha256": sha256_bytes(deck.encode())},
            "models": [{**m, "card_sha256": sha256_bytes(json.dumps(m, sort_keys=True).encode())} for m in nl.models_used],
            "settings": {"command": cmd, "temperature_c": analysis.temperature, "reltol": analysis.reltol,
                         "tolerances": "ngspice defaults unless reltol is set (RELTOL=1e-3, ABSTOL=1e-12, VNTOL=1e-6)",
                         "limits": {"timeout_s": limits.timeout_s, "memory_bytes": limits.memory_bytes,
                                    "file_bytes": limits.file_bytes},
                         "vectors": nl.vectors()},
            "boundaries": "Lumped-element circuit; node 0 is the reference. No parasitics unless drawn.",
            "random_seed": None,
            "environment": {"os": platform.system(), "os_release": platform.release(), "machine": platform.machine(),
                            "python": sys.version.split()[0], "workbench_version": __version__},
            "cache_key": cache_key, "exit_code": None, "diagnostics": diags, "artifacts": [],
            "measurements": [], "display": "Circuit simulation output (ngspice)",
        }
        write_json(rdir / "manifest.json", manifest)
        cancel = threading.Event()
        with self._lock:
            self.cancels[rid] = cancel
        self.pool.submit(self._execute, rdir, manifest, analysis, cancel, limits)
        return manifest

    # ---------- execute
    def _execute(self, rdir: Path, manifest: dict[str, Any], analysis: Analysis, cancel: threading.Event,
                 limits: Limits) -> None:
        try:
            if cancel.is_set():
                manifest.update(status="cancelled", finished_at=now_iso())
                return
            manifest.update(status="running", started_at=now_iso())
            write_json(rdir / "manifest.json", manifest)
            log = rdir / "solver.log"
            log.write_text("")
            outcome = run_process(NGSPICE.argv(rdir / "input.cir"), rdir, log, limits, cancel)
            manifest["exit_code"] = outcome.exit_code
            manifest["duration_s"] = round(outcome.duration_s, 4)
            log_text = log.read_text(errors="replace")
            manifest["diagnostics"] = manifest["diagnostics"] + NGSPICE.interpret_log(log_text)
            if outcome.status == "error":
                manifest["status"] = "failed"
                manifest["diagnostics"].append({"severity": "error", "code": "launch_failed", "message": outcome.error, "hint": ""})
            elif outcome.status in ("cancelled", "timeout"):
                manifest["status"] = outcome.status
                if outcome.status == "timeout":
                    manifest["diagnostics"].append({"severity": "error", "code": "timeout",
                                                    "message": f"Run exceeded its {limits.timeout_s:g} s limit and was stopped.",
                                                    "hint": "Increase the timeout in the analysis or reduce the number of points."})
            raw = rdir / "results.raw"
            parsed = None
            if raw.exists() and raw.stat().st_size > 0:
                try:
                    parsed = NGSPICE.parse_results(raw, analysis.kind)
                except (RawFileError, KeyError, ValueError, IndexError) as e:
                    manifest["diagnostics"].append({"severity": "error", "code": "parse_failed",
                                                    "message": f"Could not read solver output: {e}", "hint": ""})
            if parsed:
                self._write_results(rdir, manifest, analysis, parsed)
            if manifest["status"] == "running":
                if parsed and outcome.exit_code == 0:
                    manifest["status"] = "succeeded"
                    # ngspice recovered (e.g. gmin/source stepping or transient-OP fallback):
                    # its intermediate errors become warnings, with an explicit note.
                    for dg in manifest["diagnostics"]:
                        if dg.get("source") == "solver_log" and dg["severity"] == "error":
                            dg["severity"] = "warning"
                    if "transient op finished successfully" in log_text.lower():
                        manifest["diagnostics"].append({"severity": "warning", "code": "op_fallback",
                            "message": "The DC operating point only converged through ngspice's transient-OP fallback.",
                            "hint": "Treat DC values on nodes without a DC path to ground as unreliable.", "source": "workbench"})
                elif parsed:
                    manifest["status"] = "partial"
                else:
                    manifest["status"] = "failed"
                    if not any(d["severity"] == "error" for d in manifest["diagnostics"]):
                        manifest["diagnostics"].append({"severity": "error", "code": "no_output",
                                                        "message": "ngspice finished without producing results.",
                                                        "hint": "Open the solver log for details."})
            elif manifest["status"] in ("cancelled", "timeout") and parsed:
                manifest["partial_output"] = True
        except Exception as e:  # keep the manifest truthful even on bugs
            manifest["status"] = "failed"
            manifest["diagnostics"].append({"severity": "error", "code": "internal_error", "message": repr(e), "hint": ""})
        finally:
            manifest["finished_at"] = now_iso()
            manifest["artifacts"] = [
                {"name": p.name, "bytes": p.stat().st_size, "sha256": sha256_file(p)}
                for p in sorted(rdir.iterdir()) if p.is_file() and p.name != "manifest.json" and not p.name.startswith(".")
            ]
            write_json(rdir / "manifest.json", manifest)
            with self._lock:
                self.cancels.pop(manifest["run_id"], None)

    def _write_results(self, rdir: Path, manifest: dict[str, Any], analysis: Analysis, parsed: dict[str, Any]) -> None:
        cols = parsed["columns"]
        names = list(cols.keys())
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\n")
        w.writerow([f"{n} [{parsed['units'].get(n, '')}]" if parsed["units"].get(n) else n for n in names])
        for row in zip(*(cols[n] for n in names)):
            w.writerow([repr(float(v)) for v in row])
        atomic_write(rdir / "results.csv", buf.getvalue())
        meas = [evaluate(m, analysis.kind, cols, parsed["x_name"], parsed["units"]) for m in analysis.measurements]
        summary = {"plotname": parsed["plotname"], "x_name": parsed["x_name"], "x_unit": parsed["x_unit"],
                   "points": parsed["points"], "signals": [n for n in names if n != parsed["x_name"]],
                   "units": parsed["units"], "measurements": meas,
                   "op_values": {n: cols[n][0] for n in names if n != "point"} if analysis.kind == "op" else None}
        write_json(rdir / "results.json", summary)
        manifest["measurements"] = meas
        manifest["points"] = parsed["points"]

    # ---------- queries
    def list_runs(self, pid: str) -> list[dict[str, Any]]:
        d = self.store.project_dir(pid) / "runs"
        out = []
        for m in d.glob("*/manifest.json"):
            try:
                out.append(read_json(m))
            except (OSError, json.JSONDecodeError):
                continue
        return sorted(out, key=lambda r: r.get("created_at", ""), reverse=True)

    def get_run(self, pid: str, rid: str) -> dict[str, Any]:
        return read_json(self.store.run_dir(pid, rid) / "manifest.json")

    def wait(self, pid: str, rid: str, timeout: float = 120) -> dict[str, Any]:
        t0 = time.monotonic()
        while time.monotonic() - t0 < timeout:
            m = self.get_run(pid, rid)
            if m["status"] in TERMINAL and rid not in self.cancels:
                return m
            time.sleep(0.05)
        raise TimeoutError(f"Run {rid} did not finish in {timeout}s")

    def cancel(self, pid: str, rid: str) -> dict[str, Any]:
        self.store.run_dir(pid, rid)
        with self._lock:
            ev = self.cancels.get(rid)
        if ev is None:
            m = self.get_run(pid, rid)
            if m["status"] in TERMINAL:
                return m
            raise RunError("This run is not active in this service process (it may predate a restart).")
        ev.set()
        return self.get_run(pid, rid)

    def rerun_from_manifest(self, pid: str, rid: str) -> dict[str, Any]:
        """Re-execute the exact stored input deck and record whether results reproduce."""
        rdir = self.store.run_dir(pid, rid)
        man = read_json(rdir / "manifest.json")
        deck = (rdir / "input.cir").read_text()
        if sha256_bytes(deck.encode()) != man["inputs"]["deck_sha256"]:
            raise RunError("The stored input deck does not match the manifest hash; it was modified.")
        design_data = read_json(rdir / "design.json")
        if sha256_bytes(canonical_json(design_data)) != man["inputs"]["design_sha256"]:
            raise RunError("The stored design snapshot does not match the manifest hash.")
        design = Design.model_validate(design_data)
        analysis = Analysis.model_validate(man["analysis"])
        nl = build_netlist(design)
        info = NGSPICE.info()
        if not info.available:
            raise RunError(info.reason)
        warn = []
        if info.version != man["solver"]["version"]:
            warn.append({"severity": "warning", "code": "solver_version_changed",
                         "message": f"Solver changed from {man['solver']['version']} to {info.version}.", "hint": ""})
        return self._launch(pid, man["design_revision"], design, analysis, nl, man["settings"]["command"], deck,
                            man["cache_key"], warn, info, rerun_of=rid)


def compare_runs(a: dict[str, Any], b: dict[str, Any]) -> dict[str, Any]:
    ma = {m["id"]: m for m in a.get("measurements", [])}
    rows = []
    worst = 0.0
    for m in b.get("measurements", []):
        o = ma.get(m["id"])
        if o and o.get("value") is not None and m.get("value") is not None and o["value"] != 0:
            rel = abs(m["value"] - o["value"]) / abs(o["value"])
            worst = max(worst, rel)
            rows.append({"id": m["id"], "label": m["label"], "a": o["value"], "b": m["value"], "rel_diff": rel})
    return {"rows": rows, "max_rel_diff": worst, "reproduced": bool(rows) and worst <= 1e-9,
            "same_inputs": a["inputs"] == b["inputs"]}


def load_columns(rdir: Path) -> tuple[list[str], dict[str, list[float]]]:
    p = rdir / "results.csv"
    if not p.exists():
        raise StoreError("This run has no results.")
    with open(p, newline="") as f:
        r = csv.reader(f)
        header = next(r)
        names = [h.rsplit(" [", 1)[0] for h in header]
        cols: dict[str, list[float]] = {n: [] for n in names}
        for row in r:
            for n, v in zip(names, row):
                cols[n].append(float(v))
    return names, cols
