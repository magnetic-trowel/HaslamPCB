# BLDCM Power: power board of a two-board gimbal-motor BLDC controller (TMC6300, phase current sensing, CAN)

Corpus id: `pcbcorpus-brenocq-bldc-motor-bldcm-power` · Source: https://github.com/brenocq/bldc-motor @ `b74fb1d7a463` (MIT) · Evidence: partial

## 1. Goal
The power board of a high-precision BLDC motor controller built from scratch: it drives an off-the-shelf EM3215
gimbal motor through a TMC6300 three-phase driver and measures phase currents and voltages for rotor-position
estimation (FOC) [S/B]. It stacks under an STM32 MCU board through a Molex board-to-board connector and mounts to the
motor [S]. Success: smooth, precise low-current motor control with accurate phase sensing, fitting the motor's
footprint [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Motor phases U/V/W | out | 3-phase drive | ≤ 11 V, up to ~1-2 A RMS (TMC6300 limit) [I] | Molex 3-pin | [B/I] |
| Supply VIN | in | motor/board supply | ~5-11 V [A] | Molex connector | [B] |
| CAN | both | CAN bus (TCAN1462, CAN FD) | 120 Ω | 2× Molex 4-pin (daisy chain) | [B] |
| USB | both | to MCU board (VBUS, D+/D-) | USB FS 90 Ω | Molex / via stack | [B] |
| Stack to MCU board | both | gate inputs UH/UL…WL, currents, voltages, CAN, USB, debug | 3.3 V | Molex board-to-board stack | [S/B] |
| Debug | in | SWD + VCP | 3.3 V | Samtec FTSH 2x7 | [B] |

## 3. Power
- VIN and VBUS (USB 5 V) selected by TPS2115A power mux (VIN_5V); LDO40L 5 V and LDLN030 3.3 V LDOs [B].
- TMC6300 runs from the motor supply (2-11 V) [I, confirm from datasheet].
- BAT54S clamps on the sense lines [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Motor | EM3215 BLDC, original windings | [S] |
| REQ-2 | Architecture | two-board stack (MCU + power), Molex stack connector | [S] |
| REQ-3 | Layers | 4 | [S] |
| REQ-4 | Sensing | 3 phase currents (INA240), 3 phase voltages + source voltage | [B] |

## 5. What we care about (in priority order)
1. Phase current sensing: three INA240 amplifiers across low-ohm shunts in the phase lines; INA240 rejects PWM
   common-mode, but the Kelvin sense pairs must be short and symmetric [B/I].
2. Driver power loop: TMC6300 supply decoupling and phase outputs; PWM at ~20-50 kHz [A] with fast edges near the
   analog sense lines [I].
3. Phase-voltage dividers (VOLT.U/V/W/SRC) for back-EMF observation: matched and quiet [B/I].
4. Heat of the TMC6300 in a small motor-mounted board [I].
5. CAN pair to two connectors, USB pair to the stack [B/I].

## 6. Constraints
- Board outline fits the motor and the mechanical PCB cut-outs (FreeCAD design) [S].
- 4-layer, stacked under the MCU board [S].

## 7. Parts
- Required or named by the source: EM3215 motor, Molex stack connector [S].
- Used by the reference board (free to change): TMC6300-LA, 3× INA240A1, TCAN1462, TPS2115A, LDO40L 5 V, LDLN030
  3.3 V, 4× BAT54S, Molex 505578/53048/501920/217179 connectors, Samtec FTSH [B].

## 8. Open questions and assumptions
- Supply voltage, motor current and PWM frequency [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 32.0 × 32.0 mm, 60 footprints, 60 nets; 24 resistors, 17 capacitors, 1 diode [B].
