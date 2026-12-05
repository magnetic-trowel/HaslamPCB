# BB-PWR-8009: tiny synchronous buck regulator module (SY8009A)

Corpus id: `d3a-bb-pwr-8009-bb-pwr-8009-reva` · Source: https://github.com/PCBench/PCBench @ `dec3be75cbde` (Apache-2.0) · Evidence: thin

## 1. Goal
A small open-hardware power module that steps an input voltage down to a fixed output with a Silergy SY8009A buck
converter, for breadboard or embedded use [I, from the part, the "input"/"output" silk and the BB- name]. The packet
text only describes the PCBench dataset [B]. Success: stable regulated output at up to ~1 A with good efficiency [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Input | in | DC supply | 2.5-5.5 V [I, SY8009A range] | 2-pin header | [B] |
| Output | out | regulated DC (e.g. 3.3 V or 1.8 V, set by divider [A]) | up to 1 A [I] | 2-pin header | [B] |
| LED | out | power indicator | — | — | [B] |

## 3. Power
- SY8009A synchronous buck, 1.2 MHz, 1 A class [I, confirm from datasheet]; output set by a resistor divider [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Converter | SY8009A buck | [B] |
| REQ-2 | Size | very small square module | [B] |

## 5. What we care about (in priority order)
1. Buck hot loop: input cap, IC VIN/GND and switch pin; switch node short; ~1.2 MHz edges [I].
2. Feedback divider node kept away from the switch node and inductor [I].

## 6. Constraints
- Input and output headers on opposite sides (silk "input", "output") [B].

## 7. Parts
- Used by the reference board (free to change): SY8009AAAC (SOT23-5), 1 inductor, 4 capacitors, 3 resistors, 1 LED,
  2× 2-pin headers [B].

## 8. Open questions and assumptions
- Output voltage setpoint and maximum load [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 11.43 × 11.43 mm, 17 footprints, 6 nets; silk "open hardware rev.A BB-PWR-8009" [B].
