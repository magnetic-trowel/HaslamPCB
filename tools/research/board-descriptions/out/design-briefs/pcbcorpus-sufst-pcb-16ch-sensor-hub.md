# SUFST 16-channel sensor hub: analog sensor concentrator with CAN for a Formula Student car

Corpus id: `pcbcorpus-sufst-pcb-16ch-sensor-hub` · Source: https://github.com/sufst/pcb @ `70456059d4c9` (GPL-3.0-only) · Evidence: thin

## 1. Goal
The source is a Formula Student team's PCB repository that lists other car boards but not this one [S]. From its name
and parts, this hub reads 16 analog sensors on the car, plus an on-board IMU and temperature sensor, and reports them
over the car's CAN bus [B/I]. It runs from the car's grounded low-voltage (GLV) system [B]. Success: 16 buffered
analog channels sampled accurately in a noisy vehicle, sensors supplied through protected rails, data on CAN [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Sensor connectors x4 (top/bottom, left/right) | in / power out | 16 analog inputs (ADC_L_1-8, ADC_R_1-8), fused 3.3 V sensor supply | 0-3.3 V | Molex Micro-Fit 3.0 2x6 right-angle | [B] |
| Power + CAN | power in / bidirectional | GLV supply, CAN+/CAN- | GLV 12-24 V [A]; CAN up to 1 Mb/s | Micro-Fit 3.0 2x2 | [B/I] |
| SWD/JTAG | in | debug | 3.3 V | 10-pin ARM header | [B] |
| UART | bidirectional | USART1 | 3.3 V | 2-pin header [A] | [B] |
| Reset, 2 LEDs | misc | — | — | — | [B] |

## 3. Power
- GLV input with protection (+GLV_PROT: reverse/transient protection) [B/I].
- AP7375 3.3 V LDO for logic; filtered +3V3A analog rail [B]; two fused 3.3 V sensor supplies (left, right) [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Analog channels | 16, each buffered by an op-amp (TLV9101) | [B] |
| REQ-2 | Bus | CAN (TCAN3404 transceiver) | [B] |
| REQ-3 | MCU | STM32F105 | [B] |
| REQ-4 | On-board sensing | 6-axis IMU (ISM330DHCX), temperature (MCP9800, TOO_HOT alert) | [B] |

## 5. What we care about (in priority order)
1. Analog input accuracy and robustness: 16 off-board inputs, each with protection, filtering and an op-amp buffer into
   the ADC; inputs separate from digital lines; analog reference/supply quiet [B/I].
2. Automotive environment: protected GLV input, fused sensor supplies (a short on one harness side must not kill the
   board), ESD on external lines [B/I].
3. CAN pair to the connector, 120 Ω differential [I].
4. IMU mounting: rigid, near the board's mounting points so it measures chassis motion [I].
5. 25 MHz crystal near the MCU [B].

## 6. Constraints
- Vehicle harness connectors (Micro-Fit 3.0) [B].
- Formula Student rules for LV systems apply [I].

## 7. Parts
- Used by the reference board: STM32F105RB, 16x TLV9101, TCAN3404-Q1, ISM330DHCX, MCP9800, AP7375Q-33, 25 MHz crystal,
  Molex Micro-Fit 3.0 connectors [B].

## 8. Open questions and assumptions
- Sensor types and required sample rate/accuracy [A].
- GLV voltage range [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 83.41 × 46.33 mm, 173 footprints, 108 nets; 59 resistors, 33 capacitors, 18 diodes, 2 LEDs,
1 transistor [B].
