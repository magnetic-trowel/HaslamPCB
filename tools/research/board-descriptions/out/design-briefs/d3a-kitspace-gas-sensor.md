# MQ gas sensor board: MQ-135 sensor breakout with analog and comparator outputs

Corpus id: `d3a-kitspace-gas-sensor` · Source: https://github.com/PCBench/PCBench @ `dec3be75cbde` (MIT) · Evidence: thin

## 1. Goal
A breakout for an MQ-series heated metal-oxide gas sensor (MQ-135, air-quality gases such as NH3, NOx, CO2-proxy,
benzene) that gives a microcontroller an analog reading and a thresholded digital alarm [B/I]. The text in the
packet describes the PCBench dataset, not this board [S].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Power | in | +5V, GND | 5 V, ~150 mA (sensor heater ~0.8 W) [I] | 4-pin JST XH | [B] |
| A1 | out | analog sensor voltage (load-resistor divider) | 0-5 V | JST XH | [B] |
| D1 | out | comparator alarm (LM393) | open collector / 5 V logic | JST XH | [B] |
| LEDs | out | power and alarm indicators | — | 2 LEDs | [B] |

## 3. Power
5 V only; the sensor heater takes most of the current (~150 mA); LM393 and LEDs a few mA [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Sensor | MQ-135 | [B] |
| REQ-2 | Outputs | analog + comparator digital | [B] |

## 5. What we care about (in priority order)
1. Heater current and heat: the sensor body runs hot; keep the comparator and its threshold resistors away from the
   heat and give the heater path adequate copper [I].
2. Analog output: high-impedance sensor/load-resistor node; keep it away from the comparator output edges [I].
3. Comparator threshold: set by a resistor divider or trimmer (4 resistors) [B/I].

## 6. Constraints
- JST XH 4-pin connector [B].

## 7. Parts
- Used by the reference board (free to change): MQ-135 module footprint, LM393, JST XH 4-pin, 4 resistors, 1
  capacitor, 2 LEDs [B].

## 8. Open questions and assumptions
- Threshold adjustment (fixed or trimmer) [A]. Silk names "MQ gas sensor v0.2", author licence CERN-OHL-W 2.0 on silk
  while the dataset lists MIT [B].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 45.5 × 32.5 mm, 15 footprints, 7 nets [B].
