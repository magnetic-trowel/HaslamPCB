# ATtiny461 dev board: breakout of a DIP ATtiny461 with headers, LEDs and ISP

Corpus id: `d3b-attiny461breakout-attiny461devboard` · Source: https://github.com/PCBench/PCBench @ `dec3be75cbde` (LGPL-3.0-only) · Evidence: thin

## 1. Goal
A small breakout/development board for the Atmel ATtiny461 (DIP-20) that brings all port pins to two 8-pin headers,
adds power and indicator LEDs, and a 6-pin angled header for in-system programming [B/I]. Upstream text covers only
the routing dataset; purpose inferred from parts [I]. Success: breadboard-friendly access to every pin and easy
ISP programming [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| I/O headers ×2 | bidirectional | ATtiny461 port A and port B pins | VCC logic (1.8-5.5 V) | 1x8 headers | [B/I] |
| Power | in | VCC and GND | 5 V [A] | 1x2 header | [B] |
| ISP / serial | in | programming (MOSI, MISO, SCK, RESET, VCC, GND) [A] | VCC | 1x6 angled header | [B] |
| LEDs ×2 | out | power / user | ~5-10 mA | — | [B] |

## 3. Power
External VCC on a 2-pin header; decoupling capacitors at the MCU [B/I]. No regulator [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | MCU | ATtiny461 DIP | [B] |

## 5. What we care about (in priority order)
1. Decoupling at the ATtiny VCC/AVCC pins and a clean AVCC for the ADC [I].
2. Reset pull-up and ISP access [I].

## 6. Constraints
- 2-layer, through-hole friendly; header pitch 2.54 mm for breadboards [B/I].

## 7. Parts
- Used by the reference board (free to change): ATTINY461-P, headers 1x8 ×2, 1x2, 1x6 angled, 3 resistors,
  2 capacitors, 2 LEDs [B].

## 8. Open questions and assumptions
- Exact ISP pinout on the 6-pin header (FTDI serial vs AVR ISP) [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 24.13 × 33.02 mm, 12 footprints, 20 nets [B].
