# Longboi: 4-lane AFC (filament changer) controller for the BoxTurtle, STM32H723 with CAN/USB

Corpus id: `kungfupancake-longboi-longboi` · Source: https://github.com/KungfuPancake/longboi @ `bf7c915679c4` (Apache-2.0) · Evidence: partial

## 1. Goal
Control a BoxTurtle automated filament changer (multi-material add-on for Klipper 3D printers): drive each lane's
extruder stepper and respooler motor, read the lane sensors, run LEDs, a PWM fan and an optional filament-dryer
heater [S/B]. The board sits behind the full width of the BoxTurtle front panel so every lane gets a short,
equal-length cable [S]. It is controlled over USB or CAN, and CAN boards daisy-chain for 8, 12 or more lanes [S].
Success: tidy wiring, reliable steppers and DC motors at 24 V, safe fused heater output, JLCPCB-assemblable [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| 24 V + CAN in/out | both | power and CAN bus, daisy-chained | 24 V; CAN up to 1 Mbit/s, 120 Ω | 2× Molex Micro-Fit 3.0 2x2 | [S/B] |
| USB | both | Klipper host link | USB 2.0 FS | USB-C and JST-PH 4-pin | [S/B] |
| Stepper outputs ×4 | out | extruder lane motors (TMC2209, UART config, DIAG) | 24 V, up to ~1.5-2 A RMS [I] | JST XH 4-pin | [B] |
| DC motor outputs ×4 | out | respooler motors (DRV8837 H-bridges) | low voltage DC motor, ~1 A [I] | JST XH 2-pin | [B/I] |
| Lane switches ×16 | in | filament/lane sensors SW1-16 | 3.3 V with pull-ups | JST XH 3-pin | [B] |
| RGB LEDs | out | addressable LED chains RGB1-5 (buffered to 5 V) | 5 V data | JST XH 3-pin | [B] |
| Heater / fan outputs OUT1-3 | out | dryer heater, PWM fan | 24 V, heater fused (4 A suggested) | Micro-Fit / XH | [S/B] |
| Thermistor TH0 | in | dryer temperature | analog | JST XH 2-pin | [B] |
| I2C5, buttons, SWD | both | expansion; reset/boot; debug | 3.3 V | headers, test pads | [B] |

## 3. Power
- 24 V input; fuse holder (2410/1808 fuse, 4 A as starting value, scaled to the heater) on the heater path [S].
- TPS56637 synchronous buck 24 V to 5 V (6 A class, ~500 kHz [I]) for LEDs and logic; ME6211 LDO to 3.3 V [B].
- TPS2116 power mux selects 5 V from USB VBUS or from the buck, so the MCU can be flashed with USB only [S/B].
- Stepper drivers run from 24 V directly [I]; DC motor drivers DRV8837 (≤11 V motor supply) from 5 V [B/I].
- SMF05 ESD on USB/CAN [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | MCU | STM32H723 | [S] |
| REQ-2 | Host link | CAN or USB, CAN daisy-chainable | [S] |
| REQ-3 | Lanes | 4 per board (stepper + respooler each) | [B] |
| REQ-4 | Fan | PWM controlled | [S] |
| REQ-5 | Heater | optional dryer heater, fused | [S] |
| REQ-6 | Mechanics | full width behind the BoxTurtle front panel; 7 M3 mounting points | [S] |
| REQ-7 | Fab | JLCPCB assembly; through-hole connectors hand soldered | [S] |

## 5. What we care about (in priority order)
1. 24 V buck converter hot loop and switch node (SW): fast edges at 24 V input, 5 V at several A; away from the MCU
   crystal and CAN [B/I].
2. Stepper driver heat: TMC2209 dissipates ~1 W at 1.5 A through its exposed pad; spread copper and vias, keep the
   drivers' heat apart [I].
3. Motor current loops: driver supply decoupling and sense resistors per TMC2209 (low-ohm, Kelvin) [I].
4. Heater current: fused 24 V path at several A with wide copper [S/I].
5. CAN bus pair (120 Ω, termination option) through the board between the two Micro-Fit connectors; USB FS pair [I].
6. Long, thin board (358 mm outline in the reference): ground return continuity along the length [I].
7. 25 MHz crystal for the MCU [B].

## 6. Constraints
- Board spans the BoxTurtle front panel width and mounts to a printed skirt with 7 M3 screws [S].
- Connectors per lane along the edge facing the lanes [S/I].
- JLCPCB-tested production files, ENIG recommended [S].

## 7. Parts
- Required or named by the source: STM32H723 [S].
- Used by the reference board (free to change): 4× TMC2209, 4× DRV8837, TPS56637, ME6211C33, TPS2116, TCAN332G,
  2× SN74LVC245A, 6× 74LVC1G126, 2× SMF05C, 25 MHz crystal, JST XH and Molex Micro-Fit connectors [B].

## 8. Open questions and assumptions
- Stepper current per lane and motor type [A].
- Heater power and whether OUT1-3 are MOSFET low-side switches [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 358.0 × 40.0 mm, 297 footprints, 258 nets; 109 resistors, 81 capacitors, 1 inductor, 3 diodes,
23 LEDs, 3 transistors [B].
