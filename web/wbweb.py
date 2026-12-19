"""Run the workbench service inside the browser (Pyodide).

The FastAPI app is called directly through ASGI, with no server and no threads.
ngspice runs as WebAssembly in a separate worker: RunManager queues each run here,
the page runs the deck and hands back the raw output, and the normal run code
(_execute) then writes the results, measurements and manifest exactly as on a server.
"""
from __future__ import annotations

import asyncio
import json
import os
import time
from typing import Any

# ---- no threads in the browser: run "threadpool" work inline
import sys
import types

import anyio.to_thread

# `resource` (rlimits for solver subprocesses) does not exist in the browser; nothing uses it here.
sys.modules.setdefault("resource", types.ModuleType("resource"))


async def _run_sync_inline(func, *args, **_kw):  # noqa: ANN001
    return func(*args)

anyio.to_thread.run_sync = _run_sync_inline

from workbench.adapters import base as _base  # noqa: E402
from workbench.adapters import ngspice as _ng  # noqa: E402

ENGINE: dict[str, Any] = {"version": "ngspice (WebAssembly)", "build": {}}


def set_engine(version: str, build_json: str) -> None:
    ENGINE["version"] = version
    ENGINE["build"] = json.loads(build_json)
    _ng._detect.cache_clear() if hasattr(_ng._detect, "cache_clear") else None


def _detect(binary: str) -> _base.AdapterInfo:
    return _base.AdapterInfo(
        id="ngspice", name="ngspice", domain="circuit", available=True, path="(in browser, WebAssembly)",
        version=ENGINE["version"], build=ENGINE["build"], analyses=_ng.ANALYSES,
        license="BSD-3-Clause (ngspice core) — see ngspice COPYING; WebAssembly build: eecircuit-engine (MIT)",
        homepage="https://ngspice.sourceforge.io/")

_ng._detect = _detect

# planned adapters probe PATH with shutil.which; there is no PATH in the browser
import shutil  # noqa: E402
shutil.which = lambda *_a, **_k: None  # type: ignore[assignment]

from workbench import runs as _runs  # noqa: E402

_CURRENT: dict[str, Any] = {}


def _run_process(argv, cwd, log_path, limits, cancel, on_line=None):  # noqa: ANN001
    """Stand-in for the subprocess launcher: the page already ran ngspice."""
    r = _CURRENT
    log_path.write_text(r.get("log", ""))
    if r.get("raw"):
        (cwd / "results.raw").write_text(r["raw"])
    if cancel.is_set():
        return _base.ProcessOutcome(None, "cancelled", r.get("duration", 0.0))
    if r.get("error"):
        return _base.ProcessOutcome(None, "error", r.get("duration", 0.0), r["error"])
    return _base.ProcessOutcome(r.get("exit_code", 0), "completed", r.get("duration", 0.0))

_runs.run_process = _run_process


class _DeferredPool:
    def __init__(self) -> None:
        self.jobs: list[tuple[Any, tuple[Any, ...]]] = []

    def submit(self, fn, *args):  # noqa: ANN001
        self.jobs.append((fn, args))


from workbench.api import create_app  # noqa: E402

DATA = os.environ.get("MWB_DATA", "/data")
app = create_app(DATA)
_pool = _DeferredPool()
app.state.runs.pool = _pool
_jobs: dict[str, tuple[Any, tuple[Any, ...]]] = {}


def take_jobs() -> str:
    """Runs waiting for the solver: [{id, deck}]."""
    out = []
    while _pool.jobs:
        fn, args = _pool.jobs.pop(0)
        rdir, manifest = args[0], args[1]
        jid = manifest["run_id"]
        _jobs[jid] = (fn, args)
        out.append({"id": jid, "deck": (rdir / "input.cir").read_text()})
    return json.dumps(out)


def finish_job(jid: str, result_json: str) -> None:
    fn, args = _jobs.pop(jid)
    _CURRENT.clear()
    _CURRENT.update(json.loads(result_json))
    try:
        fn(*args)
    finally:
        _CURRENT.clear()
        with app.state.runs._lock:
            app.state.runs.cancels.pop(jid, None)


async def handle(method: str, url: str, headers_json: str, body: Any) -> dict[str, Any]:
    path, _, query = url.partition("?")
    body_bytes = bytes(body.to_py()) if hasattr(body, "to_py") else (body or b"")
    headers = [(k.lower().encode("latin-1"), v.encode("latin-1")) for k, v in json.loads(headers_json)]
    if body_bytes and not any(k == b"content-length" for k, _ in headers):
        headers.append((b"content-length", str(len(body_bytes)).encode()))
    scope = {
        "type": "http", "asgi": {"version": "3.0", "spec_version": "2.3"}, "http_version": "1.1",
        "method": method.upper(), "scheme": "http", "path": path, "raw_path": path.encode(),
        "query_string": query.encode(), "root_path": "", "headers": headers,
        "client": ("127.0.0.1", 0), "server": ("127.0.0.1", 8765), "state": {},
    }
    done = False

    async def receive() -> dict[str, Any]:
        nonlocal done
        if not done:
            done = True
            return {"type": "http.request", "body": body_bytes, "more_body": False}
        await asyncio.sleep(3600)
        return {"type": "http.disconnect"}

    status = 500
    out_headers: list[list[str]] = []
    chunks: list[bytes] = []

    async def send(msg: dict[str, Any]) -> None:
        nonlocal status, out_headers
        if msg["type"] == "http.response.start":
            status = msg["status"]
            out_headers = [[k.decode("latin-1"), v.decode("latin-1")] for k, v in msg.get("headers", [])]
        elif msg["type"] == "http.response.body":
            chunks.append(bytes(msg.get("body", b"")))

    t0 = time.monotonic()
    await app(scope, receive, send)
    return {"status": status, "headers": out_headers, "body": b"".join(chunks),
            "ms": round((time.monotonic() - t0) * 1000, 1)}
