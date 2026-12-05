# BLDCM-MCU: control board of a two-board high-precision BLDC motor controller stack

Corpus id: `pcbcorpus-brenocq-bldc-motor-bldcm-mcu` · Source: https://github.com/brenocq/bldc-motor @ `b74fb1d7a463` (MIT) · Evidence: partial

## 1. Goal
The top (MCU) board of a two-board BLDC motor controller built for an off-the-shelf EM3215 gimbal-class BLDC motor, aimed
at precise motor control and rotor-position estimation [S]. It holds the STM32 controller, a magnetic angle encoder
over the rotor, an IMU and an addressable LED ring, and connects through a Molex stacking connector to the power board,
which carries the motor driver and sensing [S/B]. Success: accurate rotor angle, clean current/voltage measurements
from the power board, stable PWM control, and a fit to the motor's mechanics [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Power-board stack | bidirectional | 6 gate PWMs (TMC.UH/UL/VH/VL/WH/WL), driver DIAG, phase currents and voltages (analog), supply voltage sense, CAN RX/TX, USB D+/D-, UART, 5 V and 3.3 V | PWM tens of kHz; analog 0-3.3 V | Molex 30-pin board-to-board (52991-0308) | [S/B] |
| Encoder | in | AS5048A magnetic angle sensor, SPI | 14-bit angle; SPI up to 10 MHz | on board, above the motor magnet | [B/I] |
| IMU | in | ISM330DHCX 6-axis, SPI + interrupts | SPI | on board | [B] |
| LED ring | out | 16 SK6805 addressable LEDs (LED.DI via level shifter) | 5 V data | on board | [B] |
| Button | in | user/boot button | — | EVPAKE31A tactile | [B] |
| Debug | bidirectional | SWD, SWO | 3.3 V | via stack / pads | [B] |

## 3. Power
- 5 V and 3.3 V supplied from the power board through the stack connector [B/I].
- SK6805 LEDs at 5 V (~10-15 mA per LED at full white, up to ~0.2 A total) [I].
- SN74LV1T34 shifts LED data from 3.3 V to 5 V [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Role | MCU board of a two-board BLDC controller | [S] |
| REQ-2 | MCU | STM32 (STM32F446RE) | [S/B] |
| REQ-3 | Inter-board link | Molex PCB stacking connector | [S] |
| REQ-4 | Layers | 4-layer (stated for both boards) | [S] |
| REQ-5 | Motor | EM3215 BLDC, original windings | [S] |

## 5. What we care about (in priority order)
1. Encoder position: the AS5048A must sit centred over the motor shaft magnet; position fixed by the motor mechanics
   and PCB cutouts (FreeCAD files) [S/I].
2. Analog sense lines from the power board (CURR.U/V/W, VOLT.*) into the MCU ADC: keep away from PWM gate lines and
   LED data; clean analog reference [B/I].
3. Gate PWM lines to the power board: fast edges, return paths via ground pins of the stack connector [I].
4. 24 MHz oscillator next to the MCU [B/I].
5. USB full-speed pair and CAN lines routed via the stack [B].

## 6. Constraints
- Round/square ~32 mm board matching the EM3215 motor; stack connector position shared with the power board [S/B/I].
- KiCad 9 [S].

## 7. Parts
- Required or named by the source: STM32 microcontroller, Molex stacking connector [S].
- Used by the reference board (free to change): STM32F446RE, AS5048A encoder, ISM330DHCX IMU, 16 × SK6805, SN74LV1T34,
  ECS 24 MHz oscillator, Molex 52991-0308 [B].

## 8. Open questions and assumptions
- Where the CAN transceiver and USB connector sit (power board, by the nets) [A].
- PWM frequency and current-sense bandwidth [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 31.99 × 31.98 mm, 91 footprints, 87 nets; 3 resistors, 28 capacitors [B].
