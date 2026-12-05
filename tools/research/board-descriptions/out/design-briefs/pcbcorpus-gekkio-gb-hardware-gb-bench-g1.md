# GB-BENCH-G1: test bench board for first-generation Game Boy CPUs (DMG-CPU, SGB-CPU)

Corpus id: `pcbcorpus-gekkio-gb-hardware-gb-bench-g1` · Source: https://github.com/Gekkio/gb-hardware @ `b5ade559bd98` (CC-BY-4.0) · Evidence: partial

## 1. Goal
A bench board for running and probing original Game Boy (DMG) and Super Game Boy CPUs outside the console, used for
reverse engineering and hardware research [S/I]. It hosts the CPU with its work and video SRAM, a cartridge slot,
a clock, two CPLDs that can observe or emulate parts of the system, and headers exposing buses, LCD, audio and
serial signals [B/I]. Success: the CPU runs a cartridge normally while every bus is accessible to instruments [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Cartridge slot | bidirectional | A0-A15, D0-D7, RD/WR/CS, CLK, RES | 5 V, ~1 MHz bus [I] | Game Boy cartridge slot (DS Lite type) | [B] |
| System bus headers | bidirectional | SYS_A, SYS_D, SYS_C, SYS_RD/WR/RST/CLK | 5 V | 2x16, 2x13 2.54 mm headers | [B] |
| LCD signals | out | LD0/LD1, CP, CPG, CPL, FR, HSYNC, VSYNC | 5 V | headers | [B] |
| Audio | out | LOUT, ROUT | analog | header | [B] |
| Serial link | bidirectional | SCLK, SIN, SOUT | 5 V | header | [B] |
| Joypad | in | P10-P15 | 5 V | header | [B] |
| JTAG ×2 | in | CPLD programming (TDO1/TDO2) | 3.3 V | 2x5 headers | [B] |
| Power | in | VDC_IN | ~6-12 V DC [A] | barrel jack, Molex | [B] |

## 3. Power
- DC input via barrel jack and power switch [B]; MCP1703A LDOs to +5V (CPU, SRAM, cartridge), +3V3 (CPLD I/O) and
  +1V8 (CPLD core) [B/I].
- Loads small (< 300 mA) [I]; LDO dissipation from VDC_IN sets heat [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Target CPUs | DMG-CPU, SGB-CPU (1st generation) | [S] |
| REQ-2 | PCB size | 100 × 100 mm | [S] |
| REQ-3 | Layer count | 4 | [S] |
| REQ-4 | Thickness, surface finish | any | [S] |

## 5. What we care about (in priority order)
1. Bus connectivity: CPU to SRAMs (MA/MD video RAM bus, A/D work-RAM bus), cartridge slot, CPLDs and headers —
   many nets, ~1-4 MHz, 5 V CMOS; short and direct but not critical [B/I].
2. Clock: 4.19 MHz class crystal/oscillator (XO32 [B]) at the CPU, away from bus headers [I].
3. 5 V to 3.3 V interfacing between Game Boy chips and CPLDs (CPLD 5 V tolerance, confirm) [I].
4. Audio outputs kept away from digital buses for clean measurement [I].

## 6. Constraints
- 100 × 100 mm, 4 layers [S]; cartridge slot accessible at an edge [I].

## 7. Parts
- Required or named by the source: DMG-CPU / SGB-CPU [S].
- Used by the reference board (free to change): Lattice LC4256ZE ×2 CPLDs, Game Boy 64 kbit SRAM ×2, MCP1703A-5002,
  -3302, -1802, DS Lite cartridge slot, CUI PJ-202A barrel jack, Molex 19708 [B].

## 8. Open questions and assumptions
- Input voltage range [A]; role of CPLDs (bus monitor or peripheral emulation) [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 100.0 × 100.0 mm, 98 footprints, 157 nets; 16 resistors, 38 capacitors, 11 LEDs [B].
