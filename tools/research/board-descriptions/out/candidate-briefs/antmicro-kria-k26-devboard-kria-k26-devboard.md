# Antmicro's open source Kria K26 Devboard

Board `antmicro-kria-k26-devboard-kria-k26-devboard` from https://github.com/antmicro/kria-k26-devboard at `9ead4dfc5b29`, file `kria-k26-devboard.kicad_pcb`. Licence Apache-2.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/antmicro/kria-k26-devboard/9ead4dfc5b29fa9308206ccdfe013dd8f6d93b67/README.md.

## Description (upstream)

Overview:
This project contains open hardware design files for a devkit created for AMD-Xilinx Kria K26 System on Module (SoM).

This development board routes the I/O interfaces from the SoM and provides the necessary power buses.
The design files were prepared in KiCad 7.

Key Features:
* AMD-Xilinx Kria K26 SOM
* Gigabit Ethernet
* DisplayPort output
* 4x USB 3.2 Gen 1 connector
* USB Type-C connector for FTDI JTAG and debug
* M.2 connector (key E) for optional WiFi and Bluetooth connectivity
* 2x 4-lane MIPI CSI-2 camera interface
* PMOD
* SD 3.0 (MicroSD UHS-1)

The board supports multiple power supply scenarios, including:

* PoE (Power over Ethernet)
* USB-C PD (Power Delivery)
* External PSU via DC Jack

The on-board camera connector is electrically compatible with several video accessories created by Antmicro, such as:
 
* OV9281 Dual Camera Board
* SDI-MIPI bridge
* HDMI-MIPI bridge

## Measured from the board (withhold for a description-only test)

- 8 copper layers; outline 118.0 × 100.0 mm; 660 footprints, 804 nets.
- Corpus tags: 6plus, diff-pairs, ethernet, fpga, mipi, pcie, usb2, usb3.
- Parts: ICs: 8× TPD4E05U06QDQARQ1, 7× 82400152, 7× AP62301_TSOT, 4× 74AVC4T245_UQFN, 3× LTC4358CDE, 3× SN74AVC2T245_UQFN, 2× USB-A_Amphenol_GSB3112311HR, 2× TPS3840PH30DBVR, 2× TPS2066TDGNRQ1, 2× RT6236AHGQUF, 2× NCP730BMT330_WSON, NVT4858_XQFN; modules: XILINX-KRIA-K26; timing: 2× Oscillator_25MHz_ESC_2016MV, Oscillator_26MHz_ESC_2520MV, Oscillator_100MHz_NX324, Resonator_12MHz_ABM8G, Oscillator_24MHz_ESC_2016MV, Oscillator_27MHz_JU6, Oscillator_125MHz_AX3DA; connectors: 2× USB-C_GCT_USB4105-GF-A [USB-C_Receptacle_GCT_USB4105-GF-A], DisplayPort_Molex_472720001 [DisplayPort_Receptacle_Molex_472720001], PinSocket_2x6_P2.54mm_Drill1.04mm_Horizontal [PinSocket_2x6_P2.54mm_Drill1.04mm_Horizontal], JST_SH_1x8_BM08B-SRSS-TB-LF-SN [Conn_JST_SH_1x8_BM08B-SRSS-TB-LF-SN], BarrelJack_Pin2mm_MJ-179PH [BarrelJack_Pin2mm_MJ-179PH], PinHeader_2x7_P2mm_Drill1mm_Shrouded [PinHeader_2x7_P2mm_Drill1mm_Shrouded], MicroSD_1140084168 [MicroSD_Amphenol_1140084168], Bus_RJ45_5-2337992-8 [RJ45_5-2337992-8_Horizontal], PinHeader_1x2_P2.54mm_Drill1.02mm [PinHeader_1x2_P2.54mm_Drill1.02mm], Conn_FFC_WE_68715014522_CUSTOM_TWO-SIDES [Conn_FFC_WE_68715014x22_ALT]; switches: SW_KMR211NGLFS_SMD [SW_KMR211NGLFS_SMD], SW_SPST_KMR211NGLFS [SW_KMR211NGLFS_SMD]; also 178 resistors, 253 capacitors, 9 inductors, 17 diodes, 10 leds, 19 transistors.
- Title block: title: Kria K26 Devboard; rev: 1.2.5; comment 1: www.antmicro.com; comment 2: Antmicro Ltd..
- Text on the board: PCB SHA ######## / Bottom Solder / Solder Resist / Power Plane 3 / Recommended PCB stackup / Solder mask: matt black / Recommended PCB finish:.
