# Dual Camera to GMSL Serializer CSI Adapter

Board `antmicro-dual-gmsl-serializer-adapter-dual-camera-to-gmsl-serializer-csi-adapter` from https://github.com/antmicro/dual-gmsl-serializer-adapter at `2ef65e727ef5`, file `dual-camera-to-gmsl-serializer-csi-adapter.kicad_pcb`. Licence Apache-2.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/antmicro/dual-gmsl-serializer-adapter/2ef65e727ef532cffeaf47ea1d502d565ce9dbd1/README.md.

## Description (upstream)

Overview:
This project provides open hardware design files for the Dual Camera to GMSL Serializer CSI Adapter. 
The board is designed to receive two MIPI CSI-2 x2 signals from the OV5640 Dual Camera Board and output them to two GMSL Serializer Boards.
The on-board power distribution circuit allows the Dual Camera Board to be powered by one of the selected serializer boards.
The design files were prepared using KiCad 8.x.

Key features:
* 50-pin FFC input connector for the Dual Camera Board connection, exposing two 4-lane MIPI CSI-2 interfaces
* Two 50-pin FFC output connectors for the GMSL Serializer Boards, each supporting a 4-lane MIPI CSI-2 interface
* Two QWIIC connectors for seamless integration of additional I²C devices

Licensing:
This project is published under the Apache-2.0 license.

## Measured from the board (withhold for a description-only test)

- 4 copper layers; outline 100.0 × 43.0 mm; 129 footprints, 127 nets.
- Corpus tags: 4layer, diff-pairs, mipi.
- Parts: ICs: 2× TPS2117DRLR, AP62301_TSOT; connectors: 3× Conn_FFC_WE_68715014022 [Conn_FFC_WE_68715014x22], 2× JST_SH_1x4_SM04B-SRSS-TB-LF-SN [Conn_JST_SH_1x4_SM04B-SRSS-TB-LF-SN]; also 48 resistors, 24 capacitors, 1 inductors, 2 diodes, 6 leds.
- Text on the board: Dual Camera to GMSL Serializer CSI Adapter Rev. ${REVISION}  01/2025 / GMSL SERIALIZER 2 / GMSL SERIALIZER 1.
