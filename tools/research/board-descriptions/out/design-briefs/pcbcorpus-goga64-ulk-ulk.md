# ULK: ultra-low-profile wireless split keyboard (Corne 42 layout, Cherry ULP switches)

Corpus id: `pcbcorpus-goga64-ulk-ulk` · Source: https://github.com/Goga64/ULK @ `32fccf4621cc` (MIT) · Evidence: rich

## 1. Goal
A very thin split keyboard with the 42-key Corne layout, built to sit on top of a laptop's own keyboard so a traveller
gets a split ergonomic layout on the go [S]. Each half runs from a small LiPo on a nice!nano-compatible nRF52840
board (ZMK, Bluetooth) [S]. Success: total thickness of a few millimetres (6.8 mm with rubber feet), reliable wireless
typing, long battery life [S].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Key switches | in | 21 per half, Cherry ULP (or Kailh PG1316S), one 1N4148W per key | matrix 4 rows × 6 cols per half | SMD ULP footprints | [S/B] |
| MCU board | — | SuperMini nRF52840 (nice!nano v2 compatible) per half | BLE 2.4 GHz | Pro Micro footprint | [S/B] |
| Battery | in | ~100 mAh 401525 LiPo per half | 3.7 V | 2-pin header pads | [S/B] |
| Power switch | in | battery on/off | — | PCM12 mini slide switch | [S/B] |
| Reset | in | reset button | — | push button | [S/B] |
| I2C (SDA/SCL) | bidirectional | optional display | 3.3 V | pads | [B] |
| USB | bidirectional | charging, flashing | via the MCU board | on MCU board | [I] |

## 3. Power
LiPo per half, charged by the nRF52840 board's charger from USB; power switch in the battery lead [S/I]. No
on-board regulator [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Layout | Corne 42 keys, split | [S] |
| REQ-2 | Switches | Cherry MX ULP or Kailh PG1316S | [S] |
| REQ-3 | Controller | SuperMini nRF52840, nice!nano compatible | [S] |
| REQ-4 | Battery | ~100 mAh 401525 LiPo or smaller | [S] |
| REQ-5 | Thickness | ~6.8 mm including 1 mm silicone strip | [S] |
| REQ-6 | Diodes | 1N4148W, SOD-123 | [S] |

## 5. What we care about (in priority order)
1. Thickness: everything must be low profile; through-hole parts are covered with Kapton on the bottom, battery fits
   the stack height [S].
2. Mechanical: 19.05 mm-class key pitch adapted to ULP keycaps (PG1316S 1U), Corne column stagger, two mirrored
   halves [S/I].
3. BLE antenna of the nRF52840 board kept clear of copper and battery [I].
4. Key matrix with one diode per key [S].

## 6. Constraints
- Two halves on one panel, right half mirrored (_r nets) [B].
- Sits on top of a laptop keyboard [S].

## 7. Parts
- Required or named by the source: Cherry ULP / Kailh PG1316S switches, 1N4148W SOD-123, SuperMini nRF52840,
  7-pin mini slide switch, 3×6×4.3 mm push button, 401525 LiPo [S].
- Used by the reference board (free to change): Pro Micro footprints ×2, PCM12SMTR switches ×2, 42 Cherry ULP SMD
  footprints, 42 diodes [B].

## 8. Open questions and assumptions
- Purpose of the 1V5 nets and GNDA (possibly the solar version's parts) [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 275.51 × 105.6 mm (both halves), 124 footprints, 90 nets; silk "ULK by GOGA_OO" [B].
