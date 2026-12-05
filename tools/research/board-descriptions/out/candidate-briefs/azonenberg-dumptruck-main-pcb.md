# dumptruck

Board `azonenberg-dumptruck-main-pcb` from https://github.com/azonenberg/dumptruck at `cf9f1febba63`, file `main-pcb/main-pcb.kicad_pcb`. Licence BSD-3-Clause (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/azonenberg/dumptruck/cf9f1febba63e9b9a5b1b7411ed84f1616414a60/README.md.

## Description (upstream)

## Main PCB errata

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

- 10 copper layers; outline 130.0 × 90.0 mm; 445 footprints, 618 nets.
- Corpus tags: 6plus, bga, ddr, diff-pairs, ethernet, fpga, mipi, rf, usb2.
- Parts: ICs: 12× INA230, 6× 19-C47/RSGHBHC-5V01/2T, 6× NCP45525IMNTWG-H, 2× RCLAMP0514M, XC7S100-1FGGA484C, S27KL0642GABHB020, STM32H735-UFBGA176-25, AT24MAC402, IS25WP256D-JLLE, 74LVC1T45, S27KS0642GABHI030, STM32L431-QFN48; modules: 5× MECHANICAL, 4× SCREWHOLE; timing: 3× ECS-1612MV-250-CN; connectors: 4× CONN_DUMPTRUCK_HOST [CONN_SAMTEC_BTE-040-01-F-D-A-K], 3× CONN_01X03 [CONN_HEADER_2.54MM_1x3], 2× CORTEX_DEBUG_ETM [CONN_HEADER_1.27MM_2x10_SMT_SAMTEC_FTSH-110-01-L-DV-K], 2× PMOD_HOST [CONN_HEADER_2.54MM_2x6_RA_PMOD_HOST], 0826-1G1T-23-F [CONN_BELFUSE_0826_1G1T_23_F], XILINX_JTAG [XILINX_JTAG_PTH_MOLEX_0878311420], USB_C_Receptacle_USB2.0 [GCT_USB4500-03-0-A]; switches: 2× SWITCH [SWITCH_RAFI_MICON_5]; also 110 resistors, 219 capacitors, 8 inductors, 11 leds, 1 transistors.
- Text on the board: MCU PMOD / DUT VCORE / DUT_VDD / FPGA LED / USB PWR 5V 900 mA / INA_ALERT / MCU LED / DUMPTRUCK v0.1b A. Zonenberg / 2024-10-30 / SUPER UART.
