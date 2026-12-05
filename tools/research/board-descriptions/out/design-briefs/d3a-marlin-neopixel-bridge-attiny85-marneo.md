# Marneo: ATtiny85 I2C-to-NeoPixel bridge for Marlin 3D-printer firmware

Corpus id: `d3a-marlin-neopixel-bridge-attiny85-marneo` · Source: https://github.com/PCBench/PCBench @ `dec3be75cbde` (GPL-3.0-only) · Evidence: thin

## 1. Goal
A tiny adapter from the PCBench routing dataset; the upstream text describes only the dataset [S]. From its name, parts
and silk ("BLINKMhack"), an ATtiny85 pretends to be a BlinkM I2C LED on a Marlin 3D-printer controller and drives an
addressable NeoPixel strip [B/I]. Success: printer status colours shown on the strip [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| I2C | in | commands from the printer board, power | 5 V, 100 kHz [I] | 1x4 socket | [B] |
| NEO | out | NeoPixel data (DOUT), power | 5 V, 800 kHz | 1x3 socket | [B] |

## 3. Power
- VCC (5 V [I]) from the printer board; LED strip current passes through the NEO connector [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | MCU | ATtiny85 (DIP) | [B] |

## 5. What we care about (in priority order)
1. Decoupling at the ATtiny85 and a series resistor on DOUT [I].

## 6. Constraints
- Very small board (two sockets and a DIP-8) [B].

## 7. Parts
- Used by the reference board (free to change): ATtiny85-P, 3 resistors, 2 capacitors [B].

## 8. Open questions and assumptions
- Function inferred from name and silk [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 34.8 × 18.03 mm, 8 footprints, 9 nets [B].
