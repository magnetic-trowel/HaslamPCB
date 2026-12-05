# Data Center RDIMM DDR4 Tester

Board `antmicro-rdimm-ddr4-tester-data-center-rdimm-ddr4-tester` from https://github.com/antmicro/rdimm-ddr4-tester at `e7c85ebc9eb3`, file `data-center-rdimm-ddr4-tester.kicad_pcb`. Licence Apache-2.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/antmicro/rdimm-ddr4-tester/e7c85ebc9eb35645a6c467b0362270a5792d2726/README.md.

## Description (upstream)

Overview:
This repository contains open hardware KiCad design files for an experimental platform built around the Xilinx Kintex-7 FPGA which can be used to interface with RDIMM DDR4 RAM modules used in data centers.

This hardware platform is used in Antmicro's and Google's Rowhammer testing framework which can be used to perform (and potentially mitigate) Rowhammer attacks on DRAM memories. You can learn more about Rowhammer and our work towards mitigating it in a Google Open Source blog note describing a related platform.
The usage instructions for this board are also provided in the Rowhammer testing framework documentation.

Key Features:
* Kintex-7 FPGA (XC7K160T-FFG676)
* DDR4 RDIMM connector with hotswap
* HDMI output connector
* Ethernet RJ45 connector with 1GbE transciever
* USB-C debug connector with FT4232HQ FTDI USB controller
* JTAG
* microSD card slot
* 16 MBytes S25FL128S QSPI FLASH memory
* S27KL0641 HyperRAM
* External 7-12V DC power input
* PoE++
* Power consumption monitoring
* 5 user LEDs
* Optional FMC HPC expansion connector

## Measured from the board (withhold for a description-only test)

- 12 copper layers; outline 152.89 × 90.0 mm; 691 footprints, 919 nets.
- Corpus tags: 6plus, bga, ddr, diff-pairs, ethernet, fpga, hdmi, pcie.
- Parts: ICs: 4× AP62301WU-7, 3× SN74AHCT1G125_SOT, 2× PAC1954T-E_VQFN, 2× 74LVC2G07_SOT457, TPS54561QDPRRQ1, LM3881MME_NOPB, KSZ9031RNXCA, TPD8S009DSMR, TPS65295RJE, S27KL0641DABHI023, XC7K160T-FFG676, Bus_DDR4_2199155-1; modules: Mech_Lightpipe_Mentor_1296.2013; timing: Oscillator_SMD_12MHz_KX-7, Oscillator_SMD_25MHz_KX-7, Oscillator_SMD_100MHz_ASFLMB; connectors: BarrelJack_3167288 [BarrelJack_3167288_Horizontal], PinHeader_1x3_P2.54mm_Drill1.1mm [PinHeader_1x3_P2.54mm_Drill1.1mm], HDMI_A_Female_685119134923 [HDMI-A_Receptacle_WE_685119134923], Bus_RJ45_5-2337992-8 [RJ45_5-2337992-8_Horizontal], PinHeader_2x7_P2mm_SMD_Shrouded_no-locator [PinHeader_2x7_P2mm_SMD_Shrouded_no-locator], USB-C_USB4105-GF-A [USB-C_GCT_USB4105-GF-A], ASP-134486-01 [FMC_SAMTEC_ASP-134486-01], MicroSD_693071020811 [MicroSD_Wurth_693071020811]; switches: 2× SW_1-1825027-1 [SW_1-1825027-1_THT], SW_DS04-254-1-01BK-SMT [SW_DS04-254-1-01BK-SMT]; also 222 resistors, 318 capacitors, 7 inductors, 10 diodes, 9 leds, 12 transistors.
- Title block: title: Data Center RDIMM DDR4 Tester; rev: 1.2.4.
- Text on the board: DEBUG USB / Data Center RDIMM  DDR4 Tester / JTAG connector (J1) / HDMI connector (J6) / Configuration mode selector / FPGA programming button / FPGA programming DONE LED / USB-C debug connector (J9) / HOT SWAP status LED / DC Power connector (J3).
