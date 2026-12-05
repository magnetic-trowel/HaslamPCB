# 12 V 5 A breakout: power distribution board from a barrel jack to nine JST-XH outputs

Corpus id: `d3a-kitspace-12v5a-breakout` · Source: https://github.com/PCBench/PCBench @ `dec3be75cbde` (MIT; silk states CERN-OHL-W-2.0) · Evidence: thin

## 1. Goal
A passive splitter that takes 12 V from a barrel-jack power supply (5 A class, from the name) and distributes it to nine
2-pin JST-XH outputs for powering several modules [B/I]. The silk warns that modules drawing more than 3 A must use two
connectors in parallel [B]. Success: the full input current reaches the outputs with low drop and no copper overheating [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| DC input | in | 12 V supply | 12 V, up to 5 A [I from name] | barrel jack with switch | [B] |
| 9 outputs | out | +12V / GND | ≤ 3 A per connector (JST-XH rating) | JST XH 2-pin vertical | [B] |
| Indicator | out | power LED via resistor [A] | mA | — | [B/I] |

## 3. Power
- Single 12 V net, no conversion; one resistor (likely LED series resistor) [B/I]. No fuse or reverse protection seen [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Input | 12 V barrel jack | [B] |
| REQ-2 | Total current | 5 A | [I] |
| REQ-3 | Outputs | 9 × JST-XH, >3 A loads use two | [B] |

## 5. What we care about (in priority order)
1. Current distribution: 5 A total in +12V and GND; copper pours wide enough on both layers for low temperature rise
   with 1 oz copper (≈ 2-3 mm width per amp-class on outer layers, by IPC-2152) and low drop to the far connector [I].
2. Barrel jack rating (often 5 A) is the input limit [I].

## 6. Constraints
- Simple 2-layer, through-hole connectors [B].

## 7. Parts
- Used by the reference board (free to change): horizontal barrel jack, 9 × JST B2B-XH-A, 1 resistor [B].

## 8. Open questions and assumptions
- Whether a fuse or reverse-polarity protection is wanted [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 48.5 × 45.5 mm, 18 footprints, 3 nets; silk credits Ihor Sobianin, CERN-OHL-W-2.0, and the >3 A warning [B].
