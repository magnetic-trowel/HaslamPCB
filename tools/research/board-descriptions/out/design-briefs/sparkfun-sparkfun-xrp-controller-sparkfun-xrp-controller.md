# SparkFun XRP Controller: RP2350B robot controller with four motor drivers, IMU and Wi-Fi

Corpus id: `sparkfun-sparkfun-xrp-controller-sparkfun-xrp-controller` · Source: https://github.com/sparkfun/SparkFun_XRP_Controller @ `86c4cd7fbc40` (CC-BY-SA-4.0) · Evidence: rich

## 1. Goal
The main controller of the Experiential Robotics Platform (XRP) educational robot kit [S]. It drives the robot's
motors with encoders, servos and sensors, and is programmed by students in Blockly, Python or WPILib, optionally over
Wi-Fi/Bluetooth [S]. Success: four DC motors and four servos controlled from battery power, encoders and line/distance
sensors read, IMU data available, wireless remote control working, robust in a classroom [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Battery / barrel jack (VIN) | in | robot battery pack | ~4.5-11 V [A] (AA pack class) | barrel jack, power switch | [B/I] |
| USB-C | bidirectional | programming, power | USB 2.0 FS, 90 Ω, 5 V | USB-C | [B] |
| Motor outputs ×4 (L, R, 3, 4) | out | DC motor H-bridge outputs with encoder inputs | VIN, ~1-2 A peak per motor [I] | JST 1.0 mm 6-pin (motor + encoder) | [S/B] |
| Servo headers ×4 | out | PWM servo signal + power | 3.3 V signal | 1x3 headers | [S/B] |
| Qwiic ×2 | bidirectional | I2C | 3.3 V, 100-400 kHz | JST SH 4-pin | [S] |
| Line and distance sensor connectors | in | line follower analog, ultrasonic trigger/echo | 3.3 V/5 V | JST 1.0 mm | [B] |
| Expansion headers 2×20 | bidirectional | most RP2350/RM2 pins, inner row Pico 2 compatible | 3.3 V | 2x20 (as 4× 1x20) | [S/B] |
| Wireless | RF | Wi-Fi and Bluetooth | 2.4 GHz | RM2 module | [S] |
| User button, RGB LED, BOOT/RESET | — | UI | — | — | [S/B] |

## 3. Power
- Sources: battery VIN (VRAW, switched via slide switch and ~VIN_EN) or USB VUSB, combined into VSYS [B].
- AP63357 synchronous buck (3.5 A class, ~1.1 MHz [I]) makes 5 V for servos/sensors [B/I]; RT9080 LDO makes 3.3 V for
  logic [B]; RP2350 internal regulator makes 1.1 V core (inductor on the reference) [B/I].
- Motor drivers take VIN directly [I]. VIN_MEAS divider monitors battery [B]. POWER_GOOD net [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | MCU | RP2350B, 16 MB flash, 8 MB PSRAM | [S] |
| REQ-2 | Motors | two dual-channel drivers, four DC motors, with encoder inputs and current sensing | [S/B] |
| REQ-3 | Servos | four headers | [S] |
| REQ-4 | IMU | LSM6DSOX 6-DoF | [S] |
| REQ-5 | Wireless | Raspberry Pi RM2 (Wi-Fi, BLE) | [S] |
| REQ-6 | Qwiic | two connectors | [S] |
| REQ-7 | Expansion | pair of 2x20 headers, inner row Pico 2 pinout (except ADC pins) | [S] |
| REQ-8 | UI | user button, RGB LED | [S] |

## 5. What we care about (in priority order)
1. Motor power: four H-bridges switching battery current (PWM ~20 kHz [I]); bulk capacitance at VIN, wide copper for
   motor outputs, current-sense (CURRENT_Mx, VREF) analog lines kept away from motor and buck switching [B/I].
2. Buck converter: hot loop and switch node compact; away from IMU, ADC and the RF module [I].
3. RF: RM2 module antenna needs a ground-free keep-out at a board edge [I].
4. QSPI flash and PSRAM: ~133 MHz bus, short and matched to the clock [I].
5. IMU: away from motor drivers (magnetic/vibration less important; electrical noise and heat) and mechanically stiff
   area [I].
6. USB full-speed pair, 90 Ω, ESD at connector [I].
7. ADC accuracy: ADC_VREF filtered, sense dividers quiet [B/I].

## 6. Constraints
- Fits the XRP kit chassis and mounting pattern [S/I]; exact hole positions from the kit [A].
- Fab notes on board: epoxy-filled and capped vias (via-in-pad), white silkscreen [B].

## 7. Parts
- Required or named by the source: RP2350B, 16 MB flash, 8 MB PSRAM, LSM6DSOX, RM2 radio module, Qwiic connectors [S].
- Used by the reference board (free to change): 2× DRV8411A, AP63357, RT9080-3.3, APS6404L PSRAM, W25Q128JV flash,
  12 MHz crystal, USB-C, barrel jack, JST 1.0 mm connectors [B].

## 8. Open questions and assumptions
- Battery voltage range and motor stall current [A].
- Servo supply rail and current [A].

## 9. Reference board (withhold for a description-only test)
6 copper layers, 63.5 × 53.97 mm, 387 footprints, 159 nets; 49 resistors, 45 capacitors, 3 inductors, 5 LEDs,
9 transistors; silk fab notes "Via Covering: Epoxy Filled & Capped" [B].
