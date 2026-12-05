# GMSL Deserializer Board

Board `antmicro-gmsl-deserializer-gmsl-deserializer` from https://github.com/antmicro/gmsl-deserializer at `43d9aad97bb4`, file `gmsl-deserializer.kicad_pcb`. Licence Apache-2.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/antmicro/gmsl-deserializer/43d9aad97bb4ee6b41d31b778ddc4b8d0eceaa63/README.md.

## Description (upstream)

Overview:
This project contains open hardware design files for the Antmicro GMSL Deserializer Board, capable of translating up to 4 GMSL signals into 2x 4-lane MIPI CSI-2 interfaces. The board is designed to connect to a baseboard, e.g. Jetson Orin Baseboard, via a 50-pin Antmicro Dual Camera interface.

The design files were prepared in KiCad 8.

Key features:
* Four GMSL2 ports
* PoC circuit for providing up to 12W per GMSL line, over coaxial cable
* MIPI CSI-2 interface on a 50-pin Antmicro Dual Camera connector
* DC Power connector

Licensing:
This project is published under the Apache-2.0 license.

## Measured from the board (withhold for a description-only test)

- 4 copper layers; outline 75.0 × 60.0 mm; 237 footprints, 149 nets.
- Corpus tags: 4layer, diff-pairs, mipi.
- Parts: ICs: 2× SN74LV1T125DBVR, 2× AP62301_TSOT, MAX96724GTN_VY+, AP22615A_TSOT26, NTS0102_TSSOP, LMR62014XMF; timing: Resonator_25MHz_ABM8G; connectors: 4× Conn_FAKRA_59S2AQ-40MT5-Z_1 [Conn_FAKRA_7-2287906-0], Molex_Nano-Fit_1x2_SMD_1054301202 [Conn_Molex_Nano-Fit_1x2_SMD_1054301202], Conn_FFC_WE_68715014522 [Conn_FFC_WE_68715014x22]; also 81 resistors, 60 capacitors, 19 inductors, 10 diodes, 10 leds, 6 transistors.
- Text on the board: GMSL Deserializer Rev. ${REVISION}	10/2025 / PCB SHA: ########.
