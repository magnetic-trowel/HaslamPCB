# Important note

Board `glasgowembedded-glasgow-revc3-glasgow` from https://github.com/GlasgowEmbedded/glasgow at `46ec8cf8b133`, file `hardware/boards/glasgow/revC3/glasgow.kicad_pcb`. Licence 0BSD OR Apache-2.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/GlasgowEmbedded/glasgow/46ec8cf8b1330390004042f6473b2bdd673ce3c1/hardware/boards/glasgow/README.md, https://raw.githubusercontent.com/GlasgowEmbedded/glasgow/46ec8cf8b1330390004042f6473b2bdd673ce3c1/README.md.

## Description (upstream)

Although revA and revB may be tempting to build yourself because these revisions do not use BGA ICs, do not do so unless you have a COMPLETE understanding of the pitfalls of the level shifter used in revA/B. Thank you for understanding.

To render the Glasgow boards:

* Use the 3D renderer in KiCad
* Enable raytracing
* Change the soldermask color to "Saturated Green" which is rgb(13, 104, 11)
* Export the resulting view to a .png file
* Do not use symlinks as they are not supported by GitHub pages.

Project context (repository README):

For all information regarding this project, please refer to our documentation manual.

## Measured from the board (withhold for a description-only test)

- 4 copper layers; outline 80.0 × 49.0 mm; 272 footprints, 251 nets.
- Corpus tags: 4layer, bga, fpga, usb2.
- Parts: ICs: 17× SN74LVC1T45DCKR, 2× TPS73101DBV, 2× PCA6408APW, 2× INA233, 2× DAC081C081CIMK, CY7C68013A-56LTX, ICE40HX8K-BG121, TPD3S014, CAT24M01X, BL24C256A-SFRC, TLV75533PDRVR, TLV73312PQDRVR; timing: 24M; connectors: 4× Conn_01x08 [PinSocket_1x08_P1.27mm_Vertical_DNP], 2× IDC-Header_2x10_P2.54mm [IDC-Header_2x10_P2.54mm_Vertical], AUX [PinHeader_1x03_P2.54mm_Vertical], USB_C_USB2.0 [USB_C_Receptacle_HRO_TYPE-C-31-M-12], PinHeader_2x22_P1.27mm [PinHeader_2x22_P1.27mm_Vertical__SMD], Conn_01x02 [Molex_KK-254_1x02_P2.54mm_Horizontal]; switches: RST [SW_Tactile_SPST_Angled_TC-1109DE]; also 72 resistors, 92 capacitors, 12 diodes, 12 leds.
- Title block: title: base board; rev: C3.
- Text on the board: Pull-Up/Down Resistors Bank B / USB FIFO / ESD PROTECTION / STATUS LEDS / Wave soldering keepout.
