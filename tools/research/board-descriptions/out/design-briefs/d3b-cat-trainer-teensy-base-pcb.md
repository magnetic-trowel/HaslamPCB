# Cat Trainer Teensy base: Teensy 3.2 carrier with nRF24L01+ radio and DC motor driver

Corpus id: `d3b-cat-trainer-teensy-base-pcb` · Source: https://github.com/PCBench/PCBench @ `dec3be75cbde` (BSD-3-Clause) · Evidence: thin

## 1. Goal
A base board for a "cat trainer" device: a Teensy 3.2 controls a DC motor or actuator through a TA8428K H-bridge and
communicates wirelessly through an nRF24L01+ radio, powered from 9 V [I, from the silk text, parts and nets; the
packet text only describes the PCBench dataset]. Success: the actuator runs on command and the radio link works
[I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| +9V | in | supply | 9 V | terminal/pads [A] | [B] |
| ACC1/ACC2 | out | motor/actuator drive | ~9 V, up to ~1 A [I] | pads/terminal [A] | [B] |
| nRF24L01+ | RF | 2.4 GHz radio module | SPI to Teensy | 2x4 module socket | [B] |
| Teensy 3.2 | — | MCU module | 3.3 V logic | socket headers | [B] |

## 3. Power
- +9V in; LM7805 linear regulator to +5V (Teensy VIN), LD1117V33 to +3.3V for the radio [B].
- Linear drop from 9 V to 5 V dissipates ~4 V × load current [I].
- TA8428K H-bridge drives ACC1/ACC2 from 9 V [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | MCU | Teensy 3.2 module | [B] |
| REQ-2 | Radio | nRF24L01+ module | [B] |
| REQ-3 | Motor driver | TA8428K | [B] |

## 5. What we care about (in priority order)
1. Motor current path and H-bridge decoupling; motor noise kept off the 3.3 V radio supply [I].
2. Regulator heat (TO-220 7805) [I].
3. nRF24L01+ module antenna end clear of copper and at the board edge [I].

## 6. Constraints
- Through-hole parts (TO-220 regulators, SIP H-bridge) [B].

## 7. Parts
- Used by the reference board (free to change): Teensy 3.2, nRF24L01+ module, LM7805CT, LD1117V33, TA8428K [B].

## 8. Open questions and assumptions
- What ACC1/ACC2 drive (motor, solenoid, spray valve) and its current [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 69.85 × 52.07 mm, 28 footprints, 27 nets; 1 resistor, 7 capacitors; silk "Cat Trainer rev. 1a" [B].
