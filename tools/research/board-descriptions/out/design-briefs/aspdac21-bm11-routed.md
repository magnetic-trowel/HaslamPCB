# ASP-DAC 2021 benchmark bm11: Feather-format nRF52 Bluetooth LE board (anonymised Adafruit design)

Corpus id: `aspdac21-bm11-routed` · Source: https://github.com/aspdac-submission-pcb-layout/PCBBenchmarks @ `4fc65cdbcfc8` (CC-BY-SA-3.0) · Evidence: thin

## 1. Goal
A routing benchmark built from an Adafruit design [S/B]. The Feather outline, NFC antenna pins, DFU/FRST and P0.xx
GPIO names indicate an Adafruit Feather nRF52 Bluefruit-class board: a Bluetooth LE microcontroller board with a USB
serial bridge and LiPo battery support [I]. Success: a working BLE Feather with programming over USB and battery
operation [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB | bidirectional | 5 V power, UART bridge (TXD/RXD, DTR) | USB 2.0 FS, 90 Ω | Micro-USB [A] | [B/I] |
| Battery | in | LiPo (VBAT) | 3.7 V | JST-PH 2-pin [A] | [B/I] |
| Feather headers | bidirectional | GPIO, SPI, I2C, UART, analog, EN, RESET | 3.3 V | 0.1" headers | [B] |
| NFC | bidirectional | NFC antenna pads | 13.56 MHz | pads | [B] |
| BLE | RF | 2.4 GHz | module antenna [A] | — | [I] |
| SWD | in | SWDIO, SWCLK, SWO | 3.3 V | pads | [B] |

## 3. Power
- VBUS 5 V or VBAT → 3.3 V regulator; LiPo charger from USB [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Form factor | Adafruit Feather | [I] |

## 5. What we care about (in priority order)
1. Radio antenna keep-out at the board end [I].
2. USB pair (USBD+/-) 90 Ω [I].
3. Regulator and charger currents [I].

## 6. Constraints
- Feather outline and header positions [I].

## 7. Parts
- Footprints are anonymised ("Adafruit" library), so parts are not identifiable [B].

## 8. Open questions and assumptions
- Exact original board and parts [A]. Upstream text describes the benchmark repository only.

## 9. Reference board (withhold for a description-only test)
2 copper layers, 50.8 × 22.86 mm, 46 footprints, 69 nets [B].
