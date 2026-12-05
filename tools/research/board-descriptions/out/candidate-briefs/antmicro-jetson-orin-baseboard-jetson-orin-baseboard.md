# Antmicro Baseboard for Jetson Orin

Board `antmicro-jetson-orin-baseboard-jetson-orin-baseboard` from https://github.com/antmicro/jetson-orin-baseboard at `34f0e7f5fbca`, file `jetson-orin-baseboard.kicad_pcb`. Licence Apache-2.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/antmicro/jetson-orin-baseboard/34f0e7f5fbca441191e20ed55d93cf8614e12bed/README.md.

## Description (upstream)

Overview:
This project contains open hardware design files for a baseboard supporting NVIDIA Jetson Orin series of System on Modules (SoMs) including Jetson Orin NX and Jetson Orin Nano.
The board break-routes the typical I/O interfaces from the SoM.
Additionally, it exposes an expansion connector which allows it to be integrated with external processing modules using USB, PCIe or low-speed interfaces.

The design files were prepared in KiCad 9.x.

Key features:
* Two USB PD ports
* DC Power connector
* MIPI CSI-2 interfaces on 50-pin connectors with configurable lane mapping
* Micro HDMI connector
* USB-C 10 Gbps with USB PD and DP
* USB-C 10 Gbps
* USB-C UART with USB PD
* M.2 key M
* M.2 key E
* 1Gb Ethernet with PoE
* Custom expansion connector
* RTC battery backup

Licensing:
This project is published under the Apache-2.0 license.

## Measured from the board (withhold for a description-only test)

- 8 copper layers; outline 120.0 × 60.0 mm; 681 footprints, 799 nets.
- Corpus tags: 6plus, diff-pairs, ethernet, hdmi, mipi, pcie, usb2, usb3.
- Parts: ICs: 12× TPD4E05U06QDQARQ1, 7× AP22615A_TSOT26, 6× NTS0102_XSON, 2× SIC431AED-T1-GE3, 2× TPS259474, 2× NCP730BMT330_WSON, 2× 74LVC2G07_SOT457, ULS-12_5-D48N-C, HD3SS3220RNH, W25Q80DV_USON, TUSB1046-DCIRNQ, TPS2372-3RGWR; modules: Jetson-Orin-NX-Nano, Mech_M2_2242_H2.5mm, Mech_M2_2280_H2.5mm; timing: Oscillator_32.768kHz_ECS_2520MV; connectors: 2× USB-C_WE_632723300011 [USB-C_Receptacle_WE_632723300011], 2× Conn_FFC_WE_68715014522 [Conn_FFC_WE_68715014x22], Bus_DDR4_SODIMM_CUSTOM_Jetson-Orin-H9.2mm-socket [TE_2309413], Bus_RJ45_5-2337992-8 [RJ45_X-2337992-8_Horizontal], Molex_PicoBlade_1x4_0533980471 [Conn_Molex_PicoBlade_1x4_0533980471], HDMI-Mini-C_WE_685119136923 [HDMI-Mini-C_Receptacle_WE_685119136923], Socket_Samtec_ERF8_2x40_ERF8-040-05.0-L-DV-K-TR [Conn_Socket_Samtec_ERF8_2x40_ERF8-040-05.0-L-DV-K-TR], Molex_Nano-Fit_1x2_SMD_1054301202 [Conn_Molex_Nano-Fit_1x2_SMD_1054301202], Bus_M.2_2199230-6 [Bus_M.2_Socket_Key_E_TE_2199230-6], Tag-Connect_TC2050-IDC-NL_2x5_P1.27mm [Tag-Connect_TC2050-IDC-NL_2x5_P1.27mm]; switches: 5× SW_KMR211NGLFS_SMD [SW_KMR211NGLFS_SMD], SW_SPDT_PCM12SMTR [PCM12SMTR]; also 291 resistors, 158 capacitors, 2 inductors, 43 diodes, 20 leds, 22 transistors.
- Text on the board: Jetson Orin Baseboard Rev. ${REVISION}   3/2025 / PCB SHA ######## / STARTUP MANUAL     AUTO.
