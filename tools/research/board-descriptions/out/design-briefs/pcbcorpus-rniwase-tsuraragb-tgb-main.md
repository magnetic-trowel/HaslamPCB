# tsuraraGB main PCB: Game Boy cartridge-shaped iCE40UP5K FPGA board

Corpus id: `pcbcorpus-rniwase-tsuraragb-tgb-main` · Source: https://github.com/rniwase/tsuraraGB @ `04d25e09f397` (BSD-3-Clause) · Evidence: partial

## 1. Goal
An FPGA development board in the shape of a Nintendo Game Boy cartridge [S]. It plugs into the Game Boy cartridge
slot so a Lattice iCE40UP5K can emulate ROM/mapper logic or act as a peripheral on the Game Boy bus [S/I]. Success:
the FPGA answers the Game Boy's 5 V bus correctly at its timing, boots from SPI flash, and is reprogrammable from a
side programming port [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Cartridge edge | bidirectional | GB bus: A0-A15, D0-D7, CLK, /CS, /RD, /WR, /RST, VIN | 5 V logic, ~1 MHz bus | Game Boy cartridge card edge | [S/B] |
| PROG_PORT | in | SPI flash/FPGA programming (CRESET, CDONE, SPI) | 3.3 V | 1x10 side-mount header | [B] |
| LEDs | out | RGB LED and status | — | 4 LEDs | [B] |

## 3. Power
- +5 V from the Game Boy cartridge slot [B/I]; two TPS79901 LDOs make +3V3 (I/O, flash) and +1V2 (FPGA core) [B].
  FPGA PLL supply VCCPLL filtered from 1V2 [B]. Total current tens of mA [I]; the Game Boy's 5 V budget is limited [A].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Form factor | Game Boy cartridge | [S] |
| REQ-2 | FPGA | Lattice iCE40UP5K | [S] |
| REQ-3 | Bus level translation | 5 V Game Boy bus to 3.3 V FPGA, bidirectional data with DIR control | [B/I] |
| REQ-4 | Configuration | SPI flash boot, external programming port | [B] |

## 5. What we care about (in priority order)
1. Mechanics: cartridge outline, edge-contact positions and board thickness must match the Game Boy slot [S/I].
2. Level translation: 16 address, 8 data and control lines through two 16-bit 5 V-tolerant translators (DIR on
   data) [B].
3. FPGA supplies: 1.2 V core and PLL rail decoupled and filtered [I].
4. Clocking: 20 MHz oscillator to the FPGA; Game Boy CLK input kept clean [B/I].
5. Two-layer routing of ~30 bus lines between edge, translator and FPGA (QFN48) [B/I].

## 6. Constraints
- Game Boy cartridge outline and edge connector [S]; card thickness per the cartridge slot [A].

## 7. Parts
- Required or named by the source: iCE40UP5K [S].
- Used by the reference board (free to change): ICE40UP5K-SG48I, 2× TC74LCXR163245 translators, 2× TPS79901, W25Q80
  flash, SG-210STF 20 MHz oscillator, 3 transistors (RGB LED or level), 4 LEDs [B].

## 8. Open questions and assumptions
- Intended use (ROM emulation, cartridge mapper, co-processor) [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 51.0 × 61.0 mm, 70 footprints, 99 nets; 18 resistors, 30 capacitors, 1 diode, 4 LEDs; title
"tsuraraGB Main PCB rev B" [B].
