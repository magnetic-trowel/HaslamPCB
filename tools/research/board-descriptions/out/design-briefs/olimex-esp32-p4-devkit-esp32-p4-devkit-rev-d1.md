# Olimex ESP32-P4-DevKit rev D1: compact ESP32-P4 development board with Ethernet, MIPI camera and display

Corpus id: `olimex-esp32-p4-devkit-esp32-p4-devkit-rev-d1` · Source: https://github.com/OLIMEX/ESP32-P4-DevKit @ `26705d36407a` (CERN-OHL-S-2.0) · Evidence: partial

## 1. Goal
A narrow development board for Espressif's ESP32-P4 dual-core RISC-V application processor, for developers building
HMI and camera products [S/I]. It brings out the P4's MIPI DSI display and MIPI CSI camera ports (Olimex MIPI-LCD2.8
is the companion display), 10/100 Ethernet, USB, SD card and GPIO headers [S/B]. Success: the chip boots from flash,
the MIPI links and Ethernet run, and all GPIO reach the headers [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| MIPI DSI | out | display: clock + 2 data lanes | D-PHY up to ~1.5 Gbps/lane [I], 100 Ω diff | FPC connector [A] | [S/B] |
| MIPI CSI | in | camera: clock + 2 data lanes, reset/strobe | D-PHY, 100 Ω diff | FPC connector [A] | [B] |
| Ethernet | bidirectional | 10/100 via IP101GR RMII PHY | 100BASE-TX, 100 Ω diff (TD±/RD±) | RJ45 with magnetics [A] | [B] |
| USB | bidirectional | USB (P4 USB 2.0/1.1 ports, also power) | USB 2.0, 90 Ω diff; 5 V | USB connector(s) [A] | [B] |
| microSD | bidirectional | SD 4-bit, switchable supply | 3.3 V | microSD slot | [B] |
| GPIO headers | bidirectional | GPIO, SPI, I2C, UART | 3.3 V | pin headers | [B] |
| External power | in | 5 V input (PW+/PW-) | 5 V | terminal/header [A] | [B] |

## 3. Power
- 5 V from USB or external input (+5V_USB, +5VP, PW+) [B].
- TLV62585 buck (3 A, ~1.5 MHz [I]) for +3.3 V; TPS62A02 buck (2 A) for the P4 core VDD_CORE with FB/PG [B/I].
- P4 internal LDOs (ESP_LDO_VO1/VO4) supply flash/PSRAM/SD rails; +1V8, +2.5V and a separate 3.3V_PHY for Ethernet [B].
- SD card supply switched (SD1_PWR_EN) [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Processor | ESP32-P4 (QFN104), with in-package PSRAM | [S/B] |
| REQ-2 | Display support | MIPI DSI for Olimex MIPI-LCD2.8 | [S] |
| REQ-3 | Flash | 16 MB QSPI (W25Q128) | [B] |
| REQ-4 | Ethernet | 10/100 RMII PHY | [B] |

## 5. What we care about (in priority order)
1. MIPI DSI/CSI pairs: 100 Ω differential, lanes length-matched to the clock lane, continuous reference plane [I].
2. Core supply: the P4 core buck (VDD_CORE) and its feedback; low-impedance path and decoupling at the core pins;
   both bucks are the main noise sources [B/I].
3. Ethernet: RMII 50 MHz clock (50MHz_CLKO) and data short and matched; MDI pairs 100 Ω to the jack, isolation from
   logic ground (LAN_Shield) [B/I].
4. Clocks: 40 MHz main crystal, 25 MHz PHY crystal, 32.768 kHz RTC crystal close to their pins and guarded [B/I].
5. USB pairs 90 Ω [I].

## 6. Constraints
- Narrow stick form factor (about 30 mm wide) with headers along the long edges [B/I].

## 7. Parts
- Required or named by the source: ESP32-P4 [S].
- Used by the reference board (free to change): W25Q128JV, TLV62585, TPS62A02, IP101GRR, 40 MHz / 25 MHz / 32.768 kHz
  crystals [B].

## 8. Open questions and assumptions
- Exact connector types for MIPI, Ethernet and USB are not listed in the packet [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 30.0 × 72.0 mm, 168 footprints, 177 nets; 45 resistors, 64 capacitors, 4 inductors [B].
