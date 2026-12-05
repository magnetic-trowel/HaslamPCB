# Glasgow revD1: FPGA-based multi-tool for talking to digital electronics over USB

Corpus id: `glasgowembedded-glasgow-revd1-glasgow` · Source: https://github.com/GlasgowEmbedded/glasgow @ `46ec8cf8b133` (0BSD OR Apache-2.0) · Evidence: thin

## 1. Goal
The upstream text included here only covers rendering and a warning about older revisions; purpose comes from the
board's parts and the project's known role [B/I]. Glasgow is a USB-connected interface tool: an FPGA reconfigured by
host software implements protocol "applets" (SPI, I2C, UART, JTAG, logic analysis, custom buses) on level-shifted I/O
ports with per-port programmable voltage, current monitoring and protection [I]. Users are hardware engineers and
reverse engineers on a bench. Success: every I/O pin works at its programmed voltage (roughly 1.2-5 V) at tens of MHz,
ports survive mis-wiring, and per-port voltage/current is measurable [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB-C | bidirectional / power in | host link and 5 V power, USB PD negotiation (FUSB302) | USB 2.0 [A: HS]; 5 V, up to ~3 A | USB-C receptacle | [B/I] |
| I/O ports x4 | bidirectional | 8 I/O each through single-bit level shifters, port supply out | programmable ~1.2-5 V, tens of MHz | 2x10 IDC headers | [B/I] |
| LVDS / high-speed expansion | bidirectional | FPGA differential I/O | LVDS | 2x30 0.5 mm Hirose DF12 | [B] |
| Analog front end | in | precision analog inputs (NAFE71388) | multi-channel, high resolution | via ports/header [A] | [B/I] |
| CLK_EXT | in/out | external reference clock | — | U.FL | [B] |
| SYNC | bidirectional | multi-device sync | — | JST SH 3-pin | [B] |
| JTAG, SWD, FPGA test points | in | debug | 3.3 V | 1.27 mm headers, Hirose BM29 | [B] |
| COM, RST button, 15 LEDs | misc | — | — | header, switch, LEDs | [B] |

## 3. Power
- Input: USB-C 5 V through a TPS259472 eFuse (inrush, over-current, over-voltage) [B].
- Fixed rails: 3x TLV62569 bucks (FPGA core 1.1 V, 2.5 V/3.3 V auxiliaries) [B/I].
- Per-port I/O supplies: 4x TPS629203 programmable bucks, each followed by an NCP456 load switch and an INA233 power
  monitor, with TLV6001 op-amps in the voltage-set/sense loop [B/I].
- Clocking: Si5351A programmable clock generator plus 24, 25 and 18.432 MHz references [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | FPGA | Lattice ECP5 LFE5U-25F (BGA256) | [B] |
| REQ-2 | I/O ports | 4 ports, each with programmable voltage, current monitoring and switchable supply | [B/I] |
| REQ-3 | Memory | 2x Xccela octal-SPI RAM | [B] |
| REQ-4 | Host link and power | USB-C | [B] |

## 5. What we care about (in priority order)
1. Level-shifted I/O integrity: 34 single-bit translators between FPGA banks and the headers; edge rates of ~1 ns
   into ribbon cables; each port's signals and return paths together, per-port supply decoupling [B/I].
2. Per-port supply accuracy: programmable buck plus INA233 current/voltage sensing; Kelvin sense lines and quiet
   feedback, switch nodes away from the analog front end [B/I].
3. Analog front end (NAFE71388): precision measurement, needs a quiet reference, separate analog return, distance from
   the five switchers [I].
4. FPGA BGA256 breakout with octal RAM (DDR-like, ~200 MHz class) buses length-matched [I].
5. USB 2.0 pair (90 Ω) and CC lines; LVDS pairs 100 Ω [I].
6. Clock generator outputs and the U.FL external clock: short, controlled-impedance [I].

## 6. Constraints
- Uses BGA ICs; the upstream warns builders that earlier non-BGA revisions had level-shifter pitfalls [S].
- Board render colour guidance only (saturated green mask) [S].

## 7. Parts
- Used by the reference board (free to change): Lattice LFE5U-25F, 2x Xccela OPI RAM, NXP NAFE71388 AFE, Si5351A clock
  generator, FUSB302B PD controller, TPS259472 eFuse, 4x TPS629203, 3x TLV62569, 4x INA233, 4x NCP456, 4x TLV6001,
  34x 74AXP1T45, 2x TCA6416A I/O expanders [B].

## 8. Open questions and assumptions
- No specification text in the packet; all ratings above are inferred [A].
- Which device provides the USB link (no dedicated USB controller is identifiable in the parts list) [A].
- Port voltage range and per-port current limit [A].

## 9. Reference board (withhold for a description-only test)
6 copper layers, 95.0 × 55.0 mm, 782 footprints, 598 nets; 273 resistors, 229 capacitors, 10 inductors, 105 diodes,
15 LEDs, 2 transistors; silk "Glasgow revD1, glasgow-embedded.org" [B].
