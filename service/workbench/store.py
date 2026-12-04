"""Local, persistent project store with atomic writes and revisions.

Layout under the data root (default ~/.microelectronics-workbench, or $MWB_DATA):
    projects/<project_id>/project.json      metadata (current revision, timestamps)
    projects/<project_id>/design.json       current design
    projects/<project_id>/revisions/NNNNNN.json  immutable snapshot per saved revision
    projects/<project_id>/runs/<run_id>/    one isolated directory per solver run
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import shutil
import tempfile
import threading
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from .schema import SCHEMA_VERSION, Design, load_design, new_id

ID_RE = re.compile(r"^[a-z]+_[0-9a-f]{10}$")
MAX_ARCHIVE_BYTES = 200 * 1024**2
MAX_ARCHIVE_FILES = 5000


class StoreError(ValueError):
    pass


class ConflictError(StoreError):
    pass


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def canonical_json(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def atomic_write(path: Path, data: bytes | str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data, str):
        data = data.encode()
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass
        raise


def write_json(path: Path, obj: Any) -> None:
    atomic_write(path, json.dumps(obj, indent=2, ensure_ascii=False) + "\n")


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


class ProjectStore:
    def __init__(self, root: Path | str | None = None) -> None:
        root = root or os.environ.get("MWB_DATA") or Path.home() / ".microelectronics-workbench"
        self.root = Path(root).expanduser().resolve()
        self.projects_dir = self.root / "projects"
        self.projects_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()

    # ---------- paths
    def project_dir(self, pid: str) -> Path:
        if not ID_RE.match(pid):
            raise StoreError(f"Invalid project id {pid!r}")
        d = self.projects_dir / pid
        if not d.is_dir():
            raise StoreError(f"Project {pid} does not exist")
        return d

    def run_dir(self, pid: str, rid: str) -> Path:
        if not ID_RE.match(rid):
            raise StoreError(f"Invalid run id {rid!r}")
        d = self.project_dir(pid) / "runs" / rid
        if not d.is_dir():
            raise StoreError(f"Run {rid} does not exist")
        return d

    # ---------- projects
    def list_projects(self) -> list[dict[str, Any]]:
        out = []
        for d in sorted(self.projects_dir.iterdir()):
            meta = d / "project.json"
            if d.is_dir() and meta.exists():
                try:
                    out.append(read_json(meta))
                except (OSError, json.JSONDecodeError):
                    out.append({"id": d.name, "name": d.name, "error": "project.json is unreadable"})
        return sorted(out, key=lambda m: m.get("updated_at", ""), reverse=True)

    def create_project(self, name: str, design: Optional[Design] = None, description: str = "",
                       example: Optional[str] = None) -> dict[str, Any]:
        with self._lock:
            pid = new_id("prj")
            d = self.projects_dir / pid
            (d / "revisions").mkdir(parents=True)
            (d / "runs").mkdir()
            design = design or Design(name=name)
            design.name = name
            meta = {"id": pid, "name": name, "description": description, "workflow": design.workflow,
                    "created_at": now_iso(), "updated_at": now_iso(), "revision": 0,
                    "schema_version": SCHEMA_VERSION, "example": example}
            write_json(d / "project.json", meta)
            self._write_revision(d, meta, design, "Created")
            return read_json(d / "project.json")

    def _write_revision(self, d: Path, meta: dict[str, Any], design: Design, message: str) -> int:
        rev = int(meta.get("revision", 0)) + 1
        data = design.model_dump()
        snap = {"revision": rev, "saved_at": now_iso(), "message": message,
                "design_sha256": sha256_bytes(canonical_json(data)), "design": data}
        write_json(d / "revisions" / f"{rev:06d}.json", snap)
        write_json(d / "design.json", data)
        meta.update(revision=rev, updated_at=now_iso(), name=design.name)
        write_json(d / "project.json", meta)
        return rev

    def get_project(self, pid: str) -> dict[str, Any]:
        d = self.project_dir(pid)
        meta = read_json(d / "project.json")
        design = load_design(read_json(d / "design.json"))
        return {"project": meta, "design": design.model_dump()}

    def get_design(self, pid: str, revision: Optional[int] = None) -> tuple[Design, int]:
        d = self.project_dir(pid)
        if revision is None:
            meta = read_json(d / "project.json")
            return load_design(read_json(d / "design.json")), int(meta["revision"])
        p = d / "revisions" / f"{int(revision):06d}.json"
        if not p.exists():
            raise StoreError(f"Revision {revision} does not exist")
        return load_design(read_json(p)["design"]), int(revision)

    def save_design(self, pid: str, design: Design, base_revision: Optional[int] = None,
                    message: str = "Saved") -> dict[str, Any]:
        with self._lock:
            d = self.project_dir(pid)
            meta = read_json(d / "project.json")
            if base_revision is not None and int(base_revision) != int(meta["revision"]):
                raise ConflictError(
                    f"The project changed since you loaded it (you have revision {base_revision}, "
                    f"the store has {meta['revision']}). Reload to merge."
                )
            current = read_json(d / "design.json")
            if canonical_json(current) == canonical_json(design.model_dump()):
                return meta  # no-op save keeps the revision count meaningful
            self._write_revision(d, meta, design, message)
            return read_json(d / "project.json")

    def rename_project(self, pid: str, name: str) -> dict[str, Any]:
        design, rev = self.get_design(pid)
        design.name = name
        return self.save_design(pid, design, rev, f"Renamed to {name}")

    def list_revisions(self, pid: str) -> list[dict[str, Any]]:
        d = self.project_dir(pid)
        out = []
        for p in sorted((d / "revisions").glob("*.json")):
            snap = read_json(p)
            out.append({k: snap[k] for k in ("revision", "saved_at", "message", "design_sha256")})
        return out

    def duplicate_project(self, pid: str, name: Optional[str] = None) -> dict[str, Any]:
        design, _ = self.get_design(pid)
        meta = read_json(self.project_dir(pid) / "project.json")
        return self.create_project(name or f"{meta['name']} (copy)", design, meta.get("description", ""))

    def delete_project(self, pid: str) -> None:
        d = self.project_dir(pid)
        trash = self.root / "trash"
        trash.mkdir(exist_ok=True)
        shutil.move(str(d), trash / f"{pid}-{datetime.now().strftime('%Y%m%d%H%M%S')}")

    # ---------- archive
    def export_archive(self, pid: str, include_runs: bool = True) -> bytes:
        d = self.project_dir(pid)
        files = [p for p in sorted(d.rglob("*")) if p.is_file() and not p.name.startswith(".")]
        if not include_runs:
            files = [p for p in files if "runs" not in p.relative_to(d).parts]
        buf = io.BytesIO()
        sums = []
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for p in files:
                rel = p.relative_to(d).as_posix()
                z.write(p, rel)
                sums.append(f"{sha256_file(p)}  {rel}")
            z.writestr("SHA256SUMS", "\n".join(sums) + "\n")
            z.writestr("ARCHIVE.json", json.dumps({"format": "mwb-project-archive", "version": 1,
                                                    "project_id": pid, "exported_at": now_iso(),
                                                    "schema_version": SCHEMA_VERSION}, indent=2))
        return buf.getvalue()

    def import_archive(self, data: bytes) -> dict[str, Any]:
        if len(data) > MAX_ARCHIVE_BYTES:
            raise StoreError("Archive is larger than 200 MB.")
        try:
            z = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile as e:
            raise StoreError(f"Not a valid project archive: {e}") from e
        with z:
            infos = z.infolist()
            if len(infos) > MAX_ARCHIVE_FILES:
                raise StoreError("Archive contains too many files.")
            total = sum(i.file_size for i in infos)
            if total > MAX_ARCHIVE_BYTES * 5:
                raise StoreError("Archive expands to more than 1 GB.")
            names = {i.filename for i in infos}
            for n in names:
                pp = Path(n)
                if pp.is_absolute() or ".." in pp.parts or n.startswith(("/", "\\")) or ":" in n:
                    raise StoreError(f"Archive contains an unsafe path: {n!r}")
            if "SHA256SUMS" not in names or "design.json" not in names:
                raise StoreError("Archive is missing SHA256SUMS or design.json.")
            for line in z.read("SHA256SUMS").decode().splitlines():
                if not line.strip():
                    continue
                digest, rel = line.split("  ", 1)
                if rel not in names:
                    raise StoreError(f"Checksummed file {rel} is missing from the archive.")
                if sha256_bytes(z.read(rel)) != digest:
                    raise StoreError(f"Checksum mismatch for {rel}; the archive is corrupt or was modified.")
            design = load_design(json.loads(z.read("design.json")))
            meta_in = json.loads(z.read("project.json")) if "project.json" in names else {}
            proj = self.create_project(meta_in.get("name", design.name) + " (imported)", design,
                                       meta_in.get("description", ""))
            d = self.project_dir(proj["id"])
            for i in infos:
                parts = Path(i.filename).parts
                if parts and parts[0] in ("runs",) and not i.is_dir():
                    target = (d / i.filename).resolve()
                    if d.resolve() not in target.parents:
                        raise StoreError(f"Unsafe path {i.filename!r}")
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(z.read(i))
            # imported runs keep their manifests but now belong to the new project id
            for man in (d / "runs").glob("*/manifest.json"):
                m = read_json(man)
                m["imported_from_project"] = m.get("project_id")
                m["project_id"] = proj["id"]
                write_json(man, m)
            return proj


def diff_designs(a: Design, b: Design) -> dict[str, Any]:
    """Structural diff between two design revisions (by stable ids)."""
    ca = {c.id: c for c in a.components}
    cb = {c.id: c for c in b.components}
    added = [cb[i].ref or cb[i].kind for i in cb.keys() - ca.keys()]
    removed = [ca[i].ref or ca[i].kind for i in ca.keys() - cb.keys()]
    changed = []
    for i in ca.keys() & cb.keys():
        x, y = ca[i], cb[i]
        fields = []
        for f in ("ref", "x", "y", "rotation", "model"):
            if getattr(x, f) != getattr(y, f):
                fields.append({"field": f, "from": getattr(x, f), "to": getattr(y, f)})
        for k in sorted(set(x.params) | set(y.params)):
            if x.params.get(k) != y.params.get(k):
                fields.append({"field": f"params.{k}", "from": x.params.get(k), "to": y.params.get(k)})
        if fields:
            changed.append({"component": y.ref or y.kind, "id": i, "changes": fields})
    wa, wb = {w.id for w in a.wires}, {w.id for w in b.wires}
    aa = {x.id: x.model_dump() for x in a.analyses}
    ab = {x.id: x.model_dump() for x in b.analyses}
    return {
        "components_added": sorted(added), "components_removed": sorted(removed), "components_changed": changed,
        "wires_added": len(wb - wa), "wires_removed": len(wa - wb),
        "analyses_changed": sorted(ab[i].get("name") or i for i in ab if aa.get(i) != ab[i]),
        "models_changed": [m.name for m in b.models if m.model_dump() not in [x.model_dump() for x in a.models]],
    }
