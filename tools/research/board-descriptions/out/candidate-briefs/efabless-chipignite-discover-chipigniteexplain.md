# ChipIgnite educational FPGA dev board

Board `efabless-chipignite-discover-chipigniteexplain` from https://github.com/efabless/chipignite_discover at `443cba65cccb`, file `ChipigniteExplain.kicad_pcb`. Licence Apache-2.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/efabless/chipignite_discover/443cba65cccb072d621b94604c2f9dbcee92ac67/README.md.

## Description (upstream)

This FPGA experimentation and development board was developped for efabless chipignite workshops and labs to serve as an easy to use experimentation board and stepping stone towards ASIC digital design, allowing for simple migration of design to Tiny Tapeout projects.

It is released as open hardware, and all the design files are included here, as akicad project.

Schematic:
The full schematic pdf is available, but is in essence:

 * An UP5K FPGA, tied to 8 input switches, 8 outputs through a 7-segment display and 8 additional I/O (the latter two sets also appearing on Pmod headers)
 
 * An RP2040 MCU, used to manage bitstreams and allow for easy programming of FPGA through drag & drop of UF2 files on a virtual USB drive (powered by riffpga )

## Measured from the board (withhold for a description-only test)

- 4 copper layers; outline 53.5 × 65.5 mm; 251 footprints, 117 nets.
- Corpus tags: 4layer, usb2.
- Parts: ICs: TLV1117LV33, W25Q32JVSS, RP2040, AP2112K-1.2, 157112V12700, TPD1E05U06QDPYRQ1, ICE40UP5K-SG48ITR; timing: 12.0MHz, 24MHz; connectors: 2× Conn_01x02 [PinHeader_1x02_P2.54mm_Vertical], 2× 613012243121 [PinSocket_2x06_P2.54mm_PMODHost1A], USB_C [USB_C_Receptacle_HRO_TYPE-C-31-M-12], Conn_01x03 [PinHeader_1x03_P2.54mm_Vertical], Conn_02x03_Odd_Even [PinHeader_2x03_P2.54mm_Vertical], Conn_01x02 [PinHeader_1x02_P2.54mm_Vertical_SMD_Pin1Right], Conn_01x06 [PinHeader_1x06_P2.54mm_Vertical_SMD_Pin1Right]; switches: 5× 434121025816 [434121025816], 193-8MSR [GENERIC_PIANO_8DIP]; also 50 resistors, 52 capacitors, 4 diodes, 6 leds, 1 transistors.
- Text on the board: tinytapeout.com / To update the PCB driver itself,  hold the RPBOOT button while  plugging into USB and the RP2 may be flashed. / https://psychogenic.com / PMOD1: BIDIR / Project Updates.
