import pytest
from fastapi.testclient import TestClient

from conftest import needs_ngspice
from workbench.api import create_app


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(str(tmp_path), static_dir=str(tmp_path / "nope")))


def test_capabilities_gate_unavailable_workspaces(client):
    caps = client.get("/api/capabilities").json()
    ws = {w["id"]: w for w in caps["workspaces"]}
    assert not ws["device"]["available"] and "Phase 2" in ws["device"]["reason"]
    xyce = next(a for a in caps["adapters"] if a["id"] == "xyce")
    assert not xyce["available"] and xyce["reason"]


def test_schema_rejects_unsupported_analysis(client):
    p = client.post("/api/projects", json={"example": "rc_lowpass"}).json()
    d = client.get(f"/api/projects/{p['id']}").json()["design"]
    d["analyses"][0]["kind"] = "noise"
    r = client.put(f"/api/projects/{p['id']}/design", json={"design": d, "base_revision": 1})
    assert r.status_code == 422 and r.json()["diagnostics"]


@needs_ngspice
def test_end_to_end_via_http(client):
    p = client.post("/api/projects", json={"example": "rc_lowpass"}).json()
    d = client.get(f"/api/projects/{p['id']}").json()["design"]
    # modify the circuit through the API like the UI does: R1 = 2k -> f_c halves
    next(c for c in d["components"] if c["ref"] == "R1")["params"]["resistance"] = "2k"
    saved = client.put(f"/api/projects/{p['id']}/design", json={"design": d, "base_revision": 1}).json()
    assert saved["project"]["revision"] == 2
    run = client.post(f"/api/projects/{p['id']}/runs", json={"analysis_id": "ana_ac"}).json()
    app = client.app
    man = app.state.runs.wait(p["id"], run["run_id"])
    assert man["status"] == "succeeded" and man["design_revision"] == 2
    fc = man["measurements"][0]["value"]
    assert fc == pytest.approx(795.77, rel=0.02)
    assert man["measurements"][0]["pass"] is False  # expected value is still the 1 kΩ hand estimate
    wf = client.get(f"/api/projects/{p['id']}/runs/{run['run_id']}/waveform", params={"signals": "db(v(out))", "max_points": 100}).json()
    assert len(wf["series"][0]["x"]) <= 100 and wf["series"][0]["full_points"] == 1001
    csv = client.get(f"/api/projects/{p['id']}/runs/{run['run_id']}/artifact/csv")
    assert csv.status_code == 200 and csv.text.startswith("frequency [Hz],")
    rep = client.get(f"/api/projects/{p['id']}/runs/{run['run_id']}/report")
    assert "<svg" in rep.text and "Model provenance" in rep.text
    zipped = client.get(f"/api/projects/{p['id']}/export")
    assert zipped.status_code == 200
    imp = client.post("/api/projects/import", files={"file": ("x.zip", zipped.content, "application/zip")}).json()
    assert client.get(f"/api/projects/{imp['id']}/runs").json()[0]["run_id"] == run["run_id"]


def test_validate_endpoint_reports_diagnostics(client):
    p = client.post("/api/projects", json={"example": "rc_lowpass"}).json()
    d = client.get(f"/api/projects/{p['id']}").json()["design"]
    d["components"] = [c for c in d["components"] if c["kind"] != "GND"]
    v = client.post("/api/validate", json={"design": d}).json()
    assert not v["ok"] and any(x["code"] == "no_ground" for x in v["diagnostics"])
