# Libre Solar BMS C1: 3-16S lithium battery management system with a 100 A high-side switch

Corpus id: `libresolar-bms-c1-bms-c1` · Source: https://github.com/LibreSolar/bms-c1 @ `0ca09706f499` (CERN-OHL-W-2.0) · Evidence: rich

## 1. Goal
Protect and monitor a series lithium battery pack of 3 to 16 cells (LiFePO4, NMC and similar) used for off-grid
energy storage and light electric vehicles [S]. The board measures every cell voltage, the pack voltage and current
and several temperatures, balances cells, and disconnects the pack through a high-side MOSFET switch on a fault [S].
It reports over CAN or RS-485, USB, UART, I2C and Bluetooth/Wi-Fi [S]. Success: continuous 70-100 A through the switch
without overheating, accurate cell and current measurement, safe disconnect on over/under-voltage, over-current and
over-temperature [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Battery terminals BAT+/BAT- | in | pack power | 3-16 cells, up to ~60 V; 70-100 A continuous | M5 screw terminals (high-current SMD terminals) | [S] |
| Pack terminals PACK+/PACK- | out | switched pack power to load/charger | same current, through the high-side switch | M5 screw terminals | [S] |
| Cell sense taps C1+..C16+ | in | individual cell voltages, balancing current | 0-~4.3 V per cell, mV accuracy | multi-pin wire-to-board connector (2x12) | [S/B] |
| Temperature sensors | in | pack temperatures (2x), MOSFET and shunt temperature | NTC thermistors | small 2/3-pin connectors, on-board NTCs for FETs and shunt | [S/B] |
| CAN / RS-485 | bidirectional | host communication | CAN 125 k-1 Mbit/s; RS-485 half duplex | one shared connector | [S] |
| USB | bidirectional | CDC-ACM console and JTAG debug | USB 2.0 full speed, 90 Ω differential | USB-C receptacle | [S/B] |
| UART, I2C | bidirectional | expansion / debugging | 3.3 V logic | JST PH headers | [S/B] |
| Bluetooth LE, Wi-Fi | RF | wireless monitoring | 2.4 GHz | module antenna | [S] |
| Buttons | in | wake / user input | — | 2 tactile switches | [B] |
| Status LEDs | out | status | — | red and green LED | [B] |

## 3. Power
- Source: the battery pack itself (3-16 cells, roughly 9-60 V) [S/I].
- Logic supply: a buck converter (LMR38010 class, up to ~60 V in) from the pack to 3.3 V for the ESP32-C3 and
  transceivers; the bq76952 also provides an internal regulator (REG18) [B]. Load: ESP32-C3 radio peaks ~350 mA at
  3.3 V, transceivers tens of mA [I].
- Main path: high-side N-channel MOSFET switch (charge and discharge FETs, driven by the bq76952's charge pump) with a
  current shunt in the return path, 70-100 A continuous [S/B].
- Protection: fuse on the logic supply input, reverse/overvoltage protection of the converter input, TVS on the
  communication lines [I/B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Cell count | 3-16 in series | [S] |
| REQ-2 | Continuous current through switch and shunt | 70-100 A (depends on MOSFETs and heat sink fitted) | [S] |
| REQ-3 | Cell chemistry | LiFePO4, NMC, configurable | [S] |
| REQ-4 | Measurements | each cell voltage, pack voltage, pack current, 4 temperatures (2 pack, MOSFET, shunt) | [S] |
| REQ-5 | Battery monitor / protector | TI bq76952 | [S] |
| REQ-6 | Microcontroller | ESP32-C3 (Wi-Fi, BLE) | [S] |
| REQ-7 | Interfaces | CAN, RS-485 (shared connector), USB, UART, I2C | [S] |
| REQ-8 | Heat removal | heat sink on the back side of the board | [S] |
| REQ-9 | Terminals | M5 screw terminals for battery and pack | [S] |

## 5. What we care about (in priority order)
1. High-current path: 70-100 A from BAT+ through the MOSFET switch and the shunt to PACK; copper resistance sets
   conduction loss (I²R at 100 A: every 0.1 mΩ is 1 W) and current-crowding at the terminals and FET pads; needs the
   current, the FET R_DS(on) and the copper weight (thick outer and inner copper) [S/I].
2. Heat: MOSFETs and shunt dissipate several watts at full current and must reach the back-side heat sink through the
   board; their temperatures are measured (NTCs on FETs and shunt), so the sensors must see the heat they guard [S/I].
3. Current-measurement accuracy: the shunt's sense lines (SRP/SRN) are a low-millivolt Kelvin measurement into the
   bq76952; keep them as a differential pair away from the switched high-current copper and the buck converter's
   switch node [I].
4. Cell-voltage accuracy: 16 sense lines (VC0-VC16) with RC filters into the bq76952 at mV accuracy; the cells span
   up to ~60 V, so adjacent taps differ by one cell voltage and the far ends by the full pack voltage (spacing by
   voltage difference) [I].
5. Switching converter: the buck from pack voltage (up to ~60 V) to 3.3 V is the main noise source; give its
   topology, input range, output current (~0.5 A) and switching frequency (~2 MHz class, confirm from the part) so its
   hot loop is priced [B/I].
6. High voltage spacing: up to ~60 V between pack nets and logic; clearances by the IPC voltage table [I].
7. Interfaces: USB 2.0 full-speed differential pair (90 Ω), CAN and RS-485 differential pairs (120 Ω) with ESD
   protection at the connector [B/I].
8. RF: the ESP32-C3 module antenna needs copper keep-out and the module at a board edge [I].

## 6. Constraints
- Board is a compact, centralised BMS with a back-side heat sink; the board stack must carry heat to the back [S].
- 4-layer PCB with 70 µm copper on outer and inner layers (stated on the board) [B]; heavy copper is needed for the
  current [I].
- M5 screw terminals for the high-current connections; a separate mechanical design (enclosure, back plate) exists, so
  terminal and mounting positions are fixed by it [S].
- Population options set the current rating (MOSFET count/type, heat sink) [S].

## 7. Parts
- Required or named by the source: TI bq76952 battery monitor/protector; Espressif ESP32-C3 (module) [S].
- Used by the reference board (free to change): ESP32-C3-MINI-1 module, LMR38010 buck converter, SN65HVD230 CAN
  transceiver, SN65HVD75 RS-485 transceiver, USB-C receptacle (USB 2.0), Molex Micro-Fit 2x12 for cell taps, JST PH
  headers, Würth PowerOne SMD terminals, ~12 power and small-signal transistors, shunt resistor [B].

## 8. Open questions and assumptions
- Maximum pack voltage and transient rating (16 × 4.2 V = 67 V for NMC; load dump on LEV use) [A].
- Number of parallel MOSFETs and their R_DS(on) for the 100 A option [A].
- Balancing current per cell (bq76952 internal balancing is ~tens of mA unless external FETs are added) [A].
- Shunt value (sets current resolution and dissipation; ~0.1-0.3 mΩ class at 100 A) [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 135.0 × 70.0 mm, 210 footprints, 142 nets; 64 resistors, 47 capacitors, 1 inductor, 23 diodes,
12 transistors; silk notes "4-layer PCB, 70 µm outer and inner layers, silkscreen top only" [B].
