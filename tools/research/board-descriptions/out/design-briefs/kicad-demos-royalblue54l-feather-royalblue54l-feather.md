# RoyalBlue54L Feather: nRF54L15 Bluetooth LE development board in Feather format with on-board debugger and PMIC

Corpus id: `kicad-demos-royalblue54l-feather-royalblue54l-feather` · Source: https://gitlab.com/kicad/code/kicad.git @ `69cafb907ebc` (CC-BY-SA-4.0) · Evidence: partial

## 1. Goal
A Feather-format development board for the Nordic nRF54L15 wireless SoC [S]. From the parts it carries an nRF54L15
module, an nRF52833 acting as on-board USB debugger/serial bridge, an nPM1300 PMIC with Li-ion charging, and SPI flash
[B/I]. Success: plug-and-debug over USB-C, battery operation with charging, Feather-compatible pinout and a working
2.4 GHz radio [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB-C | bidirectional | power, USB 2.0 to the nRF52833 debugger | 5 V; 12 Mbit/s | USB-C 16-pin | [B/I] |
| Battery | in | single-cell Li-ion/LiPo (+BATT) | 3.0-4.2 V | JST PH 2-pin | [B] |
| Feather headers | bidirectional | A0-A5, D5-D13, I2C, SPI, UART, ENABLE, VBUS, BATT | 1.8-3.3 V logic | 1×16 + 1×12 0.1" | [B] |
| Qwiic/STEMMA QT | bidirectional | I2C | 3.3 V | JST SH 4-pin | [B] |
| FPC | bidirectional | 5-pin 0.5 mm FPC (peripheral) | — | FPC connector | [B] |
| Debug | bidirectional | SWD to target or debugger | — | Tag-Connect TC2030 | [B] |
| Buttons / LEDs | in/out | 2 buttons (reset/user, ship-hold SHPHLD), 2 LEDs | — | — | [B] |
| Antenna | RF | BLE 2.4 GHz | module antenna | BM15x module | [B] |

## 3. Power
- nPM1300 PMIC: USB VBUS in, Li-ion charger, buck(s) to VDD, ship/hibernate mode via SHPHLD [B/I].
- Separate nRF52_VDD supply for the debugger MCU [B].
- TXB0106 level translator between debugger and target domains [B].
- TPD3E001 ESD on USB [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | SoC | Nordic nRF54L15 | [S] |
| REQ-2 | Form factor | Adafruit Feather | [S] |

## 5. What we care about (in priority order)
1. Module antenna at a board end, copper keep-out [I].
2. PMIC buck switch loop compact; away from the antenna and 32 MHz / 32.768 kHz crystals [I].
3. USB 2.0 pair (90 Ω) with ESD at the connector [I].
4. Two separate SWD domains (target vs debugger) through the level shifter [B].

## 6. Constraints
- Feather form factor: 0.9" wide, header rows on the long edges, USB-C on a short edge [S/I].
- KiCad demo project (pinned to KiCad 10.0.7) [S].

## 7. Parts
- Required or named by the source: nRF54L15 [S].
- Used by the reference board (free to change): BM15x nRF54L15 module, nRF52833 (debugger), nPM1300 PMIC, W25Q16JV
  flash, TXB0106, TPD3E001, 32 MHz and 32.768 kHz crystals, HRO USB-C [B].

## 8. Open questions and assumptions
- Board length 58.42 mm (2.3") exceeds the 2.0" basic Feather length; accepted as a Feather variant [B/A].

## 9. Reference board (withhold for a description-only test)
8 copper layers, 58.42 × 22.86 mm, 71 footprints, 95 nets; 8 resistors, 25 capacitors, 1 inductor, 2 LEDs; silk
"Guide at: lordsboards.com/royalblue54l" [B].
