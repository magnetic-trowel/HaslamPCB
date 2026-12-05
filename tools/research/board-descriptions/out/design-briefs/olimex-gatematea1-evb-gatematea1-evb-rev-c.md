# Olimex GateMateA1-EVB: evaluation board for the Cologne Chip GateMate A1 FPGA

Corpus id: `olimex-gatematea1-evb-gatematea1-evb-rev-c` · Source: https://github.com/OLIMEX/GateMateA1-EVB @ `a2b3e4132a7d` (CERN-OHL-S-2.0) · Evidence: rich

## 1. Goal
A low-cost development board for learning and prototyping with the GateMate A1 (CCGM1A1, 20,480 logic cells) FPGA [S].
It is powered and programmed over one USB-C cable through an on-board RP2040 that acts as programmer and debugger, and
offers PSRAM, configuration flash, VGA and PS/2 for retro/video projects, buttons and LEDs, and four I/O banks with
selectable voltage plus level-shifted PMOD and UEXT [S]. Users are students, hobbyists and FPGA developers on a bench.
Success: the FPGA configures from flash or from the RP2040, all banks work at their chosen voltage, and VGA/PS/2 work
[S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB-C | bidirectional / power in | 5 V power; RP2040 USB for FPGA programming, JTAG, debug UART | USB 2.0 full speed | USB-C | [S/B] |
| FPGA I/O banks x4 (EA, EB, NA, NB...) | bidirectional | general I/O pairs (A/B per pin, usable as differential) | selectable 1.2, 1.8 or 2.5 V | headers | [S/B] |
| SerDes | bidirectional | FPGA serial transceiver TX/RX pair and reference clock pair | multi-Gb/s (GateMate SerDes up to ~5 Gb/s) [I] | header/pads [A] | [B] |
| VGA | out | 4-bit R, G, B resistor DAC, HSYNC, VSYNC | 0.7 V video into 75 Ω | DB15 HD | [S/B] |
| PS/2 | bidirectional | keyboard/mouse clock and data | 5 V open-collector | mini-DIN 6 | [S/B] |
| PMOD | bidirectional | 8 I/O through level shifters | 3.3 V | 2x6 header | [S/B] |
| UEXT | bidirectional | UART, I2C, SPI through level shifters | 3.3 V | 2x5 header | [S/B] |
| Buttons, LEDs, config switch | in/out | 4 buttons, power LED, user LED, 4-way configuration slide switch | — | — | [S] |

## 3. Power
- 5 V from USB-C [S].
- Five TPS62A02A synchronous bucks (2 A class, ~2.4 MHz, confirm from datasheet) make 3.3 V, 2.5 V, 1.8 V, 1.2 V and
  the FPGA core rail [B/I]; core voltage is set by the configuration switch to 0.90 V (low power), 1.00 V (economy)
  or 1.10 V (speed) [B].
- Power-good signals (PG_*) sequence the FPGA (POR_EN) [B]; a supervisor (MCP120) holds reset [B].
- Separate PLL and SerDes supplies (VDD_PLL, VDD_SER, VDD_SER_PLL) filtered from the main rails [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | FPGA | Cologne Chip CCGM1A1, 20,480 logic cells | [S] |
| REQ-2 | RAM | 64 Mbit PSRAM | [S] |
| REQ-3 | Configuration flash | 2 MB | [S] |
| REQ-4 | Programmer / debugger | RP2040 | [S] |
| REQ-5 | Power and programming | USB-C | [S] |
| REQ-6 | Bank voltages | 4 banks, selectable 1.2 / 1.8 / 2.5 V | [S] |
| REQ-7 | Peripherals | VGA, PS/2, PMOD and UEXT with level shifters, 4 buttons, power and user LEDs, 4-section slide switch | [S] |
| REQ-8 | Size | 120 × 80 mm | [S] |

## 5. What we care about (in priority order)
1. FPGA core and I/O supplies: five ~2 MHz bucks next to a BGA324; each buck's hot loop, and decoupling at the BGA
   supply balls; switch nodes away from PLL/SerDes supplies and VGA DAC outputs [B/I].
2. PLL and SerDes supply filtering (VDD_PLL, VDD_SER, VDD_SER_PLL): quiet, separately decoupled [B/I].
3. SerDes TX/RX/clock pairs: 100 Ω differential, matched, AC-coupled as required [B/I].
4. Bank I/O as differential pairs (A/B naming): matched within each pair, 100 Ω where used as LVDS [B/I].
5. PSRAM and configuration flash quad/octal SPI buses (up to ~100 MHz): short and length-matched [I].
6. VGA resistor DAC to 75 Ω outputs; RP2040 USB pair 90 Ω; crystals (12 MHz RP2040, 10 MHz FPGA oscillator) close to
   their ICs [B/I].

## 6. Constraints
- Board size 120 × 80 mm [S].
- Olimex silkscreen credits must be kept (licence condition) [S].

## 7. Parts
- Required or named by the source: Cologne Chip CCGM1A1, RP2040, 64 Mbit PSRAM, 2 MB configuration flash [S].
- Used by the reference board (free to change): 5x TPS62A02A bucks, 2x LY68S3200 PSRAM (2 x 32 Mbit), ZD25WQ16 flash
  (second footprint not fitted), 2x TXB0108 level shifters, MCP120 supervisor, HX7027, 12 MHz crystal, 10 MHz
  oscillator [B].

## 8. Open questions and assumptions
- Where the SerDes pair is brought out and the target line rate [A].
- Bank header pinout and voltage-select mechanism (jumpers vs regulator setting) [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 120.0 × 80.0 mm, 305 footprints, 288 nets; 79 resistors, 126 capacitors, 7 inductors, 1 diode; title
block rev C, OLIMEX LTD.; silk documents core-voltage modes and SPI active-mode settings [B].
