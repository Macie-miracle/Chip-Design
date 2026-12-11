# Arduino Leonardo design

Design with an Arduino Leonardo in two ways, from **Projects → New board project**:

| Starting point | What you get |
|---|---|
| **Arduino Leonardo module** | A ready-made Leonardo symbol. Wire LEDs, buttons, potentiometers, TMP36, I²C sensors, an I²C OLED or a servo to its header pins. The PCB tab is a shield/carrier board on the Leonardo outline with every header pad, the mounting holes and keep-outs over the DC jack and USB plug. |
| **Leonardo-compatible PCB** | An editable ATmega32U4 reference design: 16 MHz crystal and load caps, decoupling, reset button and pull-up, HWB pull-down, native USB (micro-B, 22 Ω series resistors, ESD varistors, 500 mA PTC fuse), DC jack with reverse-polarity diode, 5 V NCP1117 and 3.3 V LP2985 regulators, automatic USB/external power switching (LMV358 + FDN340P), L/TX/RX/ON LEDs, ICSP and the four R3 headers. Already placed on the Leonardo outline with no DRC errors. |

Both use the new tabs **Board**, **PCB** and **Firmware** alongside **Design** (the schematic editor).

![Board view with SDA selected](screenshots/leo-02-board-sda.png)

## One pin definition

`service/workbench/boards/leonardo.py` is the only place a Leonardo pin is defined. The board view, the schematic
symbol (`ARDUINO_LEONARDO` part), the shield footprint (`LEONARDO-SHIELD`), the reference design's MCU wiring and
headers, the wiring checks and the sketch generator all read it.

- Each **signal** (D0–D13, A0–A5, MISO/SCK/MOSI, 5V, 3V3, VIN, GND, RESET, AREF) has its ATmega32U4 port and TQFP-44
  pin, Arduino pin number, ADC channel, PWM timer, categories and **labels**. A label is a valid name for the signal
  with the functions it offers: `D4` offers digital I/O, `A6` offers analog input, both are PD4.
- **SDA = D2, SCL = D3.** The dedicated SDA/SCL header positions are extra pads on the same signals.
- **Hardware SPI** is on the ICSP header only (MISO = D14, SCK = D15, MOSI = D16).
- **Serial1** is D0/RX, D1/TX; `Serial` is native USB and on no header pin.
- **PWM**: D3, D5, D6, D9, D10, D11, D13. **Analog**: A0–A5 plus A6–A11 on D4, D6, D8, D9, D10, D12 (12 inputs).
- 5 V logic, 16 MHz, IOREF tied to 5 V.

In the schematic the symbol has one port per label (38 ports). The netlister joins the labels of one signal, so
wiring to `SDA` or `D2` lands on the same net (named after the signal, e.g. `D2`).

## Board view

Board outline, micro-USB, DC jack, reset button, L/TX/RX/ON LEDs, MCU, crystal, mounting holes, shield keep-outs and
every header pad. Click a pad (or a Leonardo port in the schematic, or a shield pad in the PCB tab) and the same
signal highlights in all three views. Filter by digital I/O, analog, PWM, UART, I²C, SPI, power and ground. The
inspector shows every alias, its functions per label, the MCU port, header positions, the net and what is connected.
Green ring: used by the design. Red ring: involved in a conflict.

## Wiring checks

Run live as you edit (Design diagnostics) and in the Board tab. Each issue names the component, the net and the pin,
and clicking it highlights them.

| Check | Example |
|---|---|
| `power_ground_short`, `rail_short` | 5V wired to GND; 5V wired to 3V3 |
| `output_conflict`, `pins_shorted`, `io_on_supply` | D5 and D6 both driving one LED; an output pin wired to GND |
| `alias_conflict`, `function_conflict` | LED (digital output) on D4 and a potentiometer (analog input) on A6 |
| `function_unsupported` | I²C SDA wired to D5 (lists the pins that offer it) |
| `voltage_mismatch`, `undervoltage` | 3.3 V-only sensor on the 5 V rail or on 5 V I²C, from the part's ratings |
| `i2c_incomplete`, `i2c_address_clash`, `serial1` | SDA without SCL, two devices at 0x76, UART use notes |

Functions are inferred from the peripheral pins (through one series resistor, so `D9 → R → LED` counts). You can
also reserve a pin in the Leonardo's inspector (**Pin function assignments**).

![D4/A6 conflict](screenshots/leo-05-conflict.png)

## Firmware

The Firmware tab shows an editable `.ino` generated from the schematic: pin constants, a wiring table
(`LED1.A -> D9 (PB5) Digital output`, `U1.SDA -> SDA = D2 (PD1) I²C SDA`), and code for what is wired. Examples:
**Blink**, **Analog input**, **I²C** (Wire on D2/D3, checks each device address) and **USB HID** (a physical button
sends exactly one keystroke per press: debounced edge detection, no auto-repeat). Once you edit it, your text is kept
and exported as is; **Regenerate** starts over.

## PCB

There was no PCB editor in the workbench before this feature; this adds a built-in 2-layer one.

- Footprints from the parts library (TQFP-44, SOIC-8, SOT-223, SOT-23(-5), 0603/0805/1206, SMA, micro-USB, DC jack,
  tact switch, headers, the shield interface). Millimetres, origin at the board's lower-left corner, +y up (the same
  frame as Gerber).
- Move (drag, 0.25 mm grid, Shift 0.05 mm), rotate (R), flip side (F), lock, delete; edit the outline by dragging
  vertices or in the table, or reset it to the Leonardo outline; draw tracks pad to pad on F.Cu/B.Cu; ratsnest.
- DRC: outline, pads off-board and edge clearance, pad-to-pad and track clearance, courtyard overlap, drill and
  annular ring, mounting-hole clearance, shield keep-outs, unplaced parts, unrouted connections (warning), and Leonardo
  headers moved off the R3 position (shield compatibility warning).
- **Gerber + drill** downloads Gerber X2 copper, mask, silkscreen and profile with Excellon PTH/NPTH drill files and a
  README. Export is refused while DRC has errors. **Verify files against layout** parses the exported files back and
  checks every pad flash, mask opening, track segment, drill hit and the outline against the layout.
- No autorouter and no copper pours. The reference board ships unrouted (127 connections); route it with the track
  tool or in a dedicated PCB tool before ordering.

![Reference PCB](screenshots/leo-07-pcb.png)

## Exports

Schematic PDF, BOM CSV and sketch `.ino` from the Design side panel, Board and Firmware tabs; Gerber + drill from the
PCB tab; the project archive as before. Save and reopen use the existing project store (schema 1.1.0; 1.0.0 designs
migrate unchanged).

## Data sources and what is verified

| Data | Source | Status |
|---|---|---|
| Pin map, aliases, PWM, analog channels, Serial1, I²C, SPI | Arduino AVR core `variants/leonardo/pins_arduino.h` (copy in `service/tests/data`, cross-checked by a test) and the [A000057 full pinout](https://docs.arduino.cc/resources/pinouts/A000057-full-pinout.pdf) | **Verified** |
| ATmega32U4 TQFP-44 pin numbers | Microchip ATmega16U4/32U4 datasheet | From the datasheet pinout |
| Board outline, header positions, mounting holes | Arduino R3 shield form factor (68.6 × 53.3 mm, 160 mil D7–D8 offset match Arduino's published data) | **Not verified against the A000057 CAD files**: the build environment could not download them. Shown as "unverified" in the UI, PDF and Gerber README. |
| Reference circuit topology and part values | Arduino Leonardo Rev3 reference design | **Not re-read from the A000057 schematic PDF** in this build. Shown as "unverified". |
| Feature positions in the board view (USB, jack, LEDs, MCU) | Approximate | For orientation only |

Before ordering boards, compare `HEADERS` and `MOUNTING_HOLES_MIL` in `leonardo.py` with the official
[CAD files](https://docs.arduino.cc/hardware/leonardo/) and the reference values with the
[schematic](https://docs.arduino.cc/resources/schematics/A000057-schematics.pdf), then change the status constants.

Arduino Leonardo is open hardware by Arduino, released under CC BY-SA 4.0. The pin map and reference design here are
derived from it and keep that licence. `pins_arduino.h` is LGPL 2.1 (Arduino AVR core).

## Tests

- `service/tests/test_leonardo.py`: pin definition vs the official core file, the three requested workflows over HTTP,
  checks, sketch examples, DRC, Gerber/drill read-back (including a tampered file), PDF and BOM.
- `ui/e2e/leonardo-ui.mjs`: the same workflows through the browser (31 checks).
