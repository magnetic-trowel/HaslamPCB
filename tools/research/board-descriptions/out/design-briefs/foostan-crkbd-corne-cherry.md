# Corne Cherry v4 (hotswap): split 3x6+3 column-staggered keyboard with RP2040 per half

Corpus id: `foostan-crkbd-corne-cherry` · Source: https://github.com/foostan/crkbd @ `63366fb7f51c` (MIT AND CC-BY-4.0) · Evidence: partial

## 1. Goal
A compact split mechanical keyboard for enthusiasts: each half has 3 rows × 6 column-staggered keys plus 3 thumb keys
for Cherry MX-compatible switches in hot-swap sockets [S]. Each half carries its own RP2040 controller, USB-C, and a
TRS link to the other half [B/I]. Success: every key registers without ghosting, both halves communicate reliably,
and the board is immune to nearby phone EMI (v4 has a reported EMI bug where a half stops working) [S].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB-C | bidirectional | USB HID to host and 5 V power | USB 2.0 full speed, 90 Ω diff | USB-C receptacle | [B] |
| Inter-half link | bidirectional | serial link between halves (TX) and power | 5 V/3.3 V single-wire serial [I] | TRS 3.5 mm jack | [B] |
| Key switches | in | 21 keys per half (KEY1-21) plus extra keys (KEYEX1/2) | direct GPIO per key [B/I] | Cherry MX hot-swap sockets (1u and 1.5u) | [S/B] |
| Rotary encoder | in | optional encoder (RE0A/RE1A/REB) | 3.3 V | encoder footprint [A] | [B] |
| OLED | out | optional display | I2C [I] | 4-pin header | [B] |
| RGB LED | out | addressable LED chain (LED net) | 5 V data [I] | — | [B] |
| SWD | bidirectional | debug | 3.3 V | 3-pin header | [B] |

## 3. Power
- 5 V from USB VBUS per half; NCP1117 LDO to 3.3 V; RP2040 internal LDO makes 1.1 V core (+1V1) [B].
- TPD4E05 ESD protection on USB [B].
- Nets with an R suffix (+5VR, +3V3R, GNDR, VBUSR, +1V1R) indicate the circuit for the second half is duplicated on
  the same file (reversible/mirrored halves) [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Key layout | split, 3x6 column-staggered + 3 thumb keys per half | [S] |
| REQ-2 | Switches | Cherry MX compatible, hot-swappable | [S] |
| REQ-3 | Controller | RP2040 with 16 MB QSPI flash | [B] |
| REQ-4 | Revision | v4.1.0 | [B] |

## 5. What we care about (in priority order)
1. Mechanics: key positions on the column-stagger grid (19.05 mm key pitch), thumb cluster, hot-swap sockets and
   mounting are fixed by the case design [S/I].
2. EMI robustness: the stated v4 bug (halves stop under phone RF) points at susceptible nets: the inter-half link,
   long key and reset traces, and the RP2040 crystal and QSPI; a solid ground return and filtering on the TRS link
   and reset help [S/I].
3. RP2040 support: 12 MHz crystal, QSPI flash traces short, core 1.1 V decoupling [B/I].
4. USB 2.0 pair 90 Ω, ESD at the connector [I].

## 6. Constraints
- Keyboard outline and switch grid set by the Corne layout and case [S].
- 2-layer board [B].

## 7. Parts
- Required or named by the source: Cherry MX hot-swap sockets [S].
- Used by the reference board (free to change): RP2040, W25Q128JV, NCP1117 3.3 V LDO, TPD4E05U06, 12 MHz crystals,
  TYPE-C-31-M-13C USB-C, PJ-398/399 TRS jack [B].

## 8. Open questions and assumptions
- Whether keys are a matrix with diodes (22 diodes listed) or direct-wired [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 277.23 × 107.49 mm (both halves), 180 footprints, 158 nets; 21 switch footprints, 22 diodes;
title block "Corne rev 4.1.0" [B].
