# dumptruck eMMC interposer: adapter from an eMMC BGA-153 socket/footprint to a 20-pin FFC for a flash dumper

Corpus id: `azonenberg-dumptruck-emmc-interposer` · Source: https://github.com/azonenberg/dumptruck @ `cf9f1febba63` (BSD-3-Clause) · Evidence: thin

## 1. Goal
A small adapter for "dumptruck", an FPGA-based tool that reads out flash memories [S]. This board carries an eMMC
in a 153-ball BGA footprint and brings its bus out on a 20-pin 0.5 mm FFC so the dumper can read the device under
test [B/I]. Success: the eMMC enumerates and reads reliably over the flex cable [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| eMMC bus to dumper | bidirectional | CLK, CMD, D0-D7, DS, RST_N | 1.8 V or 3.3 V I/O (VCCQ); up to 52-200 MHz depending on mode [I] | 20-pin 0.5 mm FFC | [B] |
| Supplies | in | VCC (core/flash), VCCQ (I/O), VDDI (internal regulator cap) | VCC 3.3 V, VCCQ 1.8/3.3 V [I] | through FFC | [B] |

## 3. Power
VCC and VCCQ supplied by the dumper over the FFC; VDDI is the eMMC's internal regulator output and needs only its
capacitor [B/I]. Decoupling at the BGA [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Device footprint | eMMC BGA-153 | [B] |
| REQ-2 | Host connection | 20-way 0.5 mm FFC | [B] |

## 5. What we care about (in priority order)
1. eMMC bus integrity: CLK/DS and CMD/DATA lines matched in length to each other, short, ~50 Ω; the FFC adds length
   so speed may be limited to legacy/HS modes [I].
2. Supply decoupling of VCC/VCCQ/VDDI at the BGA [I].
3. Ground return in the FFC (ground pins between signals) [I].

## 6. Constraints
- Very small strip-shaped board with mechanical mounting features [B]; FFC at one end [I].
- BGA-153 at 0.5 mm pitch needs fine trace/via rules [I].

## 7. Parts
- Used by the reference board (free to change): eMMC BGA-153 footprint, 20-way 0.5 mm FFC connector, 3 mechanical
  parts [B].

## 8. Open questions and assumptions
- Upstream text describes the main dumper, not this interposer; purpose inferred from parts and nets [A].
- Target bus speed and VCCQ level [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 33.55 × 10.5 mm, 5 footprints, 16 nets; silk "eMMC BGA-153 interposer A. Zonenberg v0.1 /
2025-04-03" [B].
