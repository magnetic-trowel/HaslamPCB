# Kharon-386 main board: motherboard of a 10 × 10 cm IBM PC-compatible 386 computer

Corpus id: `pcbcorpus-uzixls-pc-kharon-386-kharon386-main-42508b` · Source: https://github.com/UzixLS/pc-kharon-386 @ `83f08c6beea1` (CC-BY-SA-4.0) · Evidence: rich

## 1. Goal
The main board of a compact retro PC: an M6117D system-on-chip (386SX40 core plus chipset) with 4 MB RAM, BIOS flash,
serial ports, PS/2, CF-card storage, RTC and a Wi-Fi modem, stacked with a second board for VGA and Sound Blaster
audio [S]. It runs MS-DOS from CF and fits a G738/G706 enclosure [S]. Success: boots DOS, all ISA-bus peripherals on
the stacked board work, runs from 5.1 V micro-USB [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| micro-USB | in/bidir | 5.1 V power; USB-serial (CH340G) | 5.1 V, ~1-2 A [A] | Molex micro-B | [S/B] |
| PS/2 keyboard, mouse | in | KBCLK/KBDAT, MSCLK/MSDAT | 5 V open collector | 2× Mini-DIN-6 | [S/B] |
| COM1, COM2 | bidirectional | RS-232 (GD75232 drivers) | ±5-12 V levels | 2x5 headers | [S/B] |
| CF card | bidirectional | IDE storage | ISA/IDE 16-bit | TE CF socket | [S/B] |
| ISA expansion to top board | bidirectional | 16-bit ISA bus (SA, SD, LA, IRQ, DRQ/DACK, IOR/IOW...) | 5 V TTL, ~8 MHz | PC/104-style 2x32 + 2x20 sockets | [B] |
| Audio jack | out | speaker/line (PC speaker path) | analog | PJ-320 3.5 mm | [B] |
| ESP8266 header | bidirectional | ESP firmware upload UART, BOOT jumper | 3.3 V | header | [S] |
| Wi-Fi | RF | modem / SLIP | 2.4 GHz | ESP-12F | [S] |

## 3. Power
- 5.1 V from micro-USB [S]. +3V3 for ESP and logic [B]; an ICL7660 charge pump makes −5 V; ±12 V rails also exist for ISA
  and RS-232 (generation from other parts on the board or top board) [B/I].
- RTC backup battery (+BATT) [S/B]. ESD protection IP4220 on USB/PS2 [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | SoC | ALi M6117D (386SX40 + M1217B chipset) | [S] |
| REQ-2 | RAM | 4 MB | [S] |
| REQ-3 | I/O | PS/2 keyboard and mouse, 2× COM, CF slot, RTC with battery, PC speaker | [S] |
| REQ-4 | Wi-Fi | ESP8266 on COM4 | [S] |
| REQ-5 | Power | 5.1 V micro-USB | [S] |
| REQ-6 | Size | 10 × 10 cm, 4 layers, stacked with a second board; front/back panel PCBs | [S] |
| REQ-7 | Enclosure | G738 or G706 | [S] |

## 5. What we care about (in priority order)
1. Memory bus: two MSM5118160 EDO DRAMs on multiplexed address (MA), RAS/CAS and 16-bit data; short, similar
   lengths, series termination where needed [B/I].
2. ISA bus to the stacked board: ~70 signals at ~8 MHz with 5 V TTL edges; ground pins interleaved and continuous
   reference plane [B/I].
3. Clocks: 14.318 MHz system, 1.8432 MHz UART, 12 MHz USB, 80 MHz CPU and 32.768 kHz RTC crystals near their ICs [B].
4. Power distribution from a single 5 V input with plane; charge pump and RS-232 driver noise away from audio [I].
5. RF: ESP-12F antenna at the board edge with keep-out, inside a metal or plastic case [I].
6. Mechanics: connectors at the front/back panels of the enclosure; stack connector positions shared with the top
   board [S/I].

## 6. Constraints
- 100 × 100 mm, 4 layers, stacked board pair, front/back panel PCBs, enclosure G738/G706 [S].

## 7. Parts
- Required or named by the source: M6117D, 4 MB RAM, ESP8266 module, CF slot, RTC battery [S].
- Used by the reference board (free to change): 2× MSM5118160F, SST 39SF040 BIOS flash, ST16C554D quad UART, 2×
  GD75232, CH340G, TXS0104, ICL7660A, 74HCT138/32, IP4220, ESP-12F [B].

## 8. Open questions and assumptions
- Total current from micro-USB with both boards and CF card [A].
- How ±12 V is generated (only −5 V charge pump visible) [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 100.0 × 100.0 mm, 169 footprints, 355 nets; 34 resistors, 74 capacitors, 1 inductor, 6 diodes,
3 LEDs [B].
