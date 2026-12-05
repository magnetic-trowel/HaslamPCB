# LNA3030

Board `greatscottgadgets-lna3030-lna3030` from https://github.com/greatscottgadgets/LNA3030 at `1774ced0f414`, file `LNA3030.kicad_pcb`. Licence CERN-OHL-P-2.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/greatscottgadgets/LNA3030/1774ced0f414df2da65889201be2145e1f78b5ae/README.md.

## Description (upstream)

LNA3030 is an in-line SMA Low Noise Amplifier with SAW filter.

hardware notes:
Schematic and layout files were designed in KiCad, an open source electronic
design automation package.

This design may be assembled with any SAW filter with a standard 3.0 x 3.0 mm
footprint (DCC6C).

The PCB is designed to fit the Crystek SMA-KIT-1.5MF housing.

PCBs of this specification are available from JLCPCB (JLC7628 4-layer 0.8 mm stackup).

frequency options:
LNA3030 may be populated with different components to support various frequency
bands.

frequency band | U4 part number | L1-L4 part number | C1-C6 part number
314-315 MHz | B39321B3722U410 | HK1005R27J-T | GCM1555C1H681JA16D
430-435 MHz | B39431B3710U410 | HK1005R27J-T | GCM155R71H471KA37D
868-870 MHz | SF2415E | HK1005R10J-T | GCM1555C1H470JA16D

## Measured from the board (withhold for a description-only test)

- 4 copper layers; outline 11.74 × 8.72 mm; 25 footprints, 17 nets.
- Corpus tags: 4layer, legacy-format, rf.
- Parts: ICs: 2× SWITCH, SAW-DCC6C, LNA; connectors: SMA-KIT-1.5MF [SMA-KIT-1.5MF]; also 2 resistors, 11 capacitors, 4 inductors, 3 diodes.
- Title block: company: Copyright (c) 2014-2020 Great Scott Gadgets <info@greatscottgadgets.com>; comment 1: Licensed under the CERN-OHL-P v2.
- Text on the board: LNA3030.
