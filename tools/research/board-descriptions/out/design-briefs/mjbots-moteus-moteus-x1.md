# moteus-x1: high-power brushless servo motor controller with CAN-FD

Corpus id: `mjbots-moteus-moteus-x1` · Source: https://github.com/mjbots/moteus @ `8f747f4ac448` (Apache-2.0) · Evidence: rich

## 1. Goal
A field-oriented brushless motor controller for robot actuators: it drives a three-phase BLDC/PMSM motor from a DC
bus, reads an on-board magnetic rotor encoder, and is commanded over CAN-FD [S/B]. The x1 is the largest variant:
10-54 V input, 1 kW peak at 36 V, 25 A uncooled / 62 A cooled / 120 A peak phase current, 56 × 56 mm [S]. Success:
deliver rated phase current without overheating, accurate phase current sensing for torque control, reliable
CAN-FD, and the stated mass/size [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| DC power in (V+) | in | motor bus | 10-54 V; up to ~30 A average at 1 kW/36 V [I] | XT30 right-angle | [S/B] |
| Motor phases MOTOR1-3 | out | three-phase PWM | bus voltage, 120 A peak, 62 A cooled | solder pads / M2.5 lugs | [S/B] |
| CAN-FD | bidirectional | command bus | 5 Mbit/s, 120 Ω diff | JST GH | [S/B] |
| RS-422 | bidirectional | auxiliary differential serial | — | aux connector | [B] |
| AUX1 / AUX2 | bidirectional | encoder/sensor ports (SPI, I2C, UART, hall), with I2C pull-ups | 3.3 V; 5 V supply out | JST/pin | [B] |
| Motor temperature | in | VTEMP_MOT thermistor | analog | aux | [B] |
| SWD | in | programming | 3.3 V | header | [B] |

## 3. Power
- Input: 10-54 V DC bus [S].
- Gate drive: DRV8353S (100 V class gate driver with integrated current-sense amps and charge pump) driving six
  external N-MOSFETs [B/I]; 12 V gate supply (+12V) [B].
- Logic: MAX17760 (76 V synchronous buck, ~0.5 A class) from V+ to an intermediate rail, then TPS629203 bucks (2×)
  to +5V and +3V [B/I]; confirm switching frequencies from datasheets.
- Separate power ground GNDPWR and signal GND, plus MOUNT_GND [B].
- Protection: bulk capacitance on the bus; TVS on input [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Input voltage | 10-54 V | [S] |
| REQ-2 | Peak electrical power | 1 kW at 36 V | [S] |
| REQ-3 | Phase current | 25 A uncooled, 62 A cooled, 120 A peak | [S] |
| REQ-4 | Communications | 5 Mbps CAN-FD | [S] |
| REQ-5 | CPU | STM32G4 | [S] |
| REQ-6 | Control / PWM rate | 15-30 kHz control, 15-60 kHz PWM | [S] |
| REQ-7 | Size and mass | 56 × 56 × 10 mm, 23.8 g | [S] |

## 5. What we care about (in priority order)
1. Power stage current path: V+ → MOSFET half-bridges → phases; 62 A continuous / 120 A peak means milliohm copper
   matters (I²R), heavy copper on several layers, and wide phase outputs [S/I].
2. Commutation loop: each half-bridge with its bus capacitors forms the hot loop switched at 15-60 kHz with fast
   edges (tens of ns); loop inductance sets ringing and EMI; bus capacitors at the bridges [S/I].
3. Heat: MOSFETs dissipate several watts each at cooled current; heat must spread to the board and the heat sink /
   case; FET temperature is measured (VTEMP_FET) so its sensor must see the FETs [S/B/I].
4. Phase-current sensing: low-side shunts (CUR1-3, filtered FCUR1-3) into the DRV8353 amplifiers; Kelvin sense,
   differential routing, away from switch nodes; accuracy sets torque control [B/I].
5. Gate drive: GHx/GLx and source returns as tight pairs from DRV8353 to each FET; charge pump (CPH/CPL) [B/I].
6. Encoder: MA600 magnetic angle sensor must sit on the motor axis (centre of the board, facing the magnet) and
   away from high-current fields that disturb it [B/I].
7. Logic buck converters from up to 54 V; CAN-FD (TCAN1057) and RS-422 differential pairs with 120 Ω class
   impedance [B/I].

## 6. Constraints
- 56 × 56 mm, 10 mm tall, round/square servo outline with mounting holes matching the motor and the encoder on the
  rotor axis [S/I].
- Voltage spacing for 54 V bus (low; IPC B2 fine) [I].

## 7. Parts
- Required or named by the source: STM32G4 microcontroller [S].
- Used by the reference board (free to change): STM32G474CEU6, DRV8353SRTAR, MAX17760ATC+, TPS629203 ×2,
  TCAN1057AEV-Q1, SN65HVD35 (RS-422), MA600 encoder, XT30PW-M, JST GH 6-pin, 6 power MOSFETs [B].

## 8. Open questions and assumptions
- MOSFET part and R_DS(on); number per switch [A].
- Shunt value and current-sense gain [A].
- Cooling arrangement (heat sink side) for the "cooled" rating [A].

## 9. Reference board (withhold for a description-only test)
6 copper layers, 56.0 × 56.0 mm, 187 footprints, 130 nets; 44 resistors, 82 capacitors, 3 inductors, 9 diodes,
2 LEDs, 6 transistors [B].
