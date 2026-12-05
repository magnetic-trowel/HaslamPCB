# SparkFun RTK Postcard: quad-band RTK GNSS receiver with ESP32 Wi-Fi/Bluetooth for base or rover use

Corpus id: `sparkfun-sparkfun-rtk-postcard-sparkfun-rtk-postcard` · Source: https://github.com/sparkfun/SparkFun_RTK_Postcard @ `01ade7997ec6` (CC-BY-SA-4.0) · Evidence: rich

## 1. Goal
A compact development board for centimetre-level positioning: a Quectel LG290P multi-band RTK GNSS receiver paired
with an ESP32-PICO-MINI-02 running RTK Everywhere firmware, working as an RTK base station or rover [S]. Corrections
(RTCMv3) arrive or leave over a locking serial connector to a telemetry radio, over ESP-NOW, or over Wi-Fi/Bluetooth
as an NTRIP client/caster; NMEA goes to GIS apps over Bluetooth [S]. Full functionality comes when it is stacked with
SparkFun's Portability Shield (OLED, buttons, microSD, LiPo charger and fuel gauge) [S]. Success: RTK fix with the
module's full sensitivity on L1/L2/L5/L6, with the 2.4 GHz radio not desensitising the GNSS receiver [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| GNSS antenna | in | L1/L2/L5/L6 GNSS RF (1.16-1.61 GHz) + active antenna bias VCC_RF | 50 Ω, ~3.3 V bias tens of mA [I] | edge SMA (U.FL alternative) | [S/B] |
| USB | both | USB serial to ESP32 and LG290P (CH342F dual UART) + 5 V power | USB 2.0 FS, 90 Ω | USB-C | [B] |
| Corrections radio | both | RTCMv3 in/out on LG290P UART | 3.3 V UART | 4-pin locking JST-GH | [S/B] |
| Qwiic ×2 | both | I2C buses SDA_0/SCL_0 and SDA_1/SCL_1 | 3.3 V | JST SH 4-pin | [B] |
| Shield headers | both | SPI to shield (microSD, display), I2C, power, PPS, event, device sense | 3.3 V | 1x10 and 1x09 0.1 in headers | [S/B] |
| PPS, EVENT, RTK status | out/in | timing pulse, event input, fix status | 3.3 V | headers, LEDs | [B] |
| Wi-Fi / Bluetooth / ESP-NOW | RF | 2.4 GHz | module antenna | ESP32-PICO-MINI-02 module | [S] |
| Buttons, LEDs | in/out | boot, reset; status | — | 2 SMD buttons, 5 LEDs | [B] |

## 3. Power
- 5 V from USB-C VBUS (or from the Portability Shield's battery through the header) [B/I].
- RT9080-3.3 LDO (~600 mA [I]) to 3.3 V for ESP32 (Wi-Fi TX peaks ~350 mA) and LG290P (~100 mA [A]) [B/I].
- V_BCKP backup supply for the GNSS module's RTC/ephemeris (hot start) [B].
- DT1042 ESD protection on USB [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | GNSS receiver | Quectel LG290P, quad-band L1/L2/L5/L6(E6), all constellations, RTK | [S] |
| REQ-2 | MCU / radio | ESP32-PICO-MINI-02 (Wi-Fi, BT, BLE, 8 MB flash, 2 MB PSRAM) | [S] |
| REQ-3 | Correction port | 4-pin locking JST-GH | [S] |
| REQ-4 | Shield compatibility | stacks with the SparkFun Portability Shield | [S] |
| REQ-5 | Firmware | RTK Everywhere, base and rover | [S] |
| REQ-6 | Form | compact board, 1.7 in square [B] | [B] |

## 5. What we care about (in priority order)
1. GNSS RF input: 50 Ω grounded-coplanar line from antenna connector to LG290P ANT_IN with the bias feed (VCC_RF
   through an inductor/resistor) and stitched ground; loss directly lowers C/N0 [I].
2. Coexistence: ESP32 2.4 GHz transmit harmonics and digital clocks can desensitise the GNSS receiver; keep the module
   antenna end at a board edge with copper keep-out, and separate it from the GNSS RF trace [I].
3. Clean 3.3 V to the GNSS module (an LDO, not a switcher, close to it) [B/I].
4. USB FS pair 90 Ω to CH342F with ESD at the connector [I].
5. PPS timing output: clean edge to the header [I].

## 6. Constraints
- Board sized and pinned to stack with the Portability Shield (headers fixed by the shield) [S].
- Antenna SMA on a board edge [B].
- Red solder mask, ENIG finish (ordering notes on silk) [B].

## 7. Parts
- Required or named by the source: Quectel LG290P, Espressif ESP32-PICO-MINI-02 [S].
- Used by the reference board (free to change): RT9080-3.3 LDO, CH342F dual USB-UART, DT1042-04SO ESD, edge SMA and
  U.FL, JST-GH locking 4-pin, 2× Qwiic [B].

## 8. Open questions and assumptions
- Active antenna bias voltage and current limit [A].
- Whether the board can be powered from the shield header alone [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 43.18 × 43.18 mm, 151 footprints, 102 nets; 20 resistors, 12 capacitors, 1 inductor, 4 diodes,
5 LEDs, 1 transistor; corpus marks it partially routed [B].
