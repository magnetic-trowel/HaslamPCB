# SUFST 8-channel sensor hub: Formula Student car analog sensor node with CAN, IMU and temperature sensor

Corpus id: `pcbcorpus-sufst-pcb-8ch-sensor-hub` · Source: https://github.com/sufst/pcb @ `70456059d4c9` (GPL-3.0-only) · Evidence: thin

## 1. Goal
A node for a student Formula racing car (the repository holds the team's car electronics) [S]: from its parts and
nets it reads eight buffered analog sensor channels on each side (ADC_L_1-8, ADC_R_1-8), an IMU and a board
temperature sensor, and reports over CAN [B/I]. It runs from the car's grounded low-voltage system (GLV) [B/I].
Success: robust analog readings in a noisy vehicle, reliable CAN, survival of automotive supply transients [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Sensor connectors (left, right) | in | 8 analog inputs via TLV9101 buffers, sensor power | 0-3.3 V or 0-5 V sensors [A] | Molex Micro-Fit 3.0 2x6 ×2 | [B] |
| Power / CAN | in/bidirectional | +GLV supply and CAN+/CAN- | GLV 12-24 V [A]; CAN 500 kbit/s-1 Mbit/s [A] | Micro-Fit 3.0 2x2 | [B] |
| IMU | internal | ISM330DHCX 6-axis on I2C/SPI | — | on board | [B] |
| Debug | in | SWD/JTAG | 3.3 V | 10-pin ARM header | [B] |
| Over-temperature flag | out | TOO_HOT from MCP9800 [B/I] | logic | — | [B] |

## 3. Power
- +GLV input with protection (+GLV_PROT) [B]; AP7375Q-33 LDO (45 V input class, confirm) to +3V3, filtered +3V3A
  for analog, fused 3.3 V to the sensor side (3V3_FUSED_L) [B/I].
- Load: STM32F105 + 8 op-amps + sensors, under 150 mA [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Analog sensor channels | 8 buffered (TLV9101 ×8) | [B] |
| REQ-2 | Vehicle bus | CAN (TCAN3404) | [B] |
| REQ-3 | Motion sensing | ISM330DHCX IMU | [B] |

## 5. What we care about (in priority order)
1. Analog accuracy: buffered sensor inputs to the MCU ADC; separate analog supply (+3V3A) and quiet reference; input
   protection and filtering against harness noise [B/I].
2. Supply robustness: reverse polarity and transient protection on GLV (vehicle environment) [B/I].
3. CAN pair: 120 Ω differential, ESD/common-mode protection near the connector [I].
4. IMU: mounting rigidity and away from vibration-sensitive or hot parts; LDO dissipation heats nearby sensors [I].
5. 25 MHz crystal for the STM32F105 (CAN timing) [B].

## 6. Constraints
- Automotive-style Micro-Fit connectors; vehicle vibration and temperature [B/I].

## 7. Parts
- Used by the reference board (free to change): STM32F105RBT, TLV9101 ×8, ISM330DHCX, TCAN3404-Q1, MCP9800,
  AP7375Q-33, 25 MHz crystal, Molex Micro-Fit 3.0 [B].

## 8. Open questions and assumptions
- Board not listed in the upstream project table; purpose inferred [A].
- GLV nominal voltage and sensor input range [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 58.5 × 57.5 mm, 114 footprints, 91 nets; 35 resistors, 25 capacitors, 10 diodes, 2 LEDs,
1 transistor [B].
