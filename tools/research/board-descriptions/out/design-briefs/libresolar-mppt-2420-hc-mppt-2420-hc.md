# Libre Solar MPPT 2420 HC: 20 A solar MPPT charge controller with load switch and CAN

Corpus id: `libresolar-mppt-2420-hc-mppt-2420-hc` · Source: https://github.com/LibreSolar/mppt-2420-hc @ `b1c11fee826d` (CERN-OHL-W-2.0) · Evidence: rich

## 1. Goal
Charge 12 V or 24 V batteries from a solar panel (and, in development, a wind turbine) with maximum power point
tracking, in off-grid systems [S]. A synchronous buck converter steps the panel voltage down to the battery, a
high-side switch feeds a load output, and an STM32G4 runs the control loop and reports over CAN (RJ45) and a UEXT
expansion port [S]. Success: 20 A charging without overheating, efficient conversion, accurate current/voltage
measurement for MPPT and protection, safe at up to 80 V panel voltage [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Solar input | in | PV panel (DCDC_HV+/-) | up to 80 V; inductor current up to 20 A | 5 mm screw terminal | [S/B] |
| Battery | bidirectional | battery charging / system supply | 10-32 V (12/24 V systems), 20 A | 5 mm screw terminal | [S/B] |
| Load | out | switched load output | 20 A | 5 mm screw terminal | [S/B] |
| CAN | bidirectional | CAN_H/L with bus power (CAN_PWR) | CAN up to 1 Mbit/s, 120 Ω | 2 × RJ45 (daisy chain) | [S/B] |
| UEXT | bidirectional | I2C, SPI, UART, 3.3 V | 3.3 V logic | 2×5 box header | [S/B] |
| Temperature sensor | in | battery NTC | analog | JST PH 3-pin | [B/I] |
| Debug | bidirectional | SWD, reset | 3.3 V | header / pads | [B] |
| LEDs | out | two red/green status LEDs | — | — | [S] |

## 3. Power
- Power stage: synchronous buck, panel (≤ 80 V) to battery (10-32 V), 20 A inductor current; N-MOSFETs rated 100 V in
  TO-220, driven by an LM5107 half-bridge driver from MCU PWM (PWM_HS/PWM_LS) [S/B]. Switching frequency not stated;
  ~50-100 kHz typical for this class [A].
- Current sensing: shunts with INA186 amplifiers on the DC/DC and load paths [B].
- Load output: high-side N-MOSFET switch with a charge pump (CP_OUT, CP_PWM) [B].
- Auxiliary: LMR16006 buck (up to 60 V in, 0.6 A) from the battery to +12 V, then 3.3 V for logic [B/I].
- Reverse-current / input protection via diodes and FETs [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Solar input voltage | max 80 V (100 V MOSFETs) | [S] |
| REQ-2 | Inductor current | max 20 A | [S] |
| REQ-3 | Battery voltage | 10-32 V (12 V and 24 V systems) | [S] |
| REQ-4 | Battery current | max 20 A | [S] |
| REQ-5 | Load terminal current | 20 A | [S] |
| REQ-6 | MCU | STM32G431 | [S] |
| REQ-7 | Interfaces | CAN via RJ45, UEXT, 2 bi-colour LEDs | [S] |
| REQ-8 | Cooling | TO-220 MOSFETs screwed to a heat sink at the back | [S] |

## 5. What we care about (in priority order)
1. Buck power stage hot loop: 80 V input, 20 A, fast MOSFET edges; input capacitors, high- and low-side MOSFETs form
   the high-di/dt loop; the switch node (SW_NODE) radiates and must stay compact [S/I].
2. High-current copper: 20 A through inductor, shunt, battery and load terminals; I²R losses and temperature rise set
   copper widths/weight [S/I].
3. Heat: TO-220 MOSFETs (buck and load switch) mount to a rear heat sink, so their positions are tied to the heat sink
   mechanics [S].
4. Current and voltage measurement: shunt Kelvin sense into INA186 amplifiers and divider inputs to the MCU ADC are
   millivolt-level; keep them away from the switch node and gate drive [B/I].
5. Gate drive: LM5107 bootstrap and gate loops short; high-side drive referenced to SW_NODE [B/I].
6. Voltage spacing: up to 80 V between PV nets and logic [S/I].
7. CAN pair to RJ45s with protection [I].

## 6. Constraints
- TO-220 MOSFETs screwed to a large heat sink at the back of the board [S].
- Plastic cover in development; front-panel UI via UEXT [S].
- Development prototype [S/B].

## 7. Parts
- Required or named by the source: STM32G431 MCU, 100 V MOSFETs (TO-220), UEXT connector, RJ45 for CAN, bi-colour LEDs [S].
- Used by the reference board (free to change): LM5107 half-bridge driver, 2 × INA186 current-sense amplifier,
  TCAN334 CAN transceiver, LMR16006 buck, W25Q80 flash, 8 MHz crystal, Phoenix MKDS 5 mm terminals, JST PH [B].

## 8. Open questions and assumptions
- Buck switching frequency and inductor value [A].
- Shunt values and current-measurement accuracy target [A].
- Wind-turbine input requirements (in development) [S/A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 100.0 × 100.0 mm, 172 footprints, 99 nets; 47 resistors, 43 capacitors, 3 inductors, 14 diodes,
11 transistors [B].
