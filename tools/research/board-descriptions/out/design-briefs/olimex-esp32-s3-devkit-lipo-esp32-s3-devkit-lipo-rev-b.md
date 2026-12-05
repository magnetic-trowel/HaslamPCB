# Olimex ESP32-S3-DevKit-LiPo: ESP32-S3 module board with USB-serial, USB-OTG and LiPo charging

Corpus id: `olimex-esp32-s3-devkit-lipo-esp32-s3-devkit-lipo-rev-b` · Source: https://github.com/OLIMEX/ESP32-S3-DevKit-LiPo @ `98e62ae2b9b1` (CERN-OHL-S-2.0) · Evidence: rich

## 1. Goal
A small development board for the ESP32-S3 that can run from USB or a single-cell LiPo, with automatic switch-over,
on-board charging and measurement of battery and external power [S]. Makers and firmware developers use it on a
breadboard or in battery-powered projects [I]. Success: programs over either USB-C port, charges the battery safely,
runs from battery when USB is removed, Wi-Fi/BLE range unaffected by the board [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB-C #1 | in/bidir | 5 V supply and USB-serial (CH340X) programmer | USB 2.0 FS, 90 Ω | USB-C | [S/B] |
| USB-C #2 | bidirectional | ESP32-S3 native USB OTG / JTAG / serial | USB 2.0 FS, 90 Ω | USB-C | [S] |
| LiPo battery | in/out | single cell 3.7 V | 4.2 V charge | 2-pin battery connector | [S/B] |
| pUEXT | bidirectional | UART, I2C, SPI, 3.3 V | 3.3 V | small pitch connector | [S] |
| GPIO pin rows | bidirectional | ESP32-S3 GPIOs | 3.3 V | two 0.1 in rows | [B/I] |
| Buttons, LEDs | — | RESET, USER (GPIO0); green status, yellow charge | — | — | [S] |

## 3. Power
- Sources: USB 5 V or LiPo; automatic switch-over between them [S] (transistors/diodes on the reference [B]).
- LiPo charger BL4054B-42 linear, 4.2 V, charge current set by resistor (~100-500 mA [I]) [B].
- 3.3 V by SY8089 synchronous buck (~1.5 MHz, 2 A class [I]) from the selected source [B]; ESP32-S3 Wi-Fi peaks
  ~350-500 mA [I].
- Sense dividers: PWR_SENS (external power present) and BAT_SENS (battery voltage) into ADC pins [S/B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Module | ESP32-S3-WROOM-1-N8R8 (8 MB flash, 8 MB PSRAM) | [S] |
| REQ-2 | Programming | USB-serial on USB-C, plus native USB-OTG/JTAG USB-C | [S] |
| REQ-3 | Battery | LiPo charger, connector, automatic source switching | [S] |
| REQ-4 | Sensing | battery voltage and external-power detection to ADC | [S] |
| REQ-5 | UI | RESET, USER buttons; status and charge LEDs | [S] |
| REQ-6 | Expansion | pUEXT connector | [S] |

## 5. What we care about (in priority order)
1. RF: the WROOM-1 PCB antenna needs a copper-free keep-out and should overhang or sit at a board edge [I].
2. Buck converter hot loop and switch node (SY8089) kept compact and away from the antenna and ADC sense lines [I].
3. Charger heat: linear charger dissipates (V_USB − V_BAT) × I_charge, up to ~0.5-1 W [I].
4. USB full-speed pairs (two ports), 90 Ω, ESD at connectors [I].
5. ADC sense dividers high-impedance; filter and keep away from switching nodes [I].

## 6. Constraints
- Breadboard-friendly narrow board with pin rows on 0.1 in pitch [I].

## 7. Parts
- Required or named by the source: ESP32-S3-WROOM-1-N8R8 [S].
- Used by the reference board (free to change): CH340X, BL4054B-42TPRN, SY8089AAAC, 2× USB-C, 4 diodes, 2 transistors [B].

## 8. Open questions and assumptions
- Charge current and battery connector type [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 27.94 × 55.88 mm, 64 footprints, 71 nets; 25 resistors, 8 capacitors, 1 inductor; silk "3.7V Lipo
Battery" and GPIO labels [B].
