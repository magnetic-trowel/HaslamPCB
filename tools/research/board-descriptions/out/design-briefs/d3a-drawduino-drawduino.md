# Drawduino: ATtiny85 stick board with wire pads (from the PCBench routing dataset)

Corpus id: `d3a-drawduino-drawduino` · Source: https://github.com/PCBench/PCBench @ `dec3be75cbde` (Apache-2.0) · Evidence: thin

## 1. Goal
A minimal ATtiny85 board on a long, narrow outline with two solder-wire pads, likely a pencil-shaped beginner
project (Drawduino) [I, from name, parts and outline]. The packet text only describes the PCBench dataset [B].
Success: the ATtiny85 runs from the supply on the wire pads [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Wire pads ×2 | in | VCC and GND (battery or sense leads [A]) | 2.7-5.5 V | solder wire pads | [B/I] |

## 3. Power
- VCC/GND from the wire pads, decoupled at the ATtiny85; no regulator [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | MCU | ATtiny85 (DIP-8) | [B] |

## 5. What we care about (in priority order)
1. Decoupling capacitor at the ATtiny85 supply pins [I].

## 6. Constraints
- Long, narrow stick outline [B].

## 7. Parts
- Used by the reference board (free to change): ATtiny85-P, 2 resistors, 2 capacitors, 2 wire pads [B].

## 8. Open questions and assumptions
- Function of the resistors and of the pads (touch/drawing sense or power) [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 15.0 × 95.0 mm, 9 footprints, 8 nets [B].
