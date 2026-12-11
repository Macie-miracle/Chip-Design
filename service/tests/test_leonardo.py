"""Arduino Leonardo: shared pin definition, wiring checks, sketch, PCB, exports and the
verification workflows from the feature request."""
import io
import re
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from workbench.api import create_app
from workbench.boards import footprints as FP
from workbench.boards import leonardo as L
from workbench.boards import pcb
from workbench.boards.parts import PARTS
from workbench.schema import load_design

CORE = Path(__file__).with_name("data") / "pins_arduino_leonardo.h"


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(str(tmp_path), static_dir=str(tmp_path / "nope")))


def ok(r):
    assert r.status_code == 200, r.text
    return r.json()


_n = [0]


def nid(prefix):
    _n[0] += 1
    return f"{prefix}_{_n[0]:010x}"


def add(d, kind, ref, x, y, part=None, **params):
    c = {"id": nid("cmp"), "kind": kind, "ref": ref, "x": x, "y": y, "rotation": 0, "params": params, "ratings": {},
         "model": None, "part": part}
    d["components"].append(c)
    return c


def wire(d, a, ap, b, bp):
    d["wires"].append({"id": nid("wir"), "a": {"component": a["id"], "port": ap}, "b": {"component": b["id"], "port": bp}})


def module_project(client, name="Leonardo test"):
    p = ok(client.post("/api/projects", json={"name": name, "template": "leonardo_module"}))
    d = ok(client.get(f"/api/projects/{p['id']}"))["design"]
    board = next(c for c in d["components"] if c["part"] == "ARDUINO_LEONARDO")
    return p, d, board


def save(client, pid, d, msg="edit"):
    rev = ok(client.get(f"/api/projects/{pid}"))["project"]["revision"]
    return ok(client.put(f"/api/projects/{pid}/design", json={"design": d, "base_revision": rev, "message": msg}))


# ------------------------------------------------------------------ pin definition
def test_pin_definition_matches_official_core():
    """Cross-check against a copy of Arduino's variants/leonardo/pins_arduino.h (official AVR core)."""
    src = CORE.read_text()
    port_of = {}
    for m in re.finditer(r"P([B-F]),?\s*//\s*D(\d+)(?:\s*/\s*D(\d+))?\s*-\s*(?:(\w+)\s*-\s*)?P([B-F])(\d)", src):
        port_of[int(m.group(2))] = f"P{m.group(5)}{m.group(6)}"
    for s in L.SIGNALS:
        assert port_of[s["arduino"]] == s["mcu_port"], s["id"]
    line = next(ln for ln in src.splitlines() if "#define digitalPinHasPWM" in ln)
    pwm = sorted(int(x) for x in re.findall(r"\(p\) == (\d+)", line))
    assert sorted(L.PWM_PINS) == pwm == [3, 5, 6, 9, 10, 11, 13]
    aliases = dict(re.findall(r"static const uint8_t (A\d+) = PIN_A\d+;\s*// (D\d+)", src))
    for a, dpin in aliases.items():
        assert L.LABEL_TO_SIGNAL[a] == dpin
    assert re.search(r"#define PIN_WIRE_SDA\s+\(2\)", src) and L.LABEL_TO_SIGNAL["SDA"] == "D2"
    assert re.search(r"#define PIN_WIRE_SCL\s+\(3\)", src) and L.LABEL_TO_SIGNAL["SCL"] == "D3"
    assert re.search(r"#define PIN_SPI_MISO\s+\(14\)", src) and L.SIGNAL_BY_ID["MISO"]["arduino"] == 14
    assert re.search(r"#define PIN_SPI_SCK\s+\(15\)", src) and L.SIGNAL_BY_ID["SCK"]["arduino"] == 15
    assert re.search(r"#define PIN_SPI_MOSI\s+\(16\)", src) and L.SIGNAL_BY_ID["MOSI"]["arduino"] == 16
    assert "#define NUM_ANALOG_INPUTS 12" in src and len(L.ANALOG_LABELS) == 12
    assert "SERIAL_PORT_HARDWARE       Serial1" in src


def test_pin_definition_rules():
    assert L.SPECS["microcontroller"] == "ATmega32U4" and L.SPECS["clock_hz"] == 16_000_000 and L.SPECS["logic_voltage"] == 5.0
    assert L.LABEL_TO_SIGNAL["A6"] == L.LABEL_TO_SIGNAL["D4"] == "D4"
    assert "uart_rx" in L.SIGNAL_BY_ID["D0"]["labels"]["D0"] and "uart_tx" in L.SIGNAL_BY_ID["D1"]["labels"]["D1"]
    # SPI is only on the ICSP header; SDA/SCL positions are extra pads on D2/D3
    pads = L.pads()
    spi = [p for p in pads if p["signal"] in ("MISO", "MOSI", "SCK")]
    assert {p["header"] for p in spi} == {"J_ICSP"} and len(spi) == 3
    assert sorted(p["header"] for p in pads if p["signal"] == "D2") == ["J_DH", "J_DL"]
    assert sorted(p["header"] for p in pads if p["signal"] == "D3") == ["J_DH", "J_DL"]
    # geometry: R3 board size and the 160 mil D7-D8 offset
    assert abs(FP.get("LEONARDO-SHIELD")["courtyard"][2] - 68.58) < 0.01 and abs(FP.get("LEONARDO-SHIELD")["courtyard"][3] - 53.34) < 0.01
    x = {p["label"]: p["x"] for p in pads if p["label"]}
    assert x["D7"] - x["D8"] == 160
    # one definition everywhere: symbol ports, footprint pads and part pad map agree
    mod = PARTS["ARDUINO_LEONARDO"]
    assert {p["name"] for p in mod["ports"]} == set(L.LABEL_TO_SIGNAL)
    fp_pads = {p["name"] for p in FP.get("LEONARDO-SHIELD")["pads"]}
    assert {pad for pl in mod["pad_map"].values() for pad in pl} == {p["pad"] for p in pads if p["label"]} <= fp_pads


# ------------------------------------------------------------------ workflow 1: module with LED on D9 and I2C sensor
def test_workflow_module_led_d9_i2c_sensor(client):
    p, d, A = module_project(client, "LED and I2C sensor")
    led = add(d, "U", "LED1", 30, -2, "LED")
    r = add(d, "R", "R1", 22, -2, resistance="330")
    wire(d, A, "D9", r, "p"); wire(d, r, "n", led, "a"); wire(d, led, "k", A, "GND")
    s = add(d, "U", "U1", 34, 10, "I2C_SENSOR_5V")
    wire(d, A, "SDA", s, "SDA"); wire(d, A, "SCL", s, "SCL"); wire(d, A, "5V", s, "VIN"); wire(d, A, "GND", s, "GND")
    save(client, p["id"], d)

    b = ok(client.get(f"/api/projects/{p['id']}/board"))
    errors = [x for x in b["report"]["diagnostics"] if x["severity"] == "error"]
    assert errors == []
    uses = {(u["signal"], u["label"], u["function"]) for u in b["report"]["uses"]}
    assert uses == {("D9", "D9", "digital_out"), ("D2", "SDA", "i2c_sda"), ("D3", "SCL", "i2c_scl")}
    # schematic: the nets the board view highlights
    pn = b["port_net"]
    assert pn[f"{A['id']}.D9"] == pn[f"{r['id']}.p"] == "D9"
    assert pn[f"{A['id']}.SDA"] == pn[f"{A['id']}.D2"] == pn[f"{s['id']}.SDA"] == "D2"
    assert pn[f"{A['id']}.SCL"] == pn[f"{A['id']}.D3"] == pn[f"{s['id']}.SCL"] == "D3"
    # board view / footprint: both physical pads of D2 (and D3) carry the net of the sensor
    v = b["pcb"]["view"]["pads"]
    d2 = {q["pad"] for q in v if q["net"] == "D2" and q["component"] == A["id"]}
    assert d2 == {"J_DH.2", "J_DL.6"}
    assert {q["pad"] for q in v if q["net"] == "D3" and q["component"] == A["id"]} == {"J_DH.1", "J_DL.5"}
    assert {q["pad"] for q in v if q["net"] == "D9" and q["component"] == A["id"]} == {"J_DH.9"}
    # exported sketch
    ino = client.get(f"/api/projects/{p['id']}/sketch.ino")
    assert ino.status_code == 200 and 'filename="LED_and_I2C_sensor.ino"' in ino.headers["content-disposition"]
    t = ino.text
    assert re.search(r"const uint8_t LED1_PIN = 9;", t) and "pinMode(LED1_PIN, OUTPUT)" in t
    assert "Wire.begin();" in t and "0x76" in t
    assert "LED1.A -> D9 (PB5) Digital output" in t
    assert "U1.SDA -> SDA = D2 (PD1) I²C SDA (Wire)" in t and "U1.SCL -> SCL = D3 (PD0) I²C SCL (Wire)" in t


# ------------------------------------------------------------------ workflow 2: D4 / A6 conflict
def test_workflow_alias_conflict_d4_a6(client):
    p, d, A = module_project(client, "Alias conflict")
    led = add(d, "U", "LED1", 30, 0, "LED")
    r = add(d, "R", "R1", 22, 0, resistance="330")
    wire(d, A, "D4", r, "p"); wire(d, r, "n", led, "a"); wire(d, led, "k", A, "GND")
    pot = add(d, "U", "RV1", -30, 10, "POT_10K")
    wire(d, A, "A6", pot, "W"); wire(d, A, "5V", pot, "1"); wire(d, A, "GND", pot, "2")
    save(client, p["id"], d)
    rep = ok(client.get(f"/api/projects/{p['id']}/board"))["report"]
    conf = [x for x in rep["diagnostics"] if x["code"] == "alias_conflict"]
    assert len(conf) == 1
    c = conf[0]
    assert c["severity"] == "error" and c["pin"] == "D4/A6" and c["net"] == "D4" and "PD4" in c["message"]
    assert "digital output via D4" in c["message"] and "analog input via A6" in c["message"]
    assert c["component"] in (led["id"], pot["id"])
    # also reported by live validation in the editor
    v = ok(client.post("/api/validate", json={"design": d}))
    assert any(x["code"] == "alias_conflict" for x in v["diagnostics"])
    # moving the pot to A0 clears it
    d["wires"] = [w for w in d["wires"] if not (w["b"]["component"] == pot["id"] and w["b"]["port"] == "W")]
    wire(d, A, "A0", pot, "W")
    save(client, p["id"], d)
    rep = ok(client.get(f"/api/projects/{p['id']}/board"))["report"]
    assert not [x for x in rep["diagnostics"] if x["severity"] == "error"]


def test_explicit_assignment_conflict_and_unsupported_function(client):
    p, d, A = module_project(client)
    A["params"]["fn:D4"] = "digital_out"
    A["params"]["fn:A6"] = "analog_in"
    s = add(d, "U", "U1", 30, 0, "I2C_SENSOR_5V")
    wire(d, A, "D5", s, "SDA")  # D5 has no I2C
    rep = ok(client.post("/api/board/analyze", json={"design": d}))["report"]
    codes = {x["code"] for x in rep["diagnostics"]}
    assert "alias_conflict" in codes and "function_unsupported" in codes


def test_short_output_conflict_and_voltage_checks(client):
    p, d, A = module_project(client)
    wire(d, A, "5V", A, "GND")                      # power-to-ground short
    s = add(d, "U", "U2", 30, 10, "I2C_SENSOR_3V3")  # 3.3 V-only part on 5 V and 5 V I2C
    wire(d, A, "5V", s, "VCC"); wire(d, A, "SDA", s, "SDA"); wire(d, A, "SCL", s, "SCL")
    l1, l2 = add(d, "U", "LED1", 30, 0, "LED"), add(d, "U", "LED2", 30, 4, "LED")
    wire(d, A, "D5", l1, "a"); wire(d, A, "D6", l1, "a"); wire(d, l1, "k", l2, "a")
    rep = ok(client.post("/api/board/analyze", json={"design": d}))["report"]
    by = {}
    for x in rep["diagnostics"]:
        by.setdefault(x["code"], []).append(x)
    assert by["power_ground_short"][0]["severity"] == "error"
    assert any(x["pin"] == "VCC" and "3.6 V" in x["message"] for x in by["voltage_mismatch"])
    assert any(x["pin"] == "SDA" for x in by["voltage_mismatch"])
    oc = by["output_conflict"][0]
    assert oc["severity"] == "error" and set(oc["pin"].split("/")) == {"D5", "D6"} and oc["net"]


def test_sketch_examples(client):
    p, d, A = module_project(client)
    btn = add(d, "U", "SW1", 30, 0, "PUSHBUTTON")
    wire(d, A, "D7", btn, "1"); wire(d, A, "GND", btn, "2")
    pot = add(d, "U", "RV1", -30, 0, "POT_10K")
    wire(d, A, "A0", pot, "W")
    d["sketch"] = {"example": "hid", "text": None}
    sp = ok(client.post("/api/board/analyze", json={"design": d}))["sketch"]
    t = sp["text"]
    assert "#include <Keyboard.h>" in t and "INPUT_PULLUP" in t and "SW1_PIN = 7" in t
    assert t.count("Keyboard.write(") == 1 and "r == LOW" in t and "DEBOUNCE_MS" in t
    for ex, needle in (("blink", "digitalWrite("), ("analog", "analogRead(RV1_PIN)"), ("i2c", "Wire.begin()")):
        d["sketch"] = {"example": ex, "text": None}
        assert needle in ok(client.post("/api/board/analyze", json={"design": d}))["sketch"]["text"], ex
    # edits are kept and exported verbatim
    d["sketch"] = {"example": "auto", "text": "// my edit\nvoid setup(){}\nvoid loop(){}\n"}
    save(client, p["id"], d)
    assert client.get(f"/api/projects/{p['id']}/sketch.ino").text.startswith("// my edit")


# ------------------------------------------------------------------ workflow 3: Leonardo-compatible PCB
def test_workflow_reference_pcb_persists_and_exports(client, tmp_path):
    p = ok(client.post("/api/projects", json={"template": "leonardo_pcb"}))
    pid = p["id"]
    b1 = ok(client.get(f"/api/projects/{pid}/board"))
    d1 = ok(client.get(f"/api/projects/{pid}"))["design"]
    assert d1["workflow"] == "arduino_pcb"
    refs = {c["ref"]: c for c in d1["components"] if c["kind"] != "NET"}
    for needed in ("U1", "Y1", "C1", "C2", "J1", "J2", "U2", "U3", "SW1", "F1", "J7"):
        assert needed in refs, needed
    assert refs["U1"]["part"] == "ATMEGA32U4_AU" and refs["J7"]["part"] == "LEO_J_ICSP"
    # electrical checks on the template are clean
    assert not [x for x in b1["report"]["diagnostics"] if x["severity"] == "error"]
    pn = b1["port_net"]
    u1 = refs["U1"]["id"]
    assert pn[f"{u1}.29"] == "d9" and pn[f"{u1}.19"] == "d2" and pn[f"{u1}.17"] == "xtal1" and pn[f"{u1}.11"] == "miso"
    # DRC: no errors (unrouted connections are a warning)
    s1 = b1["pcb"]["summary"]
    assert s1["errors"] == 0 and abs(s1["width_mm"] - 68.58) < 1e-6 and abs(s1["height_mm"] - 53.34) < 1e-6

    # edit: move the crystal and rotate a capacitor, save, reopen with a fresh app on the same store
    for f in d1["pcb"]["footprints"]:
        if f["component"] == refs["C1"]["id"]:
            f["rotation"] = 180
    d1["pcb"]["outline"][1][0] = 68.0  # editable outline (keeps the notch)
    d1["pcb"]["outline"][2][0] = 68.0
    save(client, pid, d1, "PCB edit")
    fresh = TestClient(create_app(str(tmp_path), static_dir=str(tmp_path / "nope")))
    d2 = ok(fresh.get(f"/api/projects/{pid}"))["design"]
    assert d2["pcb"] == d1["pcb"] or {k: v for k, v in d2["pcb"].items()} == load_design(d1).pcb.model_dump()
    b2 = ok(fresh.get(f"/api/projects/{pid}/board"))
    assert b2["port_net"] == b1["port_net"]
    c1 = next(f for f in d2["pcb"]["footprints"] if f["component"] == refs["C1"]["id"])
    assert c1["rotation"] == 180
    pads_c1 = {q["pad"]: (q["x"], q["y"]) for q in b2["pcb"]["view"]["pads"] if q["component"] == refs["C1"]["id"]}
    assert pads_c1["1"][0] > pads_c1["2"][0]  # rotated 180: pad 1 now on the right
    assert b2["pcb"]["summary"]["errors"] == 0

    # manufacturing files read back and match the layout
    v = ok(fresh.get(f"/api/projects/{pid}/pcb/verify"))
    assert v["ok"], v
    rows = {r["file"]: r for r in v["layers"]}
    assert rows["F_Cu.gtl"]["expected"] == rows["F_Cu.gtl"]["found"] > 100
    assert rows["PTH.drl"]["mismatches"] == 0 and rows["NPTH.drl"]["expected"] == 4
    z = fresh.get(f"/api/projects/{pid}/pcb/manufacturing.zip")
    assert z.status_code == 200
    names = zipfile.ZipFile(io.BytesIO(z.content)).namelist()
    assert any(n.endswith("Edge_Cuts.gm1") for n in names) and any(n.endswith("PTH.drl") for n in names)
    assert "README.txt" in names

    # BOM and schematic PDF
    bom = fresh.get(f"/api/projects/{pid}/bom.csv").text.splitlines()
    assert bom[0].startswith("Item,Qty,References") and any("ATmega32U4-AU" in r for r in bom) and any("22p" in r for r in bom)
    pdf = fresh.get(f"/api/projects/{pid}/schematic.pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF-1.4") and pdf.content.rstrip().endswith(b"%%EOF")


def test_drc_catches_layout_errors(client):
    p = ok(client.post("/api/projects", json={"template": "leonardo_pcb"}))
    d = ok(client.get(f"/api/projects/{p['id']}"))["design"]
    refs = {c["ref"]: c["id"] for c in d["components"] if c.get("ref")}
    for f in d["pcb"]["footprints"]:
        if f["component"] == refs["C3"]:
            f["x"], f["y"] = 38.0, 26.0           # on top of the MCU
        if f["component"] == refs["R10"]:
            f["x"], f["y"] = 80.0, 10.0           # off the board
        if f["component"] == refs["J3"]:
            f["x"] += 2.54                        # header moved from the R3 position
    res = ok(client.post("/api/board/analyze", json={"design": d}))["pcb"]
    codes = {x["code"] for x in res["diagnostics"]}
    assert {"courtyard_overlap", "pad_off_board", "header_moved"} <= codes
    save(client, p["id"], d)
    assert client.get(f"/api/projects/{p['id']}/pcb/manufacturing.zip").status_code == 422


def test_tracks_export_and_clearance():
    from workbench.boards.templates import leonardo_module, add_part, wire as w2, place_unplaced
    d = leonardo_module()
    A = d.components[0]
    led = add_part(d, "LED", "LED1", 30, 0)
    w2(d, A, "D13", led, "a"); w2(d, led, "k", A, "GND")
    place_unplaced(d)
    view = pcb.placed(d)
    pa = next(q for q in view["pads"] if q["component"] == A.id and q["pad"] == "J_DH.5")      # D13
    pl = next(q for q in view["pads"] if q["component"] == led.id and q["pad"] == "2")        # anode
    from workbench.schema import PcbTrack
    d.pcb.tracks.append(PcbTrack(id="trk_0000000001", net="D13", layer="F.Cu", width=0.3,
                                 points=[[pa["x"], pa["y"]], [pl["x"], pa["y"]], [pl["x"], pl["y"]]]))
    res = pcb.drc(d)
    files = pcb.manufacturing_files(d, "t")
    rep = pcb.verify_files(d, files)
    assert rep["ok"], rep
    assert any(r["file"].startswith("F_Cu") and r["expected"] == 2 for r in rep["layers"] if "tracks" in r["file"])
    assert res["summary"]["unrouted"] < len(pcb.ratsnest({**view, "tracks": []}))
    # a tampered file is caught
    k = next(k for k in files if k.endswith("F_Cu.gtl"))
    files[k] = files[k].replace("D03*", "D02*", 1)
    assert not pcb.verify_files(d, files)["ok"]


def test_existing_circuit_designs_still_load():
    import json
    root = Path(__file__).resolve().parents[2] / "examples"
    for f in root.glob("*.design.json"):
        d = load_design(json.loads(f.read_text()))
        assert d.schema_version == "1.1.0" and d.workflow == "circuit"
