# ULK: low-profile wireless split keyboard (Corne 42-key layout) to sit on a laptop keyboard

Corpus id: `pcbcorpus-goga64-ulk-ulk-4ead33` · Source: https://github.com/Goga64/ULK @ `32fccf4621cc` (MIT) · Evidence: partial

## 1. Goal
A very thin split keyboard with the Corne 42-key layout and ultra-low-profile switches (Cherry ULP or Kailh PG1316S),
meant to lie on top of a laptop's built-in keyboard for ergonomic typing on the go [S]. Each half runs from a small LiPo
through an nRF52840 SuperMini controller (nice!nano compatible, ZMK firmware) [S]. Success: thin overall stack
(about 6.8 mm with the optional rubber strip), every key reads independently, long battery life [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Key switches | in | 42 keys (21 per half), 4 rows × 6 columns per half | matrix scan | Kailh PG1316S / Cherry ULP footprints | [S/B] |
| Controller | — | SuperMini nRF52840 (Pro Micro footprint), USB-C on module | BLE 2.4 GHz | Pro Micro pinout | [S/B] |
| Battery | in | LiPo ~100 mAh (401525) per half | 3.7-4.2 V | 2-pin header | [S/B] |
| Power switch | in | battery on/off | — | 7-pin mini slide switch (PCM12) | [S/B] |
| Reset | in | reset button | — | push button | [S] |
| I2C | bidirectional | SDA/SCL for optional display/peripheral | 3.3 V | — | [B/I] |

## 3. Power
- Single-cell LiPo per half, charged by the controller module's charger via its USB-C [S/I].
- No regulators on the keyboard PCB; the controller module regulates [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Layout | Corne 42 keys, split | [S] |
| REQ-2 | Switches | Cherry ULP or Kailh PG1316S | [S] |
| REQ-3 | Diodes | 1N4148W SOD-123, one per key | [S] |
| REQ-4 | Controller | SuperMini nRF52840 (nice!nano V2 compatible) | [S] |
| REQ-5 | Battery | ~100 mAh 401525 LiPo or smaller | [S] |
| REQ-6 | Thickness | ~6.8 mm including 1 mm rubber strip | [S] |

## 5. What we care about (in priority order)
1. Mechanics: key positions on the Corne column-stagger grid at the low-profile key pitch; switch footprints fixed by
   the layout [S/I].
2. Thinness: through-hole parts on the bottom are covered with Kapton, so low bottom-side profile matters [S].
3. BLE antenna of the controller module: no copper or ground fill under/near the module antenna end [I].
4. Matrix rows/columns with per-key diodes; reversible/mirrored halves (nets with _r suffix) [B/I].

## 6. Constraints
- Two halves; the file holds both halves on one panel [B/I].
- Sits on top of a laptop keyboard [S].

## 7. Parts
- Required or named by the source: Cherry ULP or Kailh PG1316S switches, 1N4148W diodes, SuperMini nRF52840, 7-pin mini
  slide switch, 3×6×4.3 mm reset button, 401525 LiPo [S].
- Used by the reference board (free to change): PCM12SMTR slide switches [B].

## 8. Open questions and assumptions
- Whether the reference file is the original or solar variant (folder says original silkscreen, PG1316S) [B/A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 275.51 × 105.6 mm (both halves), 124 footprints, 90 nets; 42 switches, 42 diodes, 2 controller
footprints, 2 slide switches [B].
