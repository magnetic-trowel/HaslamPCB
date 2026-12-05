# RTB_C11

Board `git4dcc-rtb-c11-c11` from https://github.com/git4dcc/RTB_C11 at `f5cca03e8bd5`, file `C11.kicad_pcb`. Licence Apache-2.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/git4dcc/RTB_C11/f5cca03e8bd507d38ee0bc006acc5e0e76a34c14/README.md.

## Description (upstream)

Smart Power Protection: This homebrew powerboard actively monitors input voltage to safeguard connected RTB modules. It automatically interrupts power to the RTB subsystem if the voltage drifts outside the safe range of 12V to 18V, preventing damage from erroneous power conditions.

See also

- RTB_C10 - Master
- RTB_C12 - Micro Booster
- RTB_C13 - Track Sensor
- RTB_P15 - Base

User Guides

- User Guide - DE
- User Guide - EN

Powerboard features:
- FDX bus
 - 2Mbps full duplex, RS-485 differential
- HDX bus
 - 2Mb, half duplex, RS-485 differential
 - up to 2A DCC continuous current
 - up to 2A HDX continuous current
- Power input
 - Under-, Over-, Reverse voltage protection
 - 14-18V DC, >4A
 - Soft start
 - Short circuit detection with software configurable latch-off, hiccup or current limiter mode
- Expansion slots
 - Bus Master Slot (Slot-A)
 - Booster Slot (Slot-0)
- firmware update over the bus

The PCB layout uses SMD footprints with 0.4mm pitch and a mix of 0603 and 0402 parts. Reflow soldering is mandatory.

top | bottom

PCB:
- 2-layer PCB, FR4, 1.6mm
- CPU: AVR64DA48, Atmega4809
- PMIC: MAX17613AATP+

Filename structure: { pcb }{ code }{ version }.hex

Example: C11F0001.hex

 | Description
pcb | Name of matching hardware (C11)
code | Type of code contained (R=rom, B=bootloader, F=flash, U=bld update, P=UPDI factory code)
version | Release version (####)

Firmware files

UPDI / Fuses:
The fuse settings as well as the P-code (C11Pxxxx.hex) has to be installed by using UPDI.

Fuses Setting

Standalone | Closeup | FDX + HDX bus connected

## Measured from the board (withhold for a description-only test)

- 2 copper layers; outline 160.26 × 71.67 mm; 163 footprints, 194 nets.
- Corpus tags: 2layer, kicad10-format, power.
- Parts: ICs: 4× THVD1450DRBR, 2× MAX17613AATP+, 2× 74AHC1G02, 2× TPSM365R15RDNR, AVR64DA48, ATmega4809-A, INA181A1; timing: ASE-24MHz; connectors: 2× UDPI [PinHeader_2x03_P1.27mm_Vertical], RTBUS.in [RJ45_Amphenol_54602-x08_Horizontal], RTBUS.out [RJ45_Amphenol_54602-x08_Horizontal], V24 debug IF [PinHeader_1x06_P2.54mm_Horizontal], Screw_Terminal_01x02 [TerminalBlock_RND_205-00001_1x02_P5.00mm_Horizontal], Slot-a1 [PinSocket_1x08_P2.54mm_Vertical], Slot-a0 [PinSocket_1x16_P2.54mm_Vertical], Conn_01x16 [PinHeader_2x08_P2.54mm_Vertical], Slot-0 [PinSocket_1x32_P2.54mm_Vertical], Screw_Terminal_01x04 [1725672]; also 71 resistors, 33 capacitors, 3 diodes, 19 leds.
- Text on the board: RTB.base C11.5.
