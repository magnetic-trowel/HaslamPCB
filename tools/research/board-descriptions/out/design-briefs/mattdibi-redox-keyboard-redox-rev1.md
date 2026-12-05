# Redox rev 1.0: one half of an ergonomic split mechanical keyboard with a Pro Micro controller

Corpus id: `mattdibi-redox-keyboard-redox-rev1` · Source: https://github.com/mattdibi/redox-keyboard @ `55979e1f78d6` (MIT) · Evidence: rich

## 1. Goal
The PCB of an ergonomic split mechanical keyboard ("Reduced Ergodox"): 7x5 column-staggered layout plus a thumb
cluster with a rotated 1.25u key, running QMK on an Arduino Pro Micro [S]. The same reversible board serves both halves;
either half can be the master and either can work alone [S]. It is hand-soldered by hobbyists [S]. Success: every key
reads independently, halves talk over a TRRS cable, optional RGB underglow works [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB (on Pro Micro) | bidirectional / in | host connection and 5 V | USB 2.0 FS | Pro Micro micro-USB | [S/I] |
| Inter-half link | bidirectional | I2C (SDA/SCL) or serial, VCC, GND | 5 V logic | PJ-320A TRRS jack | [S/B] |
| Key matrix | in | 7 columns × 5 rows, 1N4148 per key | low speed | 35 MX switch positions | [S/B] |
| RGB underglow | out | optional addressable LED strip data (rgb_data) | 5 V | solder pads | [S/B] |
| Reset button | in | RST | — | momentary switch | [S/B] |

## 3. Power
- 5 V from USB via the Pro Micro; passed to the other half over the TRRS cable [I]. No regulators on this PCB [B].
- 4.7 kΩ I2C pull-ups fitted on one half only (omitted if using RGB underglow, which uses serial) [S].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Layout | 7x5 columnar stagger + thumb cluster with rotated 1.25u key | [S] |
| REQ-2 | Switches | Cherry MX style; option for Mill-Max 7305 hot-swap receptacles | [S] |
| REQ-3 | Controller | Arduino Pro Micro (right half mounted flipped vs left) | [S] |
| REQ-4 | Inter-half | PJ-320A TRRS jack | [S] |
| REQ-5 | Diodes | 1N4148 per key, through-hole | [S] |
| REQ-6 | Reversible | one PCB design for both halves | [S/I] |
| REQ-7 | Assembly | hand soldering, through-hole parts | [S] |

## 5. What we care about (in priority order)
1. Key positions: switch footprints on the Redox key grid (19.05 mm pitch, column stagger, rotated thumb keys) are fixed
   by the plate and case; they are mechanics, not placement choices [S/I].
2. Reversibility: footprints and Pro Micro header usable from either side so one PCB makes left and right [S/I].
3. Matrix routing: 12 row/column nets across a large 2-layer board; no speed or impedance concerns [I].
4. Case compatibility: mounting holes and outline match existing cases (Falbatech bamboo/PVC, 3D-printed) [S].

## 6. Constraints
- Must fit existing Redox cases and top plate; hot-swap option requires about 1 mm extra clearance [S].
- Hand-solderable through-hole parts [S].

## 7. Parts
- Required or named by the source: Arduino Pro Micro, 1N4148 diodes, PJ-320A, MX switches, 4.7 kΩ resistors [S].
- Used by the reference board (free to change): momentary reset switch [B].

## 8. Open questions and assumptions
- Whether the inter-half link uses I2C or serial (both supported in QMK) [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 162.18 × 126.49 mm, 86 footprints, 57 nets; 35 key switches, 35 diodes, 2 resistors; silk "RIGHT" [B].
