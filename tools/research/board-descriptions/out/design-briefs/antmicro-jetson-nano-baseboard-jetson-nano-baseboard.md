# Antmicro Jetson Nano Baseboard: compact carrier for Jetson Nano / Xavier NX / TX2 NX modules with camera, display and PCIe I/O

Corpus id: `antmicro-jetson-nano-baseboard-jetson-nano-baseboard` · Source: https://github.com/antmicro/jetson-nano-baseboard @ `d8d0b2d71ab4` (Apache-2.0) · Evidence: rich

## 1. Goal
A small carrier board that hosts an NVIDIA Jetson Nano, Xavier NX or TX2 NX system-on-module in its SO-DIMM socket and
breaks out the module's high-speed I/O for embedded vision and edge-AI products [S]. Users plug in up to four MIPI
CSI-2 cameras over flat cables, a display (micro HDMI or mini DisplayPort), Gigabit Ethernet, a USB-C host port and an
NVMe/PCIe device on M.2 [S]. Success: every high-speed link trains at its full rate, the module boots from the board's
supply, and the board fits a 100 × 55 mm outline [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| DC input | in | board and module power | wide-input DC, range not stated (buck accepts ~3.5-36 V class) | barrel jack | [B/A] |
| SoM socket | bidirectional | Jetson Nano / Xavier NX / TX2 NX | 260-pin SO-DIMM; 5 V module supply | SO-DIMM socket | [S/B] |
| Cameras | in | up to 4 × 2-lane or 3 × 4-lane MIPI CSI-2, camera I2C, 3.3 V camera power | D-PHY ~1.5-2.5 Gbit/s per lane, 100 Ω differential | 2 × 50-pin FFC | [S/B/I] |
| Micro HDMI | out | TMDS video, DDC, HPD, CEC | HDMI 1.4/2.0 class, 100 Ω differential; DDC at 5 V | micro HDMI (type D) | [S/B] |
| Mini DisplayPort | out | 4 main-link lanes + AUX, HPD | DP 1.2/1.4 class, 100 Ω differential | mini DP receptacle | [S/B] |
| Gigabit Ethernet | bidirectional | 4 MDI pairs + LEDs | 1000BASE-T, 100 Ω differential | RJ45 with magnetics | [S/B] |
| USB-C host | bidirectional | USB 3.x SuperSpeed + USB 2.0, CC | 5 Gbit/s, 90 Ω differential; VBUS source current-limited | USB-C receptacle | [S/B] |
| Micro USB OTG | bidirectional | module USB 2.0 OTG / recovery | 480 Mbit/s, 90 Ω | micro USB | [B] |
| Micro USB debug | bidirectional | UART console via USB-UART bridge | 12 Mbit/s full speed | micro USB | [S/B] |
| M.2 key M | bidirectional | PCIe x4 for NVMe SSD | PCIe Gen2/3, 85 Ω differential, AC-coupled TX | M.2 socket | [S/B] |
| CAN | bidirectional | CAN bus from module | CANH/CANL, 120 Ω | small JST SH header | [B/I] |
| Fan | out | 5 V fan with PWM and tach | ~0.1-0.3 A | 4-pin PicoBlade | [B] |
| RTC battery | in | backup for module RTC | coin cell, µA | — | [S/B] |
| Buttons / control | in | power, reset, recovery, shutdown | logic level | — | [B] |

## 3. Power
- Input: DC barrel jack; exact input range not stated [B/A].
- 5 V system rail (5V0_SYS) from a synchronous buck controller (LM62440-Q1, up to 36 V in, ~4 A class, 400 kHz or
  2.2 MHz selectable; confirm from datasheet) [B/I]. Loads: the Jetson module (up to ~10-15 W, i.e. 2-3 A at 5 V),
  USB-C VBUS, fan, M.2 SSD (via 3.3 V) [I].
- 3.3 V rails (3V3_SYS, camera 3V3_FFC1/2) from LM3671 2 MHz bucks (600 mA each) [B/I]; an M.2 SSD may draw up to
  ~2.5 A at 3.3 V, so confirm where the M.2 3.3 V comes from [A].
- 1.8 V rails (1V8_SYS, 1V8_DBG) from TPS7A05 LDOs [B].
- USB VBUS outputs through NCP380 current-limit switches with fault flags [B].
- ESD protection on HDMI/DP (TPD8S009) [B]; RTC backup battery input [S].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Supported modules | Jetson Nano, Xavier NX, TX2 NX (SO-DIMM) | [S] |
| REQ-2 | Camera inputs | up to 4 × CSI-2 2-lane or 3 × 4-lane via 2 × 50-pin FFC | [S] |
| REQ-3 | Video outputs | micro HDMI and mini DisplayPort | [S] |
| REQ-4 | Ethernet | Gigabit, RJ45 | [S] |
| REQ-5 | USB | USB-C host (DFP) port; micro USB debug | [S] |
| REQ-6 | Storage / expansion | M.2 key M with PCIe x4 | [S] |
| REQ-7 | Board ID | EEPROM for ID / serial number | [S] |
| REQ-8 | RTC | battery backup | [S] |
| REQ-9 | Outline | 100 × 55 mm | [S] |

## 5. What we care about (in priority order)
1. Multi-gigabit differential links: PCIe x4 (85 Ω), USB 3.x SuperSpeed (90 Ω) through the HD3SS3220 orientation mux,
   DP main link and HDMI TMDS (100 Ω), CSI-2 lanes (100 Ω) — intra-pair skew within a few ps, length matching within
   each link group, continuous reference plane, AC coupling caps on transmit lanes, few layer changes [I].
2. SoM socket breakout: the SO-DIMM pin field carries nearly every signal and the 5 V module current; dense fan-out
   on a many-layer stack [B/I].
3. 5 V buck: input up to tens of volts, several amps out, switching at 0.4-2.2 MHz; hot loop and switch node (5V_SW)
   are the main noise source next to the camera and display links [B/I].
4. Gigabit Ethernet MDI pairs (100 Ω) from module to RJ45 magnetics, with isolation between line side and logic [I].
5. Connector-edge ESD: HDMI, DP, USB, Ethernet need their protection parts at the connector [I].
6. Small LM3671 bucks (2 MHz) for 3.3 V rails and camera supplies; low-noise 1.8 V LDOs [B/I].
7. Fan header and thermal: the Jetson module dissipates up to ~15 W and relies on its own heat sink and fan [I].

## 6. Constraints
- Outline 100 × 55 mm [S]; all external connectors (RJ45, USB-C, micro HDMI, mini DP, micro USB, barrel jack) on board
  edges [I].
- SO-DIMM socket matching the Jetson module height/keep-out (custom socket footprint) [B].
- Board silk recommends a specific stackup and finish (see section 9) [B].

## 7. Parts
- Required or named by the source: Jetson SO-DIMM socket, RJ45, micro USB, USB-C, micro HDMI, mini DisplayPort,
  2 × 50-pin FFC, M.2 key M, EEPROM [S].
- Used by the reference board (free to change): LM62440-Q1 buck controller, 2 × LM3671 buck, 2 × TPS7A05 LDO,
  2 × NCP380 current-limit switch, HD3SS3220 USB-C DRP/mux, 2 × TPD8S009 HDMI/DP ESD, PCA9547 I2C mux (camera I2C),
  PCA9517 I2C buffer, FT232R USB-UART, 74HC00/74LVC1G126/74LV1T125 glue logic, Bel RJ45 with magnetics [B].

## 8. Open questions and assumptions
- DC input voltage range and maximum input current [A].
- Source of M.2 3.3 V and its current budget (an NVMe SSD can draw ~2.5 A) [A].
- PCIe generation targeted (depends on module: Nano Gen2, Xavier NX Gen4 x4 limited by board) [A].
- CAN transceiver: CANH/CANL nets exist, but no transceiver IC is listed; check whether it is on the module side [A].

## 9. Reference board (withhold for a description-only test)
8 copper layers, 100.23 × 55.0 mm, 391 footprints, 488 nets; 139 resistors, 90 capacitors, 11 inductors, 18 diodes,
9 transistors; partially routed in the corpus; silk carries "Recommended PCB stackup" and finish notes [B].
