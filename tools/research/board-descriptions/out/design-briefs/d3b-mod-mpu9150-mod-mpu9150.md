# MOD-MPU9150: 9-axis motion sensor module with a UEXT connector

Corpus id: `d3b-mod-mpu9150-mod-mpu9150` · Source: https://github.com/PCBench/PCBench @ `dec3be75cbde` (Apache-2.0) · Evidence: thin

## 1. Goal
A small add-on module carrying an InvenSense MPU-9150 (3-axis gyro, accelerometer and magnetometer) that plugs into a
host board's UEXT connector and reports motion over I2C [B/I]. The upstream text only describes the routing dataset
[S]; the module name and UEXT connector suggest an Olimex-style module [I]. Success: clean I2C communication and
sensor readings undisturbed by board stress or magnetic parts [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| UEXT | bidirectional | 3.3 V, GND, I2C (SCL/SDA) | I2C up to 400 kHz, 3.3 V | 10-pin 2.54 mm (HE10) | [B] |
| Pin headers ×2 | bidirectional | breakout of SCL, SDA, AD0, CLKIN, interrupts, aux I2C | 3.3 V | 2× 1x5 SIP | [B] |

## 3. Power
3.3 V (VDD) from the UEXT host; decoupling and the MPU-9150 regulator/charge-pump capacitors (REGOUT, CPOUT) [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Sensor | MPU-9150 | [B] |
| REQ-2 | Host interface | UEXT (I2C) | [B] |
| REQ-3 | Address select | AD0 jumper/resistor | [B] |

## 5. What we care about (in priority order)
1. Sensor accuracy: keep magnetic parts and current loops away from the magnetometer; mechanical stress from
   connectors biases the MEMS [I].
2. MPU-9150 support capacitors (REGOUT 0.1 µF, CPOUT 2.2 nF class) close to their pins per datasheet [I].
3. I2C pull-ups [B].

## 6. Constraints
- Small module (UEXT add-on) [B].

## 7. Parts
- Required or named by the source: none [S].
- Used by the reference board (free to change): MPU-9150, UEXT female 10-pin, 2× 1x5 headers, 5 resistors,
  5 capacitors [B].

## 8. Open questions and assumptions
- Whether auxiliary I2C and interrupt pins are broken out on the 1x5 headers [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 22.22 × 16.51 mm, 17 footprints, 26 nets; silk "MOD-MPU9150 Rev.A" [B].
