# Game Boy -related custom hardware by gekkio

Board `pcbcorpus-gekkio-gb-hardware-gb-bench-g1` from https://github.com/Gekkio/gb-hardware at `b5ade559bd98`, file `GB-BENCH-G1/GB-BENCH-G1.kicad_pcb`. Licence CC-BY-4.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/Gekkio/gb-hardware/b5ade559bd988fd6c4f5941615d4d6d79dec9098/README.markdown.

## Description (upstream)

## GB-BENCH-G1

Licensed under Creative Commons Attribution 4.0 International.

Used libraries:

* gekkio-kicad-libs
* kicad-footprints
* kicad-symbols

GB-BENCH-G1:
Test bench board for 1st generation Game Boy CPUs (DMG-CPU, SGB-CPU).

* PCB size: 100x100mm
* PCB thickness: any
* Layer count: 4
* Surface finish: any

GB-BRK-CART:
Breakout Game Boy cartridge.

* PCB size: 51.4x61mm
* PCB thickness: 1.0mm
* Layer count: 2
* Surface finish: ENIG (absolutely do not choose HASL)

GB-BRK-CART v4.0 Mouser project for easy part shopping

GB-BRK-M-XS:
Compact male breakout board for the Game Boy cartridge slot.

* PCB size: 51.4x25mm
* PCB thickness: 1.0mm
* Layer count: 2
* Surface finish: ENIG (absolutely do not choose HASL)

GB-BRK-SLOT-A:
Breakout board for original Game Boy (DMG) cartridge slot.

* PCB size: 81x80mm
* PCB thickness: 1.2mm
* Layer count: 2
* Surface finish: any

GB-BRK-SLOT-B:
Breakout board for Super Game Boy (SGB) / Super Game Boy 2 (SGB2) cartridge
slot.

* PCB size: 81x80mm
* PCB thickness: 1.2mm
* Layer count: 2
* Surface finish: any

GB-LIVE32:
32 kB ROM-only rapid development cartridge.

* PCB size: 51.4x61mm
* PCB thickness: 1.0mm
* Layer count: 4
* Surface finish: ENIG (absolutely do not choose HASL)

Firmware + software

GB-LIVE32 v2.0 Mouser project for easy part shopping

GB-CART32K-A:
Simple ROM-only flash cartridge for 32kx8 PLCC-32 flash (larger chips up to
512kx8 are supported, but only 32k is usable).

* PCB size: 51.4x61mm
* PCB thickness: 1.0mm
* Layer count: 2
* Surface finish: ENIG (absolutely do not choose HASL)

GB-CART256K-A:
Simple ROM-only flash cartridge for 128kx8 / 256kx8 PLCC-32 flash.

* PCB size: 51.4x61mm
* PCB thickness: 1.0mm
* Layer count: 2
* Surface finish: ENIG (absolutely do not choose HASL)

Firmware

GB-BRK-CPU-G1:
Breakout board for 1st generation Game Boy CPUs (DMG/SGB).

* PCB size: 80x80mm
* PCB thickness: any
* Layer count: 2
* Surface finish: any

GB-BRK-CPU-G2:
Breakout board for 2nd generation Game Boy CPUs (MGB/SGB2).

* PCB size: 80x80mm
* PCB thickness: any
* Layer count: 2
* Surface finish: any

GB-BRK-TR-A:
Breakout board for original Game Boy (DMG) power board transformer.

* PCB size: 24x35mm
* PCB thickness: any
* Layer count: 2
* Surface finish: any

GB-MBCTEST:
Game Boy MBC (Memory Bank Controller) testing cartridge.

* PCB size: 51.4x61mm
* PCB thickness: 1.0mm
* Layer count: 2
* Surface finish: ENIG (absolutely do not choose HASL)

GB-CARTPP-XC:
An eXtra Cheap Game Boy cartridge dumper/flasher based on PIC18F45K50.

* PCB size: 80x55mm
* PCB thickness: any (1.0mm recommended)
* Layer count: 2
* Surface finish: any

GB-CARTPP-DIY:
A Game Boy cartridge dumper/flasher based on PIC18F45K50 with DIY-friendly
parts (big and easy to solder).

* PCB size: 100x100mm
* PCB thickness: any
* Layer count: 2
* Surface finish: any

## Measured from the board (withhold for a description-only test)

- 4 copper layers; outline 100.0 × 100.0 mm; 98 footprints, 157 nets.
- Corpus tags: 4layer.
- Parts: ICs: 2× LC4256ZE-XXTN100, 2× GameBoy_SRAM_64K, MCP1703A-1802/MB, MCP1703A-3302/MB, MCP1703A-5002/MB, GameBoy_CPU_DMG-SGB; timing: XO32; connectors: 2× CONN_02X08 [IDC_Header_Straight_16pins], 2× CONN_01X06 [Pin_Header_Straight_1x06_Pitch2.54mm], BARREL_JACK [CUIInc_PJ-202A], Conn_Molex_19708 [Molex_19708-401X], CONN_02X13 [Pin_Header_Straight_2x13_Pitch2.54mm], CONN_01X08 [Pin_Header_Straight_1x08_Pitch2.54mm], CONN_02X16 [Pin_Header_Straight_2x16_Pitch2.54mm], Conn_GameBoy_Cartridge_Slot [GameBoy_Cartridge_Slot_DSLite], CONN_01X05 [Pin_Header_Straight_1x05_Pitch2.54mm], CONN_02X05 [Pin_Header_Straight_2x05_Pitch2.54mm]; switches: SW_SPST [E-Switch_RA12131100]; also 16 resistors, 38 capacitors, 11 leds.
