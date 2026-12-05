# Important note

Board `glasgowembedded-glasgow-revd1-glasgow` from https://github.com/GlasgowEmbedded/glasgow at `46ec8cf8b133`, file `hardware/boards/glasgow/revD1/glasgow.kicad_pcb`. Licence 0BSD OR Apache-2.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/GlasgowEmbedded/glasgow/46ec8cf8b1330390004042f6473b2bdd673ce3c1/hardware/boards/glasgow/README.md, https://raw.githubusercontent.com/GlasgowEmbedded/glasgow/46ec8cf8b1330390004042f6473b2bdd673ce3c1/README.md.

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

- 6 copper layers; outline 95.0 × 55.0 mm; 782 footprints, 598 nets.
- Corpus tags: 6plus, bga, ddr, fpga, kicad10-format, rf, usb2.
- Parts: ICs: 34× 74AXP1T45, 4× TPS629203, 4× INA233, 4× TLV6001DCK, 4× NCP456R, 3× TLV62569PDRL, 2× XccelaOPI, 2× TCA6416APW, LFE5U-25F-8BG256x, NAFE71388, FUSB302B01MPX, TPS259472ARPW; timing: 24M, 18.432MHz, 25M, Si5351A-B-GM1; connectors: 4× P1 [IDC-Header_2x10_P2.54mm_Vertical_SMD], COM [PinHeader_1x02_P2.54mm_Vertical], CLK_EXT [U.FL_Molex_MCRF_73412-0110_Vertical], FPGA_TP [Hirose_BM29_BM29B0.6-4DS_2-0.35V], JTAG [PinHeader_2x05_P1.27mm_Vertical_SMD], SWD [PinHeader_2x05_P1.27mm_Vertical_SMD], LVDS [Hirose_DF12NB_DF12E3.0-60DP-0.5V_2x30_P0.50mm_Vertical], USB-C [USB_C_Receptacle_HRO_TYPE-C-31-M-12], SYNC [JST_SH_SM03B-SRSS-TB_1x03-1MP_P1.00mm_Horizontal]; switches: RST [SW_Tactile_SPST_Angled_TC-1109DE]; also 273 resistors, 229 capacitors, 10 inductors, 105 diodes, 15 leds, 2 transistors.
- Text on the board: @tachiniererin @whitequark Terra, eq and others <3 / Glasgow revD1 / glasgow-embedded.org.
