# CH552G dev board: breadboard-friendly breakout for the CH552G USB microcontroller

Corpus id: `pcbcorpus-blueokiris-ch552g-dev-board-ch552g-dev-board` · Source: https://github.com/blueOkiris/ch552g-dev-board @ `011213b2495a` (GPL-3.0-only) · Evidence: partial

## 1. Goal
A minimal breakout that puts the WCH CH552G 8051 microcontroller (built-in USB, factory USB bootloader, no
programmer needed) on a breadboard for prototyping [S]. Success: plugs into a breadboard, programs over USB, all
GPIO reachable with a pin-function legend on the silkscreen [S/B].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB | bidirectional | programming and USB device | USB 2.0 FS 12 Mb/s; VBUS 5 V | USB connector or pins (USB_DP/DM) [A] | [B] |
| GPIO P1.1, P1.4-P1.7, P3.0-P3.4 | bidirectional | timers, ADC, SPI, UART, PWM, INT | 3.3 or 5 V | breadboard pin rows | [B] |
| Power pins | in/out | VCC/VBUS 5 V, 3V3 | — | pin rows | [B] |

## 3. Power
5 V from USB or the VCC pin; the CH552G's internal 3.3 V regulator output (V33) needs its decoupling capacitor;
two capacitors total [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | MCU | CH552G | [S] |
| REQ-2 | Form | breadboard-compatible | [S] |
| REQ-3 | Programming | over USB, no external programmer | [S] |

## 5. What we care about (in priority order)
1. USB D+/D- short and paired from connector to the chip [I].
2. Decoupling at VCC and V33 pins [I].
3. Pin rows on a 0.1" grid at breadboard spacing [S/I].

## 6. Constraints
- Breadboard pin pitch and row spacing [S]. Silkscreen pin-function table [B].

## 7. Parts
- Required or named by the source: CH552G [S].
- Used by the reference board (free to change): 2 capacitors, pin headers [B].

## 8. Open questions and assumptions
- USB connector type is not listed among parts (may be pins or an edge plug) [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 55.88 × 50.8 mm, 9 footprints, 17 nets; silk pin-function table, "Created by Dylan Turner /
Poly-Math Studio" [B].
