# Antmicro's OV5640 Dual Camera Board

Board `antmicro-ov5640-dual-camera-board-ov5640-dual-camera-board` from https://github.com/antmicro/ov5640-dual-camera-board at `055001427fad`, file `OV5640-dual-camera-board.kicad_pcb`. Licence Apache-2.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/antmicro/ov5640-dual-camera-board/055001427fade37ac5752579b36f8737d5baf7dd/README.md.

## Description (upstream)

Overview:
This project contains open hardware design files for a camera board supporting two OV5640 image sensors from OmniVision. 
These RGB sensors provide a rolling shutter and offer a resolution of 5MP (2591x1944).
The design files for this project are provided and maintained in KiCad.

Key features:
* Two OV5640 image sensors placed on a PCB
* Fastening holes spaced by 20mm for a standard S-mount lens holder
* Each sensor is accessible through an independent 2-lane MIPI CSI-2 interface
* Separate I2C buses for sensor configuration 
* Unified, 50-pin FFC interface
* On-board clock generator for driving the image sensors 

The OV5640 Dual Camera board is electrically compatible with a variety of processing platforms created by Antmicro.
Below is a list of a few selected ones:

* Jetson Nano Baseboard supporting NVIDIA Jetson Nano, Jetson TX2 NX, Jetson Xavier NX System on Modules
* Jetson Orin Baseboard supporting NVIDIA Jetson Orin NX, Jetson Orin Nano
* Kria K26 Devboard supporting AMD-Xilinx KRIA K26 System on Module
* Google Coral Baseboard supporting Google Coral System on Module
* Snapdragon 845 Baseboard based on Quectel SA800 SoM with Qualcomm Snapdragon 845 Mobile Platform
* Snapdragon 625 Baseboard based on Quectel SC606T SoM with Qualcomm Snapdragon 625 Mobile Platform

## Measured from the board (withhold for a description-only test)

- 4 copper layers; outline 100.0 × 25.0 mm; 92 footprints, 124 nets.
- Corpus tags: 4layer, diff-pairs, mipi.
- Parts: ICs: 2× OV5640, TLV73315PDBVT, TLV73328PDBVT; timing: 2× 7C-24.000MBB-T; connectors: WE_68715014522 [WE_68715014522]; also 15 resistors, 50 capacitors, 4 inductors.
- Title block: rev: 1.3.1.
- Text on the board: Board Layer Stack / Bottom Overlay / Bottom Solder / Ground Plane.
