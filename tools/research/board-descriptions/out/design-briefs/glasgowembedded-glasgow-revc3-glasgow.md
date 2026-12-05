# Glasgow revC3: USB FPGA interface tool with two level-shifted 8-bit I/O banks

Corpus id: `glasgowembedded-glasgow-revc3-glasgow` · Source: https://github.com/GlasgowEmbedded/glasgow @ `46ec8cf8b133` (0BSD OR Apache-2.0) · Evidence: thin

## 1. Goal
A digital interface multitool for electronics engineers: a host computer drives an FPGA over USB, and the FPGA talks
to a target device through two 8-bit I/O ports whose voltage is set per port [I, from parts and nets; the packet
text does not state the purpose]. Success: reliable USB 2.0 high-speed streaming, I/O at any target voltage
1.8-5 V with per-port current measurement, and protection of the I/O against misuse [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB | both | host link + 5 V power | USB 2.0 HS, 90 Ω | USB-C | [B] |
| Port A, Port B | both | 8 I/O each, per-pin direction | VIOA/VIOB adjustable ~1.65-5 V [I]; tens of MHz [I] | 2× 2x10 IDC headers with GND | [B] |
| LVDS / expansion | both | 13 differential pairs Z0-Z12 to the FPGA | LVDS [I] | 2x22 1.27 mm header | [B] |
| AUX / SYNC | both | sync between devices, aux VIO | 3.3 V | 1x3 header, KK 1x02 | [B] |
| Reset button, LEDs | in/out | reset; activity, error, FPGA, USB status | — | — | [B] |

## 3. Power
- USB VBUS 5 V in through TPD3S014 current-limited switch with ESD [B].
- 3.3 V (TLV755) and 1.2 V (TLV733) for FX2 and FPGA core; filtered PLL supplies (VCCPLL0/1) [B].
- Per-port VIO: DAC081C081 sets the feedback of an adjustable TPS73101 LDO for VIOA and VIOB; INA233 measures port
  current with a shunt (ISNS_H) [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Host link | USB 2.0 high speed via Cypress FX2LP | [B] |
| REQ-2 | Logic | Lattice iCE40HX8K FPGA | [B] |
| REQ-3 | I/O | 2 × 8 bits, individually buffered with direction control | [B] |
| REQ-4 | Port voltage | programmable per port, current monitored | [B/I] |

## 5. What we care about (in priority order)
1. I/O integrity: 16 single-bit level translators (SN74LVC1T45) with series resistors and pull resistor banks; fast
   edges at the header, matched paths for timing between pins of a bank [B/I].
2. FX2 to FPGA parallel FIFO bus (FD0-7, FLAGA-D, RD/WR/PKTEND, IFCLK ~48 MHz) [B/I].
3. USB 2.0 HS pair 90 Ω with ESD at the connector [I].
4. LVDS pairs Z0-Z12 to the expansion header: 100 Ω differential, pair matching [B/I].
5. Clean adjustable VIO and current sense: INA233 shunt sense lines and DAC/LDO feedback are precision analog [I].
6. FPGA BGA (BG121, 0.8 mm pitch [I]) breakout and PLL supply filtering [B].

## 6. Constraints
- Wave-soldering keepout marked on silk, so through-hole headers are wave soldered [B].
- The BGA FPGA rules out simpler home assembly (upstream warns against building earlier non-BGA revisions) [S].

## 7. Parts
- Used by the reference board (free to change): CY7C68013A-56 FX2LP, ICE40HX8K-BG121, 17× SN74LVC1T45, 2× PCA6408A,
  2× INA233, 2× DAC081C081, 2× TPS73101, TLV75533, TLV73312, TPD3S014, CAT24M01 and BL24C256 EEPROMs, 24 MHz crystal [B].

## 8. Open questions and assumptions
- Exact VIO range and I/O speed targets (from upstream documentation, not in the packet) [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 80.0 × 49.0 mm, 272 footprints, 251 nets; 72 resistors, 92 capacitors, 12 diodes, 12 LEDs; title
"base board" rev C3; silk blocks "Pull-Up/Down Resistors Bank B", "USB FIFO", "ESD PROTECTION", "STATUS LEDS" [B].
