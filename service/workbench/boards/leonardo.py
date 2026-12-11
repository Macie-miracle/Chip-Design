"""Arduino Leonardo (A000057): the single pin definition shared by every view.

The board view, the schematic symbol, the shield/carrier footprint, the reference
design, the electrical checks and the sketch generator all read this module. Nothing
else in the code base hard-codes a Leonardo pin.

Sources and their status (see docs/ARDUINO_LEONARDO.md for details):

* Pin mapping, aliases, PWM, analog channels, Serial1, I2C and SPI pins:
  **verified** against Arduino's official AVR core
  (github.com/arduino/ArduinoCore-avr, variants/leonardo/pins_arduino.h) and the
  official full pinout, docs.arduino.cc/resources/pinouts/A000057-full-pinout.pdf.
* ATmega32U4 TQFP-44 package pin numbers: Microchip ATmega16U4/32U4 datasheet.
* Board geometry (outline, header positions, mounting holes): Arduino R3 shield
  form factor, in mils from the board's lower-left corner. The 68.6 x 53.3 mm size and
  the 160 mil D7-D8 offset match Arduino's published data, but the coordinates were
  **not** re-checked against the A000057 CAD files, which could not be downloaded in the
  build environment. GEOMETRY_STATUS says so in the UI and in every export.

Arduino Leonardo is open hardware, released by Arduino under CC BY-SA 4.0.
"""
from __future__ import annotations

from typing import Any

BOARD_ID = "leonardo"
MIL = 0.0254  # mm per mil

SOURCES = [
    {"title": "Arduino Leonardo product page (A000057)", "url": "https://docs.arduino.cc/hardware/leonardo/"},
    {"title": "Arduino Leonardo full pinout (PDF)", "url": "https://docs.arduino.cc/resources/pinouts/A000057-full-pinout.pdf"},
    {"title": "Arduino Leonardo schematics (PDF)", "url": "https://docs.arduino.cc/resources/schematics/A000057-schematics.pdf"},
    {"title": "Arduino Leonardo CAD files (ZIP)", "url": "https://docs.arduino.cc/static/fd50e8f3be44a3217bbfd5d123295bdf/A000057-cad-files.zip"},
    {"title": "Arduino AVR core, variants/leonardo/pins_arduino.h",
     "url": "https://github.com/arduino/ArduinoCore-avr/blob/master/variants/leonardo/pins_arduino.h"},
]
LICENSE = "Arduino Leonardo reference design © Arduino, CC BY-SA 4.0. Derived data keeps that licence."

PIN_STATUS = ("verified", "Pin map checked against Arduino's AVR core (pins_arduino.h) and the A000057 full pinout.")
GEOMETRY_STATUS = ("unverified",
                   "R3 shield form factor from published dimensions; not yet re-checked against the A000057 CAD files. "
                   "Check header and hole positions against the official CAD files before ordering boards.")
SCHEMATIC_STATUS = ("unverified",
                    "Reference circuit follows the topology of Arduino's Leonardo Rev3 schematic; part values were not re-read "
                    "from the A000057 schematic PDF in this build. Check values before ordering.")

SPECS = {
    "microcontroller": "ATmega32U4", "clock_hz": 16_000_000, "logic_voltage": 5.0,
    "input_voltage_recommended": "7-12 V", "input_voltage_limit": "6-20 V",
    "digital_io": 20, "pwm": 7, "analog_inputs": 12, "usb": "Native USB (micro-B), CDC serial + HID",
    "io_current_ma": 20, "pin_3v3_current_ma": 50, "flash_kb": 32, "sram_kb": 2.5, "eeprom_kb": 1,
    "length_mm": 68.6, "width_mm": 53.3,
}

# Function vocabulary. A peripheral pin asks for one of these; a pin label offers some.
FUNCTIONS = {
    "digital_in": "Digital input", "digital_out": "Digital output", "pwm": "PWM output",
    "analog_in": "Analog input", "uart_rx": "Serial1 RX", "uart_tx": "Serial1 TX",
    "i2c_sda": "I²C SDA (Wire)", "i2c_scl": "I²C SCL (Wire)",
    "spi_miso": "SPI CIPO/MISO", "spi_mosi": "SPI COPI/MOSI", "spi_sck": "SPI SCK",
    "interrupt": "External interrupt", "power_5v": "5 V supply", "power_3v3": "3.3 V supply",
    "power_vin": "VIN supply", "ground": "Ground", "reset": "Reset", "aref": "Analog reference",
    "ioref": "I/O reference (5 V)",
}
# Filter categories in the board view.
CATEGORIES = ["digital", "analog", "pwm", "uart", "i2c", "spi", "power", "ground"]
OUTPUT_FUNCTIONS = {"digital_out", "pwm", "uart_tx"}
# Functions that can share one signal without a conflict.
COMPATIBLE = [{"digital_out", "pwm"}, {"digital_in", "interrupt"}, {"i2c_sda"}, {"i2c_scl"}]

_DIGITAL = ["digital_in", "digital_out"]


def _sig(sid: str, port: str, tqfp: int, number: int, labels: dict[str, list[str]], categories: list[str],
         notes: str = "", channel: str = "", timer: str = "") -> dict[str, Any]:
    return {"id": sid, "mcu_port": port, "mcu_pin": tqfp, "arduino": number, "labels": labels,
            "categories": categories, "notes": notes, "adc_channel": channel, "timer": timer, "kind": "io"}


# Every electrical signal on the headers. "labels" maps each valid name to the functions
# offered through that name (so D4 offers digital, A6 offers analog, both on PD4).
SIGNALS: list[dict[str, Any]] = [
    _sig("D0", "PD2", 20, 0, {"D0": _DIGITAL + ["uart_rx", "interrupt"]}, ["digital", "uart"],
         "Serial1 RX (hardware UART). Native USB Serial is separate.", timer=""),
    _sig("D1", "PD3", 21, 1, {"D1": _DIGITAL + ["uart_tx", "interrupt"]}, ["digital", "uart"],
         "Serial1 TX (hardware UART). Native USB Serial is separate."),
    _sig("D2", "PD1", 19, 2, {"D2": _DIGITAL + ["i2c_sda", "interrupt"], "SDA": ["i2c_sda"]}, ["digital", "i2c"],
         "SDA. The dedicated SDA header position is the same signal."),
    _sig("D3", "PD0", 18, 3, {"D3": _DIGITAL + ["pwm", "i2c_scl", "interrupt"], "SCL": ["i2c_scl"]},
         ["digital", "pwm", "i2c"], "SCL. The dedicated SCL header position is the same signal.", timer="OC0B"),
    _sig("D4", "PD4", 25, 4, {"D4": _DIGITAL, "A6": ["analog_in"]}, ["digital", "analog"], "A6 is the same pin.", "ADC8"),
    _sig("D5", "PC6", 31, 5, {"D5": _DIGITAL + ["pwm"]}, ["digital", "pwm"], timer="OC3A"),
    _sig("D6", "PD7", 27, 6, {"D6": _DIGITAL + ["pwm"], "A7": ["analog_in"]}, ["digital", "pwm", "analog"],
         "A7 is the same pin.", "ADC10", "OC4D"),
    _sig("D7", "PE6", 1, 7, {"D7": _DIGITAL + ["interrupt"]}, ["digital"], "INT6"),
    _sig("D8", "PB4", 28, 8, {"D8": _DIGITAL, "A8": ["analog_in"]}, ["digital", "analog"], "A8 is the same pin.", "ADC11"),
    _sig("D9", "PB5", 29, 9, {"D9": _DIGITAL + ["pwm"], "A9": ["analog_in"]}, ["digital", "pwm", "analog"],
         "A9 is the same pin.", "ADC12", "OC1A"),
    _sig("D10", "PB6", 30, 10, {"D10": _DIGITAL + ["pwm"], "A10": ["analog_in"]}, ["digital", "pwm", "analog"],
         "A10 is the same pin.", "ADC13", "OC1B"),
    _sig("D11", "PB7", 12, 11, {"D11": _DIGITAL + ["pwm"]}, ["digital", "pwm"], timer="OC0A"),
    _sig("D12", "PD6", 26, 12, {"D12": _DIGITAL, "A11": ["analog_in"]}, ["digital", "analog"], "A11 is the same pin.", "ADC9"),
    _sig("D13", "PC7", 32, 13, {"D13": _DIGITAL + ["pwm"]}, ["digital", "pwm"], "On-board L LED (LED_BUILTIN).", timer="OC4A"),
    _sig("A0", "PF7", 36, 18, {"A0": ["analog_in"] + _DIGITAL}, ["analog", "digital"], "D18", "ADC7"),
    _sig("A1", "PF6", 37, 19, {"A1": ["analog_in"] + _DIGITAL}, ["analog", "digital"], "D19", "ADC6"),
    _sig("A2", "PF5", 38, 20, {"A2": ["analog_in"] + _DIGITAL}, ["analog", "digital"], "D20", "ADC5"),
    _sig("A3", "PF4", 39, 21, {"A3": ["analog_in"] + _DIGITAL}, ["analog", "digital"], "D21", "ADC4"),
    _sig("A4", "PF1", 40, 22, {"A4": ["analog_in"] + _DIGITAL}, ["analog", "digital"], "D22", "ADC1"),
    _sig("A5", "PF0", 41, 23, {"A5": ["analog_in"] + _DIGITAL}, ["analog", "digital"], "D23", "ADC0"),
    _sig("MISO", "PB3", 11, 14, {"MISO": ["spi_miso"] + _DIGITAL}, ["spi", "digital"],
         "Hardware SPI CIPO, only on the ICSP header (D14)."),
    _sig("SCK", "PB1", 9, 15, {"SCK": ["spi_sck"] + _DIGITAL}, ["spi", "digital"], "Hardware SPI SCK, only on the ICSP header (D15)."),
    _sig("MOSI", "PB2", 10, 16, {"MOSI": ["spi_mosi"] + _DIGITAL}, ["spi", "digital"],
         "Hardware SPI COPI, only on the ICSP header (D16)."),
]
for s in SIGNALS:
    if s["id"] in ("D3", "D5", "D6", "D9", "D10", "D11", "D13"):
        assert "pwm" in s["categories"]

POWER_SIGNALS: list[dict[str, Any]] = [
    {"id": "5V", "labels": {"5V": ["power_5v"], "IOREF": ["ioref"]}, "categories": ["power"], "kind": "power", "voltage": 5.0,
     "notes": "Regulated 5 V (from USB or the on-board regulator). IOREF is tied to 5 V on the Leonardo."},
    {"id": "3V3", "labels": {"3V3": ["power_3v3"]}, "categories": ["power"], "kind": "power", "voltage": 3.3,
     "notes": "3.3 V LDO output, 50 mA maximum."},
    {"id": "VIN", "labels": {"VIN": ["power_vin"]}, "categories": ["power"], "kind": "power", "voltage": None,
     "notes": "Unregulated input after the reverse-polarity diode; 7-12 V recommended, 6-20 V limit."},
    {"id": "GND", "labels": {"GND": ["ground"]}, "categories": ["ground"], "kind": "ground", "voltage": 0.0, "notes": "Ground."},
    {"id": "RESET", "labels": {"RESET": ["reset"]}, "categories": ["power"], "kind": "control", "voltage": 5.0,
     "notes": "Active-low reset, 10 kΩ pull-up. Also on ICSP pin 5."},
    {"id": "AREF", "labels": {"AREF": ["aref"]}, "categories": ["analog"], "kind": "control", "voltage": None,
     "notes": "ADC reference input."},
]
for s in POWER_SIGNALS:
    s.update(mcu_port="", mcu_pin=None, arduino=None, adc_channel="", timer="")

ALL_SIGNALS = SIGNALS + POWER_SIGNALS
SIGNAL_BY_ID = {s["id"]: s for s in ALL_SIGNALS}
LABEL_TO_SIGNAL = {lab: s["id"] for s in ALL_SIGNALS for lab in s["labels"]}
PWM_PINS = [s["arduino"] for s in SIGNALS if "pwm" in s["categories"]]
ANALOG_LABELS = [lab for s in SIGNALS for lab, fn in s["labels"].items() if "analog_in" in fn]

# ---------------------------------------------------------------- geometry (mils, origin lower-left, +y up)
OUTLINE_MIL = [(0, 0), (2600, 0), (2600, 100), (2700, 200), (2700, 1490), (2600, 1590),
               (2600, 2040), (2540, 2100), (0, 2100)]
MOUNTING_HOLES_MIL = [  # (x, y, drill diameter mil)
    (550, 100, 125), (600, 2000, 125), (2600, 300, 125), (2600, 1400, 125),
]


def _row(names: list[str | None], x0: int, y: int, dx: int = 100) -> list[dict[str, Any]]:
    return [{"label": n, "x": x0 + i * dx, "y": y} for i, n in enumerate(names)]


HEADERS: list[dict[str, Any]] = [
    {"id": "J_DH", "name": "Digital header (SCL to D8)", "pitch_mil": 100,
     "pins": _row(["SCL", "SDA", "AREF", "GND", "D13", "D12", "D11", "D10", "D9", "D8"], 740, 2000)},
    {"id": "J_DL", "name": "Digital header (D7 to D0)", "pitch_mil": 100,
     "pins": _row(["D7", "D6", "D5", "D4", "D3", "D2", "D1", "D0"], 1800, 2000)},
    {"id": "J_PWR", "name": "Power header", "pitch_mil": 100,
     "pins": _row([None, "IOREF", "RESET", "3V3", "5V", "GND", "GND", "VIN"], 1100, 100)},
    {"id": "J_AN", "name": "Analog header (A0 to A5)", "pitch_mil": 100,
     "pins": _row(["A0", "A1", "A2", "A3", "A4", "A5"], 2000, 100)},
    {"id": "J_ICSP", "name": "ICSP header (hardware SPI)", "pitch_mil": 100,
     # 2 x 3: pin 1 CIPO, 2 +5V, 3 SCK, 4 COPI, 5 RESET, 6 GND
     "pins": [{"label": "MISO", "x": 2475, "y": 1150}, {"label": "5V", "x": 2575, "y": 1150},
              {"label": "SCK", "x": 2475, "y": 1050}, {"label": "MOSI", "x": 2575, "y": 1050},
              {"label": "RESET", "x": 2475, "y": 950}, {"label": "GND", "x": 2575, "y": 950}]},
]
for h in HEADERS:
    for i, p in enumerate(h["pins"], 1):
        p["pin"] = i
        p["pad"] = f"{h['id']}.{i}"

# On-board features drawn in the board view (approximate placement, for orientation only).
FEATURES: list[dict[str, Any]] = [
    {"id": "USB", "kind": "usb", "label": "Micro-USB (native USB)", "x": -60, "y": 1330, "w": 300, "h": 300, "height_mm": 3.0},
    {"id": "JACK", "kind": "jack", "label": "DC power jack (7-12 V)", "x": -250, "y": 125, "w": 800, "h": 350, "height_mm": 11.0},
    {"id": "RESET_BTN", "kind": "button", "label": "Reset button", "x": 60, "y": 1830, "w": 240, "h": 240, "height_mm": 5.0},
    {"id": "LED_L", "kind": "led", "label": "L LED (D13)", "x": 1180, "y": 1760, "w": 60, "h": 40, "signal": "D13"},
    {"id": "LED_TX", "kind": "led", "label": "TX LED (PD5)", "x": 1180, "y": 1690, "w": 60, "h": 40},
    {"id": "LED_RX", "kind": "led", "label": "RX LED (PB0)", "x": 1180, "y": 1620, "w": 60, "h": 40},
    {"id": "LED_ON", "kind": "led", "label": "ON LED (5 V)", "x": 2350, "y": 1590, "w": 60, "h": 40},
    {"id": "MCU", "kind": "ic", "label": "ATmega32U4 (TQFP-44)", "x": 1350, "y": 800, "w": 390, "h": 390},
    {"id": "XTAL", "kind": "crystal", "label": "16 MHz crystal", "x": 1000, "y": 900, "w": 200, "h": 80},
]
# Areas a shield must keep clear (tall parts on the Leonardo underneath).
KEEPOUTS_MIL = [
    {"label": "DC jack (about 11 mm tall)", "x": 0, "y": 100, "w": 600, "h": 400},
    {"label": "Micro-USB plug clearance", "x": 0, "y": 1300, "w": 350, "h": 360},
]


def mil_to_mm(v: float) -> float:
    return round(v * MIL, 4)


def pads() -> list[dict[str, Any]]:
    """Every header position, with its signal (None for the NC pin)."""
    out = []
    for h in HEADERS:
        for p in h["pins"]:
            lab = p["label"]
            out.append({**p, "header": h["id"], "signal": LABEL_TO_SIGNAL.get(lab) if lab else None})
    return out


def symbol_ports() -> list[dict[str, Any]]:
    """Schematic symbol ports: one per valid label, grid units, power/analog left, digital right."""
    left = ["5V", "IOREF", "3V3", "VIN", "GND", "RESET", "AREF", None,
            "A0", "A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8", "A9", "A10", "A11"]
    right = [f"D{i}" for i in range(14)] + ["SDA", "SCL", None, "MISO", "MOSI", "SCK"]
    ports = []
    for col, x in ((left, -14), (right, 14)):
        for i, lab in enumerate(col):
            if lab:
                ports.append({"name": lab, "x": x, "y": -20 + 2 * i, "side": "left" if x < 0 else "right",
                              "signal": LABEL_TO_SIGNAL[lab]})
    return ports


def payload() -> dict[str, Any]:
    return {
        "id": BOARD_ID, "name": "Arduino Leonardo", "sku": "A000057", "specs": SPECS,
        "functions": FUNCTIONS, "categories": CATEGORIES, "signals": ALL_SIGNALS,
        "label_to_signal": LABEL_TO_SIGNAL, "pwm_pins": PWM_PINS, "analog_labels": ANALOG_LABELS,
        "headers": HEADERS, "pads": pads(), "outline_mil": OUTLINE_MIL, "mounting_holes_mil": MOUNTING_HOLES_MIL,
        "features": FEATURES, "keepouts_mil": KEEPOUTS_MIL, "symbol_ports": symbol_ports(),
        "status": {"pins": PIN_STATUS, "geometry": GEOMETRY_STATUS, "schematic": SCHEMATIC_STATUS},
        "sources": SOURCES, "license": LICENSE,
        "serial": {"usb": "Serial (native USB CDC, not on any header pin)", "uart": "Serial1 on D0/RX and D1/TX"},
    }
