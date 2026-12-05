# Sensorboard programmer: tiny serial programming adapter

Corpus id: `d3a-z2amiller-sensorboard-programmer` · Source: https://github.com/PCBench/PCBench @ `dec3be75cbde` (MIT) · Evidence: thin

## 1. Goal
A very small adapter used to program or talk to a "sensorboard" over a serial link: a 6-pin FTDI-style header with
+5V, GND, RXI and TXO, and two resistors [B]. The upstream text describes only the routing dataset, so purpose is
inferred from the name and nets [I]. Success: correct pin mapping between the USB-serial cable and the target [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Serial cable side | bidirectional | +5V, GND, RXI, TXO (FTDI pin order assumed) | 5 V / 3.3 V UART | 1x6 header | [B/A] |
| Target side | bidirectional | serial and power to the sensorboard (pads or pogo pins [A]) | same | footprint not listed [A] | [A] |

## 3. Power
Passes +5V from the serial cable to the target [B]. No regulation [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Series/protection resistors on the serial lines | 2 resistors | [B/I] |

## 5. What we care about (in priority order)
1. Correct connection order only; low-speed UART, no physical concerns of note [I].

## 6. Constraints
- Very small 2-layer board [B].

## 7. Parts
- Used by the reference board (free to change): 1x6 straight header, 2 resistors [B].

## 8. Open questions and assumptions
- The other 5 footprints (8 total) are not identified in the packet; likely test pads or a second connector [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 26.03 × 18.41 mm, 8 footprints, 11 nets [B].
