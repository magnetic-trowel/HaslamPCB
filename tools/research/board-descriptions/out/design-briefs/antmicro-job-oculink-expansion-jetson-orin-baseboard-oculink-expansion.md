# Antmicro JOB OCuLink Expansion: PCIe 4.0 x2 to OCuLink card for the Jetson Orin Baseboard

Corpus id: `antmicro-job-oculink-expansion-jetson-orin-baseboard-oculink-expansion` · Source: https://github.com/antmicro/job-oculink-expansion @ `367bbb285324` (Apache-2.0) · Evidence: partial

## 1. Goal
An expansion card for Antmicro's Jetson Orin Baseboard that brings two PCIe 4.0 lanes from the Jetson Orin NX/Nano
module out to an OCuLink connector, together with the auxiliary PCIe sideband signals, so external PCIe devices can
be cabled to the module [S]. Success: a PCIe Gen4 x2 link trains at 16 GT/s across baseboard, card, cable and remote
device [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Baseboard connector | both | PCIe x2 TX/RX, I2C, GPIO, 1V8/3V3/5V | 16 GT/s, 85 Ω | Samtec ERM8 2x40 plug (mates the baseboard's ERF8) | [S/B] |
| OCuLink | both | PCIe x2 TX/RX, refclk, PERST, CPRSNT, CWAKE, 3.3 V/5 V | 16 GT/s; 100 MHz refclk | Amphenol OCuLink x4 | [S/B] |

## 3. Power
- +3V3 and +5V from the baseboard switched/current-limited to +3V3_OCU and +5V_OCU for the cable (two TSOT23-6 load
  switches) [B/I].
- +1V8 for the sideband level shifter (MAX3373) [B].
- Redrivers PI3EQX16904 powered from 3.3 V (~0.3-0.5 W each [I]) [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Link | PCIe 4.0 ×2 | [S] |
| REQ-2 | Connector | OCuLink compliant | [S] |
| REQ-3 | Sideband | auxiliary PCIe signals provided | [S] |
| REQ-4 | Host | Antmicro Jetson Orin Baseboard expansion connector | [S] |

## 5. What we care about (in priority order)
1. PCIe Gen4 lanes: 85 Ω differential, tight intra-pair skew, TX AC-coupling caps (C.TX/C.RX nets), linear redrivers
   (PI3EQX16904) in both directions with EQ/gain/swing straps, minimal via stubs, continuous reference [B/I].
2. Reference clock pair (100 MHz HCSL, 85-100 Ω) to OCuLink [B/I].
3. Redriver configuration straps (EQ, FG, SW pins) settable by resistor options [B].
4. Sideband level translation 1.8/3.3 V for PERST, CPRSNT, CWAKE [B].
5. Cable power switching with current limit [I].

## 6. Constraints
- Board mates the baseboard's expansion connector; mechanical position set by the baseboard [S/I].

## 7. Parts
- Required or named by the source: OCuLink connector [S].
- Used by the reference board (free to change): 2× Diodes PI3EQX16904 redrivers, MAX3373 level shifter, 2× load
  switches, Amphenol G14A OCuLink x4, Samtec ERM8 2x40 [B].

## 8. Open questions and assumptions
- Whether the card is host-side only (root complex on Jetson) or also supports endpoint mode [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 38.0 × 60.0 mm, 119 footprints, 139 nets; 50 resistors, 40 capacitors; silk "JOB OCuLink Expansion
04/2025, OCuLink PCIe x2" [B].
