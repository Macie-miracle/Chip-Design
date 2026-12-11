"""Multi-pin parts for board-level design (component kind "U").

Each part carries its schematic symbol ports (grid units), its footprint and pad map,
and the electrical data the wiring checks and sketch generator use:

* pin ``type``: power_out, power_in, ground, io, input, output, analog_out, passive, nc
* pin ``requires``: functions a module pin must offer to drive this pin
* part ``ratings``: supply and logic voltage limits where the maker publishes them
* ``groups``: ports that are one electrical signal (aliases), joined by the netlister
"""
from __future__ import annotations

from typing import Any, Optional

from . import leonardo as L

PARTS_VERSION = "1.0.0"


def _pin(name: str, side: str = "left", type_: str = "passive", label: str = "", requires: Optional[list[str]] = None,
         **extra: Any) -> dict[str, Any]:
    return {"name": name, "side": side, "type": type_, "label": label or name, "requires": requires or [], **extra}


def _layout(pins: list[dict[str, Any]], width: int) -> list[dict[str, Any]]:
    """Place pins on the symbol: left/right columns 2 grid units apart, top/bottom rows."""
    cols: dict[str, list[dict[str, Any]]] = {"left": [], "right": [], "top": [], "bottom": []}
    for p in pins:
        cols[p["side"]].append(p)
    h = max(len(cols["left"]), len(cols["right"]), 1)
    half_w = width // 2
    out = []
    for side in ("left", "right"):
        n = len(cols[side])
        y0 = -(h - 1) + (h - n)  # top-align, keep even grid
        for i, p in enumerate(cols[side]):
            if "x" in p:
                out.append(p)
                continue
            out.append({**p, "x": -half_w - 3 if side == "left" else half_w + 3, "y": y0 + 2 * i})
    for side in ("top", "bottom"):
        n = len(cols[side])
        x0 = -(n - 1)
        for i, p in enumerate(cols[side]):
            out.append({**p, "x": x0 + 2 * i, "y": -h - 3 if side == "top" else h + 3})
    return out


def _part(pid: str, label: str, prefix: str, category: str, pins: list[dict[str, Any]], footprint: str,
          pad_map: dict[str, list[str]], width: int = 6, value: str = "", description: str = "",
          ratings: Optional[dict[str, float]] = None, role: str = "", groups: Optional[list[list[str]]] = None,
          mpn: str = "", source: str = "", body: str = "box") -> dict[str, Any]:
    ports = _layout(pins, width)
    names = [p["name"] for p in ports]
    assert len(set(names)) == len(names), f"{pid}: duplicate port names"
    for k in pad_map:
        assert k in names, f"{pid}: pad map names unknown port {k}"
    return {"id": pid, "label": label, "prefix": prefix, "category": category, "ports": ports, "footprint": footprint,
            "pad_map": pad_map, "width": width, "value": value or label, "description": description,
            "ratings": ratings or {}, "role": role, "groups": groups or [], "mpn": mpn, "source": source, "body": body}


def _seq(names: list[str]) -> dict[str, list[str]]:
    return {n: [str(i + 1)] for i, n in enumerate(names)}


# ------------------------------------------------------------------ Arduino Leonardo module
def _leonardo_module() -> dict[str, Any]:
    pins = []
    for sp in L.symbol_ports():
        sig = L.SIGNAL_BY_ID[sp["signal"]]
        t = {"power": "power_out", "ground": "ground", "control": "io"}.get(sig["kind"], "io")
        if sp["name"] == "VIN":
            t = "power_in"
        pins.append(_pin(sp["name"], sp["side"], t, sp["name"], signal=sig["id"], x=sp["x"], y=sp["y"],
                         voltage=sig.get("voltage")))
    pad_map: dict[str, list[str]] = {}
    for p in L.pads():
        if p["label"]:
            pad_map.setdefault(p["label"], []).append(p["pad"])
    groups = [list(s["labels"]) for s in L.ALL_SIGNALS if len(s["labels"]) > 1]
    part = _part("ARDUINO_LEONARDO", "Arduino Leonardo", "A", "board", pins, "LEONARDO-SHIELD", pad_map, width=22,
                 value="Leonardo (A000057)", description="Arduino Leonardo board (ATmega32U4, 16 MHz, 5 V logic, native USB). "
                 "Place it, wire peripherals to its header pins; the PCB view gives a shield/carrier footprint.",
                 ratings={"logic_v": 5.0, "io_current_ma": 20}, role="board", groups=groups, mpn="A000057",
                 source="docs.arduino.cc/hardware/leonardo", body="board")
    part["board"] = L.BOARD_ID
    return part


# ------------------------------------------------------------------ peripherals
PERIPHERALS = [
    _part("LED", "LED", "LED", "peripheral",
          [_pin("a", "left", "passive", "A", ["digital_out", "pwm"], x=-3, y=0), _pin("k", "right", "passive", "K", x=3, y=0)],
          "LED_0805", {"k": ["1"], "a": ["2"]}, width=0, value="Red LED", role="led", body="led",
          description="Indicator LED. Drive the anode from a digital or PWM pin through a series resistor.",
          ratings={"vf": 2.0, "if_max_ma": 20}),
    _part("PUSHBUTTON", "Push button", "SW", "peripheral",
          [_pin("1", "left", "passive", "1", ["digital_in"], x=-3, y=0), _pin("2", "right", "passive", "2", ["digital_in"], x=3, y=0)],
          "SW-TACT-6MM", {"1": ["1", "2"], "2": ["3", "4"]}, width=0, value="Tactile switch", role="button", body="switch",
          description="Momentary push button. Wire one side to a digital pin and the other to GND (uses INPUT_PULLUP)."),
    _part("POT_10K", "Potentiometer 10 kΩ", "RV", "peripheral",
          [_pin("1", "left", "passive", "1"), _pin("W", "bottom", "analog_out", "W", ["analog_in"]), _pin("2", "right", "passive", "2")],
          "POT-3", {"1": ["1"], "W": ["2"], "2": ["3"]}, width=4, value="10k", role="pot",
          description="Potentiometer as a voltage divider: ends to 5 V and GND, wiper to an analog input."),
    _part("TMP36", "TMP36 temperature sensor", "U", "peripheral",
          [_pin("+VS", "left", "power_in", "+VS"), _pin("VOUT", "right", "analog_out", "VOUT", ["analog_in"]),
           _pin("GND", "left", "ground", "GND")],
          "TO-92", {"+VS": ["1"], "VOUT": ["2"], "GND": ["3"]}, width=6, value="TMP36", role="analog_sensor", mpn="TMP36GT9Z",
          description="Analog temperature sensor, 10 mV/°C with 500 mV offset.", ratings={"vcc_min": 2.7, "vcc_max": 5.5}),
    _part("I2C_SENSOR_5V", "I²C sensor breakout (3.3-5 V)", "U", "peripheral",
          [_pin("VIN", "left", "power_in", "VIN"), _pin("GND", "left", "ground", "GND"),
           _pin("SCL", "right", "io", "SCL", ["i2c_scl"]), _pin("SDA", "right", "io", "SDA", ["i2c_sda"])],
          "HDR-1x4", _seq(["VIN", "GND", "SCL", "SDA"]), width=8, value="I²C sensor 0x76", role="i2c",
          description="Environmental sensor breakout with on-board regulator and level shifting; 3.3-5 V supply and logic.",
          ratings={"vcc_min": 3.0, "vcc_max": 5.5, "logic_max": 5.5, "i2c_address": 0x76}),
    _part("I2C_SENSOR_3V3", "I²C sensor, 3.3 V only", "U", "peripheral",
          [_pin("VCC", "left", "power_in", "VCC"), _pin("GND", "left", "ground", "GND"),
           _pin("SCL", "right", "io", "SCL", ["i2c_scl"]), _pin("SDA", "right", "io", "SDA", ["i2c_sda"])],
          "HDR-1x4", _seq(["VCC", "GND", "SCL", "SDA"]), width=8, value="I²C sensor 0x68 (3.3 V)", role="i2c",
          description="Bare 3.3 V sensor without regulator or level shifter. Do not power from 5 V; needs level shifting on 5 V I²C.",
          ratings={"vcc_min": 2.4, "vcc_max": 3.6, "logic_max": 3.6, "i2c_address": 0x68}),
    _part("OLED_I2C", "OLED display 128x64, I²C", "U", "peripheral",
          [_pin("VCC", "left", "power_in", "VCC"), _pin("GND", "left", "ground", "GND"),
           _pin("SCL", "right", "io", "SCL", ["i2c_scl"]), _pin("SDA", "right", "io", "SDA", ["i2c_sda"])],
          "HDR-1x4", _seq(["GND", "VCC", "SCL", "SDA"]), width=8, value="OLED 0x3C", role="i2c",
          description="SSD1306-class 128x64 OLED module with on-board regulator; 3.3-5 V.",
          ratings={"vcc_min": 3.0, "vcc_max": 5.5, "logic_max": 5.5, "i2c_address": 0x3C}),
    _part("SERVO", "Hobby servo", "M", "peripheral",
          [_pin("SIG", "left", "input", "SIG", ["pwm", "digital_out"]), _pin("V+", "left", "power_in", "V+"),
           _pin("GND", "left", "ground", "GND")],
          "HDR-1x3", _seq(["SIG", "V+", "GND"]), width=6, value="Servo", role="servo",
          description="Standard hobby servo; signal from any digital pin (Servo library), 4.8-6 V supply.",
          ratings={"vcc_min": 4.8, "vcc_max": 6.0, "logic_max": 5.5}),
]

# ------------------------------------------------------------------ reference-design parts
_MCU_PINS = ["PE6", "UVCC", "D-", "D+", "UGND", "UCAP", "VBUS", "PB0", "PB1", "PB2", "PB3", "PB7", "RESET", "VCC", "GND",
             "XTAL2", "XTAL1", "PD0", "PD1", "PD2", "PD3", "PD5", "GND", "AVCC", "PD4", "PD6", "PD7", "PB4", "PB5", "PB6",
             "PC6", "PC7", "PE2", "VCC", "GND", "PF7", "PF6", "PF5", "PF4", "PF1", "PF0", "AREF", "GND", "AVCC"]
assert len(_MCU_PINS) == 44
_MCU_TYPES = {"UVCC": "power_in", "VCC": "power_in", "AVCC": "power_in", "VBUS": "power_in", "GND": "ground", "UGND": "ground"}


def _mcu() -> dict[str, Any]:
    pins = []
    for i, name in enumerate(_MCU_PINS, 1):
        side = "left" if i <= 22 else "right"
        pins.append(_pin(str(i), side, _MCU_TYPES.get(name, "io"), name))
    # right column ordered top-down 44..23 so the symbol reads like the package
    left = [p for p in pins if p["side"] == "left"]
    right = sorted([p for p in pins if p["side"] == "right"], key=lambda p: -int(p["name"]))
    return _part("ATMEGA32U4_AU", "ATmega32U4-AU", "U", "ic", left + right, "TQFP-44", {str(i): [str(i)] for i in range(1, 45)},
                 width=14, value="ATmega32U4-AU", mpn="ATMEGA32U4-AU", role="mcu",
                 description="8-bit AVR with full-speed USB, 32 KB flash; 5 V at 16 MHz.",
                 ratings={"vcc_min": 2.7, "vcc_max": 5.5})


REFERENCE_PARTS = [
    _mcu(),
    _part("XTAL_16MHZ", "Crystal 16 MHz", "Y", "passive",
          [_pin("1", "left", "passive", "1"), _pin("3", "right", "passive", "3"), _pin("GND", "bottom", "ground", "GND")],
          "XTAL-3225", {"1": ["1"], "3": ["3"], "GND": ["2", "4"]}, width=4, value="16 MHz",
          description="16 MHz fundamental crystal, 3.2x2.5 mm, CL about 18 pF (22 pF load caps)."),
    _part("USB_MICRO_B", "USB micro-B receptacle", "J", "connector",
          [_pin("VBUS", "right", "power_out", "VBUS"), _pin("D-", "right", "io", "D-"), _pin("D+", "right", "io", "D+"),
           _pin("ID", "right", "nc", "ID"), _pin("GND", "right", "ground", "GND"), _pin("SHIELD", "right", "ground", "SHIELD")],
          "USB-MICRO-B", {"VBUS": ["1"], "D-": ["2"], "D+": ["3"], "ID": ["4"], "GND": ["5"], "SHIELD": ["S1", "S2", "S3", "S4"]},
          width=6, value="USB micro-B", description="Native USB to the ATmega32U4 (CDC serial + HID)."),
    _part("DC_JACK", "DC barrel jack 2.1 mm", "J", "connector",
          [_pin("1", "right", "power_out", "+"), _pin("2", "right", "ground", "−"), _pin("3", "right", "ground", "SW")],
          "DC-JACK-THT", _seq(["1", "2", "3"]), width=6, value="2.1 mm jack", description="External power 7-12 V, centre positive."),
    _part("NCP1117_5V", "NCP1117 5 V regulator", "U", "ic",
          [_pin("IN", "left", "power_in", "IN"), _pin("GND", "bottom", "ground", "GND"), _pin("OUT", "right", "power_out", "OUT")],
          "SOT-223", {"GND": ["1"], "OUT": ["2", "4"], "IN": ["3"]}, width=6, value="NCP1117ST50T3G", mpn="NCP1117ST50T3G",
          description="1 A low-dropout 5 V regulator from VIN.", ratings={"vin_max": 20.0}),
    _part("LP2985_33", "LP2985 3.3 V LDO", "U", "ic",
          [_pin("IN", "left", "power_in", "IN"), _pin("GND", "bottom", "ground", "GND"), _pin("EN", "left", "input", "EN"),
           _pin("BYP", "right", "passive", "BYP"), _pin("OUT", "right", "power_out", "OUT")],
          "SOT-23-5", {"IN": ["1"], "GND": ["2"], "EN": ["3"], "BYP": ["4"], "OUT": ["5"]}, width=6, value="LP2985-33DBVR",
          mpn="LP2985-33DBVR", description="150 mA 3.3 V LDO feeding the 3V3 header pin."),
    _part("LMV358", "LMV358 dual op-amp", "U", "ic",
          [_pin("IN1+", "left", "input", "+IN A"), _pin("IN1-", "left", "input", "−IN A"), _pin("IN2+", "left", "input", "+IN B"),
           _pin("IN2-", "left", "input", "−IN B"), _pin("OUT1", "right", "output", "OUT A"), _pin("OUT2", "right", "output", "OUT B"),
           _pin("V+", "top", "power_in", "V+"), _pin("V-", "bottom", "ground", "V−")],
          "SOIC-8", {"OUT1": ["1"], "IN1-": ["2"], "IN1+": ["3"], "V-": ["4"], "IN2+": ["5"], "IN2-": ["6"], "OUT2": ["7"], "V+": ["8"]},
          width=8, value="LMV358IDGKR", mpn="LMV358",
          description="A: compares VIN/2 with 3.3 V to switch USB power off when external power is present. B: buffers D13 for the L LED."),
    _part("FDN340P", "FDN340P P-MOSFET", "Q", "passive",
          [_pin("G", "left", "input", "G"), _pin("S", "top", "passive", "S"), _pin("D", "bottom", "passive", "D")],
          "SOT-23", {"G": ["1"], "S": ["2"], "D": ["3"]}, width=4, value="FDN340P", mpn="FDN340P",
          description="Connects USB VBUS to +5 V when no external supply is present."),
    _part("POLYFUSE_500MA", "PTC fuse 500 mA", "F", "passive",
          [_pin("1", "left", "passive", "1", x=-3, y=0), _pin("2", "right", "passive", "2", x=3, y=0)],
          "F_1206", _seq(["1", "2"]), width=0, value="MF-MSMF050-2 500 mA", mpn="MF-MSMF050-2", body="fuse",
          description="Resettable fuse protecting the host's USB port."),
    _part("DIODE_M7", "Rectifier diode M7", "D", "passive",
          [_pin("A", "left", "passive", "A", x=-3, y=0), _pin("K", "right", "passive", "K", x=3, y=0)],
          "SMA", {"K": ["1"], "A": ["2"]}, width=0, value="M7 (1N4007)", mpn="M7", body="diode",
          description="Reverse-polarity protection on the DC jack input."),
    _part("VARISTOR_05", "ESD varistor 5.5 V", "Z", "passive",
          [_pin("1", "left", "passive", "1", x=-3, y=0), _pin("2", "right", "passive", "2", x=3, y=0)],
          "VAR_0603", _seq(["1", "2"]), width=0, value="CG0603MLC-05E", mpn="CG0603MLC-05E", body="varistor",
          description="ESD protection on USB data lines."),
]


def _header_part(h: dict[str, Any]) -> dict[str, Any]:
    pins = []
    for p in h["pins"]:
        lab = p["label"] or "NC"
        pins.append(_pin(str(p["pin"]), "left", "nc" if not p["label"] else "passive", lab,
                         signal=L.LABEL_TO_SIGNAL.get(p["label"]) if p["label"] else None))
    return _part(f"LEO_{h['id']}", f"Leonardo {h['name']}", "J", "connector", pins, f"LEO_{h['id']}",
                 {str(p["pin"]): [str(p["pin"])] for p in h["pins"]}, width=6, value=h["name"],
                 description="Header at the Arduino R3 position, from the shared Leonardo pin definition.")


REFERENCE_PARTS += [_header_part(h) for h in L.HEADERS]

PARTS: dict[str, dict[str, Any]] = {p["id"]: p for p in [_leonardo_module(), *PERIPHERALS, *REFERENCE_PARTS]}

# Footprints for the two-terminal circuit kinds when used on a PCB.
KIND_FOOTPRINTS = {"R": ("R_0603", {"p": ["1"], "n": ["2"]}), "C": ("C_0603", {"p": ["1"], "n": ["2"]}),
                   "L": ("C_0603", {"p": ["1"], "n": ["2"]}), "D": ("SMA", {"k": ["1"], "a": ["2"]})}


def part(pid: Optional[str]) -> Optional[dict[str, Any]]:
    return PARTS.get(pid or "")


def parts_payload() -> dict[str, Any]:
    return {"version": PARTS_VERSION, "parts": PARTS}
