# MIDI4MiSTer / MiSTer FPGA User IO – MIDI Interface Board

Board `pcbcorpus-kabukiflux-midi4mister-midi-4-mister` from https://github.com/KabukiFlux/MIDI4MiSTer at `ec68313e4b5a`, file `kicad/MIDI_4_MiSTer.kicad_pcb`. Licence MIT (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/KabukiFlux/MIDI4MiSTer/ec68313e4b5a2be382f41cdfd56340fd08b3e9e6/README.md.

## Description (upstream)

This repository contains the KiCAD project files for a custom **MIDI Interface
Board, designed to connect to the User IO port of the MiSTer FPGA**. 
It enables MIDI input and output functionality for cores that support MIDI,
including the Atari ST, X68000, PC, and Minimig.

Why?:
The goal of this project is to provide a simple and reliable way to connect
external MIDI hardware (keyboards, synthesizers, modules) to the MiSTer FPGA platform. 

If you enjoy exploring the full capabilities of MiSTer cores such as the Atari ST,
Minimig, ao486 (PC) or X68000 with authentic MIDI input/output, this board
makes it possible.

📜 Description:
MiSTer already supports MIDI in several cores, but connecting external gear requires
proper electrical isolation and signal compliance with the MIDI standard. 
This board provides exactly that: 

- MIDI IN with optocoupler isolation (protects MiSTer from faulty external devices) 
- MIDI THRU with proper current-loop driver (for the MIDI in port)
- MIDI OUT with proper current-loop driver, 3x MIDI Out
- Compatible with MiSTer cores that support MIDI (Atari ST, X68000, PC, Minimig, and more in the future) 
- Includes KiCAD project files for modification and PCB manufacturing 

This design does not emulate MIDI or add new core support—it acts as a hardware 
bridge for existing MiSTer MIDI features.

📝 Schematics:
This is the schematics:

1️⃣ Preparation:
1. Send the Gerber files (/gerbers/) to a PCB manufacturer such as
JLCPCB or your preferred supplier. 
2. Collect the required components (see the Bill of Materials BOM). 
3. Solder the components onto the PCB.

2️⃣ Installation Steps:
1. Power off your MiSTer FPGA. 
2. Connect the MIDI Interface Board to the _User IO port_ using the provided header. 
3. Attach your MIDI hardware: 
 - Connect a MIDI keyboard, module, or sequencer to the MIDI IN port. 
 - Connect the MIDI OUT port to an external synth or interface SC-55, MT32... 
4. Power on the MiSTer and load a supported core (e.g., Atari ST). 
5. Configure the core’s settings to use MIDI and test with your device
6. Usually you don't need to configure anything on the MiSTer menu side, only inside the core.

No liability is assumed for misuse or damage.

See LICENSE for more information. 

This project is intended for hobbyist and educational purposes. 
Use at your own risk. The MiSTer FPGA and connected MIDI hardware must
be in good working condition before use. This repository is not affiliated with MiSTer project developers but we support them. 
The 3D models and footprints belong to each license holder.

## Measured from the board (withhold for a description-only test)

- 2 copper layers; outline 44.0 × 44.75 mm; 40 footprints, 38 nets.
- Corpus tags: 2layer, usb-c, usb2.
- Parts: ICs: 6N138, 74HC14, AMS1117; connectors: MIDI OUT [MIDI_DIN5], TYPE-C 16PIN 2MD(073) [USB-C-SMD_TYPE-C-6PIN-2MD-073], MIDI IN [MIDI_DIN5], MIDI_EXTRAS [PinHeader_1x05_P2.54mm_Vertical]; also 12 resistors, 4 capacitors, 1 diodes, 3 leds.
