"""Arduino sketch (.ino) generation from the schematic's pin assignments."""
from __future__ import annotations

import re
from typing import Any, Optional

from ..schema import Design
from . import leonardo as L
from .checks import BoardReport, Use, analyze
from .parts import part

EXAMPLES = {
    "auto": "Everything wired in the schematic",
    "blink": "Blink the LEDs",
    "analog": "Read analog inputs and print them over USB Serial",
    "i2c": "Scan the I²C bus (Wire on SDA/D2, SCL/D3)",
    "hid": "USB keyboard: one keystroke per button press",
}


def pin_expr(label: str) -> str:
    """Arduino expression for a Leonardo label: D9 -> 9, A6 -> A6, SDA -> SDA, MISO -> MISO."""
    if re.fullmatch(r"D\d+", label):
        return label[1:]
    return label


def _ident(s: str) -> str:
    s = re.sub(r"[^A-Za-z0-9]+", "_", s).strip("_").upper()
    return s if s and not s[0].isdigit() else f"P_{s}"


def sketch_name(design_name: str) -> str:
    s = re.sub(r"[^A-Za-z0-9_]+", "_", design_name).strip("_") or "leonardo_sketch"
    return s if s[0].isalpha() else f"s_{s}"


def generate(design: Design, example: str = "auto", rep: Optional[BoardReport] = None, revision: Optional[int] = None) -> str:
    rep = rep or analyze(design)
    comps = {c.id: c for c in design.components}
    uses = [u for u in rep.uses if not u.explicit]
    by_role: dict[str, list[Use]] = {}
    for u in uses:
        by_role.setdefault(u.role, []).append(u)

    consts: list[tuple[str, str, str]] = []  # name, expr, comment
    seen_names: set[str] = set()

    def const(u: Use, suffix: str = "PIN") -> str:
        c = comps[u.component]
        name = _ident(f"{c.ref}_{suffix}")
        if name not in seen_names:
            seen_names.add(name)
            pdef = part(c.part) or {}
            consts.append((name, pin_expr(u.label), f"{c.ref} {pdef.get('label', '')} -> {u.label} ({L.FUNCTIONS[u.function]})"))
        return name

    leds = by_role.get("led", [])
    buttons = by_role.get("button", [])
    analogs = by_role.get("pot", []) + by_role.get("analog_sensor", [])
    i2c = [u for u in by_role.get("i2c", [])]
    servos = by_role.get("servo", [])
    want = {
        "blink": example in ("auto", "blink"), "analog": example in ("auto", "analog"),
        "i2c": example in ("auto", "i2c"), "hid": example in ("auto", "hid"), "servo": example == "auto",
    }

    inc: list[str] = []
    glob: list[str] = []
    setup: list[str] = []
    loop: list[str] = []
    notes: list[str] = []

    # ---- blink
    if want["blink"]:
        if leds:
            names = [const(u) for u in leds]
        elif example == "blink":
            names = ["LED_BUILTIN"]
            notes.append("No LED is wired in the schematic, so this blinks the on-board L LED (D13).")
        else:
            names = []
        if names:
            glob.append("const unsigned long BLINK_MS = 500;\nunsigned long lastBlink = 0;\nbool ledOn = false;")
            setup += [f"  pinMode({n}, OUTPUT);" for n in names]
            loop.append("  if (millis() - lastBlink >= BLINK_MS) {          // blink without delay()\n"
                        "    lastBlink = millis();\n    ledOn = !ledOn;\n"
                        + "".join(f"    digitalWrite({n}, ledOn ? HIGH : LOW);\n" for n in names) + "  }")

    # ---- analog
    if want["analog"]:
        items = [(const(u), comps[u.component], u) for u in analogs]
        if not items and example == "analog":
            consts.append(("ANALOG_PIN", "A0", "No analog part in the schematic; wire a sensor or potentiometer to A0"))
            items = [("ANALOG_PIN", None, None)]
        if items:
            glob.append("const unsigned long ANALOG_MS = 200;\nunsigned long lastAnalog = 0;")
            body = ["  if (millis() - lastAnalog >= ANALOG_MS) {\n    lastAnalog = millis();"]
            for n, c, u in items:
                role = (part(c.part) or {}).get("role") if c else ""
                body.append(f"    int raw{n.title().replace('_', '')} = analogRead({n});   // 0-1023 over 0-5 V (default AREF)")
                var = f"raw{n.title().replace('_', '')}"
                if role == "analog_sensor":
                    body.append(f"    float mv{var[3:]} = {var} * (5000.0 / 1023.0);\n"
                                f"    float celsius{var[3:]} = (mv{var[3:]} - 500.0) / 10.0;   // TMP36: 10 mV/°C, 500 mV at 0 °C\n"
                                f"    Serial.print(\"{c.ref} °C: \"); Serial.println(celsius{var[3:]});")
                else:
                    label = c.ref if c else "A0"
                    body.append(f"    Serial.print(\"{label}: \"); Serial.println({var});")
            body.append("  }")
            loop.append("\n".join(body))

    # ---- I2C
    if want["i2c"] and (i2c or example == "i2c"):
        inc.append("#include <Wire.h>")
        devices = []
        for c in design.components:
            pdef = part(c.part) if c.kind == "U" else None
            if pdef and pdef["role"] == "i2c" and any(u.component == c.id for u in i2c):
                devices.append((c.ref, pdef["label"], int(pdef["ratings"].get("i2c_address", 0))))
        if not i2c:
            notes.append("No I²C part is wired; the scan still runs on SDA (D2) and SCL (D3).")
        setup.append("  Wire.begin();                       // Leonardo: SDA = D2, SCL = D3")
        if devices:
            glob.append("bool i2cPresent(uint8_t addr) {\n  Wire.beginTransmission(addr);\n  return Wire.endTransmission() == 0;\n}")
            for ref_, label, addr in devices:
                setup.append(f"  Serial.print(\"{ref_} ({label}) at 0x{addr:02X}: \");\n"
                             f"  Serial.println(i2cPresent(0x{addr:02X}) ? \"found\" : \"not found\");")
        else:
            setup.append("  for (uint8_t addr = 1; addr < 127; addr++) {\n    Wire.beginTransmission(addr);\n"
                         "    if (Wire.endTransmission() == 0) { Serial.print(\"I2C device at 0x\"); Serial.println(addr, HEX); }\n  }")

    # ---- USB HID keyboard
    if want["hid"] and (buttons or example == "hid"):
        inc.append("#include <Keyboard.h>")
        if buttons:
            names = [const(u) for u in buttons]
        else:
            consts.append(("BUTTON_PIN", "7", "No button in the schematic; wire a push button between D7 and GND"))
            names = ["BUTTON_PIN"]
        glob.append("const char KEY_TO_SEND = 'a';           // change to the key you want\n"
                    "const unsigned long DEBOUNCE_MS = 25;\n"
                    f"int lastStable[{len(names)}];\nint lastRead[{len(names)}];\nunsigned long changedAt[{len(names)}];\n"
                    f"const uint8_t BUTTONS[{len(names)}] = {{{', '.join(names)}}};")
        setup.append(f"  for (int i = 0; i < {len(names)}; i++) {{\n    pinMode(BUTTONS[i], INPUT_PULLUP);   // pressed = LOW\n"
                     "    lastStable[i] = lastRead[i] = HIGH;\n    changedAt[i] = 0;\n  }\n  Keyboard.begin();")
        loop.append(f"  for (int i = 0; i < {len(names)}; i++) {{\n"
                    "    int r = digitalRead(BUTTONS[i]);\n"
                    "    if (r != lastRead[i]) { lastRead[i] = r; changedAt[i] = millis(); }\n"
                    "    if (millis() - changedAt[i] >= DEBOUNCE_MS && r != lastStable[i]) {\n"
                    "      lastStable[i] = r;\n"
                    "      if (r == LOW) Keyboard.write(KEY_TO_SEND);   // exactly one keystroke per press; holding does not repeat\n"
                    "    }\n  }")

    # ---- servo
    if want["servo"] and servos:
        inc.append("#include <Servo.h>")
        for u in servos:
            n = const(u)
            v = _ident(f"{comps[u.component].ref}_servo").lower()
            glob.append(f"Servo {v};")
            setup.append(f"  {v}.attach({n});")
        glob.append("unsigned long lastSweep = 0;\nint angle = 0, step = 2;")
        loop.append("  if (millis() - lastSweep >= 20) {\n    lastSweep = millis();\n    angle += step;\n"
                    "    if (angle <= 0 || angle >= 180) step = -step;\n"
                    + "".join(f"    {_ident(comps[u.component].ref + '_servo').lower()}.write(angle);\n" for u in servos) + "  }")

    serial1 = [u for u in rep.uses if u.function in ("uart_rx", "uart_tx")]
    if serial1:
        setup.append("  Serial1.begin(9600);                // hardware UART on D0 (RX) / D1 (TX)")

    # ---- assemble
    head = [
        f"// {design.name} — generated by Microelectronics Workbench for Arduino Leonardo (ATmega32U4, 16 MHz, 5 V)",
        f"// Example: {EXAMPLES.get(example, example)}",
        "// Pins come from the schematic. Edit freely; use Regenerate in the Firmware tab to start over.",
        "// Serial  = native USB (Serial Monitor). Serial1 = hardware UART on D0/RX and D1/TX.",
    ]
    for n in notes:
        head.append(f"// NOTE: {n}")
    if rep.uses:
        head.append("//")
        head.append("// Wiring from the schematic (part.pin -> Leonardo pin = signal, MCU port, function):")
        for u in sorted(rep.uses, key=lambda u: (u.signal, u.label)):
            c = comps[u.component]
            pdef = part(c.part) or {}
            pin_label = next((p["label"] for p in pdef.get("ports", []) if p["name"] == u.pin), u.pin)
            sig = L.SIGNAL_BY_ID[u.signal]
            alias = f" = {u.signal}" if u.label != u.signal else ""
            head.append(f"//   {c.ref}.{pin_label} -> {u.label}{alias} ({sig.get('mcu_port') or '-'}) {L.FUNCTIONS[u.function]}")
    out = head + [""]
    out += sorted(set(inc), key=inc.index)
    if inc:
        out.append("")
    if consts:
        out.append("// ---- pin assignments (from the schematic)")
        for name, expr, comment in consts:
            out.append(f"const uint8_t {name} = {expr};".ljust(36) + f"// {comment}")
        out.append("")
    out += glob + ([""] if glob else [])
    out.append("void setup() {")
    out.append("  Serial.begin(115200);")
    out.append("  unsigned long t0 = millis();\n  while (!Serial && millis() - t0 < 2000) { }   // wait briefly for the USB serial port")
    out += setup
    out.append("}")
    out.append("")
    out.append("void loop() {")
    out += loop or ["  // Nothing is wired yet. Add peripherals in the schematic and regenerate."]
    out.append("}")
    return "\n".join(out) + "\n"


def sketch_payload(design: Design, revision: Optional[int] = None) -> dict[str, Any]:
    ex = design.sketch.example if design.sketch else "auto"
    rep = analyze(design)
    generated = generate(design, ex, rep, revision)
    text = design.sketch.text if design.sketch and design.sketch.text is not None else generated
    pins = [{"constant": None, "label": u.label, "expr": pin_expr(u.label), "function": u.function,
             "component": u.component, "signal": u.signal} for u in rep.uses]
    return {"example": ex, "examples": EXAMPLES, "generated": generated, "text": text,
            "edited": bool(design.sketch and design.sketch.text is not None and design.sketch.text != generated),
            "filename": sketch_name(design.name) + ".ino", "pins": pins}
