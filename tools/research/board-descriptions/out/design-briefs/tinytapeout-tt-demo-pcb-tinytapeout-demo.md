# Tiny Tapeout demo board: carrier for Tiny Tapeout ASICs with RP2350 controller, PMODs and 7-segment display

Corpus id: `tinytapeout-tt-demo-pcb-tinytapeout-demo` · Source: https://github.com/TinyTapeout/tt-demo-pcb @ `bbf3dd1f771d` (Apache-2.0) · Evidence: rich

## 1. Goal
A demonstration board for the multi-project Tiny Tapeout ASIC, used by students and hobbyists who designed one of
the hundreds of small projects on the chip [S]. The ASIC sits on a removable breakout board; users interact with
their project through DIP switches and a 7-segment display, through PMOD headers to breadboards and extension
boards, or through an on-board RP2350 that selects the project via the ASIC's mux, supplies its clock, and drives
or reads its pins [S]. Analog/mixed-signal project pins are brought to a 0.1" header [S]. Success: any project on
the chip can be selected, clocked and exercised from USB, switches or PMODs [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB-C | bidirectional + power | RP2350 USB (MicroPython/firmware), 5 V input | USB 2.0 FS 90 Ω; 5 V | USB-C | [S/B] |
| ASIC breakout | bidirectional | ASIC power (1.8/3.3 V), ui_in[7:0], uo_out[7:0], uio[7:0], clock, reset, mux control, analog pins | 3.3 V logic [I]; project clock up to ~50 MHz [A] | Hirose DF12 50-pin | [S/B] |
| PMOD (input, output, bidir) | bidirectional | project I/O, one PMOD per group | 3.3 V | 3 × 2x6 sockets | [S/B] |
| Input DIP switch | in | ui_in[7:0] manual | 3.3 V | 8-way piano DIP | [S/B] |
| 7-segment display | out | uo_out[7:0] | LED current | display | [S] |
| Analog header | bidirectional | analog project pins | — | 1x16 / 2x16 0.1" headers | [S/B] |
| Manual clock / reset buttons | in | man_clk, project reset | debounced (Schmitt NC7SP14) | 3 buttons | [B] |
| RP2350 GPIO/ADC, SWD | bidirectional | debugging | 3.3 V | headers | [B] |

## 3. Power
- Input: USB VBUS 5 V through a fuse (vfused) [B].
- Rails: +3V3 from TLV1117LV33 LDO; RP2350 core +1V1 from its internal switching regulator (VREG_LX inductor,
  VREG_AVDD) [B/I]; ASIC core supply on the breakout or from the board (confirm) [A].
- IREF/IREFPWM with MCP6001 op-amp: an adjustable current reference for analog projects [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Controller | RP2350 selects projects, provides clock, reads/writes pins | [S] |
| REQ-2 | Pin map RP2350 ↔ TT pins | per the stated table (reset GPIO14, clock GPIO16, ui_in GPIO17-24, uio GPIO25-32, uo_out GPIO33-40) | [S] |
| REQ-3 | PMODs | three logical (in/out/bidir) plus standard-mapped option via interposer | [S] |
| REQ-4 | Manual I/O | input DIP switches and 7-segment display | [S] |
| REQ-5 | Analog pins on 100 mil header | since TT06 | [S] |
| REQ-6 | Breakout connector | Hirose DF12 series, removable | [S] |
| REQ-7 | Display routing can be severed by jumpers; outputs remain on the output PMOD | — | [B] |

## 5. What we care about (in priority order)
1. Clock integrity: project clock from RP2350 (or external/manual) to the ASIC breakout; clean edges, series
   termination, no stubs to headers [S/I].
2. RP2350 support: 12 MHz crystal, QSPI flash (W25Q32) routed short, core regulator inductor loop (VREG_LX) and
   decoupling [B/I].
3. ASIC I/O fan-out: 24+ signals shared between RP2350, PMODs, DIP switch and display; DIP/display isolation
   resistors so the RP2350 and switches do not fight [B/I].
4. Analog pins: quiet routing to the analog header, away from the RP2350 regulator and clock [S/I].
5. USB FS pair (90 Ω) and ESD on USB-C [B/I].

## 6. Constraints
- Headers on board edges for PMOD access; breakout removable by hand (connector placement marked on breakout) [S].
- Silk instructs users on the display jumpers and points to the project pin mapping [B].

## 7. Parts
- Required or named by the source: RP2350; Hirose DF12 breakout connectors; PMOD headers; DIP switch; 7-segment display [S].
- Used by the reference board (free to change): RP2350-QFN80, W25Q32JVSS, TLV1117LV33, MCP6001, NC7SP14 ×2,
  Würth PMOD sockets, HRO USB-C, 12 MHz crystal [B].

## 8. Open questions and assumptions
- ASIC supply voltages and who supplies them (board vs breakout) [A].
- Maximum project clock frequency [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 85.0 × 85.0 mm, 330 footprints, 148 nets; 45 resistors, 47 capacitors, 1 inductor, 24 diodes,
3 LEDs, 1 transistor; silk "Tiny Tapeout Demoboard: ETR" [B].
