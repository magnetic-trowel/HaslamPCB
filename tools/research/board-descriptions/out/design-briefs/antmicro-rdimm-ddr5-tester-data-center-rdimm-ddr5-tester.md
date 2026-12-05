# Antmicro Data Center RDIMM DDR5 Tester: FPGA platform that drives a DDR5 RDIMM for memory and Rowhammer research

Corpus id: `antmicro-rdimm-ddr5-tester-data-center-rdimm-ddr5-tester` · Source: https://github.com/antmicro/rdimm-ddr5-tester @ `6bd485778de7` (Apache-2.0) · Evidence: rich

## 1. Goal
An experimental test platform in which an FPGA talks directly to one registered DDR5 DIMM (RDIMM), so researchers
can exercise the memory with open gateware, in particular the open-source Rowhammer Tester [S]. The user is a memory or
security researcher in a lab, controlling the board over Ethernet, USB or PCIe from a host PC [S/I]. Success: the
DDR5 interface trains and runs reliably at the target data rate on both sub-channels, and the host links
(PCIe x8, 1 GbE, USB debug) work [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| DDR5 RDIMM slot | bidirectional | two 40-bit sub-channels (A/B: 32 DQ + 8 CB, 10 DQS pairs each), CA, CS, CK, sideband I2C/I3C, RESET, ALERT | DDR5 SSTL-class, 1.1 V VDDQ on the DIMM; data rate [A] | 288-pin DDR5 DIMM socket | [S/B] |
| DIMM power | out | 12 V bulk (VIN_BULK) and 3.3 V management (VIN_MGMT) for the DIMM's own PMIC | 12 V several amps [A] | DIMM socket | [B/I] |
| PCIe x8 edge | bidirectional | host link, 8 lanes, and possibly 12 V power | PCIe Gen3/Gen4 [A], 85 Ω differential | x8 card edge | [S] |
| Ethernet | bidirectional | 1000BASE-T via RGMII PHY | 100 Ω MDI pairs | RJ45 with magnetics | [S] |
| HDMI out | out | video from FPGA (TMDS) | up to ~1.65-3 Gbit/s per lane [A], 100 Ω differential | HDMI type A | [S] |
| USB-C debug | bidirectional | FT4232H: JTAG to FPGA, 2× UART, I2C | USB 2.0 high speed, 90 Ω differential | USB-C receptacle (USB 2.0 only) | [S/B] |
| JTAG | in | external FPGA JTAG (AUX JTAG) | 3.3 V/1.8 V | 2×7 2 mm shrouded header | [S/B] |
| microSD | bidirectional | storage | SD bus | microSD socket | [S] |
| DC input | in | external supply | 7-15 V DC | 2-pin connector | [S] |
| Coax ports | in/out | clocks or test signals (role not stated) | — | 5× U.FL | [B] |
| User I/O | in/out | buttons, DIP switches (FTDI JTAG off, LED mode, hot-swap), 16 LEDs | — | — | [B] |

## 3. Power
- Inputs: external 7-15 V DC [S]; the PCIe edge 12 V is also a likely source (+12V net, two LTC4412 ideal-diode
  controllers suggest OR-ing of the two inputs) [B/I].
- Rails (named nets): +0V85 (FPGA core), +0V9_MGTAVCC, +1V2_MGTAVTT, +1V8_MGTVCCAUX (transceiver supplies), +1V2,
  +1V8, +3V3, +3V3_AON, +5V [B]. Converters: two MPM54304 quad-output buck power modules, two MP8796B regulators (role
  to confirm from datasheet), NCP718 3.3 V LDOs for always-on and FTDI supplies [B].
- DIMM power: the RDIMM carries its own PMIC; the board supplies 12 V bulk and 3.3 V management and must be able to
  cut them (hot-swap, INSTANT OFF switches) [B/I].
- Monitoring: two PAC1720 dual high-side current/power monitors; REF3012 1.25 V reference [B].
- FPGA core current is several amps at 0.85 V with tight ripple (~±3 %, confirm from the AMD datasheet); MGT rails
  need low-noise supplies [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | FPGA | AMD Artix UltraScale+ AU25P | [S] |
| REQ-2 | Memory slot | one DDR5 RDIMM | [S] |
| REQ-3 | Host link | PCIe x8 edge connector | [S] |
| REQ-4 | Ethernet | 1 GbE with RJ45 | [S] |
| REQ-5 | Debug | USB-C with FT4232HQ; separate JTAG connector | [S] |
| REQ-6 | Video | HDMI output | [S] |
| REQ-7 | Storage | microSD, 16 MB S25FL128S QSPI flash, IS66WVH16M8 HyperRAM | [S] |
| REQ-8 | Power input | 7-15 V DC | [S] |
| REQ-9 | Integration | works with Rowhammer Tester gateware | [S] |

## 5. What we care about (in priority order)
1. DDR5 interface timing and integrity: two sub-channels of 40 data bits plus strobes, a CA bus and a differential
   clock between the FPGA BGA and the DIMM socket; byte lanes must be length-matched to their DQS pair, CA/CS matched
   to CK; single-ended ~40-50 Ω, differential ~80-90 Ω (confirm against AMD UltraScale+ memory guidelines) [I].
2. FPGA power integrity: 0.85 V core at several amps, MGT rails with low ripple; dense decoupling under the BGA [I].
3. High-speed serial: PCIe x8 lanes (85 Ω, AC-coupled TX), HDMI TMDS (100 Ω), RGMII 125 MHz between FPGA and
   KSZ9031, USB 2.0 HS (90 Ω) [I].
4. Clocks: 100 MHz oscillator, 25 MHz (PHY), 12 MHz (FTDI) and a 114.285 MHz resonator; keep clock sources quiet
   and away from switchers [B/I].
5. DIMM power switching: 12 V bulk to the DIMM can draw several amps during tests; hot-swap behaviour and current
   monitoring [B/I].
6. Heat: the FPGA carries a heat sink (ATS-61500R class) [B]; the switchers and DIMM add heat [I].
7. ESD: TPD4E05U06 arrays on external connectors [B].

## 6. Constraints
- Board fits a PCIe x8 card edge (add-in card form factor) [S]; DIMM socket, RJ45, HDMI and USB-C on edges [I].
- Fine-pitch BGA FPGA (FFVB676) needs a high layer count and fine via technology [I].
- Prototype-volume design; revision 2.x is being verified [S].

## 7. Parts
- Required or named by the source: XCAU25P FPGA, DDR5 RDIMM socket, FT4232HQ, S25FL128S, IS66WVH16M8DBLL, 1 GbE
  transceiver [S].
- Used by the reference board (free to change): XCAU25P-2FFVB676I, KSZ9031RNX, MPM54304 ×2, MP8796B ×2, LTC4412 ×2,
  NCP718 ×2, PAC1720 ×2, REF3012, TXS0102/TXU0304 level shifters, TS5A3359 switches, TPD4E05U06 ×9, Amphenol DDR5
  socket, Abracon RJ45 with magnetics, Würth HDMI, GCT USB4105 USB-C, U.FL ×5 [B].

## 8. Open questions and assumptions
- Target DDR5 data rate on this FPGA [A].
- PCIe generation and whether the card is powered from the slot, the DC jack, or both [A].
- Purpose of the five U.FL ports (external clock, scope trigger) [A].

## 9. Reference board (withhold for a description-only test)
12 copper layers, 165.0 × 102.7 mm, 797 footprints, 827 nets; 260 resistors, 336 capacitors, 10 inductors,
29 transistors, 16 LEDs; partially routed in the corpus copy; silk "RDIMM DDR5 Tester", "HOT SWAP", "INSTANT OFF",
"PCIe x8 connector" [B].
