# LPDDR4 test board

Board `antmicro-lpddr4-test-board-lpddr4-test-board` from https://github.com/antmicro/lpddr4-test-board at `5c8b5d3c27d6`, file `lpddr4-test-board.kicad_pcb`. Licence Apache-2.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/antmicro/lpddr4-test-board/5c8b5d3c27d6f3e802dc2d9022a1b1e87b725e5b/README.md.

## Description (upstream)

Overview:
This repository contains open hardware design files for an experimental platform built around Xilinx Kintex-7 FPGA.
The main purpose of this platform is to develop and customize RAM controllers supporting LPDDR4 ICs.

This hardware platform is supported by the Rowhammer Tester gateware.
It can be used to investigate Rowhammer DRAM attacks.
You can learn more about Rowhammer attacks from this blog note.
The usage instructions for this board are also provided in the Row Hammer Tester documentation.

The design files for this board were prepared in KiCad 9.x.

Key features:
* Kintex-7 FPGA - XC7K70T-FBG484
* Modular design with custom DDR4 SO-DIMM connector for various testbeds
* HDMI output connector
* Ethernet RJ45 connector with 1GbE transceiver
* Micro USB debug connector with FT4232HQ FTDI USB controller
* JTAG
* microSD card slot
* 16Mbytes S25FL128S QSPI FLASH memory
* S27KL0641 HyperRAM
* External 7-12V power input
* 5 user LEDs
* 4 user buttons

The LPDDR4 test board is electrically compatible with the following testbeds:

* LPDDR4 Testbed with a single LPDDR4 IC
* DDR5 Testbed with a signle DDR5 IC

Licensing:
This project is published under the Apache-2.0 license.

## Measured from the board (withhold for a description-only test)

- 8 copper layers; outline 110.0 × 90.0 mm; 497 footprints, 670 nets.
- Corpus tags: 6plus, bga, ddr, diff-pairs, ethernet, fpga, hdmi, pcie.
- Parts: ICs: 5× AP62600SJ-7, 2× SLG59M1457V, TPS54561QDPRRQ1, LM3881MME_NOPB, TPD8S009DSMR, S27KL0641DABHI023, XC7K70T-FBG484, KSZ9031RNXCA, FT4232H_VQFN, MIC61300YML, S25FL128LAGNFA010, TPS65296; modules: ddr5-testbed; timing: Oscillator_SMD_12MHz_KX-7, Oscillator_SMD_25MHz_KX-7, ASFL1-100.000MHZ-L-T; connectors: Bus_DDR4_SODIMM_TE_2309409 [Bus_DDR4_SODIMM_TE_2309409], USB-Micro-B_629105150521 [USB-Micro-B_Receptacle_WE_629105150521], BarrelJack_3167288 [BarrelJack_Pin2mm_MJ-179PH], PinHeader_2x7_P2mm_Drill0.9mm_878311420 [PinHeader_2x7_P2mm_Drill0.9mm_878311420], HDMI-A_685119134923 [HDMI-A_Receptacle_WE_685119134923], PinHeader_1x3_P2.54mm_Drill1.1mm [PinHeader_1x3_P2.54mm_Drill1.1mm], Bus_RJ45_7499111121A [RJ45_7499111121A_Horizontal], PinHeader_1x3_P2.54mm_Drill1.1mm_Horizontal [PinHeader_1x3_P2.54mm_Horizontal], MicroSD_1140084168 [MicroSD_Amphenol_1140084168]; switches: SW_EG1218 [SW_Slide_E-Switch_EG1218]; also 166 resistors, 199 capacitors, 8 inductors, 3 diodes, 7 leds, 13 transistors.
- Text on the board: FPGA programming INIT LED / FPGA programming button / JTAG connector (J4) / HDMI connector (J2) / 5V Power indicator LED / Configuration mode selector (MODE1) / DC Power connector (J6) / USB Micro-B debug connector (J1) / Power switch / 4x Power indicator LED.
