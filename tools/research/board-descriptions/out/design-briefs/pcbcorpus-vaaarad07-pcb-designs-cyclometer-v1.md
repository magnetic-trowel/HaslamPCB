# Cyclometer v1: STM32F446 bicycle computer measuring speed, distance and ride time

Corpus id: `pcbcorpus-vaaarad07-pcb-designs-cyclometer-v1` · Source: https://github.com/Vaaarad07/PCB_Designs @ `34fd3602b267` (MIT) · Evidence: partial

## 1. Goal
A minimal bicycle dashboard that measures, stores and displays speed, distance and time of rides, built around an
STM32F446 [S]. It reads a Hall-effect wheel sensor, an IMU and optionally GPS, shows data on an SPI LCD, logs to
EEPROM and can link over a Bluetooth module; it runs from a charged LiPo [B/I]. Success: accurate speed and distance,
day-long battery operation, readable display [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB-C | in / bidirectional | charging 5 V and USB FS data | 12 Mbit/s, 90 Ω | USB-C receptacle | [B] |
| Batteries | in | main LiPo and backup battery | 3.7 V | headers/pads | [B] |
| LCD | out | SPI TFT display module | 3.3 V SPI | 1×14 + 1×4 sockets | [B] |
| GPS | in | UART GPS module | 3.3 V | 1×4 socket | [B] |
| BLE module | bidirectional | nRF module over SPI/UART (REQN/RDYN) | 3.3 V | 1×9 socket | [B] |
| Hall sensor | in | wheel pulse | digital | 1×3 header | [B] |
| Debug | bidirectional | SWD (SWDIO, SWCLK, SWO) | 3.3 V | header | [B] |
| Buttons, LEDs | in/out | 2 buttons, ~10 LEDs | — | — | [B] |

## 3. Power
- USB 5 V → TP4056 linear Li-ion charger (up to 1 A, set by resistor) [B/I].
- Battery → LDK130 adjustable LDO (300 mA) → +3.3V [B]. MCU, IMU and LCD load ~50-150 mA, GPS and BLE extra [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Function | measure, store and display speed, distance, time | [S] |
| REQ-2 | MCU | STM32F446 | [S] |
| REQ-3 | Sensors | MPU-6050 IMU, Hall wheel sensor | [B] |
| REQ-4 | Storage | AT24CS32 EEPROM | [B] |

## 5. What we care about (in priority order)
1. Battery life and charger heat: linear charging dissipates up to ~1 W [I].
2. HSE crystal next to the MCU with its load capacitors [B/I].
3. USB FS pair, 90 Ω, short [I].
4. Mechanical fit on a handlebar enclosure with display and modules plugged in [I].

## 6. Constraints
- Two-layer board, plug-in modules for LCD, GPS and BLE [B].

## 7. Parts
- Required or named by the source: STM32F446 [S].
- Used by the reference board (free to change): STM32F446RCT, MPU-6050, TP4056, LDK130-ADJ, AT24CS32, XKB USB-C [B].

## 8. Open questions and assumptions
- Battery capacity; whether the backup battery powers RTC only [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 58.83 × 94.03 mm, 88 footprints, 107 nets; silk "Main Batt", "Backup Batt" [B].
