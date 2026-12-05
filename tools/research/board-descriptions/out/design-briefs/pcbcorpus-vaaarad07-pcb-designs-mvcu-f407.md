# Vegapod MVCU F407: Hyperloop pod master vehicle control unit with five CAN ports

Corpus id: `pcbcorpus-vaaarad07-pcb-designs-mvcu-f407` · Source: https://github.com/Vaaarad07/PCB_Designs @ `34fd3602b267` (MIT) · Evidence: rich

## 1. Goal
The master control unit of a student Hyperloop pod (Vegapod Hyperloop): an STM32F407 board that links five
sub-system vehicle control units over CAN through DB9 cables, reads an inertial navigation system over RS-232, talks
to the ground over a radio module, logs to SD and shows status on a 7-segment display [S]. Power comes from a
9-36 V vehicle bus [S]. Success: robust CAN links to all VCUs with heartbeat monitoring, reliable logging and
telemetry on a noisy vehicle supply [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Power input | in | vehicle supply | 9-36 V | Phoenix MSTBVA 5 mm 2-pin | [S/B] |
| VCU ports ×5 | both | CAN bus + reserved GPIOs (heartbeat VCUx_HBT) | CAN up to 1 Mbit/s, 120 Ω | DB9 | [S/B] |
| INS port | both | Pollux 2 INS over RS-232 | ±5-12 V RS-232 | DB9 | [S] |
| RF transceiver | both | XBee module (UART, RSSI) | 3.3 V | XBee 2 mm socket | [S/B] |
| SD card | both | logging over SPI | 3.3 V | microSD | [S/B] |
| 7-segment display | out | status | 5 V via 74LS47 decoder | display | [S/B] |
| Expansion | both | UART, SPI, I2C, ADC, DAC, GPIO | 3.3 V | 0.1 in headers | [S] |
| Current sense | in | load current via ACS712-20A | ±20 A Hall | on board | [B] |
| SWD, reset, LEDs | in/out | debug 5-pin; reset button; 10 user + power LEDs | — | — | [S] |

## 3. Power
- 9-36 V in through Mornsun URB2405YMD-6WR3 isolated DC/DC module (6 W, 24 V nominal input, 5 V out) [B/I].
- AMS1117-5.0 and AMS1117-3.3 linear regulators to the 5 V and 3.3 V buses [S/B].
- ACS712-20A Hall current sensor on a power path [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | MCU | STM32F407 | [S] |
| REQ-2 | Input | 9-36 V; split to 5 V and 3.3 V buses | [S] |
| REQ-3 | CAN ports | 5 DB9 ports to the VCUs, with reserved GPIOs | [S] |
| REQ-4 | RS-232 | DB9 to the Pollux 2 INS | [S] |
| REQ-5 | Radio | on-board RF transceiver mount | [S] |
| REQ-6 | UI | 7-segment display, 10 user LEDs, power LEDs, hardware reset | [S] |
| REQ-7 | Storage | SD card | [S] |
| REQ-8 | Layers | 4 | [S] |

## 5. What we care about (in priority order)
1. Vehicle-supply robustness: 9-36 V input with transients; isolated DC/DC module input filtering, and isolation
   barrier between its input and output sides [I].
2. CAN bus: one MCP2551 transceiver shared by five DB9 ports (a bus daisy-chain); 120 Ω differential, stubs short,
   ESD at connectors [B/I].
3. Linear regulator heat: AMS1117 dropping 5 V to 3.3 V dissipates ~1.7 V × I [I].
4. RS-232 charge-pump (MAX232) caps and the ±V lines to the INS DB9 [B/I].
5. Hall current sensor ACS712: 20 A primary path copper and isolation between primary and signal side [I].
6. HSE crystal at the MCU; XBee antenna end clear of copper [I].

## 6. Constraints
- DB9 connectors on board edges for cabling to the VCUs and INS [S/I].
- 4-layer board [S].

## 7. Parts
- Required or named by the source: STM32F407, Pollux 2 INS (external) [S].
- Used by the reference board (free to change): STM32F407VGT, MCP2551, MAX232, XBee XB24CDM module, Mornsun
  URB2405YMD-6WR3, AMS1117-5.0, AMS1117-3.3, ACS712-20A, 74LS47, 74LS125, Hirose DM3AT microSD [B].

## 8. Open questions and assumptions
- Whether the five DB9 ports share one CAN bus or need separate controllers (one transceiver on board) [B/A].
- What the ACS712 measures [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 132.85 × 108.37 mm, 114 footprints, 170 nets; 25 resistors, 30 capacitors, 14 LEDs; silk
"Designed By Varad / Main_PWR / Vegapod Hyperloop" [B].
