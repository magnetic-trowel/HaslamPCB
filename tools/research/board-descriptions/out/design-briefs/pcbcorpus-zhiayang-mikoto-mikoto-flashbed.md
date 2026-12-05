# mikoto flashbed: programming and GPIO test fixture for the mikoto nRF52840 Pro-Micro-footprint board

Corpus id: `pcbcorpus-zhiayang-mikoto-mikoto-flashbed` · Source: https://github.com/zhiayang/mikoto @ `86318f6c6949` (Apache-2.0) · Evidence: thin

## 1. Goal
A bench fixture for the mikoto board (an nRF52840 module in a Pro Micro footprint for keyboards) [S]: a mikoto plugs
onto it, gets programmed over SWD, and every GPIO drives an LED so a test firmware can show that all pins work [B/I].
The upstream text describes the mikoto itself, not the flashbed [S]; the fixture's purpose is inferred from its name,
the LEDs and the SWD header [I]. Success: quick flash-and-check of assembled mikoto boards [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| mikoto socket | bidirectional | all Pro Micro pins (P0.xx, P1.xx), VCC, EXT_5V, VBAT, RESET | 3.3 V logic | Pro-Micro-pin footprint | [B] |
| SWD | bidirectional | SWDIO, SWCLK, SWO, RESET, GND | 3.3 V | 1x5 right-angle header | [B] |
| Test pads ×5 | — | power and battery access | — | THT test pads | [B] |
| LEDs ×20 | out | one per GPIO | ~1-2 mA each [A] | LED + resistor | [B] |
| Reset button | in | reset | — | tact switch | [B] |

## 3. Power
Supplied through the mikoto (its USB, or EXT_5V / VBAT test pads); the fixture has no regulator [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Accept a mikoto (Pro Micro footprint) | yes | [B] |
| REQ-2 | GPIO indication | 20 LEDs | [B] |
| REQ-3 | Programming | SWD header | [B] |

## 5. What we care about (in priority order)
1. Correct pin mapping of the Pro Micro footprint to LEDs and SWD [I].
2. Total LED current within the mikoto's 3.3 V regulator budget [I].

## 6. Constraints
- Pin positions fixed by the Pro Micro footprint [I].

## 7. Parts
- Required or named by the source: none [S].
- Used by the reference board (free to change): mikoto pin footprint, 20 LEDs, 20 resistors, 1x5 header, TVBP06
  tact switch, 5 test pads [B].

## 8. Open questions and assumptions
- Whether the mikoto is soldered, socketed or held with pogo pins [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 54.0 × 41.5 mm, 48 footprints, 47 nets; silk "mikoto flashbed" [B].
