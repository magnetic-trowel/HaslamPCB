# Expansion Card Electrical CAD

Board `frameworkcomputer-expansioncards-microcontroller` from https://github.com/FrameworkComputer/ExpansionCards at `2904a95d60d4`, file `Electrical/Microcontroller/Microcontroller.kicad_pcb`. Licence CC-BY-4.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/FrameworkComputer/ExpansionCards/2904a95d60d4ba771c5c3c56d6fdba7078243fe8/Electrical/README.md, https://raw.githubusercontent.com/FrameworkComputer/ExpansionCards/2904a95d60d4ba771c5c3c56d6fdba7078243fe8/README.md.

## Description (upstream)

Fabrication and Assembly:
The templates and reference designs currently in this repository are basic, 2-layer, USB 2.0 designs.
This means the requirements around fabrication and assembly are pretty minimal. Most PCB makers
and assemblers will be able to handle this. We've listed a few popular ones below for reference.
Note that these are not necessarily vetted by Framework.

Note that there are pads next to the USB-C plug for manual soldering for additional strength.
You'll have to specify that to your assembler or hand solder that yourself.

PCB Only
 - OSHPark (

PCB+Assembly
 - Seeed (
 - PCBWay (
 - Macrofab (
 - Circuithub (

Project context (repository README):

Reference designs and documentation to create Expansion Cards for the Framework Laptop.
The Framework Laptop's Expansion Card system lets you choose exactly the ports you want
and which side you want them on. We've built USB-C, USB-A, HDMI, DP, MicroSD, and Storage
Expansion Cards, but there is an entire world of other interesting ways to extend the
capabilities of a notebook. We're releasing CAD to make it easy for you to develop your
own Expansion Cards.

Check out the Expansion Card section of the Framework Community for card ideas, support,
or just to show off what you're working on: 

Note that you should build and test
development versions before committing a design based on this CAD to mass production.

## Measured from the board (withhold for a description-only test)

- 2 copper layers; outline 26.0 × 30.0 mm; 34 footprints, 38 nets.
- Corpus tags: 2layer, legacy-format, rp2040, usb-c, usb2.
- Parts: ICs: TLV70036_SOT23-5, ATSAMD21E18A-M, AP2112K-3.3, GD25Q16CT; connectors: USB_C_Plug_USB2.0 [USB_C_Plug_Molex_105444], Conn_02x06_Odd_Even [PinHeader_2x06_P2.54mm_Vertical], Conn_ARM_JTAG_SWD_10 [PinHeader_2x05_P1.27mm_Vertical_SMD], Conn_01x10 [PinSocket_8FM-78-0010-02-146_1x10_P2.54mm_Horizontal_SMD], JST SH 1x4 [JST_SH_SM04B-SRSS-TB_1x04-1MP_P1.00mm_Horizontal]; switches: RESET [SW_SPST_B3U-3100P]; also 6 resistors, 8 capacitors, 1 diodes, 1 leds.
- Title block: title: Microcontroller Expansion Card; company: Framework Computer Inc; comment 1: This work is licensed under a Creative Commons Attribution 4.0 International License; comment 2: Inspired by Adafruit QT Py and Seeed Studio Xiao.
- Text on the board: Microcontroller Expansion Card fr.mw/FRACCXFR / RESET.
