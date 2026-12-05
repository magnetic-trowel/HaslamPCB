# Jetson Nano Baseboard

Board `antmicro-jetson-nano-baseboard-jetson-nano-baseboard` from https://github.com/antmicro/jetson-nano-baseboard at `d8d0b2d71ab4`, file `jetson-nano-baseboard.kicad_pcb`. Licence Apache-2.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/antmicro/jetson-nano-baseboard/d8d0b2d71ab4cc4bcdb204a09f78be40d4c8cda3/README.md.

## Description (upstream)

Overview:
This project contains open hardware design files for a baseboard supporting the NVIDIA Jetson Nano, Xavier NX and TX2 NX SoMs.
It was created by Antmicro, a custom hardware, software and AI engineering company and NVIDIA's Jetson ecosystem partner.
The board can be interfaced with MIPI CSI-2 video devices through a unified Flexible Flat Cable (FFC) connector, supporting up to 4 sensors in a 2-lane configuration or 3 sensors in a 4-lane configuration.
Please refer to the Product Design Guide for the relevant SoM for more details regarding the supported CSI lane mappings.
You will find the SoM-related resources in NVIDIA's Jetson Download Center. 

The design files for this project starting from Rev. 1.5 are provided and maintained in KiCad.
Older revisions of the board were prepared in Altium Designer and are kept on a separate branch.

Key features:
* Jetson Nano / Xavier NX / TX2 NX SO-DIMM connector
* Gigabit Ethernet RJ45 connector
* Micro USB debug connector
* USB-C DFP (Host) port
* Micro HDMI video output interface
* Mini DisplayPort video output interface
* 2x 50-pin FFC connectors exposing up to 4 MIPI CSI-2 camera interfaces
* M.2 (key M) connector exposing PCIe x4 interface
* RTC battery backup
* EEPROM for storing board ID/SN
* 100x55mm (3.93 x 2.16 inch) mechanical outline

## Measured from the board (withhold for a description-only test)

- 8 copper layers; outline 100.23 × 55.0 mm; 391 footprints, 488 nets.
- Corpus tags: 6plus, diff-pairs, ethernet, hdmi, mipi, partially-routed, pcie, usb3.
- Parts: ICs: 2× TPD8S009DSMR, 2× LM3671MF-3.3_SOT, 2× TPS7A0518P_SOT23-5, 2× NCP380LSNAJAAT1G, PCA9517ADP, HD3SS3220RNH, 74HC00_TSSOP, SN74LVC1G126_SC-70, SN74LV1T125DBVR, PCA9547_VQFN, LM62440-Q1, FT232R_QFN; modules: Jetson-Nano; connectors: 2× USB-Micro-B_Molex_473460001 [USB-Micro-B_Receptacle_Molex_473460001], 2× JST_SH_1x4_SM04B-SRSS-TB-LF-SN [Conn_JST_SH_1x4_SM04B-SRSS-TB-LF-SN], DisplayPort-Mini_TE_2129320-3 [DisplayPort-Mini_Receptacle_TE_2129320-3], BarrelJack_Pin2mm_MJ-179PH [BarrelJack_Pin2mm_MJ-179PH], USB-C_WE_632723300011 [USB-C_Receptacle_WE_632723300011], HDMI-Micro-D_Molex_467561001 [HDMI-Micro-D_Receptacle_Molex_467651001], Molex_PicoBlade_1x4_0533980471 [Conn_Molex_PicoBlade_1x4_0533980471], RJ45_Bel_SI-51005-F [RJ45_Bel_SI-51005-F], Bus_DDR4_SODIMM_CUSTOM_Jetson-Nano-H9.2mm-socket [TE_2309413], Bus_M.2_MDT580M01001 [Bus_M.2_Socket_Key_M_Amphenol_MDT580M01001]; also 139 resistors, 90 capacitors, 11 inductors, 18 diodes, 9 transistors.
- Text on the board: Jetson Nano Baseboard Rev. ${REVISION} / PCB SHA deadbeef / Recommended PCB finish: / Solder Resist / Recommended PCB stackup / Bottom Layer.
