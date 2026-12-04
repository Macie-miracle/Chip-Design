"""Solver adapter contract.

Every backend (ngspice now; Xyce, DEVSIM, Verilator ... later) implements this.
The UI enables an action only when an adapter is *available* and advertises the
analysis in `capabilities()`.
"""
from __future__ import annotations

import os
import resource
import signal
import subprocess
import threading
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional


@dataclass
class AdapterInfo:
    id: str
    name: str
    domain: str
    available: bool
    version: str = ""
    path: str = ""
    build: dict[str, str] = field(default_factory=dict)
    reason: str = ""           # why unavailable, actionable
    analyses: list[str] = field(default_factory=list)
    license: str = ""
    homepage: str = ""

    def as_dict(self) -> dict[str, Any]:
        return dict(self.__dict__)


@dataclass
class Limits:
    timeout_s: float = 60.0
    memory_bytes: int = 2 * 1024**3
    file_bytes: int = 512 * 1024**2


@dataclass
class ProcessOutcome:
    exit_code: Optional[int]
    status: str  # "completed" | "cancelled" | "timeout" | "error"
    duration_s: float
    error: str = ""


class SolverAdapter(ABC):
    id: str
    name: str
    domain: str

    @abstractmethod
    def info(self) -> AdapterInfo: ...

    def capabilities(self) -> list[str]:
        return self.info().analyses if self.info().available else []


def _limit_fn(limits: Limits) -> Callable[[], None]:
    def apply() -> None:
        try:
            resource.setrlimit(resource.RLIMIT_AS, (limits.memory_bytes, limits.memory_bytes))
            resource.setrlimit(resource.RLIMIT_FSIZE, (limits.file_bytes, limits.file_bytes))
            cpu = int(limits.timeout_s) + 5
            resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu + 5))
        except (ValueError, OSError):
            pass
    return apply


def run_process(
    argv: list[str],
    cwd: Path,
    log_path: Path,
    limits: Limits,
    cancel: threading.Event,
    on_line: Optional[Callable[[str], None]] = None,
) -> ProcessOutcome:
    """Run a solver in an isolated working directory with bounded resources.

    stdout+stderr are streamed to log_path line by line (so the UI can tail it).
    """
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": str(cwd),
        "LANG": "C",
        "LC_ALL": "C",
        "TMPDIR": str(cwd),
    }
    t0 = time.monotonic()
    try:
        proc = subprocess.Popen(
            argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, start_new_session=True, preexec_fn=_limit_fn(limits),
            text=True, errors="replace",
        )
    except OSError as e:
        return ProcessOutcome(None, "error", 0.0, f"Could not start {argv[0]}: {e}")

    def pump() -> None:
        assert proc.stdout is not None
        with open(log_path, "a", encoding="utf-8") as log:
            for line in proc.stdout:
                log.write(line)
                log.flush()
                if on_line:
                    on_line(line)

    th = threading.Thread(target=pump, daemon=True)
    th.start()
    status = "completed"
    while proc.poll() is None:
        if cancel.is_set():
            status = "cancelled"
            break
        if time.monotonic() - t0 > limits.timeout_s:
            status = "timeout"
            break
        time.sleep(0.02)
    if status != "completed":
        try:
            os.killpg(proc.pid, signal.SIGTERM)
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.wait()
        except ProcessLookupError:
            pass
    th.join(timeout=5)
    return ProcessOutcome(proc.returncode, status, time.monotonic() - t0)
