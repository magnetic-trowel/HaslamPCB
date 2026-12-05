# moteus c1: 38 mm brushless motor servo controller with FOC, CAN-FD and on-board encoder

Corpus id: `mjbots-moteus-moteus-c1` · Source: https://github.com/mjbots/moteus @ `8f747f4ac448` (Apache-2.0) · Evidence: rich

## 1. Goal
A compact brushless (BLDC/PMSM) motor controller that turns a motor into a closed-loop servo actuator for robots
(legged robots, arms) [S]. It is mounted directly on the back of the motor, reads the rotor angle with an on-board
magnetic encoder, runs field-oriented control on an STM32G4 and takes commands over CAN-FD [S/B]. Success: drives
5 A phase current uncooled, 14 A cooled, 20 A peak, from 10-51 V, at up to 250 W peak, in a 38 × 38 mm, 8.9 g
package [S].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| DC input V+/GND | in | motor supply | 10-51 V, 250 W peak (@28 V) | XT30PW-M right-angle | [S/B] |
| Motor phases A/B/C | out | 3-phase PWM | up to 20 A peak, 14 A cooled per phase | 3 solder/screw pads (M2.5 style) | [S/B] |
| CAN-FD | bidirectional | command bus | 5 Mbit/s data phase, 120 Ω diff | header / pads | [S/B] |
| AUX1, AUX2 | bidirectional | auxiliary encoders, I2C, SPI, UART, hall, GPIO | 3.3 V logic, selectable I2C pull-ups | small connectors | [B] |
| Motor temperature | in | thermistor | analog | via AUX | [B] |
| SWD | bidirectional | programming | 3.3 V | pads/header | [B] |
| LEDs | out | status | — | 2 LEDs | [B] |

## 3. Power
- Input 10-51 V DC directly to the 3-phase bridge (V+) [S].
- Logic supply: MAX15062 synchronous step-down (up to 60 V in, ~300 mA) to +5 V, then TLV70233 LDO to 3.3 V
  (+3V) [B/I]. Confirm MAX15062 f_sw (fixed ~500 kHz class) [I].
- Gate driver DRV8323S: integrated buck/charge pump for gate drive, three half-bridge drivers, three current-sense
  amplifiers, SPI configuration [B/I].
- Power stage: six N-channel MOSFETs (3 half-bridges) [B].
- Protection: driver over-current/fault reporting; reverse-polarity protection not evident [B/A].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Input voltage | 10-51 V | [S] |
| REQ-2 | Peak electrical power | 250 W at 28 V | [S] |
| REQ-3 | Phase current | 5 A uncooled, 14 A cooled, 20 A peak | [S] |
| REQ-4 | Size and mass | 38 × 38 × 9 mm, 8.9 g | [S] |
| REQ-5 | Communications | CAN-FD, 5 Mbit/s | [S] |
| REQ-6 | MCU | STM32G4 (STM32G474) | [S/B] |
| REQ-7 | Control rate / PWM | 15-30 kHz control, 15-60 kHz PWM (stated for the family) | [S] |
| REQ-8 | Rotor position | on-board AS5047P magnetic encoder, centred on the motor shaft magnet | [B/I] |

## 5. What we care about (in priority order)
1. Power-stage commutation loops: each half-bridge switches up to 51 V at 15-60 kHz with fast edges; the loop
   V+ → high-side FET → low-side FET → GNDPWR and its bulk/ceramic capacitors sets ringing and EMI; phase current
   up to 20 A peak sets copper width [S/I].
2. Heat: six MOSFETs dissipate conduction and switching loss; rated current depends on cooling, so the FETs must
   couple to the board copper / housing; FET temperature is measured (VTEMP_FET) [S/B].
3. Current sensing: three low-side shunts into the DRV8323 amplifiers (CUR1-3, filtered FCUR1-3 to ADC); Kelvin
   sense pairs, mV-level signals next to the switched power path; grounding of GND vs GNDPWR [B/I].
4. Gate drive: GHx/GLx and switch-node returns per phase are short, high-di/dt loops [B/I].
5. Encoder: AS5047P must sit on the motor axis and away from current-carrying copper whose magnetic field disturbs
   it [I].
6. Logic buck: 10-51 V to 5 V converter's switch node versus the ADC and encoder [I].
7. CAN-FD at 5 Mbit/s: 120 Ω differential pair with TCAN1057 transceiver [S/B].

## 6. Constraints
- 38 × 38 mm board mounting to the motor with fixed mounting holes; total height 9 mm [S].
- Small mass target (8.9 g) [S].
- Mounting ground (MOUNT_GND) kept separate from GND [B].

## 7. Parts
- Required or named by the source: STM32G4 MCU, CAN-FD [S].
- Used by the reference board (free to change): STM32G474CEU6, DRV8323SRTA, AS5047P, TCAN1057A-Q1, MAX15062,
  TLV70233, 6 MOSFETs, XT30PW-M, 3 phase terminals [B].

## 8. Open questions and assumptions
- MOSFET part and R_DS(on); shunt values [A].
- Bulk capacitance on V+ and its ripple-current rating [A].
- Exact AUX connector types [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 38.0 × 38.0 mm, 125 footprints, 100 nets; 30 resistors, 49 capacitors, 1 inductor, 6 diodes,
2 LEDs, 6 transistors [B].
