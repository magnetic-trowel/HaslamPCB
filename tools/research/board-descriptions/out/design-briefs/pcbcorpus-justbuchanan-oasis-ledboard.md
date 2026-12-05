# Oasis terrarium LED board: high-power LED string for a smart terrarium's grow light

Corpus id: `pcbcorpus-justbuchanan-oasis-ledboard` · Source: https://github.com/justbuchanan/oasis @ `3462f162f80e` (Apache-2.0) · Evidence: partial

## 1. Goal
The lighting board of Oasis, an open-source 3D-printed smart terrarium for humidity-loving plants [S]. It carries the
high-power LEDs that light the plants and is driven from the terrarium's main controller through a two-wire
cable [S/B]. Success: even light over the plants and LED temperatures low enough in a humid enclosure [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| LED supply | in | led_P, led_N from a current-controlled driver on the main board | series string voltage ~5 × 3 V ≈ 15 V; current [A] (hundreds of mA) | 2-pin SMT wire-to-board | [B/I] |

## 3. Power
- Five high-power LEDs in series between led_P and led_N, no on-board regulation [B/I]. Dissipation a few watts [A].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Light source | high-power LEDs | [S] |
| REQ-2 | LED count | 5 in series | [B] |
| REQ-3 | Fit | lid of an ~8 in diameter terrarium | [S/I] |

## 5. What we care about (in priority order)
1. Heat spreading: several watts in five LEDs on FR4; large copper areas under each thermal pad [I].
2. Even light distribution across the round terrarium [I].

## 6. Constraints
- Outline and mounting fixed by the 3D-printed terrarium lid [I]. Two-layer FR4 [B].

## 7. Parts
- Used by the reference board (free to change): 5 LEDs, one 2-pin SMT connector [B].

## 8. Open questions and assumptions
- LED part, drive current and driver location [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 140.0 × 140.0 mm, 11 footprints, 11 nets; silk "Terrarium LED Board v0.3" [B].
