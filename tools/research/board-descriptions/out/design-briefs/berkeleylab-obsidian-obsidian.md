# Obsidian: Artix-7 FPGA carrier with DDR3, four SFP ports and White Rabbit clocking for ADC/DAC interfacing

Corpus id: `berkeleylab-obsidian-obsidian` · Source: https://github.com/BerkeleyLab/Obsidian @ `ed56e2867ba1` (CERN-OHL-W-2.0) · Evidence: partial

## 1. Goal
An FPGA carrier for accelerator/physics instrumentation that connects ADC and DAC devices, either alone or as an
I/O expansion board for the Marble FPGA board [S]. It provides an Artix-7 FPGA with DDR3, gigabit serial links on
SFP cages, a White Rabbit compatible timing chain, Pmod and Arduino-shield expansion, and USB for JTAG/UART [S].
Success: four multi-gigabit SFP links up to 6.6 Gb/s, working DDR3, low-jitter clocking suitable for White Rabbit
timing [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| SFP ×4 | bidirectional | GTP transceiver links, I2C management, LOS/TX_FAULT/TX_DIS | up to 6.6 Gb/s, 100 Ω | SFP cages (TE) | [S/B] |
| GigE | bidirectional | 1000BASE-T via PHY (RGMII from FPGA) | 4 MDI pairs 100 Ω | RJ45 with magnetics (Bel 0826) | [S/B] |
| SMA clock in | in | external reference clock | level not stated | SMA vertical | [S/B] |
| Pmod ×6 | bidirectional | FPGA I/O, differential pairs | FPGA bank voltage (PMOD VCC selectable [B]) | 2x6 headers | [S/B] |
| Arduino shield | bidirectional | D0-D13, A0-A3, I2C | 3.3 V [A] | Arduino UNO R3 header | [S/B] |
| USB-C | bidirectional + power | FT2232H JTAG/UART; USB PD | USB 2.0 HS 90 Ω | USB-C | [S/B] |
| Barrel jack | in | 12 V supply | 12 V [B] | DC jack | [B] |
| microSD | bidirectional | storage | SD | microSD socket | [B] |
| XADC inputs | in | analog AD0/1/8/9 pairs | 0-1 V differential | headers | [B] |
| DIP switches | in | config, flash write protect | — | 3 DIP | [B] |

## 3. Power
- Input: 12 V via barrel jack (+12V) [B]; USB-C power also mentioned [S].
- Rails: +1V0 (FPGA core), +1V2, +1V8, +3V3, +3V3_CLEAN (clock), +3V3_P, DDR3 VCC (1.35/1.5 V), VTT and VREF [B].
- Converters: 5× TPSM863257 buck modules (3 A class from 12 V, ~1.2 MHz, confirm) [B/I]; NCV59801 LDO (1.2 V, low
  noise for MGT/clock) and TLV62565 small buck [B/I]; DDR VTT termination supply [B].
- Total: FPGA + 4 SFP (~1 W each) + DDR3 + PHY, roughly 8-15 W [A].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | FPGA | Xilinx Artix-7 XC7A35T | [S] |
| REQ-2 | Memory | DDR3 (stated 8 GB) | [S] |
| REQ-3 | Boot | 16 MB SPI flash | [S] |
| REQ-4 | Serial links | 4 SFP ports at 6.6 Gb/s | [S] |
| REQ-5 | Timing | White Rabbit compatible; SMA external clock input | [S] |
| REQ-6 | Ethernet | 1 GigE port | [S] |
| REQ-7 | Expansion | 6 Pmod ports; Arduino shield compatible | [S] |
| REQ-8 | USB | USB-C (data and PD); FTDI interface | [S] |
| REQ-9 | Marble compatibility | usable as an I/O expansion board for Marble | [S] |

## 5. What we care about (in priority order)
1. Clock quality: White Rabbit needs low-jitter, phase-stable clocks — Si5340 jitter cleaner, 25 MHz and 20 MHz VCXO
   (CLK20_VCXO), WRCLK/REFCLK pairs to GTP quads, a clean 3.3 V (3V3_CLEAN) and isolated crystal ground
   (GND_CRYSTAL); keep switchers away from the clock chain [B/I].
2. MGT lanes: 4 TX/RX pairs at 6.6 Gb/s FPGA to SFP cages, 100 Ω differential, AC coupling, minimal vias/stubs,
   matched pairs; refclock pairs similarly [S/B/I].
3. DDR3: x16 data (2 byte lanes, DQS pairs), address/command fly-by, clock pair; length matching within byte lane,
   40 Ω single-ended / 80 Ω diff class, VTT termination and VREF decoupling [B/I].
4. Switching modules from 12 V: five buck modules, their hot loops and inductor fields kept off clock and MGT areas [B/I].
5. FPGA BGA (CSG325, 0.8 mm pitch) fan-out and decoupling per Xilinx guidelines [B/I].
6. GigE RGMII and MDI pairs; USB 2.0 pair (90 Ω) [B/I].
7. Pmod differential pairs routed as pairs (100 Ω) for LVDS use [B/I].

## 6. Constraints
- Arduino UNO R3 header footprint and Pmod pinouts fixed by those standards [S].
- Mounting holes (4 plated) [B]; must mate with Marble as an expansion board (connector placement fixed by Marble) [S/A].
- KiCad 9.0.0-rc3 [S].

## 7. Parts
- Required or named by the source: XC7A35T, DDR3, SPI flash 16 MB, FTDI USB interface [S].
- Used by the reference board (free to change): XC7A35T-CSG325, MT41K512M16 DDR3, S25FL128S, FT2232HQ, SI5340B,
  KC2520Z 25 MHz oscillator, TPSM863257 ×5, NCV59801, TLV62565, PCA9546 I2C mux, TCA9535 ×2, 24AA256UID EEPROM,
  TE SFP cages, Bel RJ45, Amphenol SMA, GCT USB-C [B].

## 8. Open questions and assumptions
- "8 GB DDR3" vs one MT41K512M16 (1 GB): stated capacity likely in Gb [A].
- PHY part not visible in the parts list (possibly in Marble or a symbol not listed) [A].
- SMA input level and frequency (10 MHz assumed) [A].
- Which connector mates with Marble (Pmod/FMC) [A].

## 9. Reference board (withhold for a description-only test)
8 copper layers, 117.0 × 86.0 mm, 521 footprints, 444 nets; 194 resistors, 221 capacitors, 18 inductors, 6 diodes,
6 transistors; silk "PMOD VCC", "FPGA DONE", "POWER GOOD", "FLASH WRITE PROTECTION" [B].
