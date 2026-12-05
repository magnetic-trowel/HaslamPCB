# Antmicro LPDDR4 test board: Kintex-7 FPGA platform for developing LPDDR4/DDR5 memory controllers

Corpus id: `antmicro-lpddr4-test-board-lpddr4-test-board` · Source: https://github.com/antmicro/lpddr4-test-board @ `5c8b5d3c27d6` (Apache-2.0) · Evidence: rich

## 1. Goal
A lab platform around a Xilinx Kintex-7 FPGA for developing and tuning memory controllers for LPDDR4 (and DDR5)
devices, used with the Rowhammer Tester gateware to study Rowhammer DRAM attacks [S]. The memory under test sits on
a plug-in testbed card reached through a DDR4 SO-DIMM-style connector, so different DRAM types can be swapped [S].
Success: the FPGA trains and runs the LPDDR4 interface reliably across the connector, the host controls it over
Ethernet/USB, and all FPGA rails come up in sequence [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| DC input | in | board power | 7-12 V | barrel jack, with power switch | [S/B] |
| Memory testbed | bidirectional | LPDDR4 channel (CA, CK, CS, CKE, DQ0-15, DQS0/1, DMI) plus testbed rails | LPDDR4 up to ~1-1.6 Gb/s/pin on Kintex-7 HR/HP I/O [I]; 0.6 V VDDQ / 1.1 V VDD2 / 1.8 V VDD1 | DDR4 SO-DIMM connector (custom pinout) | [S/B] |
| Ethernet | bidirectional | 1000BASE-T | 4 MDI pairs, 100 Ω; RGMII to FPGA (125 MHz DDR) | RJ45 with magnetics | [S/B] |
| HDMI | out | video | TMDS 3 data + clock pairs, 100 Ω, up to ~1.5 Gb/s [I] | HDMI-A receptacle, ESD array | [S/B] |
| USB debug | bidirectional | FT4232H: JTAG + UARTs | USB 2.0 HS 480 Mb/s, 90 Ω | micro-B | [S/B] |
| JTAG | bidirectional | FPGA programming | 3.3 V | 2x7 2 mm header | [S/B] |
| microSD | bidirectional | storage | SD 3.3 V | microSD slot | [S] |
| QSPI flash | internal | FPGA configuration, 16 MB | SPI x4 | — | [S] |
| HyperRAM | internal | 64 Mbit HyperBus RAM | 1.8 V, ~100-166 MHz DDR [I] | BGA | [S/B] |
| LEDs, buttons, mode switch | in/out | 5 user LEDs, 4 buttons, config mode selector, PROG button | — | — | [S/B] |

## 3. Power
- Input 7-12 V DC [S]; a buck (TPS54561 class) makes 5 V [B/I].
- Several synchronous bucks (AP62600 class, 6 A, with selectable f_sw via FSEL, ~0.75-1.5 MHz, confirm from datasheet)
  make 1V0 (FPGA VCCINT), 1V8 (VCCAUX), 1V2, 1V1, 3V3 system rails [B/I]; enable chain (SYS_EN, VCC_INT_EN,
  VCC_AUX_EN, VCC_IO_EN) gives the Xilinx power-up order with LM3881 sequencer and load switches (SLG59M1457V) [B/I].
- DDR rails for the testbed: VDD1 1.8 V, VDD2 1.1 V, VDDQ 0.6 V from a DDR termination/regulator (TPS65296 class,
  with VDDQ_REF and sense) [B/I]; MIC61300 LDO for a quiet rail [B].
- Ethernet PHY analog rails AVDDH/AVDDL/AVDDL_PLL filtered from system rails [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | FPGA | XC7K70T-FBG484 | [S] |
| REQ-2 | Memory testbed connector | DDR4 SO-DIMM connector, custom pinout, compatible with LPDDR4 and DDR5 testbeds | [S] |
| REQ-3 | Ethernet | 1 GbE PHY (KSZ9031) + RJ45 | [S] |
| REQ-4 | Debug | micro-USB with FT4232HQ; separate JTAG | [S] |
| REQ-5 | Storage | 16 MB QSPI flash, HyperRAM S27KL0641, microSD | [S] |
| REQ-6 | Video | HDMI output | [S] |
| REQ-7 | Power input | 7-12 V external | [S] |
| REQ-8 | User I/O | 5 LEDs, 4 buttons | [S] |

## 5. What we care about (in priority order)
1. LPDDR4 interface to the testbed: single-ended CA/CS/CKE and DQ/DMI at Gb/s rates, differential CK and DQS; byte
   lanes length-matched to their DQS (tight skew, a few ps), CA group to CK; ~40-50 Ω single-ended / 80-100 Ω
   differential target impedance, continuous reference planes and few layer changes; VDDQ is only 0.6 V so noise
   margin is small [I].
2. FPGA BGA fanout and power integrity: 484-ball 1.0 mm BGA; VCCINT 1.0 V carries several amps with fast
   transients; decoupling per Xilinx UG483 counts by rail [I].
3. Switching regulators: six or so bucks at ~1 MHz, several amps each; hot loops and switch nodes (xV_SW) are
   aggressors for the DRAM, PHY PLL and HDMI clock [B/I].
4. Gigabit Ethernet: four 100 Ω MDI pairs PHY to RJ45; RGMII timing (2 ns internal delay in the PHY); 25 MHz crystal
   and PHY analog rails kept quiet [B/I].
5. HDMI TMDS: 4 × 100 Ω differential pairs with intra-pair skew control, through the ESD array at the connector [B/I].
6. USB 2.0 HS: 90 Ω pair to FT4232H; 12 MHz clock [B/I].
7. Clocks: 100 MHz FPGA global clock oscillator; keep clock traces away from switchers [B/I].

## 6. Constraints
- Connectors on edges: DC jack, RJ45, HDMI, micro-USB, microSD; testbed SO-DIMM connector accessible for card swaps [I].
- BGA-capable fab (1.0 mm FPGA BGA, HyperRAM BGA) and controlled impedance required [I].

## 7. Parts
- Required or named by the source: XC7K70T-FBG484, FT4232HQ, S25FL128S QSPI flash, S27KL0641 HyperRAM, 1 GbE PHY,
  DDR4 SO-DIMM connector [S].
- Used by the reference board (free to change): KSZ9031RNX PHY, 5× AP62600 bucks, TPS54561 buck, TPS65296 DDR
  supply, MIC61300 LDO, LM3881 sequencer, 2× SLG59M1457V load switches, TPD8S009 HDMI ESD, 12/25/100 MHz
  oscillators, WE RJ45, HDMI-A, micro-B, Amphenol microSD, E-Switch slide switch [B].

## 8. Open questions and assumptions
- Target LPDDR4 data rate reachable on Kintex-7 I/O (likely ~800 MT/s-1.6 GT/s) [A].
- Per-rail currents (VCCINT depends on gateware utilisation; assume 2-4 A) [A].
- Exact testbed connector pinout is custom; must match the existing testbed cards [S/A].

## 9. Reference board (withhold for a description-only test)
8 copper layers, 110.0 × 90.0 mm, 497 footprints, 670 nets; 166 resistors, 199 capacitors, 8 inductors, 13
transistors, 7 LEDs; silk labels for J1 USB debug, J2 HDMI, J4 JTAG, J6 DC power, MODE1 selector, power switch [B].
