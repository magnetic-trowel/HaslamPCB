# dumptruck

Board `azonenberg-dumptruck-emmc-interposer` from https://github.com/azonenberg/dumptruck at `cf9f1febba63`, file `dut-interposers/emmc-interposer/emmc-interposer.kicad_pcb`. Licence BSD-3-Clause (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/azonenberg/dumptruck/cf9f1febba63e9b9a5b1b7411ed84f1616414a60/README.md.

## Description (upstream)

FPGA based dumper for flashes and more

Main PCB errata:
Bugs in the v0.1 PCB

* 1.0V shunt resistor is missing a zone fill. Will monitor droop under load and see if we need to add top layer power path.
* U33 is way too close to J10. Seems to have fit OK, not touching for now, but tough to assemble.
* INIT_B and PROG_B on FPGA are 1.8V signals but we try to drive with 3.3 from supervisor! Rework: add pull to 1.8V on board, open drain in super firmware
* JTAG connector VCC is connected to 3.3V. We need to supply 1.8 here. Temporary workaround: six pin extension cable, pass through JTAG + GND and supply 1.8V to dongle externally. Long term fix: interposer board
* DONE on FPGA is 1.8V signal driving 3.3V input on supervisor, too low for Vih. Rework: add 1.8V gate drive NMOS to pull low when done, invert logic in firmware

TODO: add HF caps to VCAP on STM32

Breakout board errata:
* v0.1 of parallel-nor-csp56 and dip8-qspi had EEPROM at 0xa0 which conflicted with MAC address EEPROM. Future breakouts use 0xa2 to avoid conflict

## Measured from the board (withhold for a description-only test)

- 2 copper layers; outline 33.55 × 10.5 mm; 5 footprints, 16 nets.
- Corpus tags: 2layer, bga, fpga.
- Parts: ICs: eMMC-153ball; modules: 3× MECHANICAL; connectors: CONN_01X20 [CONN_FFC_0.5MM_3.5MM_1x20_2MM].
- Text on the board: eMMC BGA-153 interposer A. Zonenberg v0.1 / 2025-04-03.
