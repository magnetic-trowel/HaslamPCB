# GMSL Serializer Board

Board `antmicro-gmsl-serializer-gmsl-serializer` from https://github.com/antmicro/gmsl-serializer at `58641df7b331`, file `gmsl-serializer.kicad_pcb`. Licence Apache-2.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/antmicro/gmsl-serializer/58641df7b331050bbb4456cb4cb73e3975ae9de9/README.md.

## Description (upstream)

Overview:
This project contains open hardware design files for the GMSL Serializer Board.
This board accepts MIPI CSI-2 signals from Antmicro's 50-pin FFC video interface and transmits the video data over GMSL2.
The GMSL Serializer Board is powered over GMSL coaxial cable.

The design files were prepared in KiCad 8.

Key features:
* Input: 4-lane MIPI CSI-2 interface on a 50-pin Antmicro Dual Camera connector
* Output: GMSL2 interface exposed on a FAKRA connector
* PoC filter for sinking power from the GMSL coaxial cable

Licensing:
This project is published under the Apache-2.0 license.

## Measured from the board (withhold for a description-only test)

- 4 copper layers; outline 43.0 × 43.0 mm; 118 footprints, 97 nets.
- Corpus tags: 4layer, diff-pairs, mipi.
- Parts: ICs: 3× AP62301_TSOT, MAX96717GTJ_VY+, REF3012AIDBZT, TLV73312PDBVT; timing: Resonator_25MHz_ABM8G; connectors: Conn_FFC_WE_68715014022 [Conn_FFC_WE_68715014x22], Conn_FAKRA_59S2AQ-40MT5-Z_1 [Conn_FAKRA_59S2AQ-40MT5-Z_1]; also 44 resistors, 33 capacitors, 7 inductors, 4 diodes, 5 leds, 2 transistors.
- Text on the board: PCB SHA ######## / GMSL Serializer  Rev. 1.1.1  11/2024.
