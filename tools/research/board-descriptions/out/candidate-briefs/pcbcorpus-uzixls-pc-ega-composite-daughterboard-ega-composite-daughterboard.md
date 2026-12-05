# ega-composite-daughterboard

Board `pcbcorpus-uzixls-pc-ega-composite-daughterboard-ega-composite-daughterboard` from https://github.com/UzixLS/pc-ega-composite-daughterboard at `107837cf62a4`, file `pcb/rev.A1/ega-composite-daughterboard.kicad_pcb`. Licence MIT (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/UzixLS/pc-ega-composite-daughterboard/107837cf62a4844f5da68296f26eb26a1904d86b/README.md.

## Description (upstream)

## EGA composite daughterboard
Daughterboard for EGA feature connector, providing CVBS composite video encoder. With this board you can connect your EGA videocard to TV using two RCA jacks, which is usually unused on most EGA cards. One jack is feed by NTSC encoder, other by PAL.

EGA composite daughterboard:
Daughterboard for EGA feature connector, providing CVBS composite video encoder. With this board you can connect your EGA videocard to TV using two RCA jacks, which is usually unused on most EGA cards. One jack is feed by NTSC encoder, other by PAL.

For proper work you must set card to CGA-compatible mode. If card tries to output EGA-Hi-Res modes, composite output will be unsupported by most monitors.

Please note that CGA composite colors will not display properly.

Jumper setting:
* JP1 is not installed - RGBI color mode
* JP1 installed - RrGgBb color mode (just for testing)
* JP2 is not installed - separate sync for AD724
* JP2 installed - composite sync for AD724 (just for testing)

Normally both jumper shouldn't be installed.

## Measured from the board (withhold for a description-only test)

- 2 copper layers; outline 47.5 × 44.3 mm; 51 footprints, 65 nets.
- Corpus tags: 2layer.
- Parts: ICs: 2× AD724, ATF16V8; timing: 3.579545 MHz, 4.433619 MHz; connectors: EGA Feature Connector [PinHeader_2x16_P2.54mm_Vertical]; also 25 resistors, 17 capacitors.
- Title block: title: EGA-COMPOSITE-DAUGHTERBOARD; rev: A1; company: Eugene Lozovoy.
- Text on the board: * Install R25, C5 and Y1 to use 3.57MHz crystal ** Install R23 and R24  to use external 14MHz clock from EGA card (preferred) / Turn on CGA monitor mode on your videocard! / Layers: 2 Dimensions: 44.3x47.5mm Thickness: 1.6mm.
