# Olimex ESP32-C3-DevKit-Lipo: RISC-V Wi-Fi/BLE development board with USB-C and LiPo charger

Corpus id: `olimex-esp32-c3-devkit-lipo-esp32-c3-devkit-lipo-rev-d` · Source: https://github.com/OLIMEX/ESP32-C3-DevKit-Lipo @ `5d93e79d46cf` (CERN-OHL-S-2.0) · Evidence: partial

## 1. Goal
A small development board for the ESP32-C3 (RISC-V, Wi-Fi, Bluetooth 5) that can run from USB or a LiPo cell and
charges the cell from USB [S]. Programming and JTAG go over the chip's native USB [S]. A UEXT connector gives
expansion; the firmware can sense external power and measure battery voltage [S]. Success: good Wi-Fi range,
battery operation with charging, simple USB programming [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB-C | bidirectional + power | native USB (serial/JTAG), 5 V in | USB 2.0 FS, 90 Ω; 5 V ~0.5 A | USB-C (CC pull-downs) | [S/B] |
| LiPo battery | bidirectional | single cell, charged on board | 3.0-4.2 V | JST-type 2-pin (BAT1) | [S/B] |
| UEXT | bidirectional | I2C, SPI, UART, 3.3 V | 3.3 V | UEXT 10-pin | [S] |
| GPIO headers | bidirectional | ESP32-C3 GPIOs | 3.3 V | 2.54 mm rows | [B/I] |
| Wi-Fi / BLE | RF | 2.4 GHz | module PCB antenna | ESP32-C3-MINI-1 | [S/B] |
| Button, LED | in/out | user button (GPIO9 boot), user LED (GPIO8) | — | — | [B] |

## 3. Power
- Sources: +5V_USB from USB-C, or VBAT from the cell [B].
- Charger: TP4054 linear Li-ion charger (4.2 V, charge current set by resistor, up to ~500 mA) [B/I].
- Regulator: SY8089 synchronous buck (~1.5 MHz, up to 2 A class) to +3.3V from 5 V or battery [B/I].
- Sensing: battery voltage divider to GPIO1 (BAT_MEASURE), external power sense divider to GPIO5 [S/B].
- Load: ESP32-C3 Wi-Fi TX peaks ~350 mA [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | SoC | ESP32-C3 (module) | [S] |
| REQ-2 | Battery charger for LiPo | on board | [S] |
| REQ-3 | UEXT connector | present | [S] |
| REQ-4 | Battery measurement on GPIO1, external power sense on GPIO5 (ADC1, not ADC2) | — | [S] |

## 5. What we care about (in priority order)
1. Antenna: module PCB antenna needs a copper-free keep-out on all layers and the module antenna at a board edge [I].
2. Buck converter hot loop and switch node (SY8089) kept away from the antenna and ADC sense dividers [I].
3. Battery and charge path currents (~0.5 A); TP4054 dissipates (V_USB − V_BAT) × I_charge, up to ~0.5 W [I].
4. USB 2.0 FS pair (90 Ω, short) [B/I].
5. High-impedance battery/external-power dividers into ADC: keep away from switching nodes [I].

## 6. Constraints
- Compact devkit, 2 layers, breadboard-style pin rows [B/I].
- KiCad 7 design [S].

## 7. Parts
- Required or named by the source: ESP32-C3, LiPo charger, UEXT [S].
- Used by the reference board (free to change): ESP32-C3-MINI-1-N4, TP4054-42, SY8089AAAC [B].

## 8. Open questions and assumptions
- Charge current value [A].
- Pin header pitch and count (2.54 mm assumed) [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 27.94 × 38.1 mm, 61 footprints, 56 nets; 18 resistors, 7 capacitors, 1 inductor, 3 diodes; title
block "ESP32-C3-DevKit-Lipo rev D, OLIMEX Ltd." [B].
