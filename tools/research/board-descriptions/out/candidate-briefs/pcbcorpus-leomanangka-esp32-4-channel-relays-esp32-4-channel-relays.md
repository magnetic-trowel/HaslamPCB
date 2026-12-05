# PCB Design for 4-Channel Relays Based on ESP32-WROOM-32 Module

Board `pcbcorpus-leomanangka-esp32-4-channel-relays-esp32-4-channel-relays` from https://github.com/leomanangka/esp32-4-channel-relays at `3c7d3b1eb80e`, file `esp32-4-channel-relays.kicad_pcb`. Licence CERN-OHL-P-2.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/leomanangka/esp32-4-channel-relays/3c7d3b1eb80e781737f5ec5bed8cc10faca1ca0c/README.md.

## Description (upstream)

This repository contains the PCB design files, schematic, and 3D model image
for a 4-channel relay board based on the ESP32-WROOM-32 module. The board is
designed for controlling various electronic devices such as light, fans,
motors, and more.

Features:
- Four independently controllable 5V relays.
- ESP32-WROOM-32 module for wireless connectivity and easy programming.
- Terminal block for easy integration to the electronic devices.
- USB TYPE-C connector for power and programming
- Small form factor for easy integration into any project.

PCB Design:
The PCB design is created using KiCad, an open-source software suite for
electronic design automation(EDA). The design files include the Schematic, the
PCB layout, and the Gerber files required for manufacturing.

The board include four 5V relays, each of which is controlled by a GPIO pin of
the ESP32-WROOM-32 module. The module is also responsible for wireless
connectivity and easy programming of the board. Terminal blocks are provided
for easy connection to the electronic devices. The board also includes a USB
TYPE-C connector for power and programming, providing a more robust and
versatile interface than traditional USB connectors.

Schematic:
The Schematic shows the circuit diagram of the design, including the
ESP32-WROOM-32 module, the relays, and the other components of the board.

## Measured from the board (withhold for a description-only test)

- 2 copper layers; outline 86.44 × 86.64 mm; 63 footprints, 90 nets.
- Corpus tags: 2layer, diff-pairs, esp32, ethernet, motor, rf, usb-c, usb2.
- Parts: ICs: 4× PC817, AMS1117-3.3, ESP32-WROOM-32, CH340C, PRTR5V0U2X; connectors: Relay-1 [TerminalBlock_Phoenix_MKDS-1,5-3-5.08_1x03_P5.08mm_Horizontal], Relay-4 [TerminalBlock_Phoenix_MKDS-1,5-3-5.08_1x03_P5.08mm_Horizontal], Relay-2 [TerminalBlock_Phoenix_MKDS-1,5-3-5.08_1x03_P5.08mm_Horizontal], HRO-TYPE-C-31-M-12 [HRO-TYPE-C-31-M-12-HandSoldering], Relay-3 [TerminalBlock_Phoenix_MKDS-1,5-3-5.08_1x03_P5.08mm_Horizontal]; relays: 4× SRD-05VDC-SL-C; switches: 2× SW_SKQG [SW_SPST_SKQG_WithStem]; also 16 resistors, 9 capacitors, 4 diodes, 5 leds, 5 transistors.
- Title block: title: ESP32 4 Channel Relays; company: Self-Employed.
- Text on the board: locked.
