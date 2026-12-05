# SDI-Fiber Adapter

Board `antmicro-sdi-fiber-adapter-sdi-fiber-adapter` from https://github.com/antmicro/sdi-fiber-adapter at `e496cd34dfe9`, file `sdi-fiber-adapter.kicad_pcb`. Licence Apache-2.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/antmicro/sdi-fiber-adapter/e496cd34dfe9626a09184513fb3891cd92e85ed7/README.md.

## Description (upstream)

Overview:
This project contains open hardware design files for Antmicro's SDI to Fiber Adapter.
This device allows extending transmission distance of SDI cameras and video accessories, and improves electromagnetic immunity due to fiber-optic transmission.

The board includes BNC connectors for SDI input and output, an SFP+ connector (compatible with a range of SDI SFP modules), a USB-C power input and a goldpin header exposing I2C (default) and SPI (optional) buses for configuration.

SDI signal conversion is implemented with an LMH0397 3G-SDI bidirectional I/O with an integrated reclocker, which is pin compatible with LMH1297 for possible upgrade to 12G-SDI.
The SDI signal is routed to an SDI SFP+ module (e.g. Transwan CSP13F6-11-SDI), which transmits the signal over a fiber-optic cable.
On the receiving end, a second SDI-Fiber Adapter unit can be used to convert the optical signal back to SDI, which is then exposed on the output BNC connector.
The device supports simultaneous transmit and receive operations using a bidirectional SDI SFP transceiver.
Communication with the SFP module and LMH integrated circuits can be established over I2C, which is the default interface.
The SPI interface can be used to communicate only with the LMH integrated circuits and requires populating the related DNP components.

The PCB design files were prepared in KiCad 9.x.

Key features:
* Bidirectional (3G-SDI) video conversion
* Includes 2x LMH0397 3G-SDI bidirectional I/O with an integrated reclocker, pin compatible with the LMH1297 for possible upgrade to 12G-SDI
* Supports SMPTE ST-424 (3G), SMPTE ST-292 (HD), and SMPTE ST-259 (SD), as well as SMPTE ST-2082-1 (12G), SMPTE ST-2081-1 (6G) when used with LMH1297
* Two BNC ports for SDI input and SDI output
* SFP+ connector for connecting a 3G-SDI SFP transceiver module for fiber-optic transmission
* I2C interface to handle the configuration of the SDI Bidirectional I/O as well as SFP module
* Optional SPI interface to handle configuration of the SDI Bidirectional I/O
* Power supply via USB-C (5V)
* 70 x 42 mm (2.76 x 1.65 inch) PCB outline

The SDI-Fiber Adapter is electrically compatible with the following accessories developed by Antmicro: 

* SDI-MIPI Video Converter
* SDI to MIPI CSI-2 Bridge

Please refer to the schematics if you plan to use it with any other 3-rd party SDI equipment.

Licensing:
This project is published under the Apache-2.0 license.

## Measured from the board (withhold for a description-only test)

- 4 copper layers; outline 70.0 × 42.0 mm; 212 footprints, 123 nets.
- Corpus tags: 4layer, diff-pairs, usb2.
- Parts: ICs: 4× TPD4E05U06QDQARQ1, 2× TPS73801, 2× LMH0397, 2× NTS0102_XSON, NTS0104_DHVQFN, AP22615A_TSOT26; connectors: 2× Conn_BNC_031-70526-21 [Conn_BNC_031-70526-21], USB-C_GCT_USB4105-GF-A [USB-C_Receptacle_GCT_USB4105-GF-A], PinHeader_1x12_P2.54m_Drill1.1mm [PinHeader_1x12_P2.54mm_Drill1.1mm], Bel-Fuse_SFP+_Cage_SS-79100-001 [Conn_Bel-Fuse_SFP+_Cage_SS-79100-001], Bel-Fuse_SFP+_1x20_SS-79100-004 [Conn_Bel-Fuse_SFP+_1x20_SS-79100-004]; also 88 resistors, 59 capacitors, 2 inductors, 1 diodes, 9 leds, 6 transistors.
- Text on the board: SDI-Fiber Adapter / SDI OUTPUT / EQCD_SEL / OUT_CTRL.
