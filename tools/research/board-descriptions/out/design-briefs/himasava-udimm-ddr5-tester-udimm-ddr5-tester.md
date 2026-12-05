# UDIMM DDR5 tester: Kintex-7 FPGA board for testing DDR5 unbuffered DIMMs

Corpus id: `himasava-udimm-ddr5-tester-udimm-ddr5-tester` · Source: https://github.com/HimaSava/udimm_ddr5_tester @ `7fb42da53f9e` (Apache-2.0) · Evidence: partial

## 1. Goal
A memory test platform for DDR5 UDIMM modules, derived from Antmicro's open DDR testers [S]. A Kintex-7 FPGA drives
both 32-bit (+ECC check bits) channels of a DDR5 UDIMM socket to exercise the module, for research on DRAM
behaviour (e.g. Rowhammer-type experiments) and controller development [I]. It is controlled over Ethernet and an
FTDI USB link [B]. Success: stable DDR5 command/data timing at the FPGA's achievable rate, module power monitored,
host access over Ethernet [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| DDR5 UDIMM socket | bidirectional | channels A and B: DQ0-31, CB0-3, DQS0-4 pairs, CA0-12, CK0/1 pairs, CS, DM; SPD/PMIC I2C | DDR5 signalling (1.1 V VDDQ), FPGA-limited rate (~800-1600 MT/s [A]) | 288-pin DDR5 DIMM socket | [B] |
| Gigabit Ethernet | bidirectional | KSZ9031 PHY, RGMII | 1000BASE-T, 100 Ω pairs | RJ45 | [B] |
| USB-C debug | bidirectional | FTDI JTAG to FPGA, UART0/1, I2C | USB 2.0 HS 90 Ω | USB-C | [B] |
| Power | in | DC barrel jack | 12 V [A] | barrel jack | [B] |
| microSD | bidirectional | storage | SD | microSD | [B] |
| Fan | out | FPGA fan (J8) | 5/12 V [A] | header | [B] |
| Config | in | config switch, mode selector, programming button, power button | — | DIP, buttons | [B] |

## 3. Power
- Input via barrel jack; MP8869S buck (high-current, ~12 A class) and 2× MPM54304 quad-output power modules produce
  +1V0 (FPGA core), +1V0_MGTAVCC, +1V2_MGTAVTT, +1V8, +3V3, +5V, +1V1 (DDR5 module VDDQ/VDD) [B/I].
- DDR5 modules carry their own PMIC, fed with 5 V (VIN_BULK) from the board [I].
- PAC1954 4-channel power monitors (2×) measure rail currents [B]; NCP718 LDOs for always-on 3.3 V [B].
- Load: FPGA plus DIMM, roughly 10-25 W [A].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Device under test | DDR5 UDIMM | [S] |
| REQ-2 | Derived from Antmicro DDR testers | — | [S] |
| REQ-3 | FPGA | Xilinx Kintex-7 XC7K160T (FFG676) | [B] |
| REQ-4 | Host interfaces | Gigabit Ethernet, USB (FTDI) | [B] |

## 5. What we care about (in priority order)
1. DDR5 interface: two independent channels, per-byte-lane DQ/DQS length matching, CA/CK matching to the DIMM,
   40-48 Ω single-ended / ~85 Ω differential class, continuous reference planes; 12 layers needed for breakout [B/I].
2. FPGA BGA (FFG676, 1.0 mm pitch) fan-out and the decoupling network for core and I/O banks [B/I].
3. Power: high-current core buck and power modules; hot loops away from DDR and clocks; current monitoring shunts
   as Kelvin connections [B/I].
4. Clocks: 100 MHz oscillator for the FPGA memory controller, 25 MHz for the PHY, 12 MHz for FTDI [B].
5. Ethernet RGMII and MDI pairs; USB 2.0 pair [B/I].
6. Heat: FPGA needs a heatsink and fan [B/I].

## 6. Constraints
- DIMM socket and its keep-out/retention latches; board must support module insertion [I].
- Title block says "SO-DIMM DDR5 Tester" while the board and silk say UDIMM [B].

## 7. Parts
- Used by the reference board (free to change): XC7K160T-FFG676, Amphenol DDR5 DIMM socket, KSZ9031RNX, MP8869S,
  MPM54304 ×2, NCP718 ×2, PAC1954 ×2, S25FL128S flash, PCA9517 I2C buffer, TXS0102, TXU0304, TS5A3359,
  TPD4E05U06 ×4, GCT USB-C, Würth microSD [B].

## 8. Open questions and assumptions
- Target data rate on the DDR5 bus [A].
- FTDI chip not in the parts list although FTDI nets exist (check) [A].
- Input voltage [A].

## 9. Reference board (withhold for a description-only test)
12 copper layers, 150.0 × 90.0 mm, 595 footprints, 725 nets; 168 resistors, 221 capacitors, 1 inductor, 2 diodes,
13 LEDs, 16 transistors; title block "SO-DIMM DDR5 Tester rev 1.2.0" [B].
