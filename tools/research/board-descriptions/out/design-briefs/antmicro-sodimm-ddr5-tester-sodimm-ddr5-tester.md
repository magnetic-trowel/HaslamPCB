# Antmicro SO-DIMM DDR5 Tester: Kintex-7 FPGA platform for exercising DDR5 SO-DIMM modules

Corpus id: `antmicro-sodimm-ddr5-tester-sodimm-ddr5-tester` · Source: https://github.com/antmicro/sodimm-ddr5-tester @ `05b265a75b87` (Apache-2.0) · Evidence: rich

## 1. Goal
An experimental FPGA platform that drives a DDR5 SO-DIMM memory module (or a single LPDDR5 device on an adapter
testbed) so memory researchers can run the open-source Rowhammer Tester and similar memory-integrity experiments [S].
A Kintex-7 FPGA acts as the memory controller; the host talks to it over Ethernet, PCIe x4 (as an add-in card) or a
USB debug link [S]. Success: the DDR5 interface trains and runs reliably at the FPGA's achievable rate, and the host
links (1 GbE, PCIe, USB/JTAG) work [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| DDR5 SO-DIMM | bidirectional | memory under test: two 32-bit subchannels (A, B) with DQ, DQS pairs, CA, CK pairs, CS, DM; SPD/sideband I2C | DDR5 signalling (1.1 V VDDQ on module), rate set by Kintex-7 I/O (~800-1600 MT/s class [I]) | DDR5 SO-DIMM socket | [S/B] |
| PCIe x4 | bidirectional | host link as add-in card | PCIe Gen2 x4 (Kintex-7 GTX, 5 GT/s) [I], 85 Ω diff | card edge connector | [S/I] |
| Ethernet | bidirectional | host link | 1000BASE-T via KSZ9031 RGMII PHY | RJ45 with magnetics | [S/B] |
| HDMI | out | video output | TMDS, 100 Ω diff | HDMI-A receptacle | [S] |
| USB-C debug | bidirectional | FT4232H: JTAG to FPGA, 2 UARTs, I2C | USB 2.0 high speed, 90 Ω diff | USB-C receptacle | [S/B] |
| JTAG | in | external FPGA programming | 3.3 V logic | 2x7 2 mm shrouded header | [S/B] |
| microSD | bidirectional | storage | SD bus, 3.3 V | microSD slot | [S] |
| DC input | in | board power | 7-15 V DC | barrel jack | [S/B] |
| Fan | out | cooling fan | 12 V / 5 V [A] | JST SH 4-pin (J8) | [B] |
| Switches, buttons, LEDs | in/out | config mode select, PCIe present select, programming button, status LEDs | — | DIP switches, tactile buttons, 13 LEDs | [B] |

## 3. Power
- Sources: 7-15 V DC barrel jack, or the PCIe edge connector's 12 V (and 3.3 V) when installed in a host [S/I];
  LTC4412 ideal-diode controllers OR the sources [B/I].
- Rails (from net names): +12V, +5V, +3V3, +3V3_AON (always-on), +1V8, +1V2, +1V1 (DDR5-related), +1V0 (FPGA core),
  +1V0_MGTAVCC and +1V2_MGTAVTT (GTX transceiver analog rails) [B].
- Converters: two MPM54304 quad-output buck power modules and an MP8869S buck for the high-current rails; NCP718 LDOs
  for low-noise 3.3 V [B]. Switching frequency ~1-2 MHz class for these MPS parts [I, confirm from datasheet].
- Monitoring: two PAC1954 4-channel power monitors on the rails [B].
- The DDR5 module carries its own PMIC and takes a 5 V class bulk input plus sideband control (PWR_EN, PWR_GOOD) [I/B].
- Protection: TPD4E05 ESD arrays on external interfaces [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | FPGA | Xilinx Kintex-7 XC7K160T-FFG676 | [S] |
| REQ-2 | Memory interface | DDR5 SO-DIMM slot; LPDDR5 via adapter testbeds | [S] |
| REQ-3 | Host interfaces | PCIe x4 edge, 1 GbE RJ45, USB-C debug (FT4232HQ), JTAG | [S] |
| REQ-4 | Other I/O | HDMI out, microSD | [S] |
| REQ-5 | Non-volatile/extra memory | 16 MB S25FL128S QSPI flash, IS66WVH16M8 HyperRAM | [S] |
| REQ-6 | Power input | 7-15 V DC | [S] |
| REQ-7 | Outline | 140 × 102 mm | [S] |

## 5. What we care about (in priority order)
1. DDR5 memory bus: two 32-bit subchannels (DQ0-31, DQS0-4 pairs, DM, CA0-12, CB, CK pairs, CS) between the FPGA
   and the socket; byte-lane length matching DQ-to-DQS, CA/CK matching, single-ended ~40-50 Ω and differential
   ~80-100 Ω impedance, solid reference planes, minimal stubs [B/I, confirm targets with the Xilinx memory guidelines].
2. FPGA power integrity: core 1.0 V and GTX analog rails (MGTAVCC 1.0 V, MGTAVTT 1.2 V) need low-impedance
   distribution and per-bank decoupling at the BGA; the GTX analog rails must be quiet (low ripple, filtered) [B/I].
3. Multi-gigabit serial: PCIe x4 lanes and reference clock (85-100 Ω diff, AC coupling caps on TX), HDMI TMDS pairs
   (100 Ω) and the 100 MHz oscillator [B/I].
4. Switching converters: MPM54304 and MP8869S modules are the main noise sources; their hot loops and switch nodes
   must stay away from the DDR and GTX paths [I].
5. Ethernet: RGMII between FPGA and KSZ9031 (125 MHz, length-matched groups) and MDI pairs to the RJ45 (100 Ω) [I].
6. USB 2.0 high-speed pair to the FT4232H (90 Ω), with its 12 MHz crystal [B/I].
7. Heat: the FPGA and power modules dissipate several watts; a fan connector exists [B/I].

## 6. Constraints
- Outline about 140 × 102 mm with a PCIe x4 card edge; edge connectors (RJ45, HDMI, USB-C, barrel jack) on a board
  edge as a PCIe card bracket would need [S/I].
- BGA FPGA (FFG676, 1.0 mm pitch) needs a fine-pitch, many-layer stackup with controlled impedance [I].

## 7. Parts
- Required or named by the source: XC7K160T-FFG676, DDR5 SO-DIMM socket, KSZ9031 1 GbE PHY, FT4232HQ, S25FL128S,
  IS66WVH16M8DBLL HyperRAM [S].
- Used by the reference board (free to change): MPM54304 (2), MP8869S, NCP718 LDOs, LTC4412 (2), PAC1954 (2),
  PCA9517 I2C buffer, TXS0102/TXU0304 level shifters, TS5A3359 analog switches, TPD4E05 ESD, Amphenol 10161033
  SO-DIMM socket, WE HDMI receptacle, Abracon RJ45 with magnetics, GCT USB4105 USB-C, 100 MHz/25 MHz/12 MHz timing [B].

## 8. Open questions and assumptions
- Target DDR5 data rate the FPGA achieves (Kintex-7 HP I/O top out near 1866 MT/s for DDR3; DDR5 here is likely run
  slower) [A].
- Exact rail currents (FPGA core and DDR5 module PMIC input) [A].
- Whether 12 V from the PCIe edge alone may power the board [A].

## 9. Reference board (withhold for a description-only test)
12 copper layers, 138.0 × 102.75 mm, 727 footprints, 762 nets; 193 resistors, 239 capacitors, 1 inductor, 5 diodes,
13 LEDs, 17 transistors; silk labels for JTAG (J4), config switch, PCIe present selector, configuration mode
selector, fan connector (J8) [B].
