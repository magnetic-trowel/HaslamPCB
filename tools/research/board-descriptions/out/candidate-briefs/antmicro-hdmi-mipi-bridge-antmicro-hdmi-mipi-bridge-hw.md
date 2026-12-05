# HDMI to MIPI CSI-2 Bridge

Board `antmicro-hdmi-mipi-bridge-antmicro-hdmi-mipi-bridge-hw` from https://github.com/antmicro/hdmi-mipi-bridge at `6c683289a319`, file `antmicro-hdmi-mipi-bridge-hw.kicad_pcb`. Licence Apache-2.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/antmicro/hdmi-mipi-bridge/6c683289a3191ee6c92cf4f9065ca9b6cb2c0784/README.md.

## Description (upstream)

Overview:
This repository contains the open hardware design files for Antmicro's HDMI-MIPI Bridge, which is a video accessory converting HDMI video stream into MIPI CSI-2 counterpart.
The conversion is performed using Toshiba TC358743XBG HDMI interface bridge.
The board includes two independent conversion channels supporting up to two HDMI streams.

Key features:
* Two independent HDMI-MIPI CSI-2 conversion channels
* Converted MIPI CSI-2 data is exposed on two 4-lane interfaces
* Two assembly variants for regular HDMI and FFC connectors

Supported platforms:
The board exposes MIPI CSI-2 data on a unified 50-pin FFC connector which is electrically compatible with a variety of processing platforms designed by Antmicro.
Those platforms include: 

* Jetson Nano / Xavier NX Baseboard
* Jetson Orin NX Baseboard
* Google Coral Baseboard
* Apalis Smart Vision Baseboard
* TX2 Deep Learning Platform

Please note that some additional work might be required to integrate this board with a particular host platform.
Antmicro’s services involve BSP development so you can hire us to make the necessary modifications.

## Measured from the board (withhold for a description-only test)

- 4 copper layers; outline 68.0 × 45.0 mm; 121 footprints, 145 nets.
- Corpus tags: 4layer, bga, diff-pairs, hdmi, mipi, pcie.
- Parts: ICs: 2× TC358743XBG, 2× TLV73312PDBVT, 2× TLV73325PDBVT, 2× PCA9517ATP, 2× TPD8S009DSMR; timing: 2× Oscillator_27MHz_TXC_7C; connectors: 2× HDMI-A_Molex_471511001 [HDMI-A_Receptacle_Molex_471511001], Conn_FFC_WE_68715014022 [Conn_FFC_WE_68715014x22]; also 26 resistors, 54 capacitors.
- Title block: title: HDMI-MIPI Bridge; rev: 1.3.2.
- Text on the board: PCB SHA: ########.
