# KiCad demo interf_u: PC ISA-bus and parallel-port interface card with FPGA and SRAM

Corpus id: `kicad-demos-interf-u-interf-u` · Source: https://gitlab.com/kicad/code/kicad.git @ `69cafb907ebc` (CC-BY-SA-4.0) · Evidence: thin

## 1. Goal
A KiCad demo project described only as an "interface board" [S]. Its nets show a PC ISA-bus card (PC-A0-A11, PC-DB0-7,
IOR/IOW, AEN, RST) with an I/O address decoder (74LS688 comparator, DIP-switch reference), bus buffers, a Xilinx
XC4003 FPGA (configured from the PC), an EP600 PLD, a 128K × 8 SRAM and a printer-port (LPT) interface [B/I]. Success:
PC can configure the FPGA and read/write its memory through I/O ports [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| ISA bus | bidirectional | 8-bit data, I/O address, IOR/IOW, AEN, reset, power | 5 V TTL, ~8 MHz | ISA card edge [A] | [B/I] |
| Parallel port | bidirectional | STROBE, ACK, AUTOFD, INIT, SLCTIN, ERROR, data bits | 5 V TTL | DB-25 [A] | [B] |
| LEDs | out | 2 status LEDs | — | — | [B] |

## 3. Power
- +5 V (VCC) from the bus [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Logic | XC4003 FPGA (PGA-120), EP600 PLD, 628128 SRAM, 74LS245/541/688 | [B] |
| REQ-2 | Clock | 8 MHz oscillator | [B] |

## 5. What we care about (in priority order)
1. Bus buffers near the connector; decoupling at every TTL/CMOS IC [I].
2. SRAM address/data bus between FPGA and SRAM kept short [I].

## 6. Constraints
- Card outline and connector set by the host bus [I].

## 7. Parts
- Used by the reference board (free to change): 4003APG120, EP600, 628128, 74LS245, 74LS688, 74LS541, 8 MHz oscillator [B].

## 8. Open questions and assumptions
- Function inferred from nets; it is a demonstration design, not a product [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 115.57 × 108.2 mm, 25 footprints, 173 nets [B].
