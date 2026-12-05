# ButterStick r1.0: compact ECP5 FPGA board with DDR3L, Gigabit Ethernet, high-speed USB and SYZYGY I/O

Corpus id: `butterstick-fpga-butterstick-hardware-butterstick` · Source: https://github.com/butterstick-fpga/butterstick-hardware @ `0694ddfa9824` (CERN-OHL-1.2) · Evidence: rich

## 1. Goal
A small FPGA development board for prototyping with a Lattice ECP5 (with 5 Gbit/s SERDES), carrying dual-rank DDR3L
memory, 1 GbE, USB 2.0 high speed, flash and microSD, and breaking out many high-speed I/Os on three SYZYGY
connectors (two standard, one transceiver) [S]. Users are FPGA developers and open-toolchain hobbyists at a desk [I].
Success: DDR3L, RGMII Ethernet, ULPI USB and 5 Gbit/s SERDES all work on an 80 × 49 mm board [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB-C | bidirectional | 5 V power in and USB 2.0 HS via ULPI PHY | 480 Mbit/s, 90 Ω differential | USB-C receptacle (USB 2.0) | [S] |
| Aux 5 V | in | alternative power | 5 V | 2-pin header | [S/B] |
| Ethernet | bidirectional | 1000BASE-T | 4 MDI pairs, 100 Ω | RJ45 MagJack | [S] |
| SYZYGY std ×2 | bidirectional | 32 single-ended or 10 diff pairs + clock in/out each | VCCIO adjustable 1.2-3.3 V | SYZYGY standard (Samtec QSE class) | [S] |
| SYZYGY TXR4 | bidirectional | 4 TX + 4 RX SERDES lanes, reference clock, 14 SE I/O | 5 Gbit/s per lane, 100 Ω | SYZYGY transceiver connector | [S] |
| JTAG | in | FPGA programming | 3.3 V | 0.1" 1×6 header | [S] |
| microSD | bidirectional | 4-bit SD | SD bus | microSD socket | [S] |
| User I/O | in/out | 2 buttons, 7 RGB LEDs | — | — | [S] |

## 3. Power
- Inputs: USB-C 5 V or aux 5 V, selected by a TPS2121 power mux with an LM74700 ideal-diode controller [S/B].
- Rails: +1V2 (ECP5-5G core, ~1 A class), +2V5 (aux/PLL), +3V3, DDR3L 1.35 V with VTT/VREF, per-port adjustable VCCIO
  1.2-3.3 V for each SYZYGY port, SERDES analog supplies [S/B/I].
- Converters: eight TLV62569 synchronous bucks (2 A, ~1.5 MHz) and two TLV75801 adjustable LDOs (clean SERDES/analog
  supplies) [B/I]. VCCIO is set at run time (VDDIO_EN, PDM nets suggest PWM-trimmed feedback) [B/I].
- Total input from USB 5 V limits the budget to ~2-3 A [A].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | FPGA | Lattice ECP5-5G 25F/45F/85F, BGA381 | [S] |
| REQ-2 | Memory | DDR3L, dual rank, up to 8 Gbit | [S] |
| REQ-3 | Ethernet | Gigabit, RGMII PHY with 25 MHz clock | [S] |
| REQ-4 | USB | USB-C, USB 2.0 high speed via ULPI PHY | [S] |
| REQ-5 | Storage | 128 Mbit QSPI flash, microSD (4-bit) | [S] |
| REQ-6 | Expansion | 2 standard SYZYGY + 1 transceiver SYZYGY, VCCIO 1.2-3.3 V | [S] |
| REQ-7 | SERDES | 2 or 4 lanes each way at 5 Gbit/s + refclk | [S] |
| REQ-8 | Board size | 80 × 49 mm | [S] |
| REQ-9 | Power | USB-C 5 V or aux 5 V | [S] |

## 5. What we care about (in priority order)
1. DDR3L between the BGA381 FPGA and two x16 DRAMs: byte lanes (DQ, DM) matched to their DQS pairs, address/command
   in fly-by with CK, 40-50 Ω single-ended and 80-100 Ω differential (confirm with Lattice ECP5 DDR guidelines);
   VREF and VTT clean [S/I].
2. SERDES lanes at 5 Gbit/s to the transceiver SYZYGY port: 100 Ω differential, AC coupling, minimal vias and stubs,
   clean SERDES supplies [S/I].
3. SYZYGY differential pairs (LVDS-class, up to several hundred Mbit/s) matched within pairs; SYZYGY clock pairs [S/I].
4. RGMII at 125 MHz (DDR, 250 Mbit/s per line) between FPGA and KSZ9031, matched within TX and RX groups; MDI pairs
   to the MagJack at 100 Ω [I].
5. ULPI: 8-bit bus at 60 MHz between FPGA and USB3343; USB D+/D- 90 Ω to the connector with ESD [I].
6. Power integrity: eight 1.5 MHz bucks next to sensitive SERDES and DDR rails; core 1.2 V transients [I].
7. Clocks: 30 MHz system oscillator and 25 MHz PHY crystal/oscillator [S].

## 6. Constraints
- Outline 80 × 49 mm (golden ratio) [S]. SYZYGY connector positions follow the SYZYGY carrier spec [I].
- BGA381 0.8 mm pitch with DDR3 BGAs on a dense board needs ≥6 layers [I].
- OSHWA certified (AU000016) [S].

## 7. Parts
- Required or named by the source: LFE5UM5G BGA381, MT41K64M16 DDR3L (variants), KSZ9031 class PHY, USB3343 class
  ULPI PHY, 128 Mbit QSPI flash [S].
- Used by the reference board (free to change): TLV62569 ×8, TLV75801 ×2, TPS2121, LM74700, PUSB3FR6 ESD, W25Q128JVSIQ,
  JD1-0001NL MagJack, HRO TYPE-C-31-M-12, Molex microSD [B].

## 8. Open questions and assumptions
- DDR3L data rate (ECP5 limit ~800 Mbit/s) [A].
- How VCCIO adjustment is implemented (PWM into feedback vs. DAC) [A].

## 9. Reference board (withhold for a description-only test)
8 copper layers, 80.0 × 49.0 mm, 350 footprints, 349 nets; 97 resistors, 167 capacitors, 8 inductors; title
"ButterStick r1.0a", company GsD [B].
