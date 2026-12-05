# Waterloo Rocketry RocketCAN processor board: STM32H733 CAN node with IMU, SD logging and sensor ports

Corpus id: `pcbcorpus-waterloo-rocketry-canhw-processor` · Source: https://github.com/waterloo-rocketry/canhw @ `d86161ee5481` (GPL-3.0-only) · Evidence: partial

## 1. Goal
A processing module on the RocketCAN bus of a student sounding rocket: single-function boards share data over CAN
[S]. This board carries an STM32H733 with an on-board IMU (LSM6DSV32X), ports for an external Movella IMU/INS and a
Pololu I2C sensor, and microSD logging, likely as a flight computer / state-estimation node [B; role inferred, I].
Success: robust CAN communication, reliable logging and sensor reads under launch vibration and in a small airframe
[S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| RocketCAN | both | CAN (FDCAN1) + 5 V bus power | CAN 120 Ω; 5 V | Harwin Gecko 2x3 locking | [S/B] |
| Movella | both | external IMU UART, sync in/out | 3.3 V | Harwin Gecko | [B] |
| Pololu | both | I2C sensor | 3.3 V | Harwin Gecko | [B] |
| microSD | both | logging over SDMMC 4-bit | 3.3 V, up to 50 MHz | microSD socket | [B] |
| Debug | in | JTAG/SWD + virtual COM | 3.3 V | STDC14 1.27 mm | [B] |
| LEDs | out | status | — | 4 LEDs | [B] |

## 3. Power
- 5 V from the CAN bus harness (radio board can switch system power) [S/B].
- TLV62568 buck (1 A, 1.5 MHz class [I]) 5 V to 3.3 V [B].
- INA180 current-sense amplifier on the 5 V input (5V_SENSE) for consumption telemetry [B].
- MCU VCAP core caps and filtered VDDA [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Bus | CAN, RocketCAN protocol (canlib) | [S] |
| REQ-2 | MCU | STM32H733 | [B] |
| REQ-3 | Sensors | on-board 6-axis IMU; external Movella, Pololu ports | [B] |
| REQ-4 | Logging | microSD | [B] |
| REQ-5 | Size | small, easy to mount in the rocket | [S] |

## 5. What we care about (in priority order)
1. IMU placement and mounting: the LSM6DSV32X should see rigid board motion and not board flex; away from the
   buck inductor's heat [I].
2. Buck converter hot loop and switch node away from the IMU and the 4 MHz oscillator [I].
3. CAN pair (120 Ω) from connector to MCP2562, ESD at the connector [I].
4. SDMMC bus (CLK, CMD, D0-3) short with matched lengths [I].
5. Current-sense shunt Kelvin lines to INA180 [I].
6. Vibration: locking connectors (Harwin Gecko) and parts that survive launch loads [B/I].

## 6. Constraints
- Fits the rocket's avionics bay; small board [S/I].

## 7. Parts
- Required or named by the source: none beyond the CAN architecture [S].
- Used by the reference board (free to change): STM32H733VGT, LSM6DSV32X, MCP2562, TLV62568, INA180, 4 MHz
  oscillator, Harwin Gecko connectors, Molex microSD [B].

## 8. Open questions and assumptions
- Exact role of this board in the RocketCAN set (the README lists other boards) [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 48.9 × 52.07 mm, 80 footprints, 114 nets; 21 resistors, 22 capacitors, 1 inductor, 4 LEDs [B].
