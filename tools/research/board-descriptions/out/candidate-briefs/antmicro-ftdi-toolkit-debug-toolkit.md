# Debug Toolkit

Board `antmicro-ftdi-toolkit-debug-toolkit` from https://github.com/antmicro/ftdi-toolkit at `6e39ebff19d7`, file `debug-toolkit.kicad_pcb`. Licence Apache-2.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/antmicro/ftdi-toolkit/6e39ebff19d7230bfa5b8266008d1ca5334f2021/README.md.

## Description (upstream)

Overview:
This project contains open hardware design files for an experimental adapter board based on FTDI FT2232H/FT4232H IC.
The board exposes the programmable IO buses from the FT2232H/FT4232H on a 2.54 mm goldpin header, allowing the implementation of many popular IO interfaces which are useful during hardware debugging.
Those interfaces include:

* UART - two independent channels with optional flow control and selectable IO voltage (5.0V, 3.3V, 1.8V) 
* I2C bus initiator with selectable IO voltage standard (5.0V, 3.3V, 1.8V)
* SPI bus initiator with selectable IO voltage standard (5.0V, 3.3V, 1.8V)
* JTAG openocd-compliant with selectable IO voltage standard (5.0V, 3.3V, 1.8V) and fixed 3.3V IO voltage standard
* SWD openocd-compliant with selectable IO voltage standard (5.0V, 3.3V, 1.8V) and fixed 3.3V IO voltage standard

The design files were prepared in KiCad 7.

Licensing:
This project is published under the Apache-2.0 license.

## Measured from the board (withhold for a description-only test)

- 4 copper layers; outline 52.96 × 20.07 mm; 130 footprints, 110 nets.
- Corpus tags: 4layer, usb2.
- Parts: ICs: 4× SN74LVC1T45_SOT-5X3, 4× 74LVC2T45_SOT833, 2× TS5A3359_VSSOP, FT4232H_VQFN, NTS0302JKZ, TXB0104_UQFN, TLV70018_SC70, TLV70033_SC70, 74HC00_DHVQFN; timing: Oscillator_12MHz_ASFLMB; connectors: 2× PinHeader_1x3_P2.54mm_Drill1.1mm [PinHeader_1x3_P2.54mm_Drill1.1mm], PinHeader_1x4_P2.54mm_Drill1.1mm [PinHeader_1x4_P2.54mm_Drill1.1mm], LED_G_0603_LG_L29K-G2J1-24-Z [LED_0603_1608Metric_G], USB-C_GCT_USB4105-GF-A [USB-C_Receptacle_GCT_USB4105-GF-A], PinHeader_2x3_P2.54mm_Drill1.1mm [PinHeader_2x3_P2.54mm_Drill1.1mm], PinHeader_2x8_P2.54mm_Drill1mm [PinHeader_2x8_P2.54mm_Drill1mm], PinHeader_2x5_P1.27mm_SMD_Shrouded [PinHeader_2x5_P1.27mm_SMD_Shrouded], PinHeader_1x2_P1.27mm_Drill0.7mm [PinHeader_1x2_P1.27mm_Drill0.7mm], PinHeader_1x2_P2.54mm_Drill1.02mm [PinHeader_1x2_P2.54mm_Drill1.02mm]; also 40 resistors, 36 capacitors, 2 inductors, 4 diodes, 7 transistors.
- Title block: rev: 1.3.7.
- Text on the board: Debug Toolkit / SPI/SWD.
