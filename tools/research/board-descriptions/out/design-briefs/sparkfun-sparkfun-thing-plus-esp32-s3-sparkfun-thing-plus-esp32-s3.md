# SparkFun Thing Plus ESP32-S3: Feather-compatible Wi-Fi/BLE development board with LiPo charging and microSD

Corpus id: `sparkfun-sparkfun-thing-plus-esp32-s3-sparkfun-thing-plus-esp32-s3` · Source: https://github.com/sparkfun/SparkFun_Thing_Plus_ESP32-S3 @ `c9fc69fc1d79` (CC-BY-SA-4.0) · Evidence: rich

## 1. Goal
An IoT development board in the Thing Plus (Adafruit Feather compatible) form factor built on an ESP32-S3-MINI
module with Wi-Fi and Bluetooth LE [S]. It runs from USB-C or a single LiPo cell, charges the cell and reports its
state of charge, and offers microSD, Qwiic and 21 GPIOs on 0.1" headers [S]. Users are makers and IoT developers
[I]. Success: reliable radio (PCB antenna unobstructed), programming over native USB, battery operation [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB-C | bidirectional | 5 V power, native USB (Serial/JTAG, OTG FS) | USB 2.0 FS 12 Mbit/s, 90 Ω | USB-C receptacle | [S] |
| LiPo | in/out | single-cell battery, charged on board | 3.7 V nominal, 4.2 V full | JST 2 mm 2-pin | [S] |
| Feather headers | bidirectional | 21 GPIO, analog A0-A5, SPI, I2C, UART, EN, VBAT, 3V3 | 3.3 V | two 0.1" PTH rows (Feather pinout) | [S] |
| Qwiic | bidirectional | I2C | 3.3 V | JST SH 4-pin right angle | [S] |
| microSD | bidirectional | 4-bit SDIO | 3.3 V, up to 40 MHz | friction-fit microSD | [S/B] |
| Wi-Fi/BLE | RF | 2.4 GHz | module PCB antenna | ESP32-S3-MINI-1 | [S] |
| Buttons, LEDs | in/out | BOOT, RESET, WS2812 RGB, STAT, charge LED | — | — | [S] |

## 3. Power
- Sources: USB VBUS 5 V or LiPo, with an automatic path (VUSB/VBATT → VIN) [S/B].
- MCP73831 linear charger (up to 500 mA, set by resistor) [S/B]; MAX17048 fuel gauge on I2C with alert [S].
- Two RT9080 3.3 V LDOs (600 mA class): main 3.3 V and a switchable 3.3V_P peripheral rail for microSD/Qwiic (LP_CTL)
  [B/I]. ESP32-S3 Wi-Fi peaks ~350-500 mA at 3.3 V [I].
- ESD: DT1042-04SO on USB data lines [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Module | ESP32-S3-MINI-1 (4 MB flash, 2 MB PSRAM), PCB antenna | [S] |
| REQ-2 | Form factor | Thing Plus / Feather compatible | [S] |
| REQ-3 | GPIO | 21 on 0.1" headers | [S] |
| REQ-4 | Battery | LiPo charger MCP73831, fuel gauge MAX17048 | [S] |
| REQ-5 | Storage | microSD | [S] |
| REQ-6 | Expansion | Qwiic connector | [S] |
| REQ-7 | Indicators | WS2812 RGB LED, blue STAT LED | [S] |
| REQ-8 | Buttons | BOOT and RESET | [S] |

## 5. What we care about (in priority order)
1. Antenna keep-out: the module's PCB antenna needs no copper beneath it and must overhang or sit at the board end
   (module datasheet keep-out) [S/I].
2. LDO and battery path: 500 mA charge current and Wi-Fi bursts; low-impedance 3.3 V with bulk capacitance near
   the module [I].
3. USB 2.0 FS pair to the module: 90 Ω, short, ESD at the connector [I].
4. SDIO bus to microSD: matched lengths, series termination on CLK [I].
5. Charger heat: linear charging dissipates up to ~1 W at full current [I].

## 6. Constraints
- Feather footprint: 0.9 × 2.3 in (22.86 × 58.42 mm) with standard header positions and mounting holes [S/I].
- USB-C on the short edge opposite the antenna (Feather convention) [I].
- Lead-free HASL, white silkscreen [B].

## 7. Parts
- Required or named by the source: ESP32-S3-MINI-1, MCP73831, MAX17048, WS2812, Qwiic, microSD, USB-C [S].
- Used by the reference board (free to change): RT9080-3.3 ×2, DT1042-04SO, JST 2 mm LiPo connector [B].

## 8. Open questions and assumptions
- Charge current setting [A]. Text mentions both 21 and 23 GPIOs; 21 is from the product page [S].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 22.86 × 58.42 mm, 139 footprints, 72 nets; 18 resistors, 14 capacitors [B].
