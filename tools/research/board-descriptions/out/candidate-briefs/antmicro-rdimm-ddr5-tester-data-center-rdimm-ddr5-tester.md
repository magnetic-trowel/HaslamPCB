# Data Center RDIMM DDR5 Tester

Board `antmicro-rdimm-ddr5-tester-data-center-rdimm-ddr5-tester` from https://github.com/antmicro/rdimm-ddr5-tester at `6bd485778de7`, file `data-center-rdimm-ddr5-tester.kicad_pcb`. Licence Apache-2.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/antmicro/rdimm-ddr5-tester/6bd485778de747d0e34551c4c34d2419e2c2d5b9/README.md.

## Description (upstream)

Overview:
This project contains open hardware KiCad design files for an experimental, FPGA-based platform for interfacing with RDIMM DDR5 RAM modules.
The latest design revision (Rev.2.x) features an AMD Artix UltraScale Plus FPGA.
The design files are now being verified with a small series of prototypes.
The previous revision (Rev.1.x) was built around an AMD (Xilinx) Kintex-7 FPGA and the design files were verified with prototypes.
This hardware DDR5 testing platform integrates with the open source Rowhammer Tester project.

Key features:
* Artix Ultrascale plus FPGA (AU25P)
* RDIMM DDR5 memory slot
* PCIe 8x Edge connector
* HDMI output connector
* Ethernet RJ45 connector with 1GbE transceiver
* USB-C debug connector with FT4232HQ FTDI USB controller
* JTAG connector
* microSD card slot
* 16 MBytes S25FL128S QSPI FLASH memory
* IS66WVH16M8DBLL HyperRAM
* External 7-15V DC power input

## Measured from the board (withhold for a description-only test)

- 12 copper layers; outline 165.0 × 102.7 mm; 797 footprints, 827 nets.
- Corpus tags: 6plus, bga, ddr, diff-pairs, ethernet, fpga, hdmi, partially-routed, pcie, rf.
- Parts: ICs: 9× TPD4E05U06QDQARQ1, 3× TXS0102DQER, 2× LTC4412IS6, 2× NCP718BSN330T1G, 2× TS5A3359_VSSOP, 2× MPM54304GMN, 2× PAC1720-1, 2× TXU0304BQAR, 2× MP8796B, KSZ9031RNXCA, XCAU25P-2FFVB676I, REF3012AIDBZT; modules: Heatsink_ATS-61500R-C2-R0; timing: Resonator_12MHz_ABM8G, Resonator_25MHz_ABM8G, Resonator_114.285MHZ_ABM8, Oscillator_100MHz_SG3225VAN; connectors: 5× U_FL-R-SMT-1 [Coax_Conn_U.FL], 2× JST_SH_1x4_BM04B-SRSS-TB-LF-SN [Conn_JST_SH_1x4_BM04B-SRSS-TB-LF-SN], HDMI-A_WE_685119134923 [HDMI-A_Receptacle_WE_685119134923], RJ45_Abracon_ARJM11B1-502-AB-EW2 [RJ45_ARJM11B1-502-AB-EW2_Horizontal], Bus_DDR5_DDR504111002KQ [Bus_DDR5_Socket_Amphenol_DDR504111002KQ], MicroSD_693071020811 [MicroSD_Wurth_693071020811], JST_SH_1x2_BM02B-SRSS-TB-LF-SN [Conn_JST_SH_1x2_BM02B-SRSS-TB-LF-SN], USB-C_GCT_USB4105-GF-A [USB-C_Receptacle_GCT_USB4105-GF-A], PCB-Edge_PCIexpress_x8 [PCB-Edge_PCIexpress_x8], PinHeader_2x7_P2mm_SMD_Shrouded_no-locator [PinHeader_2x7_P2mm_SMD_Shrouded_no-locator]; switches: 3× SW_KMR211NGLFS_SMD [SW_KMR211NGLFS_SMD], SW_CVS-08TB [SW_DIP_SPSTx08_Slide_Copal_CVS-08xB_W5.9mm_P1mm], CVS-03B [SW_DIP_SPSTx03_Slide_Copal_CVS-03xB_W5.9mm_P1mm]; also 260 resistors, 336 capacitors, 10 inductors, 6 diodes, 16 leds, 29 transistors.
- Text on the board: RDIMM DDR5 Tester / FTDI JTAG OFF / INSTANT OFF / JTAG/ SPI Flash / HOT SWAP / LED MODE / AUX JTAG / PCB SHA ######## / Serial number / PCIe x8 connector.
