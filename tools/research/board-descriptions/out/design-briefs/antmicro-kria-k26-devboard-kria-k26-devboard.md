# Antmicro Kria K26 Devboard: carrier board for the AMD-Xilinx Kria K26 system-on-module

Corpus id: `antmicro-kria-k26-devboard-kria-k26-devboard` · Source: https://github.com/antmicro/kria-k26-devboard @ `9ead4dfc5b29` (Apache-2.0) · Evidence: rich

## 1. Goal
A development carrier for the Kria K26 SoM (Zynq UltraScale+ MPSoC) that brings the module's I/O out to standard
connectors and generates the supply rails the module and peripherals need [S]. Users are embedded/FPGA engineers
building vision and edge-compute prototypes with cameras, display and networking [S/I]. Success: the SoM boots from the
board's supplies under any of three power sources, and every listed interface (Ethernet, DisplayPort, USB 3, M.2 key
E, dual MIPI CSI-2, PMOD, microSD, JTAG/debug) works at its rated speed [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Kria K26 SoM | bidirectional | all PS/PL I/O, GTR serial lanes, power | SoM board-to-board connectors | 2x Samtec ADM6 4x60 high-speed plugs | [S/B] |
| Gigabit Ethernet + PoE | bidirectional / power in | 1000BASE-T, 4 pairs (TD_A..TD_D); PoE powered device | 100 Ω pairs; PoE ~37-57 V | RJ45 with magnetics | [S/B] |
| DisplayPort | out | video, 2 GTR lanes + AUX + HPD | HBR/HBR2 class (up to 5.4 Gb/s per lane) [I] | DP receptacle | [S/B] |
| USB 3.2 Gen 1 | bidirectional | 4 host ports | 5 Gb/s SuperSpeed + USB 2.0 | 2 dual-stacked USB-A | [S/B] |
| USB-C debug | bidirectional | FTDI JTAG to the SoM + UART console | USB 2.0 full/high speed | USB-C receptacle | [S/B] |
| USB-C PD | power in | USB Power Delivery sink | up to 20 V [I] | USB-C receptacle | [S/B] |
| DC jack | power in | external PSU | ~12 V [A] | barrel jack | [S/B] |
| M.2 key E | bidirectional | Wi-Fi/Bluetooth card: PCIe lane + USB 2.0 | PCIe Gen2 class [I] | M.2 E socket | [S/B] |
| 2x MIPI CSI-2 | in | cameras, 4 data lanes + clock each, plus CCI I2C, reset, sync | D-PHY ~1.5-2.5 Gb/s per lane [I] | FFC connector (camera accessory compatible) | [S/B] |
| PMOD | bidirectional | 8 GPIO + power | 3.3 V | 2x6 right-angle socket | [S/B] |
| microSD | bidirectional | SD 3.0 UHS-I | up to 104 MB/s, 1.8/3.3 V signalling | microSD socket | [S/B] |
| Fan / aux header, buttons, LEDs | misc | user I/O | 3.3 V | JST SH 8-pin, tactile switches, LEDs | [B] |

## 3. Power
- Sources: DC jack, PoE (802.3af/at powered device; a CUI PDQE30-Q48 isolated 30 W DC-DC module, 18-75 V in, makes
  POE_12V) and USB-C PD sink; three LTC4358 ideal-diode
  controllers OR them onto a common DC_MAIN_BUS [S/B].
- Rails from DC_MAIN_BUS through nine synchronous bucks (7x AP62301, 2x RT6236A): SOM_5V, USB_5V, PS_3V3, PS_2V5,
  PS_1V8, PS_1V2, PS_1V0, PL_3V3, PL_1V2 [B]; the PS/PL I/O-bank rails are enabled by the SoM (VCCOEN_PS_M2C,
  VCCOEN_PL_M2C) [B/I]. Switching frequencies in the 0.5-2.2 MHz range, confirm from datasheets [I].
- Two 3.3 V LDOs (NCP730) for quiet/always-on loads, voltage supervisors (TPS3840) and USB port power switches
  (TPS2066) [B].
- Protection: ESD arrays (TPD4E05U06) on USB, DP and other external lines; TVS on USB-C CC/data [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Module | AMD-Xilinx Kria K26 SoM | [S] |
| REQ-2 | Ethernet | Gigabit, with PoE powering | [S] |
| REQ-3 | Video out | DisplayPort | [S] |
| REQ-4 | USB host | 4x USB 3.2 Gen 1 | [S] |
| REQ-5 | Debug | USB-C, FTDI-based JTAG and UART | [S] |
| REQ-6 | Wireless expansion | M.2 key E | [S] |
| REQ-7 | Cameras | 2x 4-lane MIPI CSI-2, compatible with Antmicro camera/bridge accessories (OV9281 dual, SDI-MIPI, HDMI-MIPI) | [S] |
| REQ-8 | Storage | microSD, SD 3.0 UHS-I | [S] |
| REQ-9 | Power options | PoE, USB-C PD, DC jack | [S] |
| REQ-10 | Expansion | PMOD | [S] |

## 5. What we care about (in priority order)
1. Multi-gigabit serial lanes (GTR): DisplayPort, USB 3, PCIe to M.2, with their AC-coupling caps and reference clocks
   (GTR_REFCLK0-3, 100 MHz PCIe ref); 85-100 Ω differential, intra-pair skew to a few ps, reference-plane continuity
   and minimal via stubs [B/I].
2. MIPI CSI-2 D-PHY lanes (2 x 4 data + clock), 100 Ω differential, matched within each camera port [S/I].
3. Power tree: nine bucks from a 12-20 V bus, several amps on the low-voltage SoM rails; each buck's hot loop (input
   cap, switch, ground) is the dominant noise source; keep switch nodes away from the camera, DP and clock nets [B/I].
4. Power-path ORing and PoE front end: PoE input carries up to ~57 V and feeds an isolated DC-DC module (PDQE30-Q48,
   1500 V class input-output isolation [I]); keep the isolation barrier under the module free of copper crossing it
   and give the 57 V side voltage-appropriate clearance [B/I].
5. SoM board-to-board connectors (2x Samtec ADM6, 240 pins each): carry the GTR lanes and all module power; fine
   pitch fan-out with impedance-controlled breakout and low-inductance power pins [B/I].
6. Gigabit Ethernet MDI pairs to the RJ45 magnetics: 100 Ω differential, pairs matched [B/I].
7. USB 2.0 pairs (FTDI, M.2, hubs, PD port) at 90 Ω with ESD at the connectors [B/I].
8. Clock sources (25, 26, 27, 24, 100, 125 MHz oscillators): short, quiet routes, away from switchers [B/I].
9. microSD UHS-I bus (up to 208 MHz SDR104 class) through level translators; length-match CLK/CMD/DAT [I].

## 6. Constraints
- Devkit form with the SoM mounted on the carrier; connectors on board edges for cable access [I].
- Designed in KiCad 7 [S].
- Controlled-impedance stackup required by the high-speed lanes (the board carries a recommended stackup note) [B/I].

## 7. Parts
- Required or named by the source: Kria K26 SoM; FTDI JTAG/UART bridge; M.2 key E socket; microSD socket [S].
- Used by the reference board (free to change): 2x Samtec ADM6-60 4x60 SoM connectors, CUI PDQE30-Q48-S12 isolated
  DC-DC (PoE to 12 V), AP62301 and RT6236A bucks, LTC4358 ideal diodes, NCP730 LDOs,
  TPS3840 supervisors, TPS2066 USB power switches, 74AVC4T245/SN74AVC2T245 and NVT4858 level translators, TPD4E05U06
  ESD arrays, Molex DisplayPort receptacle, Amphenol dual USB-A, GCT USB-C, TE RJ45 with magnetics, WE FFC camera
  connector, 8 crystal oscillators and a 12 MHz resonator [B].

## 8. Open questions and assumptions
- DC jack input voltage range and PD contract voltage [A].
- Whether the USB 3 ports use a hub or SoM lanes directly; which GTR lane serves which interface [A].
- PoE class and PD controller part (the isolated converter is identified, the PD interface controller is not) [A].
- Load currents per rail (SoM power depends on the FPGA design) [A].

## 9. Reference board (withhold for a description-only test)
8 copper layers, 118.0 × 100.0 mm, 660 footprints, 804 nets; 178 resistors, 253 capacitors, 9 inductors, 17 diodes,
10 LEDs, 19 transistors; title block rev 1.2.5; silk carries a recommended stackup, matt black solder mask and power
plane labels [B].
