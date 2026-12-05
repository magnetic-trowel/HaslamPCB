# One-Air-Max: solar and battery powered ESP32-C6 air-quality sensor node (KiCad demo)

Corpus id: `kicad-demos-openair-max-one-air-max` · Source: https://gitlab.com/kicad/code/kicad.git @ `69cafb907ebc` (CC-BY-SA-4.0) · Evidence: partial

## 1. Goal
An outdoor/indoor air-quality monitoring node [S]: an ESP32-C6 (Wi-Fi 6, BLE, 802.15.4) reads plug-in sensors for
particulate matter (two PM sensors), CO2, NO2 and a further gas sensor over UART/I2C and reports wirelessly [B/I].
It runs from a 2-cell battery charged from USB-C or a solar panel, switches each sensor's supply off between
readings, and uses a nano-power timer watchdog [B/I]. Success: long unattended operation on solar plus battery,
reliable sensor readings and wireless uplink [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB-C | in + bidirectional | 5 V charge input, USB 2.0 data to ESP32-C6 | 5 V (up to 20 V with PD [A]); USB FS 90 Ω | USB-C | [B] |
| Solar input | in | Solar+ | panel voltage, 5-20 V class [A] | connector | [B] |
| Battery | bidirectional | 2-cell Li-ion (BAT1/BAT2, BAT_TH thermistor) | 6-8.4 V [I] | connector | [B/I] |
| Sensor ports ×6 | out/in | switched power VOUT1-6, UARTs (PM1, PM2, CO2, CE), I2C, enables | 3.3/5 V | connectors | [B] |
| Wi-Fi/BLE | RF | 2.4 GHz | module antenna | ESP32-C6-WROOM-1 | [B] |
| Button | in | BOOT/user | — | tactile | [B] |

## 3. Power
- Charger: BQ25672 buck-boost charger with power path (SYS) for 1-4 cells from USB or solar, two switch nodes
  (SW1/SW2), ~750 kHz-1.5 MHz (confirm), ILIM/HIZ control [B/I].
- Protection: BQ7790512 2-cell protector with external CHG/DSG FETs and current sense (SRP/SRN) [B/I].
- Rails: TPS62903 and TPS62902 synchronous bucks (2.5 MHz class, confirm) to +3V3 and +5V [B/I]; TPS2117 power mux
  (+5VUSB/+5VBAT → VMUX) [B]; TPS27081 load switches (6×) gate each sensor supply [B].
- TPL5010 nano-timer as watchdog/wake source [B].
- Loads: PM sensors ~80-100 mA at 5 V each while fan runs; ESP32-C6 TX peaks ~300 mA [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Function | air-quality sensor node | [S] |
| REQ-2 | Sensors supported | PM (×2), CO2, NO2, one more gas/UART sensor [B] | [B/I] |
| REQ-3 | Power sources | USB-C, solar, 2-cell battery | [B/I] |
| REQ-4 | Per-sensor power switching | 6 load switches | [B] |
| REQ-5 | UART expansion | WK2132 SPI/I2C-to-dual-UART bridge with 14.7456 MHz crystal | [B] |
| REQ-6 | Storage | AT24CM02 2 Mbit EEPROM | [B] |

## 5. What we care about (in priority order)
1. Charger power stage: buck-boost with two switch nodes and four FETs (integrated) — input and output hot loops,
   inductor, PGND return; currents up to ~2-3 A [B/I].
2. Battery current sensing (SRP/SRN) for the protector: Kelvin connection across the shunt, away from switch nodes [B/I].
3. RF: ESP32-C6 module antenna at a board edge with copper keep-out; away from charger and buck switching [I].
4. Low quiescent current: leakage paths, load-switch control and divider values define standby life on battery [I].
5. Buck converters for 3.3 V and 5 V: hot loops and feedback routing [B/I].
6. Battery thermistor (BAT_TH) and battery voltages: 2-cell spacing is low voltage, no special clearance [I].
7. USB 2.0 pair (90 Ω) [B].

## 6. Constraints
- KiCad 10 demo project; 4-layer board [S/B].

## 7. Parts
- Used by the reference board (free to change): ESP32-C6-WROOM-1-N8, BQ25672RQM, BQ7790512PW, TPS62903, TPS62902,
  TPS2117, TPS27081A ×6, TPL5010, WK2132-ISSG, AT24CM02, 14.7456 MHz oscillator, GT-USB-7010ASV USB-C [B].

## 8. Open questions and assumptions
- Sensor models and their connectors (not in parts list) [A].
- Solar panel voltage and battery capacity [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 99.45 × 72.0 mm, 210 footprints, 156 nets; 74 resistors, 73 capacitors, 3 inductors, 9 diodes,
2 transistors [B].
