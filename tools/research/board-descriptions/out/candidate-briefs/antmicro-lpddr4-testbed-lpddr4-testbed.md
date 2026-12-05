# LPDDR4 testbed

Board `antmicro-lpddr4-testbed-lpddr4-testbed` from https://github.com/antmicro/lpddr4-testbed at `93e67cfc3f26`, file `lpddr4-testbed.kicad_pcb`. Licence Apache-2.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/antmicro/lpddr4-testbed/93e67cfc3f267443d9b637073688457e8f5c1f91/README.md.

## Description (upstream)

Copyright (c) 2020-2025 Antmicro

Overview

This repository contains open hardware design files for an experimental
test module in a form of SO-DIMM DDR4 module. The module includes a
standard 200-ball WFBGA (10mm × 14.5mm × 0.8mm, Ø0.35 SMD) LPDDR4 RAM
footprint break-routed in the SO-DOMM edge connector. The design files
were prepared in KiCad. Please note that this board is not electrically
compatible with off-the-shelf SO-DIMM DDR4 memory modules. It is
compatible with this
LPDDR4 test platform.

Repository structure

The main repository directory contains KiCad PCB project files, a
LICENSE and README. The remaining files are stored in the following
directories:

* img - contains graphics for this README

Licensing:
This project is published under the Apache-2.0 license.

## Measured from the board (withhold for a description-only test)

- 6 copper layers; outline 69.6 × 30.0 mm; 68 footprints, 261 nets.
- Corpus tags: 6plus, bga, ddr.
- Parts: ICs: MT53E1G32D2NP-046, AT24CS01_SOT23, TPS613221A_SOT-23-5, PCA6408A_TSSOP; connectors: Bus_DDR4_Edge_Conn [Edge_Conn_Bus_DDR4]; also 14 resistors, 39 capacitors, 1 inductors, 4 leds.
- Text on the board: LPDDR4 Testbed Rev. ${REVISION}  03/2024.
