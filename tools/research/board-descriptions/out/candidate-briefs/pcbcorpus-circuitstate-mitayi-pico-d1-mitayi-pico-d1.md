# Mitayi-Pico-D1

Board `pcbcorpus-circuitstate-mitayi-pico-d1-mitayi-pico-d1` from https://github.com/CIRCUITSTATE/Mitayi-Pico-D1 at `8411224b5795`, file `Mitayi-Pico-D1.kicad_pcb`. Licence MIT (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/CIRCUITSTATE/Mitayi-Pico-D1/8411224b5795dd74843ff87e8ead096f1e13e11d/README.md.

## Description (upstream)

# Mitayi-Pico-D1

Mitayi-Pico-D1 is the first development board from CIRCUITSTATE Electronics. The board is based on the RP2040 microcontroller from Raspberry Pi and is designed after the official Raspberry Pi Pico board, but adds a few improvements over it. D1 is the first design variant of Mitayi-Pico. Mitayi-Pico is not pin-compatible with the official Raspberry Pi Pico. The schematic and PCB are designed with KiCad, an open-source EDA tool. All the design files of Mitayi-Pico are completely open-source and released under the MIT license.

- Parent Project: Mitayi-Pico
- Variant: Mitayi-Pico-D1
- Author: Vishnu Mohanan (@vishnumaiea)
- Latest Revision: R0.6
- Layer Count: 2
- Thickness: 1 mm
- Dimensions: 51 x 21 mm
- EDA Tool: KiCad V9
- License: MIT

Mitayi-Pico-D1 is the first development board from CIRCUITSTATE Electronics. The board is based on the RP2040 microcontroller from Raspberry Pi and is designed after the official Raspberry Pi Pico board, but adds a few improvements over it. D1 is the first design variant of Mitayi-Pico. Mitayi-Pico is not pin-compatible with the official Raspberry Pi Pico. The schematic and PCB are designed with KiCad, an open-source EDA tool. All the design files of Mitayi-Pico are completely open-source and released under the MIT license.

Features & Differences:
- RP2040 dual-core, 133MHz ARM Cortex M0+ microcontroller.
- Up to 16 MB Flash memory in SOIC-8 package.
- USB-C for power and communication.
- USB solder pads.
- MIC5219 LDO with 3.3V, 500 mA output.
- Power indication LED.
- RESET button.
- BOOTSEL button reconfigurable as GPIO input button.
- Debug LED with GPIO solder jumper.
- Breaks out all MCU GPIO pins.
- EXP8 expansion connector in 2x4 2.54mm pin header. Breaks out SPI, UART and I2C.
- 3-pin SWD connector.
- Uses 0402 or larger SMD packages.
- Mitayi-Pico is not pin-compatible with the official Raspberry Pi Pico.
- Same dimensions of 21 mm x 50 mm, with almost the same positions for mounting holes.
- Completely open-source design made with KiCad 9.

Design:
- Parent Project: Mitayi-Pico
- Variant: Mitayi-Pico-D1
- Author: Vishnu Mohanan (@vishnumaiea)
- Latest Revision: R0.6
- Layer Count: 2
- Thickness: 1 mm
- Dimensions: 51 x 21 mm
- EDA Tool: KiCad V9
- License: MIT

Contributing:
If you would like to contribute this project, you are welcome to post issues and feature requests on the Issues page. If you fork this project and created a new variant, you can let us know about it and get a unique identifier assigned for your project. The ID takes the following form.

Y – Constant prefix.

`` – Digits from 0–9

`` – Characters from A–Z.

Examples:

## Measured from the board (withhold for a description-only test)

- 2 copper layers; outline 51.0 × 21.0 mm; 75 footprints, 63 nets.
- Corpus tags: 2layer, diff-pairs, memory, rp2040, usb-c, usb2.
- Parts: ICs: RP2040, W25Q32JVSSIQ, MIC5219-3.3YM5; timing: YIC-12M20P2/XT324-10/10; connectors: SWD [PinHeader_1x03_P2.54mm_Vertical], USB-C-2.0 [USB_C_Receptacle_HRO_TYPE-C-31-M-12], Header-1 [PinHeader_1x20_2H_P2.54mm_Vertical], DP [Solderpad_Rounded_Rectangle_0.8x1.3mm], EXP8 [PinHeader_2x04_P2.54mm_Vertical], Header-2 [PinHeader_1x20_2H_P2.54mm_Vertical], DM [Solderpad_Rounded_Rectangle_0.8x1.3mm], VBUS [Solderpad_Rounded_Rectangle_0.8x1.3mm], GND [Solderpad_Rectangle_0.8x1.3mm_Chamfered]; switches: 2× UK-B0273-SP25Y [CK_SW_SPST_UK-B0273-SP25Y]; also 11 resistors, 18 capacitors, 1 diodes, 2 leds.
- Text on the board: Min hole diameter: / Min track/spacing: / Copper Layer Count:.
