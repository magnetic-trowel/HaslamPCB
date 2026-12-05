# Temperature-sensor breakout: terminal-block hub joining several 3-wire sensors to one controller pin

Corpus id: `d3a-kitspace-temp-breakout` · Source: https://github.com/PCBench/PCBench @ `dec3be75cbde` (MIT; board silk states CERN-OHL-W-2.0) · Evidence: thin

## 1. Goal
A passive breakout that connects up to six three-wire sensors (power, ground, data) in parallel to one data pin of an
ESP microcontroller through a 4-pin cable connector, with one pull-up resistor on the shared data line [B/I]. The name
suggests one-wire temperature sensors such as the DS18B20 [I]. Success: robust screw-terminal wiring and a reliable
shared bus [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Sensor terminals ×6 | bidirectional | +5V, GND, data (esp_pin) | 5 V, one-wire class [A] | 3-pin 2.54 mm terminal blocks | [B] |
| Controller cable | bidirectional | +5V, GND, esp_pin | — | JST XH 4-pin | [B] |

## 3. Power
- +5V passed through from the controller connector; no regulation [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Sensor ports | 6, wired in parallel | [B] |
| REQ-2 | Data pull-up | one resistor on the shared line | [B] |

## 5. What we care about (in priority order)
1. Simple, wide power and data traces to all terminals; connector order easy to wire [I].

## 6. Constraints
- Two-layer, through-hole connectors [B].

## 7. Parts
- Used by the reference board (free to change): TE 282834-3 terminal blocks ×6, JST XH 4-pin, 1 resistor [B].

## 8. Open questions and assumptions
- Sensor type and pull-up value; data level (5 V vs 3.3 V on an ESP pin) [A]. Upstream text is the dataset README only.

## 9. Reference board (withhold for a description-only test)
2 copper layers, 45.5 × 48.5 mm, 14 footprints, 4 nets; silk credits Ihor Sobianin, CERN-OHL-W 2.0 [B].
