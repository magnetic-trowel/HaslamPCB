# StarSync Trackers reset switch: tiny 5 V switch/sensor board (inferred)

Corpus id: `d3a-starsynctrackers-reset-switch` · Source: https://github.com/PCBench/PCBench @ `dec3be75cbde` (LGPL-2.1-only) · Evidence: thin

## 1. Goal
The packet's text describes only the PCBench routing dataset [S]; the board name says it is the reset switch of the
StarSync Trackers project (a motorised star tracker for astrophotography [I]). Inferred: a small board that senses
the tracker's end-of-travel/reset position and reports it on a 4-pad connector, with two transistors and four
resistors forming a switch or sensor interface on 5 V [B/I]. Success: a clean digital reset signal to the tracker
controller [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| 4-pad connector | bidirectional | +5 V, GND, signal(s) | 5 V logic, mA | SMD 4-pad | [B] |

## 3. Power
- +5 V from the host controller; a few mA [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Supply | +5 V | [B] |

## 5. What we care about (in priority order)
1. Mechanics: small board positioned where the tracker reaches its reset point [I].
2. Signal robustness: pull-ups/transistor buffer so the signal is clean over a cable [I].

## 6. Constraints
- Small size; mounting not stated [A].

## 7. Parts
- Used by the reference board (free to change): 4-pad SMD connector, 4 resistors, 2 transistors [B].

## 8. Open questions and assumptions
- Sensing element (switch, phototransistor or Hall) is unknown [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 15.24 × 24.77 mm, 9 footprints, 7 nets [B].
