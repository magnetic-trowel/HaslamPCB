# Hardware design for the RP2040

Board `sleepdealr-rp2040-designguide-rp2040-guide` from https://github.com/Sleepdealr/RP2040-designguide at `a9afaa2ea5ee`, file `PCB/RP2040-Guide.kicad_pcb`. Licence MIT (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/Sleepdealr/RP2040-designguide/a9afaa2ea5ee9d859ef126d919c607737a75eb30/README.md.

## Description (upstream)

This guide requires you to have prerequisite knowledge about PCB design and a little about the RP2040. This is not a guide for absolute beginners and should not be treated as one.

I have multiple tested and working boards using the RP2040, including an open source one you can find here!

Bit of a disclaimer: I have mostly switched from RP2040 over to STM32F072 due to a few reasons. Mostly component cost and the amount of parts necessary, as well as overall stability. I have a tested and OSH f072 PCBs available on github. Namely here, here, and here. Designing with f072 is generally easier as well, so I would suggest it even for beginners.

Schematic:
PDF of schematic

THIS IMAGE WILL BE OUT OF DATE. LOOK AT THE PDF FOR THE LATEST VERSION.

If you want to know more about the components choices, read the section below or Raspberry's hardware design example.
The PDF is /Pico-Resources/hardware-design-with-rp2040.pdf.

I would also recommend reading my Best practices for PCB Design guide before making your own schematic or PCB

Breakout for SWD/GPIO is NOT required.

Component Choices:
Trust me on these pls

Voltage Regulator:
Use the XC6206, it's a basic part on JLC. The 200mA it provides is plenty for the RP2040.

The AMS1117 has high quiescent current, needs large caps, and has a bad minimum load. Don't use it.

Crystal:
C9002 is a great basic part for a 12MHz 3225 crystal

Pushbuttons:
Although I didn't use a button on the included PCB files, you can easily add one yourself. A good cheap button that fits the Alps SKQG footprint is C318884.

PCB:
THIS IMAGE WILL BE OUT OF DATE. LOOK AT THE KiCad FILES FOR THE LATEST VERSION.

Placement / Routing:
- Fills inside of the MCU were taken from the design example. You can just copy paste them out. Make sure to set the correct zone priority and clearances. Zones are filled from high to low numbers.
- Keep the decoupling capacitors close to their respective pins.
- Keep the flash and crystal as close as possible to the MCU with minimal overlaps and vias
 - If anything, just copy paste from my files
- I would suggest including an actual switch for USB BOOT or RESET on to make it easier to flash, but that's up to you.

EEPROM:
While the Raspberry Pi Pico RP2040 does not come with an EEPROM onboard, we simulate one by using a single 4K chunk of flash at the end of flash space.

Note that this is a simulated EEPROM and will only support the number of writes as the onboard flash chip, not the 100,000 or so of a real EEPROM. Therefore, do not frequently update the EEPROM or you may prematurely wear out the flash.

Source: 

This isn't really an issue, as the flash chip I used is rated for 100k cycles link to datasheet

Too Complicated?:
If all of this seems too daunting, my commissions are open! You can contact me on discord at Sleepdealer#0001 or through email at sleepdealer01@protonmail.com

Portfolio:

## Measured from the board (withhold for a description-only test)

- 2 copper layers; outline 45.21 × 93.42 mm; 36 footprints, 58 nets.
- Corpus tags: 2layer, diff-pairs, rp2040, usb2.
- Parts: ICs: XC6206PxxxMR-Regulator_Linear, USBLC6-2SC6, RP2040, W25Q128JVS; timing: 12MHz; connectors: 3× Conn_01x11 [PinSocket_1x11_P2.54mm_Vertical], SWD [PinSocket_1x05_P2.54mm_Vertical], USB_C_Receptacle_USB2.0 [USB_C_Receptacle_HRO_TYPE-C-31-M-12]; switches: SW_Push [PinSocket_1x02_P2.54mm_Vertical]; also 7 resistors, 17 capacitors.
- Text on the board: GPIO29 GPIO28 GPIO27 GPIO26 GPIO25 GPIO24 GPIO23 GPIO22 GPIO21 GPIO20 GND.
