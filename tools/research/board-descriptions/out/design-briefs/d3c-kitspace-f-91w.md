# F-91W replacement board ("pluto"): MSP430 watch movement for a Casio F-91W case

Corpus id: `d3c-kitspace-f-91w` · Source: https://github.com/PCBench/PCBench @ `dec3be75cbde` (GPL-3.0-only) · Evidence: thin

## 1. Goal
The packet's text describes only the PCBench dataset [S]. From the name, parts and nets this is a drop-in replacement
circuit board for the Casio F-91W digital watch: an MSP430FR6972 with a built-in LCD driver runs the original
segment LCD, reads the three case buttons, drives the buzzer and backlight LEDs, and adds an IR receiver and a
magnetometer [B/I]. Success: fits the original case and LCD, runs for months on a coin cell, keeps time [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Battery | in | coin cell (CR2016 in the original watch [I]) | ~3 V | 1-pin pads | [B/I] |
| LCD | out | F-91W segment LCD, 3 COM × 24 SEG | LCD bias from MSP430 | zebra-strip contact pads | [B] |
| Buttons | in | ALARM, LIGHT, MODE | case contact springs | 1-pin pads | [B] |
| Buzzer | out | piezo alarm | — | contact pad | [B] |
| IR receiver | in | TSOP57xxx | 38 kHz class [I] | on board | [B] |
| LEDs | out | backlight | — | 2 LEDs | [B] |
| Magnetometer | in | MAG3110 over I2C | 400 kHz | on board | [B] |

## 3. Power
- Single coin cell, ~3 V, µA average budget [I]; IR receiver and magnetometer power-switched (IR_PWR, MAG_PWR) to save
  energy [B]. 32.768 kHz crystal for timekeeping [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Fits Casio F-91W case, LCD and buttons | original mechanics | [B/I] |
| REQ-2 | MCU with LCD driver | MSP430FR6972 | [B] |
| REQ-3 | Sensors | IR receiver, 3-axis magnetometer | [B] |

## 5. What we care about (in priority order)
1. Mechanics: outline, LCD contact pads, button and buzzer contacts, battery contacts all at the original movement's
   positions [I].
2. Ultra-low leakage: high-value pull-ups and switched sensor supplies; clean surface [I].
3. 32.768 kHz crystal: short traces, guarded, away from LCD segment lines [I].
4. Magnetometer away from the buzzer, battery spring and LED current loops (magnetic interference) [I].

## 6. Constraints
- Thin board to fit the case (thickness not stated) [A].

## 7. Parts
- Used by the reference board (free to change): MSP430FR6972, TSOP57xxx, MAG3110, F-91W LCD footprint, 14 single
  pads, 3 resistors, 8 capacitors, 1 transistor [B].

## 8. Open questions and assumptions
- Board thickness and exact outline of the F-91W movement [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 30.48 × 25.4 mm, 37 footprints, 61 nets; silk "rev.1 / pluto" [B].
