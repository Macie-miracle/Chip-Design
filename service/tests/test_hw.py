"""Engineering Library acceptance tests (catalog, Copy to Project, impact flags, variants, release)."""
import io
import json
import zipfile

import pytest
from fastapi.testclient import TestClient

from workbench.api import create_app
from workbench.hw.assembly import envelope_violations, interference
from workbench.hw.store import Catalog

LEGION = "lenovo-legion-9i-gen10"


@pytest.fixture
def c(tmp_path):
    return TestClient(create_app(str(tmp_path), static_dir=str(tmp_path / "nope")))


def ok(r):
    assert r.status_code == 200, r.text
    return r.json()


def new_project(c, **kw):
    body = {"product_id": LEGION, "sku_id": "l9i-us-5090", "scope": "full", "name": "Aurora 18"} | kw
    return ok(c.post("/api/hw/projects", json=body))


def open_flags(c, hid):
    return [f for f in ok(c.get(f"/api/hw/projects/{hid}"))["flags"] if not f["resolved"]]


def test_catalog_has_required_brands_statuses_and_multiple_skus(c):
    cat = ok(c.get("/api/hw/catalog"))
    brands = {p["brand"] for p in cat["products"]}
    for b in ["Lenovo", "HP", "Dell", "Apple", "ASUS", "Acer", "MSI", "Microsoft", "Samsung", "Razer", "NVIDIA", "AMD"]:
        assert b in brands, b
    assert set(cat["statuses"]) == {"Released", "Announced", "Roadmap", "Discontinued", "Internal Concept"}
    assert {"Manufacturer-verified", "Measured", "Estimated", "Concept"} <= set(cat["evidence"])
    legion = next(p for p in cat["products"] if p["id"] == LEGION)
    assert legion["sku_count"] >= 3 and legion["flagship"]
    prod = ok(c.get(f"/api/hw/catalog/{LEGION}"))["product"]
    assert len({s["id"] for s in prod["skus"]}) == len(prod["skus"])
    # Distinct packages per SKU: the 5080 SKU really carries the 5080.
    p80 = ok(c.get(f"/api/hw/catalog/{LEGION}/package?sku=l9i-us-5080"))
    assert any(ln["part"] == "nv-rtx5080-laptop" for ln in p80["bom"]["lines"])


def test_every_seed_sku_builds_without_clashes(tmp_path):
    cat = Catalog(tmp_path)
    for p in cat.products():
        if not p.get("template"):
            continue
        for s in p["skus"]:
            pkg = cat.package(p["id"], s["id"])
            nodes = pkg["assembly"]["nodes"]
            assert not interference(nodes), (p["id"], s["id"])
            assert not envelope_violations(nodes, pkg["assembly"]["envelope"]), (p["id"], s["id"])
            assert pkg["validation"] in ("Pass", "Pass with warnings"), (p["id"], s["id"], pkg["issues"])


def test_bom_line_links_to_schematic_and_geometry(c):
    pkg = ok(c.get(f"/api/hw/catalog/{LEGION}/package"))
    gpu = next(ln for ln in pkg["bom"]["lines"] if ln["part"] == "nv-rtx5090-laptop")
    assert gpu["designators"] and gpu["node_ids"]
    node = gpu["node_ids"][0]
    assert any(n["id"] == node for n in pkg["assembly"]["nodes"])
    sheets = pkg["schematics"]["sheets"]
    sheet = next(sh for sh in sheets if any(sym.get("node") == node for sym in sh["symbols"]))
    svg = c.get(f"/api/hw/catalog/{LEGION}/svg/schematic/{sheet['id']}").text
    assert f'data-node="{node}"' in svg
    top = c.get(f"/api/hw/catalog/{LEGION}/svg/drawing/top").text
    assert f'data-node="{node}"' in top


def test_copy_assembly_reports_dependencies_and_missing_references(c):
    pv = ok(c.post("/api/hw/copy/preview", json={"product_id": LEGION, "sku_id": "l9i-us-5090", "scope": "assembly",
                                                 "items": ["cooling"]}))
    deps = {d["id"] for d in pv["dependencies"]}
    assert {"subsystem:compute", "subsystem:pcb", "subsystem:chassis"} <= deps
    assert pv["missing"] and pv["can_create"]
    # A catalog-only product has nothing to copy beyond its record.
    pv2 = c.post("/api/hw/copy/preview", json={"product_id": "nvidia-h100-sxm5", "scope": "assets", "items": ["bom"]})
    assert pv2.status_code == 400 and "no engineering assets" in pv2.text


def test_editing_project_leaves_source_intact_and_records_revision(c):
    before = ok(c.get(f"/api/hw/catalog/{LEGION}/package?sku=l9i-us-5090"))["hashes"]["package"]
    p = new_project(c)
    assert p["source"]["product_id"] == LEGION and p["source"]["sku_id"] == "l9i-us-5090"
    assert p["source"]["sku_revision"] and p["source"]["package_hash"] == before[:len(p["source"]["package_hash"])]
    ok(c.patch(f"/api/hw/projects/{p['id']}/config", json={"set": {"gpu": "nv-rtx4070-laptop"}}))
    after = ok(c.get(f"/api/hw/catalog/{LEGION}/package?sku=l9i-us-5090"))
    assert after["hashes"]["package"] == before
    assert any(ln["part"] == "nv-rtx5090-laptop" for ln in after["bom"]["lines"])


def test_major_component_change_refreshes_calcs_and_flags_assets(c):
    hid = new_project(c)["id"]
    old = ok(c.get(f"/api/hw/projects/{hid}/package"))["summary"]
    r = ok(c.patch(f"/api/hw/projects/{hid}/config", json={"set": {"gpu": "nv-rtx4070-laptop"}}))
    assets = {f["asset"] for f in r["new_flags"]}
    assert "bom" in assets and "drawings" in assets
    assert any(a.startswith("calc:") for a in assets) and any(a.startswith("schematic:") for a in assets)
    new = ok(c.get(f"/api/hw/projects/{hid}/package"))["summary"]
    assert new["sustained_power_w"] < old["sustained_power_w"]


def test_moving_a_mount_point_updates_geometry_and_flags_drawings(c):
    hid = new_project(c)["id"]
    pkg = ok(c.get(f"/api/hw/projects/{hid}/package"))
    mh = next(m for m in pkg["assembly"]["mounts"] if m["id"] == "MH5")
    r = ok(c.patch(f"/api/hw/projects/{hid}/config", json={"set": {"mounts": {"MH5": [mh["x"] + 4, mh["y"]]}}}))
    assert "drawings" in {f["asset"] for f in r["new_flags"]}
    pkg2 = ok(c.get(f"/api/hw/projects/{hid}/package"))
    assert next(m for m in pkg2["assembly"]["mounts"] if m["id"] == "MH5")["x"] == pytest.approx(mh["x"] + 4)
    assert pkg2["drawing_status"]["needs_regeneration"]
    ok(c.post(f"/api/hw/projects/{hid}/drawings/regenerate", json={}))
    assert not ok(c.get(f"/api/hw/projects/{hid}/package"))["drawing_status"]["needs_regeneration"]


def test_sku_codes_must_be_unique(c):
    hid = new_project(c)["id"]
    ok(c.post(f"/api/hw/projects/{hid}/variants", json={"sku_code": "AUR-18-A", "overrides": {"gpu": "nv-rtx5080-laptop"}}))
    assert c.post(f"/api/hw/projects/{hid}/variants", json={"sku_code": "AUR-18-A"}).status_code == 400
    assert c.post(f"/api/hw/projects/{hid}/variants", json={"sku_code": "l9i-us-5090"}).status_code == 400
    rows = ok(c.get(f"/api/hw/projects/{hid}/compare"))
    assert len(rows) == 2


def test_draft_to_release_package_has_matching_revision_ids(c):
    hid = new_project(c)["id"]
    ok(c.post(f"/api/hw/projects/{hid}/variants", json={"sku_code": "AUR-18-B", "overrides": {"gpu": "nv-rtx5080-laptop"}}))
    ok(c.patch(f"/api/hw/projects/{hid}/config", json={"set": {"ssd": "ssd-gen4-1tb"}}))
    # Release is blocked while flags are open.
    assert open_flags(c, hid)
    assert_blocked(c, hid)
    for f in open_flags(c, hid):
        ok(c.post(f"/api/hw/projects/{hid}/flags/{f['id']}/resolve", json={}))
    assert not open_flags(c, hid)
    ok(c.post(f"/api/hw/projects/{hid}/workflow", json={"action": "submit", "by": "Ana"}))
    assert c.post(f"/api/hw/projects/{hid}/workflow", json={"action": "approve", "by": ""}).status_code == 400
    ok(c.post(f"/api/hw/projects/{hid}/workflow", json={"action": "approve", "by": "Ben"}))
    p = ok(c.post(f"/api/hw/projects/{hid}/workflow", json={"action": "release", "by": "Ben",
                                                             "publish": {"mode": "new_family", "flagship_sku": "AUR-18-B"}}))
    assert p["status"] == "Released" and p["releases"][0]["published"]["mode"] == "new_family"
    z = zipfile.ZipFile(io.BytesIO(c.get(f"/api/hw/projects/{hid}/releases/1").content))
    man = json.loads(z.read("manifest.json"))
    assert man["release"] == "R01" and man["source"]["product_id"] == LEGION
    assert len(man["skus"]) == 2
    for s in man["skus"]:
        rid, pre = s["revision"], s["sku_code"] + "/"
        assert rid in z.read(pre + "drawings/drawing-set.svg").decode()
        assert rid in z.read(pre + "bom/bom.csv").decode()
        assert rid in z.read(pre + "calculations/calculation-notes.md").decode()
        assert json.loads(z.read(pre + "configuration-summary.json"))["revision"] == rid
        sch = [f for f in s["files"] if f.startswith("schematics/")]
        assert sch and all(rid in z.read(pre + f).decode() for f in sch)
    # The published family is now in the Library, with the chosen flagship.
    pub = p["releases"][0]["published"]["product_id"]
    prod = ok(c.get(f"/api/hw/catalog/{pub}"))["product"]
    assert {s["id"] for s in prod["skus"]} >= {"AUR-18-B"} and prod["flagship"]


def assert_blocked(c, hid):
    r = c.post(f"/api/hw/projects/{hid}/workflow", json={"action": "submit", "by": "Ana"})
    assert r.status_code == 400


def test_publish_new_sku_and_new_revision(c):
    def released(name, publish):
        hid = new_project(c, name=name)["id"]
        if publish["mode"] == "new_sku":
            ok(c.post(f"/api/hw/projects/{hid}/variants", json={"sku_code": "l9i-us-5070ti", "overrides": {"gpu": "nv-rtx5070ti-laptop"}}))
        for f in open_flags(c, hid):
            ok(c.post(f"/api/hw/projects/{hid}/flags/{f['id']}/resolve", json={}))
        for a in ("submit", "approve"):
            ok(c.post(f"/api/hw/projects/{hid}/workflow", json={"action": a, "by": "Ana"}))
        return ok(c.post(f"/api/hw/projects/{hid}/workflow", json={"action": "release", "by": "Ana", "publish": publish}))

    released("New SKU", {"mode": "new_sku", "target_product": LEGION})
    skus = {s["id"] for s in ok(c.get(f"/api/hw/catalog/{LEGION}"))["product"]["skus"]}
    assert "l9i-us-5070ti" in skus
    released("Rev B", {"mode": "new_revision", "target_product": LEGION, "target_sku": "l9i-us-5090"})
    s = next(s for s in ok(c.get(f"/api/hw/catalog/{LEGION}"))["product"]["skus"] if s["id"] == "l9i-us-5090")
    assert s["revision"] == "B"


def test_admin_add_and_bulk_import(c):
    ok(c.post("/api/hw/catalog/brands", json={"name": "Framework", "kind": "Laptop and workstation"}))
    ok(c.post("/api/hw/catalog/products", json={"brand": "Framework", "category": "gaming-laptop", "family": "Laptop 16",
                                                "model": "Laptop 16", "generation": "2025", "release_year": 2025,
                                                "status": "Released", "skus": [{"id": "fw16-us", "name": "Base", "region": "US"}]}))
    csv = ("brand,category,family,model,generation,release_year,status,flagship,sku_id,sku_name,region,specs\n"
           "Framework,gaming-laptop,Laptop 13,Laptop 13,2025,2025,Released,false,fw13-us,Base,US,Display=13.5\" 2880x1920\n"
           "Framework,not-a-category,X,X,2025,2025,Released,false,x-1,X,US,\n")
    r = ok(c.post("/api/hw/catalog/import", json={"payload": csv, "format": "csv"}))
    assert len(r["added"]) == 1 and len(r["errors"]) == 1
    cat = ok(c.get("/api/hw/catalog"))
    fw = [p for p in cat["products"] if p["brand"] == "Framework"]
    assert len(fw) == 2 and all(not p["template"] and p["asset_count"] == 0 for p in fw)


def test_exports_are_well_formed(c):
    dxf = c.get(f"/api/hw/catalog/{LEGION}/file/drawings.dxf").text
    assert dxf.startswith("0\nSECTION") and dxf.rstrip().endswith("EOF")
    gltf = json.loads(c.get(f"/api/hw/catalog/{LEGION}/file/assembly.gltf").text)
    assert gltf["asset"]["version"] == "2.0" and gltf["meshes"]
    bom = c.get(f"/api/hw/catalog/{LEGION}/file/bom.csv").text
    assert bom.splitlines()[0].startswith("Item")
