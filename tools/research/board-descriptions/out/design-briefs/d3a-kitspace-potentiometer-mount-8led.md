# Potentiometer board for 8 LED channels: panel board carrying eight potentiometers

Corpus id: `d3a-kitspace-potentiometer-mount-8led` · Source: https://github.com/PCBench/PCBench @ `dec3be75cbde` (CERN-OHL-1.2) · Evidence: thin

## 1. Goal
A small board that mounts potentiometers to set the levels of 8 LED channels, judging by its silkscreen title [B/I]. It
is likely a front-panel control board wired to a separate LED driver [I]. Success: each pot's wiper reaches the
connector with correct wiring [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Potentiometer wipers | out | 8 analog setpoints | 0 V to supply, DC | header [A] | [I] |
| Supply / GND | in | pot reference | low current | header [A] | [I] |

## 3. Power
Reference voltage across the pots from the host board; microamps to milliamps [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Channels | 8 | [B] |

## 5. What we care about (in priority order)
1. Mechanics: potentiometer positions match a front panel [I].
2. Low-noise analog wipers kept away from any switching nets [I].

## 6. Constraints
- Unknown panel layout [A].

## 7. Parts
- Used by the reference board: potentiometers and connectors (11 footprints) [B].

## 8. Open questions and assumptions
- Packet gives no part list; the part types are assumed from the title [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 80.0 × 40.0 mm, 11 footprints, 12 nets; silk "Potentiometer Board for 8 LED Channels" [B].
