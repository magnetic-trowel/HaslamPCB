# SO-DIMM DDR5 Tester

Board `antmicro-sodimm-ddr5-tester-sodimm-ddr5-tester` from https://github.com/antmicro/sodimm-ddr5-tester at `05b265a75b87`, file `sodimm-ddr5-tester.kicad_pcb`. Licence Apache-2.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/antmicro/sodimm-ddr5-tester/05b265a75b87d63862323082bfdcb62949d22647/README.md.

## Description (upstream)

Overview:
This project contains open hardware KiCad design files for an experimental platform built around the Xilinx Kintex-7 FPGA, which can be used to interface with SO-DIMM DDR5 RAM modules.
It is also possible to use the platform with single LPDDR5 memories by using custom adapters named LPDDR5 testbeds.

The SO-DIMM DDR5 Tester can be used with the open source Rowhammer Tester suite.

Key features:
* Kintex-7 FPGA (XC7K160T-FFG676)
* SO-DIMM DDR5 memory slot
* HDMI output connector
* Ethernet RJ45 connector with 1GbE transceiver
* USB-C debug connector with FT4232HQ FTDI USB controller
* JTAG connector
* PCIe 4x Edge connector
* microSD card slot
* 16 MBytes S25FL128S QSPI FLASH memory
* IS66WVH16M8DBLL HyperRAM
* External 7-15V DC power input
* 140x102 mm mechanical outline

## Measured from the board (withhold for a description-only test)

- 12 copper layers; outline 138.0 × 102.75 mm; 727 footprints, 762 nets.
- Corpus tags: 6plus, bga, ddr, diff-pairs, ethernet, fpga, hdmi, pcie.
- Parts: ICs: 6× TPD4E05U06QDQARQ1, 2× LTC4412IS6, 2× TXS0102DQER, 2× NCP718BSN330T1G, 2× PAC1954T-E_VQFN, 2× TS5A3359_VSSOP, 2× MPM54304GMN, 2× TXU0304BQAR, KSZ9031RNXCA, XC7K160T-FFG676, MP8869S, PCA9517ADP; timing: Resonator_12MHz_ABM8G, Resonator_25MHz_ABM8G, Oscillator_100MHz_ASFL1; connectors: HDMI-A_WE_685119134923 [HDMI-A_Receptacle_WE_685119134923], BarrelJack_Pin2mm_MJ-179PH [BarrelJack_Pin2mm_PJ-002AH], RJ45_Abracon_ARJM11B1-502-AB-EW2 [RJ45_ARJM11B1-502-AB-EW2_Horizontal], Bus_DDR5_SODIMM_Amphenol_10161033-002RHLF_CUSTOM_2xDetectPin [Bus_DDR5_SODIMM_Amphenol_10161033-002RHLF], Edge_Conn_Bus_PCIe_x4 [Edge_Conn_Bus_PCIexpress_x4], JST_SH_1x4_BM04B-SRSS-TB-LF-SN [Conn_JST_SH_1x4_BM04B-SRSS-TB-LF-SN], MicroSD_693071020811 [MicroSD_Wurth_693071020811], USB-C_GCT_USB4105-GF-A [USB-C_Receptacle_GCT_USB4105-GF-A], PinHeader_2x7_P2mm_SMD_Shrouded_no-locator [PinHeader_2x7_P2mm_SMD_Shrouded_no-locator]; switches: 3× SW_KMR211NGLFS_SMD [SW_KMR211NGLFS_SMD], CVS-03B [SW_DIP_SPSTx03_Slide_Copal_CVS-03xB_W5.9mm_P1mm], SW_CVS-08TB [SW_DIP_SPSTx08_Slide_Copal_CVS-08xB_W5.9mm_P1mm], SW_CVS-02B [SW_DIP_SPSTx02_Slide_Copal_CVS-02xB_W5.9mm_P1mm]; also 193 resistors, 239 capacitors, 1 inductors, 5 diodes, 13 leds, 17 transistors.
- Text on the board: SO-DIMM DDR5 Tester / PCB SHA ######## / JTAG connector (J4) / Config switch (SW4) / UART0 and UART1 status LEDs / PCIe present selector (SW6) / FPGA programming button / Configuration mode selector (SW1) / FAN connector (J8) / Power indicator LED.
