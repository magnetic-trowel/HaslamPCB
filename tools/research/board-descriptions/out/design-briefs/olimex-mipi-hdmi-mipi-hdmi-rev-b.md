# Olimex MIPI-HDMI rev B: MIPI DSI to HDMI converter board

Corpus id: `olimex-mipi-hdmi-mipi-hdmi-rev-b` · Source: https://github.com/OLIMEX/MIPI-HDMI @ `cb1ceb0e5e27` (CERN-OHL-S-2.0) · Evidence: rich

## 1. Goal
A small adapter that takes a MIPI DSI display output from an ESP32-P4 dev kit or a Raspberry Pi over a 15-pin FPC and
drives a standard HDMI monitor [S]. Success: 1080p at 60 Hz, 8-bit HDMI 1.4 output from 1-4 DSI lanes [S].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| MIPI DSI | in | 1 clock + 1-4 data lanes (2 data lanes on the 15-pin FPC [B/I]), I2C, 3.3 V | D-PHY 1.1, 80 Mbit/s-1.5 Gbit/s per lane, 100 Ω diff, continuous clock | 15-pin 1 mm right-angle FPC (AFA07-S15FCC), RPi/ESP32-P4 pinout | [S/B] |
| HDMI out | out | TMDS 3 data + clock, DDC (HSCL/HSDA), HPD, +5V_HDMI | up to 1.485 Gbit/s per TMDS lane at 1080p60 [I]; 100 Ω diff | HDMI connector | [S/B] |
| Power | in | +3.3 V via FPC; 5 V for HDMI | — | FPC / connector | [B/I] |

## 3. Power
- 3.3 V and 5 V input [B]; 1.8 V core (VCC_1.8V) for LT8912B from an on-board regulator [B]; ME2188 boost/regulator
  to +5V for the HDMI 5 V pin [B/I]. LT8912 analog and HDMI PLL supplies filtered separately (ferrite/inductor) [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Input connector | 15-pin FPC, pin-compatible with ESP32-P4-DevKit and Raspberry Pi MIPI | [S] |
| REQ-2 | DSI receiver | 1 clock lane, 1-4 data lanes, 80 Mbit/s-1.5 Gbit/s per lane, continuous clock only | [S] |
| REQ-3 | Output | HDMI 1.4, up to 1080p60 8-bit | [S] |
| REQ-4 | Dimensions | 60 × 24 mm | [S] |

## 5. What we care about (in priority order)
1. TMDS pairs to the HDMI connector: 100 Ω differential, intra-pair skew tight, ESD (RCLAMP0524P) at the connector with
   minimal stub [B/I].
2. DSI pairs from the FPC to the LT8912B: 100 Ω differential, matched lanes up to 1.5 Gbit/s [S/I].
3. Clean analog/PLL supplies of the LT8912B, 25 MHz crystal near the chip [B/I].
4. Connector ends: FPC and HDMI on opposite edges [I].

## 6. Constraints
- Board size 60 × 24 mm [S]. Milled slots present (silk warning) [B].
- Silkscreen credits to Olimex must remain (licence condition) [S].

## 7. Parts
- Required or named by the source: none by part number; a DSI-to-HDMI 1.4 bridge [S].
- Used by the reference board (free to change): Lontium LT8912B, 3 × RCLAMP0524P, ME2188C50 5 V regulator,
  25 MHz crystal, AFA07-S15FCC 15-pin FPC connector, 4× BSS138 (DDC/HPD level shifting [I]) [B].

## 8. Open questions and assumptions
- Source of the 1.8 V rail and current draw [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 24.0 × 60.0 mm, 70 footprints, 72 nets; 16 resistors, 20 capacitors, 4 inductors [B].
