# Kintex-7 PCIe board: XC7K160T transceiver and PCIe x8 test card

Corpus id: `piotr-binkowski-kintex-pcie-board-kintex-pcie` · Source: https://github.com/piotr-binkowski/kintex-pcie-board @ `056792c009a8` (Apache-2.0) · Evidence: partial

## 1. Goal
A small add-in card that plugs into a PC's PCIe slot and carries a Xilinx Kintex-7 XC7K160T FPGA, for experimenting with
PCIe and GTX transceivers [S]. It provides 8 GTX lanes on the x8 edge connector, board-to-board LVDS links, an 8-bit
DDR2 memory and QSPI configuration flash [S]. Success: the FPGA enumerates as a PCIe device on all 8 lanes and the GTX
links pass error-free with either the host clock or the on-board 125 MHz clock [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| PCIe x8 edge | bidirectional | 8 GTX TX/RX lanes, REFCLK, PERST, SMBus | GTX up to 6.6 Gbit/s on -1/-2 grades [I]; PCIe Gen2 5 GT/s class [I]; 85-100 Ω diff | PCIe x8 card edge | [S/B] |
| PCIe power | in | +12 V, 3V3 PCIe, 3V3 AUX | 12 V up to ~2 A class [I] | edge fingers | [B] |
| B2B TX / RX (J3, J4) | out / in | 2 TX and 2 RX LVDS lanes (data + clock) | LVDS, 100 Ω diff, AC-coupled TX | 1x4 2.54 mm sockets | [S/B] |
| UART | bidirectional | console | 3.3 V | 1x3 header | [B] |
| I2C link | bidirectional | DC-DC programming / management | 3.3 V | 2x2 header | [B] |
| JTAG | in | FPGA programming | — | test nets | [B] |
| LEDs | out | 8 user LEDs | — | — | [B] |

## 3. Power
- Input +12 V (and 3.3 V) from the PCIe slot [B].
- MPS MPM54304 quad buck module, programmed over I2C before first use: ch1 1.8 V, ch2 1.1 V (1/3 FB divider, OVP off),
  ch3 1.0 V (VCCINT), ch4 1.2 V (MGTAVTT) [S]. An MPM3683 buck module (high current) for a further rail, likely the
  1.0 V core with enable/PG (1V_EN, 1V_PG) [B/I]. Rails: +1V0, +1V8, +3V3, MGTAVCC (1.0 V), MGTAVTT (1.2 V), DDR2 1.8 V [B/I].
- Current sense VSENSE_P/N for monitoring [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | FPGA | XC7K160T (FFG676) | [S/B] |
| REQ-2 | Host interface | PCIe x8 edge connector carrying 8 GTX channels | [S] |
| REQ-3 | GTX clock | PCIe REFCLK or on-board 125 MHz oscillator | [S] |
| REQ-4 | LVDS | 2 TX + 2 RX lanes on J3/J4 | [S] |
| REQ-5 | Memory | 8-bit DDR2 | [S] |
| REQ-6 | Config | QSPI flash | [S] |
| REQ-7 | Rails | 1.8, 1.1, 1.0, 1.2 V from the MPM54304 | [S] |

## 5. What we care about (in priority order)
1. GTX lanes on the edge connector: 16 pairs at multi-Gbit/s, 85 Ω (PCIe) differential, TX AC-coupling caps, tight
   intra-pair skew, minimal vias and stubs, reference clocks 100 MHz (PCIe) and 125 MHz [S/B/I].
2. Transceiver supply noise: MGTAVCC and MGTAVTT need low ripple (~10 mV p-p class, confirm from Xilinx UG476), kept
   apart from the buck switch nodes [I].
3. DDR2 x8: 400-800 MT/s class [I]; DQ/DM/DQS byte lane matched to DQS, address/command to CK; 50 Ω single-ended,
   100 Ω differential CK/DQS; VREF/VTT clean [I].
4. FPGA core power: VCCINT 1.0 V several amperes with BGA decoupling [I].
5. LVDS B2B lanes: 100 Ω differential, matched [B/I].

## 6. Constraints
- PCIe add-in card mechanics: edge connector per PCIe CEM, card-edge chamfer and gold fingers [S/I].

## 7. Parts
- Required or named by the source: XC7K160T, MPM54304, 125 MHz oscillator, DDR2 x8, QSPI flash [S].
- Used by the reference board (free to change): MPM3683-7 buck module, MT47H64M8 DDR2, W25Q128JV flash,
  2 × OB3225 125 MHz oscillators, 2 × TPD4E02B04 ESD [B].

## 8. Open questions and assumptions
- FPGA speed grade and target PCIe generation [A].
- Total power and whether a heat sink is fitted [A].

## 9. Reference board (withhold for a description-only test)
8 copper layers, 72.5 × 75.2 mm, 166 footprints, 546 nets; 33 resistors, 90 capacitors, 12 LEDs [B].
