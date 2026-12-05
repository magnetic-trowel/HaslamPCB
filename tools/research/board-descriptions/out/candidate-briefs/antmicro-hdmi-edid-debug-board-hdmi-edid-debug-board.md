# HDMI EDID Debug Board

Board `antmicro-hdmi-edid-debug-board-hdmi-edid-debug-board` from https://github.com/antmicro/hdmi-edid-debug-board at `615be304c1d2`, file `hdmi-edid-debug-board.kicad_pcb`. Licence Apache-2.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/antmicro/hdmi-edid-debug-board/615be304c1d2a9ef7a1195692e9f67fb8a41cab3/README.md.

## Description (upstream)

Overview:
This project contains PCB design files for a board that allows to intercept, inject and replace EDID profile advertised to HDMI video source.
The board can be used for debugging, integration, troubleshooting of advanced video systems that utilize HDMI as video transmission standard. 

The PCB design files were prepared in KiCad 8.x.

Key features:
* HDMI passthrough
 * LVDS, CEC, HPD, UTIL and 5V are passed through the board
 * I2C connection can be changed by selector configuration
* LED indicators
 * HPD
* HDMI power
 * USB power
 * EEPROM power
* EDID Selectors (goldpins with jumpers / slide switches)
 * HDMI Source I2C can be connected to HDMI Sink, EEPROM or disconnected
 * FTDI I2C and QWIIC Connector can be connected to HDMI Sink, EEPROM or disconnected
* EDID EEPROM
 * 2kb
 * Default 7-bit I2C address: 0x50
* USB-C Connector and on-board USB-to-I2C bridge (FTDI FT4232H-56Q)
 * Can be used to dump data from the HDMI sink or upload it to the on-board EEPROM
* Power Mux
 * EDID EEPROM can be powered either from HDMI source or USB-C

Licensing:
This project is published under the Apache-2.0 license.

## Measured from the board (withhold for a description-only test)

- 4 copper layers; outline 55.0 × 45.0 mm; 110 footprints, 95 nets.
- Corpus tags: 4layer, diff-pairs, hdmi.
- Parts: ICs: 24AA024T-I-SN, TPS2117DRLR, NTS0102_TSSOP, FT4232H_VQFN, TLV70033_SC70; timing: Oscillator_12MHz_ASFLMB; connectors: 2× HDMI-A_WE_685119134923 [HDMI-A_Receptacle_WE_685119134923], 2× PinHeader_2x3_P2.54mm_Drill1.1mm [PinHeader_2x3_P2.54mm_Drill1.1mm], USB-C_GCT_USB4105-GF-A [USB-C_Receptacle_GCT_USB4105-GF-A], JST_SH_1x4_SM04B-SRSS-TB-LF-SN [Conn_JST_SH_1x4_SM04B-SRSS-TB-LF-SN]; also 27 resistors, 28 capacitors, 2 inductors, 16 diodes, 4 leds, 1 transistors.
- Text on the board: FTDI SELECTOR  EEPROM SCL / SDA FTDI SCL / SDA SINK SCL / SDA / HDMI SOURCE / HDMI SINK / HDMI HPD.
