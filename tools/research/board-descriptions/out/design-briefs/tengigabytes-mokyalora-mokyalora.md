# MokyaLora: standalone Meshtastic LoRa feature phone with keyboard, display and GNSS

Corpus id: `tengigabytes-mokyalora-mokyalora` · Source: https://github.com/tengigabytes/MokyaLora @ `0783a3b35bac` (CERN-OHL-S-2.0) · Evidence: rich

## 1. Goal
A handheld, battery-powered "feature phone" for the Meshtastic LoRa mesh network: users type messages on a 36-key
physical keyboard, read them on a 2.4" IPS display and share position from a built-in GNSS, with no smartphone
needed [S]. Success: long LoRa range and GNSS sensitivity in a pocket device, day-long battery life with USB-C
charging, all subsystems validated (Rev A bring-up complete) [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB-C | bidirectional | charging and USB CDC to RP2350 | USB 2.0 FS 90 Ω; 5 V input, charger up to ~1-2 A [I] | USB-C (GCT USB4105) | [S/B] |
| LoRa antenna | RF | SX1262 sub-GHz (868/915 MHz) | up to +22 dBm, 50 Ω | chip antenna + U.FL | [S/B] |
| GNSS antenna | RF in | Teseo-LIV3FL L1 | 1575 MHz, 50 Ω | chip antenna + U.FL | [S/B] |
| Display | out | ST7789VI 2.4" 240×320 IPS TFT module (Newhaven NHD-2.4-240320AF-CSXP), 8-bit 8080 bus (DB8-15), backlight | 3.3 V | FPC connector | [S/B] |
| Keyboard | in | 6×6 matrix, 36 keys + extra (38 switches), key backlight | 3.3 V | on-board switches | [S/B] |
| Battery | in/out | Li-ion cell, BSI thermistor | 3.0-4.2 V | 3-pin JST SH / board connector | [S/B] |
| Audio / mic | out/in | NAU8315 class-D amp, IM69D130 PDM mic | — | speaker pads | [S/B] |
| Vibration motor | out | MTR_PWM | — | pads | [B] |
| Debug | bidirectional | SWD, UART | 3.3 V | pads/connector | [S/B] |

## 3. Power
- BQ25622 switching charger (single cell, power-path VSYS, ~1.5 MHz, confirm) from USB VBUS; BQ27441 fuel gauge [S/B].
- TPS62840 ultra-low-Iq buck VSYS to 3.3 V (VCC_3V3) [B/I]; TPS7A20 LDO for 1.8 V (flash/PSRAM) [B/I]; RP2350 core
  1.1 V from its internal regulator [B/I].
- LM27965 LED driver for display and key backlight [S].
- Power button with PWR_nQON (charger ship-mode wake) [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | MCU | RP2350B | [S] |
| REQ-2 | LoRa | SX1262 | [S] |
| REQ-3 | GNSS | Teseo-LIV3FL | [S] |
| REQ-4 | Display | 2.4" IPS, ST7789VI, 8080 parallel | [S] |
| REQ-5 | Keyboard | 36-key physical keyboard | [S] |
| REQ-6 | Memory | W25Q128JW flash + APS6404L 8 MB PSRAM at 75 MHz | [S] |
| REQ-7 | Sensors | LIS2MDL magnetometer, LSM6DSV16X IMU, LPS22HH barometer | [S] |
| REQ-8 | Battery | BQ25622 charger, BQ27441 fuel gauge | [S] |

## 5. What we care about (in priority order)
1. Two RF paths: LoRa sub-GHz up to +22 dBm and GNSS L1 receive at -130 dBm level; 50 Ω lines with ground fencing,
   antenna keep-outs, and isolation so LoRa TX and digital noise (display bus, QSPI, switchers) do not desensitise
   GNSS [S/I].
2. Magnetometer: must stay away from currents and magnetised parts (speaker, motor, inductors, battery leads) or
   heading is corrupted [I].
3. Switching converters (charger ~1.5 MHz, TPS62840 buck, RP2350 core regulator): hot loops tight, inductors away
   from the magnetometer and RF front ends [I].
4. QSPI flash/PSRAM at 75 MHz and the 8080 display bus: short, matched groups [S/I].
5. Battery and charge path: up to ~1-2 A, thermistor sensing of the cell [B/I].
6. Low standby current: ultra-low-Iq parts and leakage-aware pull-ups [I].
7. USB 2.0 FS 90 Ω pair with ESD at the connector [B/I].

## 6. Constraints
- Handheld phone form factor: keyboard and display on one face, enclosure-defined outline and connector positions [S/I].
- 6-layer build, IPC-6012 / IPC-A-600 Class 2 fabrication (fab notes on board) [B].
- BGA parts (Teseo-LIV3FL LGA, BQ25622 WCSP) [B].

## 7. Parts
- Required or named by the source: RP2350B, SX1262, Teseo-LIV3FL, ST7789VI TFT, BQ25622, BQ27441, LM27965, W25Q128JW,
  APS6404L, LIS2MDL, LSM6DSV16X, LPS22HH, NAU8315, IM69D130 [S].
- Used by the reference board (free to change): TPS62840 buck, TPS7A2033 LDO, 32 MHz TCXO/crystal for LoRa, 12 MHz
  crystal, M830120 and M620720 chip antennas, 2× U.FL, GCT USB-C, Molex 54132 FPC, 38 SWT0105 key switches,
  Newhaven NHD-2.4-240320AF-CSXP display module, PUI HD-EMB1104 audio transducer (speaker or buzzer, to confirm [A])
  [B].

## 8. Open questions and assumptions
- LoRa band (868 vs 915 MHz) and matching network values [A].
- Audio and mic are to be removed in Rev B [S]; the brief includes them as in Rev A.

## 9. Reference board (withhold for a description-only test)
6 copper layers, 66.0 × 105.0 mm, 443 footprints, 287 nets; 103 resistors, 92 capacitors, 13 inductors, 45 diodes
(including key backlight LEDs), marked partially routed in the corpus [B].
