# Corne keyboard

Board `foostan-crkbd-corne-cherry` from https://github.com/foostan/crkbd at `63366fb7f51c`, file `pcbs/corne-cherry/hotswap/corne-cherry.kicad_pcb`. Licence MIT AND CC-BY-4.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/foostan/crkbd/63366fb7f51cf2a796462fdd90527e99dd126055/README.md.

## Description (upstream)

The Corne keyboard is a split keyboard with 3x6 column staggered keys
and 3 thumb keys, based on Helix.
Crkbd stands for Corne Keyboard.

Latest versions:
- corne-cherry: for Cherry MX compatible switches

 - v4 Hotswappable (JP/EN)
 - v4 Soldering (will be released)
- corne-chocolate: for Kailh choc v1 and v2 switches
 - v4 Hotswappable (JP/EN):
 - v4 Soldering (will be released)

Old versions:
- corne-classic: for Cherry MX compatible switches 
 - v1 Soldering: (JP/EN)
- corne-cherry: for Cherry MX compatible switches
 - v2 Hotswappable: (JP/EN)
 - v2 Hotswappable tilting version: (tilting, JP/tilting, EN):
 - v3 Hotswappable: (JP/EN)
- corne-chocolate: for Kailh choc v1 switches
 - v2 Hotswappable: (JP/EN):
- corne-light: for easy build with a simple PCB
 - v1 Soldering: (JP/EN):
 - v2 Soldering: (JP/EN):

Notice:
There are currently reports of a bug in v4.* caused by electromagnetic interference. Depending on the environment, one or both of the left and right keyboards may stop working. It is known that this is often caused by EMI emitted by mobile phones. If you experience this kind of problem, reconnect the USB, move the EMI-generating device (probably a mobile phone) more than 30 cm away from the keyboard, and observe the situation.

For more details, please see this issue. We look forward to receiving any new information.

## Measured from the board (withhold for a description-only test)

- 2 copper layers; outline 277.23 × 107.49 mm; 180 footprints, 158 nets.
- Corpus tags: 2layer, keyboard, usb2.
- Parts: ICs: TPD4E05U06DQAR, NCP1117LPST33T3G, W25Q128JVSIQ, RP2040; timing: 2× 12MHz 18pF; connectors: Conn_01x04 [OLED], Conn_01x03 [PinHeader_1x03_P2.54mm_Vertical], TYPE-C-31-M-13C [TYPE-C-31-M-13C], TRS [PJ-398A-5A_PJ-399B-6A]; switches: 20× SW_Push [keyswitch_cherrymx_hotswap_1u], SW_Push [keyswitch_cherrymx_hotswap_1.5u]; also 9 resistors, 16 capacitors, 22 diodes.
- Title block: title: Corne; rev: 4.1.0; company: foostan.
