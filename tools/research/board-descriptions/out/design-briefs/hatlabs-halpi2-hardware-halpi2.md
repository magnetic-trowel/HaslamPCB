# HALPI2: Raspberry Pi CM5 carrier for marine and industrial use

Corpus id: `hatlabs-halpi2-hardware-halpi2` · Source: https://github.com/hatlabs/HALPI2-hardware @ `43a04926cf8c` (CERN-OHL-S-2.0) · Evidence: partial

## 1. Goal
A carrier board for the Raspberry Pi Compute Module 5 aimed at boats and industrial installations [S]. It adds a
supercapacitor-backed supply that lets the computer shut down cleanly when power fails, an RP2040 that handles power
sequencing, watchdog and monitoring, isolated NMEA 2000/CAN and RS-485, and the usual computer I/O [S]. Success: the
CM5 runs from a vehicle/boat DC supply, survives power loss with a graceful shutdown, and all high-speed interfaces
work [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| DC input | in | boat/vehicle supply | 12/24 V nominal class [A] | not stated | [I] |
| CM5 module | bidirectional | compute module | high-density | 2× CM5 board-to-board connectors | [S] |
| CAN / NMEA 2000 | bidirectional | isolated CAN 2.0B | up to 1 Mbit/s (NMEA 2000 at 250 kbit/s), 120 Ω | not stated | [S] |
| RS-485 | bidirectional | isolated serial, half duplex | up to ~10 Mbit/s class | not stated | [S/B] |
| USB 3.0 / 2.0 | bidirectional | via onboard hub | 5 Gbit/s, 90 Ω | 4× USB-A 3.0 | [S/B] |
| Gigabit Ethernet | bidirectional | 1000BASE-T, optional PoE | 100 Ω pairs | RJ45 with a separate SO-24 gigabit transformer (G2415S) + PoE header | [S/B] |
| HDMI | out | full-size HDMI via FPC | TMDS, 100 Ω | 2× FPC connectors | [S/B] |
| M.2 NVMe | bidirectional | PCIe x1 Gen2/3 | 85 Ω | M.2 slot | [S] |
| MIPI DSI | out | touchscreen display | ~1 Gbit/s per lane, 100 Ω | FPC | [S] |
| microSD, RTC coin cell, buttons, JST SH I2C/Qwiic | — | storage, timekeeping, user | — | — | [S/B] |

## 3. Power
- Input from the DC supply through an ideal-diode/reverse-protection controller (LM74800) [B]; input voltage and
  current are measured [S].
- Supercapacitor bank charged from the input, held up during outage; supercap voltage monitored [S]. Charger part not
  identified [A].
- Two TPS566238 synchronous bucks (~6 A class [I]) for 5 V and 3.3 V system rails [B/I]; USB port power switches
  AP22652/AP2553 [B].
- ESD: 25× RCLAMP0524P on external interfaces [B]. Isolation barrier for CAN and RS-485 [S]; each isolated side is
  fed by its own B0505S-1WR3 isolated 5 V to 5 V, 1 W DC-DC module (1.5 kV DC class isolation [I]) [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Compute module | Raspberry Pi CM5 | [S] |
| REQ-2 | Hold-up | supercapacitor sufficient for graceful shutdown | [S] |
| REQ-3 | Supervisory MCU | RP2040 (sequencing, watchdog, monitoring) | [S] |
| REQ-4 | CAN | isolated, NMEA 2000 / CAN 2.0B | [S] |
| REQ-5 | RS-485 | isolated | [S] |
| REQ-6 | Interfaces | USB 2.0 + 3.0 hub, GbE, HDMI, M.2 NVMe, DSI, RTC | [S] |
| REQ-7 | Analog monitoring | input V, supercap V, input I | [S] |

## 5. What we care about (in priority order)
1. High-speed pairs from the CM5: PCIe (85 Ω), USB 3.0 (90 Ω), HDMI TMDS and DSI (100 Ω), Ethernet MDI (100 Ω); matched
   intra-pair, continuous reference plane, minimal via transitions [I].
2. Buck converters: 5 V rail at several amps for CM5 + USB loads; hot loops and switch nodes away from the analog
   sensing and the high-speed pairs; f_sw ~600 kHz class, confirm from datasheet [I].
3. Isolation: CAN and RS-485 sides, each powered through a B0505S 1 W isolated converter, need creepage/clearance
   across the barrier (under the converter and the signal isolator) per the 1.5 kV class rating; no copper or plane
   crosses it [B/I].
   The Ethernet transformer is a second barrier: line side (and PoE, ~57 V) kept apart from logic ground [I].
4. Power-path and hold-up: input and supercap currents through the ideal-diode stage; current-sense accuracy [S/I].
5. ESD at every external connector, return to chassis/ground short [I].
6. Clocks: 24 MHz, 40 MHz and 32.768 kHz crystals near their ICs [B/I].

## 6. Constraints
- Must accept the CM5 mechanically (connector positions per the CM5 datasheet) [S/I].
- Board outline fits an AB-FA-12 enclosure (outline drawn on the board) [B]; mounting otherwise not stated [A]. Marine environment: conformal coating, wide temperature [A].

## 7. Parts
- Required or named by the source: Raspberry Pi CM5, RP2040, supercapacitors, coin-cell RTC [S].
- Used by the reference board (free to change): LM74800, 2× TPS566238, TCAN1044A-Q1, 2× SP3485, AP22652/AP2553 load
  switches, TMP112, RCLAMP0524P, USB3 hub (π141M31 marking), USB3-A connectors, Xunpu FPCs, JST SH connectors, 2× B0505S-1WR3 isolated DC-DC, G2415S SO-24 Ethernet
  transformer [B].

## 8. Open questions and assumptions
- Input voltage range and transient (load dump) rating [A].
- Supercap capacitance, voltage and hold-up time [A].
- Isolation voltage rating of the CAN/RS-485 barrier beyond the converters' ~1.5 kV DC class [A].

## 9. Reference board (withhold for a description-only test)
6 copper layers, 187.0 × 109.0 mm, 739 footprints, 536 nets; 154 resistors, 189 capacitors, 10 inductors, 38 diodes,
12 LEDs, 12 transistors; silk mentions jumper options (Manual/Auto enable, shutdown delays) [B].
