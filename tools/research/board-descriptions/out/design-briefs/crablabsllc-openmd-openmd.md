# OpenMD: 3-phase GaN motor driver power stage, 7-80 V, 70 A

Corpus id: `crablabsllc-openmd-openmd` · Source: https://github.com/CrabLabsLLC/OpenMD @ `eb1391f8835d` (CERN-OHL-W-2.0) · Evidence: rich

## 1. Goal
An open-source, general-purpose motor driver power stage using GaN transistors, for brushless/3-phase motors in
robotics and vehicles [S/I]. An external controller supplies six gate commands and reads back phase currents,
voltages and driver temperature over two small connectors [B/I]. Success: 70 A phase current from a 7-80 V bus at
50-150 kHz PWM, up to ~4 kW, with enough cooling [S].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| DC bus V+ / GND | power in | motor supply | 7-80 V, up to ~70 A | high-current through-hole terminals | [S/B] |
| Phases A, B, C | power out | motor windings | 70 A, PWM 50-150 kHz | high-current through-hole terminals | [S/B] |
| Digital | in | six PWM inputs (AH/AL, BH/BL, CH/CL), ENABLE | logic level | JST SH 8-pin | [B] |
| Analog | out | three phase currents, phase and bus voltages, driver temperature | 0-3.3 V [A] | JST SH 12-pin | [B] |

## 3. Power
- Bus 7-80 V [S].
- Gate-drive supply V_DRV from an LM5164 synchronous buck (100 V input, ~1 A) off the bus [B/I]; analog supply V_ANA
  for the amplifiers [B].
- Three LM1205 half-bridge GaN drivers with bootstrap supplies for the high side [B/I].
- Power stage: six GaN FETs in three half-bridges [S/B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Bus voltage | 7-80 V | [S] |
| REQ-2 | Current | 70 A | [S] |
| REQ-3 | Power | up to ~4 kW theoretical | [S] |
| REQ-4 | Switching frequency | 50-150 kHz | [S] |
| REQ-5 | Switch technology | GaN | [S] |
| REQ-6 | Sensing | per-phase current (INA241), phase and bus voltage, driver temperature | [B] |

## 5. What we care about (in priority order)
1. Half-bridge commutation loops: GaN edges of a few ns at up to 80 V; each bridge's loop (bus capacitor, high FET,
   low FET, return) must be minimal, ideally a vertical loop over an adjacent ground layer, to limit overshoot and
   ringing [I].
2. Gate loops: LM1205 driver to GaN gate and source return, with separate Kelvin source returns; gate loops small and
   isolated from power loops [I].
3. High-current copper: 70 A through bus, FETs, shunts and phase terminals; I²R and current crowding at terminal and
   FET pads, multiple layers in parallel [S/I].
4. Heat: FET conduction and switching losses (tens of watts at full power) leave through the board to a heatsink;
   driver temperature is sensed (DRV_TEMP_SENSE) [B/I].
5. Current sense: INA241 amplifiers on per-phase shunts see full common-mode swing at switching frequency; Kelvin sense
   to the shunt, symmetric pair, away from switch nodes [B/I].
6. Voltage spacing: 80 V bus to logic, per IPC table [I].
7. LM5164 auxiliary buck: its switch node (SW) and hot loop kept off the analog outputs [B/I].

## 6. Constraints
- Board is a power stage only; controller is external via the two JST SH connectors [B/I].
- Ratings assume sufficient cooling and stable supply [S].

## 7. Parts
- Required or named by the source: GaN power transistors [S].
- Used by the reference board (free to change): 3x TI LM1205 half-bridge GaN drivers, 3x INA241A2 current-sense
  amplifiers, 3x OPA310 op-amps, LM5164 buck, ~123 capacitors (bus bulk and decoupling) [B].

## 8. Open questions and assumptions
- GaN FET part and R_DS(on); shunt values [A].
- Heatsink attachment (top or bottom side) [A].
- Dead time and gate-drive voltage [A].

## 9. Reference board (withhold for a description-only test)
8 copper layers, 72.0 × 50.0 mm, 220 footprints, 70 nets; 39 resistors, 123 capacitors, 1 inductor, 17 diodes,
6 transistors [B].
