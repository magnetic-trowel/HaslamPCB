# Bus Pirate 5

Board `dangerousprototypes-buspirate5-hardware-6-rev2b` from https://github.com/DangerousPrototypes/BusPirate5-hardware at `acb9cd667ce6`, file `bus_pirate_pcb/6-REV2B/6-REV2b.kicad_pcb`. Licence MIT (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/DangerousPrototypes/BusPirate5-hardware/acb9cd667ce608e7eb560a663938787343b424c4/readme.md.

## Description (upstream)

Bus Pirate 5 is the latest edition of the universal serial interface trusted by hackers since 2008.

Can't get a chip to work? Is it the circuit, code, bad part or a burned out pin? The Bus Pirate sends commands over common serial protocols (1-Wire, I2C, SPI, UART, MIDI, serial LEDs, etc) so you can get to know a chip before prototyping. Updated with tons of new features, talking to chips and probing interfaces is more fun than ever!

VT100 terminal interface:
VT100 terminal emulation supports color and a live statusbar view of the voltage and functions on each pin. Type simple commands into the terminal, the Bus Pirate translates them into popular serial protocols and displays the response. Learn how a chip works without touching a line of code.

Specifications:
- Raspberry Pi RP2040 with 128Mbit program flash
- 8 powerful IO pins - Support multiple protocols from 1.2-5volts. Analog voltage measurement and optional 10K pull-ups on all pins
- 1-5volt output power supply - 0-500mA current limit, current sense, resettable fuse and protection circuit
- 1Gbit NAND flash - Store settings and files. Appears as a USB drive.
- LCD - A beautiful 240x320 pixel color IPS (all angle viewing) LCD acts as a pin label, while also showing the voltage on each pin and the current consumption of the programmable power supply unit
- 18 RGB LEDs - It's customary to have an indicator LED, so to check that box we added 16 SK6812 RGB LEDs.
- Just one button - 18 party LEDs but just one button!
- 1-Wire, I2C, SPI, UART, MIDI, serial LEDs supported, more to come!

Bus Pirate 5 is the universal serial interface tool designed by hackers, for hackers. It's crammed full of hardware and firmware features to make probing chips pleasant and easy.

## Measured from the board (withhold for a description-only test)

- 4 copper layers; outline 60.46 × 60.02 mm; 227 footprints, 202 nets.
- Corpus tags: 4layer, diff-pairs, rp2040, usb2.
- Parts: ICs: 8× AiP74LVC1T45GC363.TR, 3× LMV321, 2× GS324MT/TR, W25Q128JVSIQ, 74HCT245BQ, AP2127, CD4067, ME6211A33PG-N, GSV331-TR, GS321A-TR, MT29F1G01ABAFDWB, 74LVC8T245BQ; timing: ABM8-272-T3; connectors: Conn_01x03 [PinSocket_1x03_P2.54mm_Vertical], Conn_01x09 [JST_SH_SM09B-SRSS-TB_1x09-1MP_P1.00mm_Horizontal], TYPE-C-31-M-12 [HRO_TYPE-C-31-M-12], Conn_01x10 [PinHeader_1x10_P2.54mm_Vertical]; switches: TS3425BA 098 2.5H 250gf [SW_SPST_PTS810], TS3315A 250gf 025 [GT-TC026X-HXXX-LX]; also 60 resistors, 83 capacitors, 1 inductors, 27 diodes, 13 transistors.
- Text on the board: <- v-groove cut here -> / http://flylin.co / http://smdprutser.com.
