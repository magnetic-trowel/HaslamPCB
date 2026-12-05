# ESPHome XIAO Base: XIAO carrier with OLED, three buttons and an expansion header

Corpus id: `pcbcorpus-0rax-esphome-xiao-base-pcb` · Source: https://github.com/0rax/esphome-xiao-base @ `78860abf7bdc` (CERN-OHL-S-2.0) · Evidence: rich

## 1. Goal
A small base board for building ESPHome sensors and controls around a Seeed XIAO module (e.g. XIAO ESP32C6 or S3)
[S]. It carries a small I2C OLED, three push buttons and a back-side header exposing I2C, UART and SPI [S]. Success:
plug in a XIAO and display, flash ESPHome, and attach sensors through the header [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| XIAO module | bidirectional | MCU with USB-C power | 3.3 V logic, 5 V from USB | XIAO castellated/pin footprint, front side | [S/B] |
| OLED | out | SSD1306 128×32 0.91 in (or other) on I2C | 3.3 V | 1x4 header (double-stacked for clearance) | [S/B] |
| Buttons ×3 | in | BTN1-3 | 3.3 V | 6 mm tactile, extended stem | [S/B] |
| Expansion header | bidirectional | I2C, UART, SPI, 3.3 V, 5 V, GND | 3.3 V logic | 2x6 2.54 mm on the back | [S/B] |

## 3. Power
- From the XIAO's USB-C (+5 V) and its 3.3 V regulator [B/I]; optional battery on the XIAO's underside pads [S].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Module | Seeed XIAO family | [S] |
| REQ-2 | UI | OLED display, three switches | [S] |
| REQ-3 | Expansion | I2C, UART, SPI header on back | [S] |
| REQ-4 | Battery access | cut-out under the XIAO for its battery pads | [S] |
| REQ-5 | Size / fab | 40 × 30 mm, 2 layers, 1 oz, 1.2 or 1.6 mm FR4, tented vias, min via hole 0.3 mm | [S] |

## 5. What we care about (in priority order)
1. Mechanics: XIAO, OLED and buttons on the front with clearance (stacked header, long-stem switches); header on the
   back; cut-out under the module [S].
2. Wi-Fi antenna of the XIAO (on-module or external U.FL) unobstructed by copper and the display [I].
3. Simple 3.3 V signal routing on two layers [I].

## 6. Constraints
- 40 × 30 mm, 2 layers, 1 oz copper, 1.2/1.6 mm, JLCPCB-compatible rules, min via 0.3 mm [S].

## 7. Parts
- Required or named by the source: XIAO module, OLED display, three switches [S].
- Used by the reference board (free to change): SSD1306 0.91 in OLED footprint, 6 mm tactile switches, 2x6 header [B].

## 8. Open questions and assumptions
- None significant.

## 9. Reference board (withhold for a description-only test)
2 copper layers, 40.0 × 30.0 mm, 10 footprints, 14 nets [B].
