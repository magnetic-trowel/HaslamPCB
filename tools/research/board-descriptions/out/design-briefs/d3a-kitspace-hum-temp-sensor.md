# Humidity and temperature sensor v0.2: DHT11 breakout with a 4-pin JST-XH connector

Corpus id: `d3a-kitspace-hum-temp-sensor` · Source: https://github.com/PCBench/PCBench @ `dec3be75cbde` (MIT; board silk states CERN-OHL-W-2.0) · Evidence: thin

## 1. Goal
A small sensor board that carries a DHT11 humidity/temperature sensor and connects it to a microcontroller over a
4-pin cable [B/I]. The upstream text describes only the routing dataset that contains it [S]. Success: the sensor
reads ambient air, not board heat, and the single-wire data line works over the cable [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Cable | bidirectional | +5 V, GND, DHT11 single-wire data | 5 V, ~1-2.5 mA | JST XH 4-pin vertical | [B] |
| LED | out | power indicator | — | LED | [B] |

## 3. Power
+5 V from the host connector; one decoupling capacitor at the sensor [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Sensor | DHT11 | [B] |
| REQ-2 | Data pull-up | resistor on the data line | [B/I] |

## 5. What we care about (in priority order)
1. Sensor exposure: the DHT11 should see ambient air and stay away from the LED and any warm part [I].
2. Decoupling at the sensor supply pin [I].

## 6. Constraints
- None stated [S].

## 7. Parts
- Required or named by the source: none [S].
- Used by the reference board (free to change): DHT11, JST B4B-XH-A, 2 resistors, 1 capacitor, 1 LED [B].

## 8. Open questions and assumptions
- Use of the fourth connector pin [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 48.5 × 27.5 mm, 12 footprints, 6 nets; silk "Humidity & temperature sensor v0.2", author and
CERN-OHL-W 2.0 notice [B].
