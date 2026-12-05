# Pi5 PCIe & M2 NVMe

Board `pcbcorpus-m1geo-pi5-pcie-pi5-pcie` from https://github.com/m1geo/Pi5_PCIe at `3047c9f160ee`, file `Pi5_PCIe.kicad_pcb`. Licence MIT (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/m1geo/Pi5_PCIe/3047c9f160eec119d914ec9dab18eb099b6ed4f7/README.md.

## Description (upstream)

# Pi5 PCIe & M2 NVMe
A crude reverse engineering of the Raspberry Pi 5's FPC PCIe connector & potential breakout board.

## Pi5 PCIe Breakout Board

A crude reverse engineering of the Raspberry Pi 5's FPC PCIe connector & potential breakout board.

OFFICIAL RASPBERRY PI PCIE DOCOUMENTATION CAN BE FOUND HERE: 

In this bare-bones project I document a working PCIe pinout talk through my hardware tinkering to get the Raspberry Pi 5's PCIe connected to something. I had only seen Raspberry Pi's boards with their RP2040 and lots of parts on board. My professional experience with PCIe was that it either just goes or it really doesn't. I decided to try and make it do something for no reason other than the technical challenge.

To see what I did, check out my walkthrough of the process on YouTube: Raspberry Pi 5 - Unofficial PCIe Success - Hacking the Pi5's PCIe into life.

Note: This project is a reverse engineering - Please wait for/use the official Raspberry Pi PCIe documentation when using the PCIe FPC

Pi5 PCIe Breakout Board:
The board is a quick test board. It could definitely be improved :)

## Measured from the board (withhold for a description-only test)

- 4 copper layers; outline 50.0 × 50.0 mm; 54 footprints, 29 nets.
- Corpus tags: 4layer, diff-pairs, pcie.
- Parts: ICs: Mini360; connectors: 12V IN [BarrelJack_Horizontal], 10018783-11200TLF [AMPHENOL_10018783-11200TLF], Pi5 PCIe [687316124422]; also 15 resistors, 20 capacitors, 3 diodes, 2 leds, 1 transistors.
- Title block: title: Raspberry Pi 5 PCIe Breakout; rev: 0.4; company: George M1GEO, Chris G8OCV; comment 1: https://www.george-smart.co.uk; comment 2: https://github.com/m1geo/Pi5_PCIe; comment 4: ** Controlled Impedances: JLC04161H-7628 Stackup **.
- Text on the board: George Smart M1GEO https://github.com/m1geo/Pi5_PCIe https://www.george-smart.co.uk Ver 0.99  -  15 Nov 2023 / Raspberry Pi 5 PCIe x1 Breakout / V0.99  15/11/2023 George M1GEO.
