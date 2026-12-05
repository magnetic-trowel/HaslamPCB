# SparkFun Qwiic 5V Boost (AP3012K): 3.3 V Qwiic to 5 V power and I2C level-shift adapter

Corpus id: `sparkfun-sparkfun-qwiic-5v-boost-ap3012k-sparkfun-qwiic-5v-boost-ap3012k` · Source: https://github.com/sparkfun/SparkFun_Qwiic_5V_Boost_AP3012K @ `2150213414cb` (CC-BY-SA-4.0) · Evidence: rich

## 1. Goal
Let a 3.3 V Qwiic (I2C) system talk to and power 5 V I2C devices, such as Sensirion SPS30/SEN54/SEN55 air-quality
sensors whose fans need 5 V [S]. The board boosts the Qwiic 3.3 V supply to 5 V and translates the I2C lines to
selectable 3.3 V or 5 V levels on through-hole pins [S]. Success: up to 100 mA at 5 V with about 90 % efficiency and
working I2C at both levels [S].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Qwiic (2) | bidirectional | 3.3 V power and I2C (pass-through daisy chain) | 3.3 V; I2C up to 400 kHz | 2 × 4-pin JST SH 1.0 mm right angle | [S/B] |
| PTH header | out/bidir | 5 V (VCC), GND, high-side SCL/SDA, SHDN | 5 V up to 100 mA; logic 3.3 V or 5 V by jumper | 1×6 0.1" pins | [S/B] |
| Power LED | out | indicator | — | 1 LED | [B] |

## 3. Power
- Input: 3.3 V from the Qwiic bus; the available current depends on what the Qwiic host can source [S].
- AP3012 boost converter (~1.5 MHz, internal switch; confirm from datasheet) to 5 V, rated 100 mA output, ~90 %
  efficiency [S/I]; Schottky rectifier, single inductor [B].
- Enable/shutdown pin (~SHDN) brought out [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Output | 5 V, up to 100 mA, ~90 % efficiency | [S] |
| REQ-2 | Input | 3.3 V from Qwiic | [S] |
| REQ-3 | I2C level | jumper-selectable 3.3 V or 5 V on the PTH pins (independent for power and logic) | [S] |
| REQ-4 | Level shifter | MOSFET (BSS138-style) bidirectional, usable for other buses such as serial | [S/B] |
| REQ-5 | Connectors | two Qwiic connectors | [S] |

## 5. What we care about (in priority order)
1. Boost converter loop: switch pin, diode and output capacitor form the high-di/dt loop at ~1.5 MHz; compact loop and
   short switch node limit EMI into the I2C lines [I].
2. Output ripple and regulation at 100 mA for the sensor fan and LEDs [S/I].
3. I2C level shifting with pull-ups on both sides; jumpers set the high-side reference [S/B].

## 6. Constraints
- SparkFun Qwiic 1" × 1" board format, Qwiic connectors on edges, PTH header row [B/I].
- Soldering required to attach a 5 V device [S].

## 7. Parts
- Required or named by the source: Diodes Inc. AP3012K boost converter, Qwiic connectors [S].
- Used by the reference board (free to change): 2 × MOSFETs for level shifting, Schottky diode, inductor, 2 capacitors [B].

## 8. Open questions and assumptions
- Inductor value and boost frequency (confirm from AP3012 datasheet) [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 25.4 × 25.4 mm, 69 footprints (many are jumpers/logos), 21 nets; 8 resistors, 2 capacitors,
1 inductor, 1 diode, 1 LED, 2 transistors [B].
