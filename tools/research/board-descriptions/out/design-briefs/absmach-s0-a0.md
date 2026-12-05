# Abstract Machines A0: ESP32-C6 base board of a modular battery-capable IoT gateway

Corpus id: `absmach-s0-a0` · Source: https://github.com/absmach/s0 @ `9b12dd35dd39` (Apache-2.0) · Evidence: partial

## 1. Goal
The base board of the A0 modular IoT gateway for smart buildings, industrial sites and city infrastructure [S]. It
carries an ESP32-C6 module (Wi-Fi 6, Bluetooth 5 LE, 802.15.4 Thread/Zigbee) as main compute and radio, provides power
from USB-C, an external supply or a rechargeable battery, and offers two expansion slots (BUS1, BUS2) for plug-in radio
modules such as NB-IoT/LTE-M + GNSS, Wireless M-Bus or a 400 MHz sub-GHz radio [S]. Success: low-power battery
operation, working radios, and interchangeable modules in either slot [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB-C | bidirectional | power and ESP32-C6 native USB (D+/D-) | 5 V; 12 Mbit/s | USB-C | [S/B] |
| External supply | in | DC power (VIN) | up to ~40 V for the buck used (range not stated) | 2-pin 5 mm screw terminal | [S/B/A] |
| Battery | in | single-cell Li-ion/LiPo with charging (VBAT) | 3.7-4.2 V | JST EH 2-pin | [S/B] |
| Expansion BUS1/BUS2 | bidirectional | UART (RX/TX) + 5 GPIO/control per slot, power | 3.3 V logic | 4 × 1×8 sockets (two per slot) | [S/B] |
| Headers | bidirectional | SPI, I2C, GPIO | 3.3 V | two 2×23 BeagleBone-style P8/P9 headers | [B] |
| Debug | bidirectional | JTAG (MTCK/MTDI/MTDO/MTMS) | 3.3 V | 2×5 1.27 mm | [B] |
| Antenna | RF | 2.4 GHz | module antenna or u.FL (-1/U variant) | module | [S/B] |
| Buttons / switches | in | reset, boot, power slide switches | — | — | [B] |

## 3. Power
- Inputs: USB-C, external supply, battery [S]; source selection by slide switch and diodes [B/I].
- XL1509-5.0 buck (non-synchronous, ~150 kHz, up to 2 A; confirm) from the external input to 5 V [B/I].
- Two AMS1117-3.3 LDOs for 3.3 V (ESP32-C6 and expansion modules) [B]; cellular modules can draw ~0.5-2 A peaks, so
  confirm the rail budget [A].
- MCP73831 linear charger (up to 500 mA) for the battery [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Main SoC | ESP32-C6 module (Wi-Fi 6, BLE 5, 802.15.4) | [S] |
| REQ-2 | Power inputs | USB-C, external supply, battery with charging | [S] |
| REQ-3 | Expansion | two slots BUS1/BUS2 for SIM7080G, WMBUS, E07-400M10S modules | [S] |
| REQ-4 | Low power | optimised for battery operation | [S] |
| REQ-5 | Security | secure boot / flash encryption (SoC features) | [S] |

## 5. What we care about (in priority order)
1. ESP32-C6 antenna: module antenna at a board edge with copper keep-out; expansion modules (cellular, sub-GHz) have
   their own antennas and must not detune it [I].
2. Supply for radio peaks: expansion modules (LTE-M bursts) need low-impedance 3.3 V/5 V delivery and bulk
   capacitance; LDO dissipation from 5 V to 3.3 V at high current heats the board [I].
3. Buck converter (XL1509, ~150 kHz, diode-rectified) hot loop and switch node away from the radio [I].
4. Battery charging and low quiescent current paths for battery life [S/I].
5. USB 2.0 pair (90 Ω) [I].

## 6. Constraints
- Modular gateway: expansion slot pitch and position fixed so modules plug in [S/I].
- Manufactured at JLCPCB (gerbers and assembly files provided) [S].

## 7. Parts
- Required or named by the source: ESP32-C6 module [S].
- Used by the reference board (free to change): ESP32-C6-MINI-1/U, XL1509-5.0 buck, 2 × AMS1117-3.3, MCP73831 charger,
  SMXS slide switches, G-Switch USB-C, JST EH battery connector, 5 mm screw terminal [B].

## 8. Open questions and assumptions
- External supply voltage range [A].
- Current budget per expansion slot [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 54.63 × 86.28 mm, 131 footprints, 124 nets; 11 resistors, 14 capacitors, 1 inductor, 8 diodes, 2 LEDs [B].
