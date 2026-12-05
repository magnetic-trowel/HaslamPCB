# BrickPico-08: Raspberry Pi Pico based 8-channel PWM LED controller for LEGO model lighting

Corpus id: `pcbcorpus-tjko-brickpico-brickpico` · Source: https://github.com/tjko/brickpico @ `25fd866a614e` (GPL-3.0-only) · Evidence: rich

## 1. Goal
A standalone smart controller that dims and schedules small LED light groups, mainly for LEGO models, though any small
load works [S]. A Raspberry Pi Pico (or Pico W for Wi-Fi, MQTT, HTTP, SSH) drives eight PWM output ports, each with its
own resettable fuse, with output voltage selectable between 5 V and 3.3 V [S]. Success: flicker-free dimming at a
programmable PWM rate, up to 200 mA per port with fault isolation per port, and plug-in connectors for common LEGO
light kits [S].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| DC input | in | board power (DC_IN) | voltage not stated (buck accepts ~4.5-18 V) | barrel jack or 2-pin 5.08 mm terminal block | [B/A] |
| USB | bidirectional | Pico USB serial console, power (VBUS) | 12 Mbit/s | on the Pico module | [S/B] |
| LED outputs (8) | out | PWM-switched LED groups | 5 V or 3.3 V, up to 200 mA each, PWM 10 Hz-100 kHz | JST SUR 0.8 mm (LEGO light kits), JST SH 1.0 mm, and 2.54 mm header | [S/B] |
| OLED | bidirectional | I2C display 128×64 or 128×128 | 3.3 V | 1×4 socket | [S/B] |
| LCD | out | SPI display | 3.3 V | 2×6 header | [B] |
| Sensors | bidirectional | I2C environmental sensors (up to 8) | 3.3 V | I2C | [S] |
| Serial | bidirectional | TTL UART console | 3.3 V | 1×3 header | [S/B] |
| Wi-Fi | RF | Pico W option | 2.4 GHz | Pico W module antenna | [S] |
| Reset | in | reset button | — | — | [B] |

## 3. Power
- DC input through reverse/ORing diodes to an AP62300 synchronous buck (~3 A, ~750 kHz class; confirm) making the LED
  output supply (LED_PWR, selectable 5 V or 3.3 V) and/or the Pico VSYS [B/I].
- Pico on-board regulator supplies 3V3 logic [I].
- Each output port: low-side or high-side MOSFET switch with a resettable PTC fuse [S/B].
- Total output current up to 8 × 200 mA = 1.6 A [S/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Channels | 8 (BrickPico-08) | [S] |
| REQ-2 | Output current | up to 200 mA per port, resettable fuse per port | [S] |
| REQ-3 | Output voltage | 5 V or 3.3 V, adjustable | [S] |
| REQ-4 | PWM frequency | 10-100 000 Hz, programmable | [S] |
| REQ-5 | MCU | Raspberry Pi Pico / Pico W | [S] |
| REQ-6 | Display | I2C OLED 128×64 or 128×128 | [S] |
| REQ-7 | Connectors | LEGO light-kit connectors and 2.54 mm headers | [S] |
| REQ-8 | PCB size | 86 × 79.5 mm (stated) | [S] |

## 5. What we care about (in priority order)
1. Output switching: 8 PWM channels at up to 100 kHz switching up to 200 mA each; MOSFET gate loops and output return
   currents back to the supply [S/I].
2. Buck converter (AP62300): hot loop and switch node compact, away from the Pico W antenna and the I2C lines [I].
3. Pico W antenna (if fitted) at a board edge without copper under it [I].
4. Per-port fusing and current paths sized for 200 mA per port and ~1.6 A total [S/I].
5. LED status indicators per port [B].

## 6. Constraints
- PCB size 86 × 79.5 mm stated [S]; the Pico mounts as a module on the board [S/B].

## 7. Parts
- Required or named by the source: Raspberry Pi Pico or Pico W; resettable fuses per port [S].
- Used by the reference board (free to change): AP62300 buck, 8 MOSFETs, JST SUR and SH connectors, Würth barrel jack,
  5.08 mm terminal block, 11 LEDs [B].

## 8. Open questions and assumptions
- DC input voltage range [A].
- Stated size 86 × 79.5 mm differs from the measured 86 × 69.5 mm outline [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 86.0 × 69.5 mm, 124 footprints, 83 nets; 23 resistors, 7 capacitors, 1 inductor, 27 diodes,
11 LEDs, 8 transistors [B].
