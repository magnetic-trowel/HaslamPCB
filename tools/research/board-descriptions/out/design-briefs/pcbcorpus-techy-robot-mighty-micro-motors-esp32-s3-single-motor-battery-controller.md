# Mighty Micro Motors controller: ESP32-S3 FOC driver for a tiny geared BLDC actuator with battery management

Corpus id: `pcbcorpus-techy-robot-mighty-micro-motors-esp32-s3-single-motor-battery-controller` · Source: https://github.com/techy-robot/Mighty-Micro-Motors @ `8bfaabd3ca5a` (CERN-OHL-S-2.0) · Evidence: partial

## 1. Goal
A controller for small robot actuators built from tiny brushless drone motors (HappyModel SE0802, 10 mm) with a
high-ratio gearbox and a magnetic encoder, aiming at miniature versions of quasi-direct-drive legged-robot
actuators [S]. This board runs field-oriented control of one motor from an ESP32-S3, reads the encoder over SPI,
and manages and charges a small battery pack [S/B/I]. Success: smooth, precise FOC torque/position control and safe
battery charging in a compact board [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Motor phases 1A/1B/1C | out | 3-phase PWM with per-phase current sense (1CSA-A/B/C) | battery voltage, ~1-3 A [A] | pads / connector [A] | [B] |
| Encoder | bidirectional | MA735 magnetic encoder over SPI (SCK1, MOSI1, MISO1, CS0/CS1) | 3.3 V, up to ~25 MHz [I] | 7-pin 0.3 mm FPC (flex to encoder) | [S/B] |
| Battery | in/out | 2-5S Li-ion pack with cell taps (BATT+, mid, BATT-) | ~7-8.4 V for 2S [A] | JST XH 3-pin | [B] |
| Charge input | in | adapter / USB-C PD power (IN) | ~12-20 V [A] | — | [B/I] |
| USB | bidirectional | ESP32-S3 native USB | USB 2.0 FS, 90 Ω | — | [B] |
| Qwiic I2C, UART | bidirectional | expansion, console | 3.3 V | JST SH 4-pin, 1.27 mm headers | [B] |
| Buttons | in | Up/Low (user), reset | — | 2× KMR2 | [B] |

## 3. Power
- BQ24780S buck-boost/buck charge controller (NVDC, ~600-800 kHz, external FETs, REGN gate supply) charges the pack
  from IN [B/I].
- BQ76905 2-5S battery monitor/protector with cell taps (mid) and charge/discharge FETs [B/I].
- AP63203 3.3 V synchronous buck (~1.1 MHz) for the ESP32-S3 [B/I].
- MOTORPWR to the motor bridge; separate GNDPWR power ground joined to GND [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Motor | HappyModel SE0802 brushless, with gearbox | [S] |
| REQ-2 | Encoder | MA735 magnetic encoder on SPI (flex cable in V2) | [S] |
| REQ-3 | Control | FOC, single motor | [S/B] |
| REQ-4 | MCU | ESP32-S3 | [B] |
| REQ-5 | Battery | charger + monitor on board | [B] |

## 5. What we care about (in priority order)
1. Motor current sensing: three phase-current sense signals for FOC are low-level analog; keep them away from the
   bridge switch nodes and charger switching, Kelvin-connect to shunts, separate GNDPWR return [B/I].
2. Power stage: bridge current loops and bulk capacitance; MOTORPWR path width for phase current [I].
3. Charger converter: BQ24780S external FETs and inductor, hot loop tight; up to a few A charging [I].
4. Battery safety: BQ76905 sense lines and protection FETs; spacing low (≤ 21 V) [I].
5. ESP32-S3 RF: antenna keep-out at board edge (bare ESP32-S3 with 40 MHz crystal implies an RF matching network
   and antenna on board) [B/I].
6. SPI encoder link over flex: clean clock edges [I].

## 6. Constraints
- Compact board (actuator-scale robotics) [S/B]. PCBWay-sponsored fabrication [S].

## 7. Parts
- Required or named by the source: MA735 encoder (on its own board), SE0802 motor [S].
- Used by the reference board (free to change): ESP32-S3 (bare chip) with 40 MHz 10 ppm crystal, BQ24780S charger,
  BQ76905 battery monitor, AP63203 buck, 74HC595, Panasonic Y3B 7-pin FPC, JST SH/XH, 6 transistors [B].

## 8. Open questions and assumptions
- Motor driver stage parts (6 transistors suggest discrete FETs; gate driver unknown) [A].
- Cell count and charge current [A]. Upstream text is about the gearbox and encoder, not this board [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 44.9 × 42.0 mm, 133 footprints, 116 nets; 34 resistors, 40 capacitors, 3 inductors, 3 diodes,
6 transistors [B].
