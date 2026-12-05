# ChipIgnite Explain: educational iCE40 FPGA board with RP2040 bitstream manager

Corpus id: `efabless-chipignite-discover-chipigniteexplain` · Source: https://github.com/efabless/chipignite_discover @ `443cba65cccb` (Apache-2.0) · Evidence: partial

## 1. Goal
A simple FPGA experimentation board for chipIgnite workshops, a stepping stone from FPGA designs to ASIC digital design
and Tiny Tapeout projects [S]. Students drop a UF2 bitstream on a virtual USB drive and the RP2040 programs the
iCE40UP5K [S]. Success: plug-and-play programming over USB-C, 8 DIP switch inputs, a 7-segment display output and PMOD
I/O working out of the box [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB-C | bidirectional / in | power, UF2 drive, serial | USB 2.0 FS 12 Mbit/s, 90 Ω diff; 5 V | USB-C receptacle | [S/B] |
| 8 DIP switches | in | FPGA inputs | 3.3 V | 8-position piano DIP | [S/B] |
| 7-segment display | out | 8 FPGA outputs (also on PMOD) | 3.3 V | display | [S] |
| 2 × PMOD | bidirectional | 8 outputs + 8 bidirectional I/O | 3.3 V | 2x6 PMOD host sockets | [S/B] |
| User buttons, RGB LED | in/out | user I/O | 3.3 V | tactile switches, RGB LED | [B] |
| Debug | in | RP2040 SWD, UART | — | headers | [B] |

## 3. Power
- VBUS 5 V from USB-C, fused (vfused) [B]; TLV1117LV 3.3 V LDO and a second 3.3 V LDO, AP2112K-1.2 for the iCE40 core
  (+1V2), +2V5 for configuration/PLL [B/I]. Total load < 200 mA [I].
- ESD protection TPD1E05U06 on USB [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | FPGA | Lattice iCE40 UP5K | [S] |
| REQ-2 | Programming | RP2040 running riffpga, drag-and-drop UF2 | [S] |
| REQ-3 | Inputs | 8 switches | [S] |
| REQ-4 | Outputs | 8 via 7-segment display, also on PMOD | [S] |
| REQ-5 | Bidirectional I/O | 8 on PMOD | [S] |

## 5. What we care about (in priority order)
1. Clocks: 12 MHz crystal for RP2040 and a 24 MHz FPGA clock; short clean clock nets; PLL supply (VCC_PLL) filtered [B/I].
2. FPGA/RP2040 SPI and QSPI flash buses (tens of MHz) kept short [B/I].
3. USB D+/D- 90 Ω differential from connector to RP2040 with ESD [B/I].
4. Student-friendly mechanics: switches, display and PMODs reachable on edges, labels on silkscreen [I].

## 6. Constraints
- Educational, low cost, hand-handling robust [I].

## 7. Parts
- Required or named by the source: iCE40UP5K, RP2040 [S].
- Used by the reference board (free to change): ICE40UP5K-SG48, W25Q32JV flash, TLV1117LV33, AP2112K-1.2,
  HRO USB-C, Würth tactile switches, 8-position DIP [B].

## 8. Open questions and assumptions
- Whether the FPGA has its own flash or is configured only from RP2040 [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 53.5 × 65.5 mm, 251 footprints, 117 nets; 50 resistors, 52 capacitors, 6 LEDs; silk "tinytapeout.com",
RPBOOT update instructions, "PMOD1: BIDIR" [B].
