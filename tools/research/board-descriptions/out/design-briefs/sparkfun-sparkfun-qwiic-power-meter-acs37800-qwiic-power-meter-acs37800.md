# SparkFun Qwiic Power Meter ACS37800: isolated DC voltage, current and power monitor on I2C

Corpus id: `sparkfun-sparkfun-qwiic-power-meter-acs37800-qwiic-power-meter-acs37800` · Source: https://github.com/sparkfun/SparkFun_Qwiic_Power_Meter_ACS37800 @ `083435b6da0c` (CC-BY-SA-4.0) · Evidence: rich

## 1. Goal
A breakout that measures DC voltage up to 60 V and current up to ±30 A in a power line, and reports voltage, current
and power over I2C (Qwiic) to a microcontroller [S]. Typical uses are 3D printers, drones, solar and battery systems [S].
It is for SELV (≤ 60 V DC) use only [S]. Success: the current path carries 30 A without overheating, logic is
galvanically isolated from the measured line by the Hall sensor, and readings are within the ACS37800 noise floor
(~±0.1 A RMS) [S].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| IP+ / IP- | through | measured current path | up to ±30 A | large through-hole pads (0.4 in spacing) for wire/terminal | [S/B] |
| VINP / VINN | in | measured voltage via divider | up to 60 V DC | through-hole pads | [S/B] |
| Qwiic × 2 | bidirectional | I2C and 3.3 V power | 3.3 V, 100/400 kHz | JST SH 4-pin right-angle | [S/B] |
| I2C header | bidirectional | same bus | 3.3 V | 1x4 0.1 in | [B] |
| IO0 / IO1 | out | zero-crossing and overcurrent fault | 3.3 V | pads | [S/B] |
| LED | out | power | — | — | [B] |

## 3. Power
- Logic powered by 3.3 V from Qwiic [B]; ACS37800 draws ~10 mA class [I].
- Measured line: up to 60 V, 30 A, isolated from logic inside the ACS37800 package [S].
- No dissipating shunt; the IC's internal conductor resistance (~0.6 mΩ class [I]) gives under 1 W at 30 A.

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Voltage range | up to 60 V DC (SELV only, no AC mains) | [S] |
| REQ-2 | Current range | ±30 A | [S] |
| REQ-3 | Sensor | Allegro ACS37800 Hall power monitor, reinforced isolation | [S] |
| REQ-4 | Interface | I2C via Qwiic connectors | [S] |
| REQ-5 | Extra outputs | zero-crossing and fast overcurrent fault pins | [S] |
| REQ-6 | Copper | 1 oz outer copper, HASL lead-free finish | [B] |

## 5. What we care about (in priority order)
1. High-current path IP+ to IP-: 30 A through wide copper pours on both layers to the sensor's primary pins; copper
   width and thermal rise with 1 oz copper set the limit (pour both sides, many vias) [S/I].
2. Isolation: keep the primary (60 V, high current) side copper away from the low-voltage logic side, respecting the
   package's isolation gap; no logic traces under or across the primary conductor [S/I].
3. Voltage-sense divider: high-value resistor string from VINP/VINN to the IC's voltage inputs; resistor count and
   spacing for 60 V; low leakage for accuracy [B/I].
4. Magnetic coupling: stray fields from the current path into the Hall sensor affect accuracy; current path symmetric
   at the sensor [I].
5. Qwiic standard: two connectors on opposite edges, I2C pull-ups with a cut jumper [I].

## 6. Constraints
- SparkFun Qwiic form: 1.0 × 1.5 in class board with mounting holes [I/B].
- SELV only: no mains spacing needed beyond 60 V DC [S].

## 7. Parts
- Required or named by the source: Allegro ACS37800 [S].
- Used by the reference board (free to change): 2 × JST SH Qwiic, through-hole pads for line wires [B].

## 8. Open questions and assumptions
- Divider ratio used for the voltage channel [A].
- ACS37800 variant (current range 15 A or 30 A version) [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 30.48 × 38.1 mm, 62 footprints, 22 nets; 10 resistors, 1 capacitor, 1 LED; silk "Finish: HASL Lead-Free /
Outer Copper Weight: 1oz" [B].
