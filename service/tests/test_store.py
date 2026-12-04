import io
import json
import zipfile

import pytest

from workbench.examples import rc_lowpass
from workbench.store import ConflictError, ProjectStore, StoreError, diff_designs


def test_revisions_conflict_and_diff(store):
    p = store.create_project("RC", rc_lowpass())
    d, rev = store.get_design(p["id"])
    assert rev == 1
    next(c for c in d.components if c.ref == "R1").params["resistance"] = "2k"
    store.save_design(p["id"], d, base_revision=1)
    with pytest.raises(ConflictError):
        store.save_design(p["id"], d, base_revision=1)
    # unchanged save does not bump revision
    assert store.save_design(p["id"], d, base_revision=2)["revision"] == 2
    a, _ = store.get_design(p["id"], 1)
    b, _ = store.get_design(p["id"], 2)
    diff = diff_designs(a, b)
    assert diff["components_changed"][0]["changes"][0] == {"field": "params.resistance", "from": "1k", "to": "2k"}
    assert [r["revision"] for r in store.list_revisions(p["id"])] == [1, 2]


def test_no_temp_files_left(store):
    p = store.create_project("RC", rc_lowpass())
    d = store.project_dir(p["id"])
    assert not [x for x in d.rglob(".*.tmp")]


def test_duplicate(store):
    p = store.create_project("RC", rc_lowpass())
    q = store.duplicate_project(p["id"])
    assert q["id"] != p["id"] and q["name"] == "RC (copy)"


def test_archive_roundtrip_and_tamper(store, tmp_path):
    p = store.create_project("RC", rc_lowpass())
    data = store.export_archive(p["id"])
    other = ProjectStore(tmp_path / "other")
    q = other.import_archive(data)
    da, _ = store.get_design(p["id"])
    db, _ = other.get_design(q["id"])
    assert da.components == db.components and da.wires == db.wires
    # tamper: change design.json without updating SHA256SUMS
    src = zipfile.ZipFile(io.BytesIO(data))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for i in src.infolist():
            content = src.read(i)
            if i.filename == "design.json":
                content = content.replace(b'"1k"', b'"9k"')
            z.writestr(i, content)
    with pytest.raises(StoreError, match="Checksum mismatch"):
        other.import_archive(buf.getvalue())


def test_archive_rejects_unsafe_paths(store):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("../evil.txt", "x")
        z.writestr("design.json", json.dumps(rc_lowpass().model_dump()))
        z.writestr("SHA256SUMS", "")
    with pytest.raises(StoreError, match="unsafe"):
        store.import_archive(buf.getvalue())


def test_invalid_ids_rejected(store):
    with pytest.raises(StoreError):
        store.project_dir("../../etc")
