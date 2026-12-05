# CogniPilot Spinali MR-MCXN-T1 Hub: MCXN947 robotics/drone base board with 100BASE-T1, dual CAN FD and sensors

Corpus id: `cognipilot-spinali-mcxn-t1-hub-spinali-mcxn-t1-hub` · Source: https://github.com/CogniPilot/spinali_mcxn_t1_hub @ `bbca5e358bdb` (Apache-2.0) · Evidence: rich

## 1. Goal
A small multi-purpose base board built on the NXP MCXN947 for mobile robots and drones: it runs from a 3S-12S
battery, talks on 100BASE-T1 automotive Ethernet and two CAN FD buses, carries an IMU, magnetometer and barometer,
and accepts add-on boards (camera, audio, SDIO, mikroBUS, display, ADC) through two board-to-board connectors [S].
Connectors follow the DS-009 (Pixhawk) standard [S]. Success: clean sensor data, reliable Ethernet/CAN, and stable
power across 3S-12S battery voltages [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| J1 VIN + T1 | in / bidirectional | battery 3S-12S and 100BASE-T1 pair on one cable | ~10-50 V; T1 100 Mbit/s, 100 Ω single pair | Molex Micro-Lock Plus 1×4 | [S] |
| J2 USB | bidirectional | USB 2.0 high speed device, ISP boot; VBUS powers board without battery | 480 Mbit/s, 90 Ω | USB-C (USB4105) | [S] |
| CAN0, CAN1 | bidirectional | CAN FD via TJA1462, two parallel connectors each | up to 5 Mbit/s, 120 Ω | JST-GH 1×4, top and bottom | [S] |
| J5 Debug | bidirectional | SWD/JTAG, console (DS-009) | 3.3 V | JST-SH 1×10 | [S] |
| J8, J9 B2B | bidirectional | add-on power (5 V 1 A, 3.3 V 500 mA, 1.8 V 200 mA), FlexComm, I3C, SDHC, SmartDMA, trace, analog | 300 mA per pin | Hirose DF40 50-pin, 0.4 mm, 3.0 mm stack ×2 | [S] |
| J13 RTC_BAT | in | RTC backup battery | ~3 V | JST-SH 1×2 | [S] |
| RGB LED chain | out | SK9822 data/clock out | 5 V logic | solder pads | [S] |
| ISP button | in | boot mode | — | tactile | [S] |

## 3. Power
- Battery 3S-12S (~9-50 V) on +BATT; LM74700 ideal-diode reverse protection [S/B].
- LM5160 synchronous buck (up to 65 V in, 1.5 A) from battery to +5V [B/I]; MPM3811 buck module 5 V → +3V3 [B/I];
  MIC5504 LDO to +1V8 [B].
- USB VBUS powers the board through NX5P3363 load switches when no battery is present [S/B].
- Separate analog/transceiver supplies (VDDA_AO, VDDA_TRX, VDD_BAT for RTC) [B].
- Rail limits on the add-on connector: 5 V 1 A, 3.3 V 500 mA, 1.8 V 200 mA [S].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | MCU | NXP MCXN947 | [S] |
| REQ-2 | Supply | 3S-12S battery | [S] |
| REQ-3 | Ethernet | 100BASE-T1 (TJA1103 PHY) | [S/B] |
| REQ-4 | CAN | 2 × CAN FD | [S] |
| REQ-5 | Sensors | ICM-45686 IMU, BMM350 magnetometer, BMP581 barometer | [S] |
| REQ-6 | USB | USB 2.0 HS device on USB-C | [S] |
| REQ-7 | Debug | 10-pin Pixhawk/DS-009 | [S] |
| REQ-8 | Add-ons | two DF40 50-pin B2B connectors with stated pin and rail limits | [S] |
| REQ-9 | Connectors | JST-GH/SH per DS-009 | [S] |

## 5. What we care about (in priority order)
1. Wide-input buck: up to ~50 V in (12S), fast edges at the LM5160 switch node; hot loop and keeping its field away
   from the magnetometer and IMU [I].
2. Sensor quality: magnetometer needs distance from inductors and high-current paths (battery input, buck); IMU
   sensitive to board flex and vibration, barometer to airflow and heat [I].
3. 100BASE-T1: single 100 Ω pair from TJA1103 through common-mode choke and coupling to the connector; RMII at 50 MHz
   between MCU and PHY [S/B/I].
4. USB 2.0 HS: 90 Ω pair to the MCU's HS PHY, ESD (PCMF1USB3S) [S/B].
5. CAN FD pairs to two parallel connectors each, 120 Ω differential, ESD [I].
6. Clocks: 24 MHz and 32.768 kHz MCU crystals, 25 MHz PHY crystal [B].
7. Dense two-sided assembly: connectors on both sides [S].

## 6. Constraints
- Compact board with connectors on both sides; the DF40 3.0 mm stack height fixes add-on board spacing [S].
- DS-009 connector standard and pinouts [S].

## 7. Parts
- Required or named by the source: MCXN947, ICM-45686, BMM350, BMP581, TJA1462 ×2, DF40TC(3.0)-50DP-0.4V ×2, Molex
  505578, USB4105, JST-GH/SH [S].
- Used by the reference board (free to change): TJA1103AHN, LM5160, MPM3811, MIC5504-1.8, LM74700, NX5P3363 ×2,
  PCMF1USB3S, SK9822 [B].

## 8. Open questions and assumptions
- Maximum continuous input current and any fuse [A]. LM5160 switching frequency [A].

## 9. Reference board (withhold for a description-only test)
6 copper layers, 36.5 × 46.0 mm, 213 footprints, 247 nets; 52 resistors, 95 capacitors, 10 inductors [B].
