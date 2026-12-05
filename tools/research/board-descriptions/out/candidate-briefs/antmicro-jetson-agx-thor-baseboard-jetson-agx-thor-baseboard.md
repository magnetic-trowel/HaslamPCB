# Antmicro baseboard for Jetson AGX Thor

Board `antmicro-jetson-agx-thor-baseboard-jetson-agx-thor-baseboard` from https://github.com/antmicro/jetson-agx-thor-baseboard at `d966e9ca4049`, file `jetson-agx-thor-baseboard.kicad_pcb`. Licence Apache-2.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/antmicro/jetson-agx-thor-baseboard/d966e9ca4049ae58b77bbc25bd75b074588b6484/README.md.

## Description (upstream)

Overview:
This repository contains open hardware design files for Antmicro's baseboard for the NVIDIA Jetson AGX Thor (T5000) System on Module.
The baseboard break-routes common IO-interfaces for standard desktop usage and potential customizations for use in embedded products, offered as a service.
The baseboard also features an FMC-style expansion connector, and can be combined with custom-designed accessories in order to accelerate the development of new Thor-based products.
The PCB design files were prepared in KiCad 9.x.

Key features:
* 2 x 50-pin FFC connectors exposing 4 x 4-lane CSI ports from the SoM with independent I2C configuration buses per each CSI port
* SFP port exposing Jetson Thor XFI interface for fiber or copper modules
* M.2 (key-M) for NVMe storage (suggested usage)
* M.2 (key-E) for wireless adapters
* FMC+ expansion connector with PCIe x2, PCIe x1, DisplayPort, CAN, UART, SPI, I2S
* On-board USB 3.2 hub with two downstream-facing ports exposed on USB-C connectors
* Recovery USB-C port for writing Board Support Package (BSP) images to the SoM
* Generic USB-C port which supports video ALT mode and 100 W USB PD sink/source
* Debug USB-C port with debug console and 100 W USB PD sink/source support
* General purpose on-board 8KB EEPROM
* On-board Infineon/SLB9673AU20FW2610XTMA1 TPM
* Two user buttons
* Two user LEDs
* FAN connector
* 100 x 180 mm (3.93 x 7.09 inch) PCB outline

The baseboard has two 50-pin FFC connectors which makes it electrically compatible with a variety of camera modules and video accessories developed by Antmicro. 
These are:

* GMSL Deserializer Board
* SDI-MIPI Video Converter
* HDMI to MIPI CSI-2 Bridge
* Composite Video to MIPI CSI-2 Bridge

There is an open hardware CNC-milled enclosure design available for this board. 
In a basic configuration, the Antmicro baseboard for Jetson AGX Thor should be powered with a DC source (24VDC, >130W) through a DC (Molex Mini-Fit) locking connector.

Licensing:
This project is published under the Apache-2.0 license.

## Measured from the board (withhold for a description-only test)

- 10 copper layers; outline 180.0 × 100.0 mm; 1172 footprints, 1399 nets.
- Corpus tags: 6plus, diff-pairs, ethernet, hdmi, mipi, pcie, power, usb2, usb3.
- Parts: ICs: 19× TPD4E05U06QDQARQ1, 11× AP22615A_TSOT26, 6× SIC437AED-T1-GE3, 5× INA219AIDCNR, 4× NTS0102_XSON, 4× LTC4412IS6, 2× TPS564247DRLR, 2× NTS0104_DHVQFN, 2× SN74AXC8T245_UQFN, 2× AT24CS01_SOIC8, PCAL6408A_VQFN, TUSB1046-DCIRNQ; modules: Jetson-Thor-AGX-T5000, Mech_M2_2242_H2.5mm, Mech_M2_2280_H2.5mm; timing: Oscillator_25MHz_ESC_2016MV, Oscillator_100MHz_NX324, Oscillator_156.25MHz_AK3LPHEF1, Oscillator_32.768kHz_ECS_2520MV; connectors: 5× USB-C_Kycon_KUSBX-SL2-CS1N24-B-TR [USB-C_Receptacle_Kycon_KUSBX-SL2-CS1N24-B-TR], 2× Tag-Connect_TC2050-IDC-NL_2x5_P1.27mm [Tag-Connect_TC2050-IDC-NL_2x5_P1.27mm], 2× Conn_FFC_WE_68715014522 [Conn_FFC_WE_68715014x22], 2× JST_SH_1x4_SM04B-SRSS-TB-LF-SN [Conn_JST_SH_1x4_SM04B-SRSS-TB-LF-SN], Molex_PicoBlade_1x4_0533980471 [Conn_Molex_PicoBlade_1x4_0533980471], Hermaphroditic_Molex_203456-0003_CUSTOM_Jetson_AGX_Thor_H8mm [Conn_Hermaphroditic_Molex_203456-0003_mirrored], Molex_Mini-Fit_2x3_50362462 [Molex_Mini-Fit_2x3_50362462], JST_SH_1x4_BM04B-SRSS-TB-LF-SN [Conn_JST_SH_1x4_BM04B-SRSS-TB-LF-SN], Amphenol_SFP28_Cage_U773GC16382071 [Conn_Amphenol_SFP28_Cage_U773GC16382071], Amphenol_SFP28_1x20_UE763GA202600T [Conn_Amphenol_SFP28_1x20_UE763GA202600T]; switches: 5× SW_KMR211NGLFS_SMD [SW_KMR211NGLFS_SMD], SW_SPDT_PCM12SMTR [PCM12SMTR]; also 413 resistors, 377 capacitors, 8 inductors, 29 diodes, 36 leds, 40 transistors.
- Text on the board: Baseboard for Jetson AGX Thor Rev. ${REVISION}   02/2026 / USB-C 0 DBG / USB PD/HUB / USR1 button / SFP+ LEDs / USB-C 4 LED / USR1 LED / Power button / FAN connector (J15) / SFP+ connector (J12).
