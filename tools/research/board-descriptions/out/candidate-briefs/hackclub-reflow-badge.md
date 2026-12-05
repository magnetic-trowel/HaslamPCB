# Pcb-Badge

Board `hackclub-reflow-badge` from https://github.com/hackclub/reflow at `6dadb13b52c5`, file `pcb/Pcb-Badge/src/badge.kicad_pcb`. Licence MIT (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/hackclub/reflow/6dadb13b52c54f0ebfe867b70f8c47976abda77b/pcb/Pcb-Badge/README.md, https://raw.githubusercontent.com/hackclub/reflow/6dadb13b52c54f0ebfe867b70f8c47976abda77b/readme.md.

## Description (upstream)

Has e ink display to show name and stuff ,... a thing that you can wear like a id card 
preview
- TOP 

- assembled

Project context (repository README):

It's a YSWS. You ship something, we ship something to you in return. Run by gh@pmnlla

Phase 1: Submit a design!:
You ship: A printed circuit board.

- Your full design criteria is situated at the website. Have a look through it, you'll need it later :3
- Your folder structure should look just about like this:

 Send it over in a PR, we'll review it, and dispatch the WS prize!
- A series of files you are not allowed to upload:
 - Anything with wildcards, relative paths, or attempts to escape your submission in the /pcb directory
 - PCB files that do NOT pass DRC with 0 errors.
 - Edits to folders you have not made the previous commit to, i.e. folders that are not your PCB.
 - Backups, ZIPs, or entire component libraries. There should be a link to where to find them in your README.
 - Gerbers - unlike onboard, this YSWS generates gerbers per every submission, for manual reviewl You do not need to upload them, and it is discouraged.

Got questions? You can reach me on slack @ U078HNSV750

We ship: A practice kit to learn SMD soldering with!

You'll get a:
- Practice board, with a set functionality of a 7 segment counter. 4 of them, to be exact.
- Components to populate at least one of the boards with
- A pair of tweezers
- A tub of flux
- A tin of solder paste, low melt, unleaded.
- A USB-C powered hotplate!

## Measured from the board (withhold for a description-only test)

- 2 copper layers; outline 73.0 × 41.0 mm; 68 footprints, 91 nets.
- Corpus tags: 2layer, usb2.
- Parts: ICs: RP2040, AP2112K-3.3, W25Q16JVSS, USBLC6-2P6, e-paper, SC18IS606PWJ; timing: Crystal_GND24; connectors: USB_C_Receptacle_USB2.0_16P [USB_C_Receptacle_GCT_USB4105-xx-A_16P_TopMnt_Horizontal], Micro_SD_Card [microSD_HC_Molex_47219-2001]; switches: 2× BOOT_SEL [SW_Push_SPST_NO_Alps_SKRK]; also 17 resistors, 29 capacitors, 1 inductors, 4 diodes, 1 transistors.
