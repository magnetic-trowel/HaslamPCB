# D. Walter brushless ESC: sensorless 3-phase BLDC motor controller for RC models

Corpus id: `d3c-brushless-esc-brushless-esc` · Source: https://github.com/PCBench/PCBench @ `dec3be75cbde` (GPL-2.0-only) · Evidence: thin

## 1. Goal
An electronic speed controller that drives a sensorless brushless DC motor from a battery, commanded by an RC PPM
pulse or I2C (e.g. from a flight controller) [B/I]. An ATmega88PA commutates three half-bridges using back-EMF zero
crossing, and measures battery voltage, current and temperature [B/I]. Success: smooth start-up and commutation at
the motor's rated current without overheating the MOSFETs [I]. The packet text describes the PCBench dataset, not
this board [S].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Battery+ / Battery- | in | motor supply | 2-4S LiPo (7-17 V) [A]; tens of A [A] | solder wire pads (2 mm) | [B] |
| Coil A/B/C | out | 3-phase motor drive | PWM at battery voltage, ~8-32 kHz [I] | solder wire pads | [B] |
| PPM | in | RC throttle | 1-2 ms pulse, 5 V | PicoBlade 3-pin | [B] |
| I2C | bidirectional | throttle / telemetry | 5 V | PicoBlade 2-pin | [B] |
| ISP | in | firmware programming | 5 V | PicoBlade 6-pin | [B] |

## 3. Power
Battery feeds the three half-bridges (6 MOSFETs driven by 3× IR2104 bootstrap drivers) and a TLE4267 5 V LDO for the
MCU and drivers (a 12 V gate supply may be derived elsewhere; IR2104 needs 10-20 V VCC) [B/I]. Current sense
(BatCurrent+) on a shunt; battery voltage divider (V_Bat); temperature sensor (T_Sense) [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Topology | 3 half-bridges, bootstrap gate drivers | [B] |
| REQ-2 | Control | ATmega88PA at 20 MHz, BEMF sensing with virtual centre | [B] |
| REQ-3 | Inputs | PPM and I2C command | [B] |

## 5. What we care about (in priority order)
1. Power stage current loops: battery bulk capacitors to each half-bridge, high di/dt; wide copper for tens of A on
   2 layers, low-inductance commutation loop [I].
2. Gate drive: IR2104 to MOSFET gates short; bootstrap capacitors at each driver [I].
3. BEMF sense dividers and the virtual centre (BEMF_Center): small analog signals taken from the switching phases;
   keep them away from gate drive and route to the comparator inputs cleanly [B/I].
4. Current shunt Kelvin sense and its filter [I].
5. MOSFET heat: spread to copper; T_Sense placed to see it [B/I].
6. 20 MHz crystal at the MCU [B].

## 6. Constraints
- Wire solder pads for battery and motor [B].

## 7. Parts
- Used by the reference board (free to change): ATmega88PA-AU, 3× IR2104, TLE4267, 6 power MOSFETs, 20 MHz crystal,
  Molex PicoBlade connectors [B].

## 8. Open questions and assumptions
- Battery voltage range and current rating [A]. Gate-driver supply (IR2104 needs ≥ 10 V) [A].
- Purpose inferred from parts and nets only [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 63.0 × 36.0 mm, 77 footprints, 50 nets; 25 resistors, 22 capacitors, 1 inductor, 6 diodes, 6
transistors; title "Brushless ESC", silk "D. Walter ESC v2.1" [B].
