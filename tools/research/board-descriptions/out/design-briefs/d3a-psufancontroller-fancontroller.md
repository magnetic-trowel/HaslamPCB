# PSU fan controller: ATtiny85 temperature-controlled fan driver

Corpus id: `d3a-psufancontroller-fancontroller` · Source: https://github.com/PCBench/PCBench @ `dec3be75cbde` (GPL-3.0-only) · Evidence: thin

## 1. Goal
A small board from the PCBench routing dataset; the upstream text describes only the dataset [S]. From its name and
parts, an ATtiny85 reads a DS18B20 temperature sensor and switches or PWM-drives a power-supply cooling fan through a
transistor, with a status LED [B/I]. Success: fan speed follows temperature [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| PWR | in | supply | 5-12 V [A] | 1x2 header | [B] |
| DS18B20 | in | 1-Wire temperature sensor | 5 V [I] | 1x3 header | [B] |
| Fan | out | low-side switched fan | 12 V, ~0.1-0.5 A [A] | 1x2 header | [B] |
| LED | out | status LED | — | 1x2 header | [B] |

## 3. Power
- Single VCC rail; no regulator listed, so supply is likely 5 V or the fan voltage feeds only the fan [B/A].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | MCU | ATtiny85 (DIP) | [B] |

## 5. What we care about (in priority order)
1. Fan switching path: transistor and fan return current kept off the MCU ground; flyback handling for the fan [I].
2. 1-Wire pull-up on the sensor line [I].

## 6. Constraints
- Through-hole headers [B].

## 7. Parts
- Used by the reference board (free to change): ATtiny85-20PU, 1 transistor, 4 resistors, 2 capacitors [B].

## 8. Open questions and assumptions
- Supply and fan voltage [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 43.22 × 25.55 mm, 12 footprints, 10 nets [B].
