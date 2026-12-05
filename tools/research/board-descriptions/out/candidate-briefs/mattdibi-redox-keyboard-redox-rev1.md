# Redox rev 1.0

Board `mattdibi-redox-keyboard-redox-rev1` from https://github.com/mattdibi/redox-keyboard at `55979e1f78d6`, file `redox/pcb/rev1.0/kicad_files/redox_rev1.kicad_pcb`. Licence MIT (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/mattdibi/redox-keyboard/55979e1f78d61375171b2c716a6c1ceb64a486ea/redox/README.md, https://raw.githubusercontent.com/mattdibi/redox-keyboard/55979e1f78d61375171b2c716a6c1ceb64a486ea/README.md.

## Description (upstream)

The Redox rev 1.0 is the first commercially available version of the Redox keyboard.

Hardware availability:
 - Falbatech

Summary:
- Bill of materials
 - Other assembly guides
 - Assembly guide
 - Firmware
 - Hot swappable mod
 - RGB Underglow

Other assembly guides:
External links to some other guides to building the Redox keyboard:

- "Build your own keyboard" by @costask.
- Imgur build log (3D printed case).
- "First Homebrew Keyboard -redox Build Log-" by インケンch (Japanese only)
- "Split Keyboard Build" by Kuba Misiorny @kubami.
- Wooden case build with hand tools by Cédric Bosdonnat

Assembly guide:
Installation steps:

- Solder components:
 1. Solder 1N4148 diodes. Keep the diode legs for the right hand controller installation.
 2. Solder PJ-320A connectors.
 3. Solder momentary switches.
 4. Solder 4.7k Ohm resistors on one half only. If you are going for the RGB-underglow ignore this step.
 5. Solder the Pro Micro header pins (do not solder the Pro Micro controllers yet). This step may differ depending on which case you're using. Refer to the following:
 * See 3D-Printed case right hand controller installation detail.
 * See Falbatech's bamboo case.
 * See socketed Pro Micro installation guide.
 6. Optional see RGB-underglow instructions.
- Flip the PCBs.
- Solder switches to the PCB.
 * If you want hot swappable switches, see
 the hot swappable switch instructions.
- Flip the PCBs again.
- Solder Pro Micros to the header pins following the PCB labeling. The Pro Micro on the right half should be installed with the bottom facing the Redox PCB, the Pro Micro on the left half should be installed with the bottom facing away from the PCB. See pictures for details.

Hot swappable mod:
With a few modifications to the original design, it is possible to make a
Redox with hot swappable switches and socketed Pro Micros. This was tested
with Falbatech's PCBs and PVC cases. The switch hotswap mod should work with
any case with a top plate that the switches snap into, with about a millimeter
of extra clearance between the top plate and the PCB, and another extra half
millimeter or so between the PCB and case bottom. If your (non-Falba) PCBs
have particularly small diameter thru-holes for switch pins, check the
Mill-Max 7305 spec sheet to ensure the receptacles will fit.

Project context (repository README):

The Redox project repository:
The Redox project is an open-source, QMK (Quantum Mechanical Keyboard Firmware) powered, ergonomic split mechanical keyboard. This repository will be used to share information about the project and instruction on how to use and assemble the Redox keyboard.

Designer's bio: Mattia Dal Ben (aka u/TiaMaT102) obtained a master's degree in Electrical Engineering with a specialization in Computer Science at the University of Udine. Currently works as a Software Engineer in R&D department for a big IoT and Embedded Computers company. Mechanical keyboard enthusiast and maker, the Redox keyboard is the result of all of his passions.

Rationale:
The Redox is a keyboard project designed with ergonomics in mind. It uses Cherry MX style mechanical switches laid out in a 7x5 columnar stagger layout with components that can easily be sourced.

The design was heavily inspired by the Ergodox keyboard, and its main goal is to reduce the size without sacrificing too many keys, hence the name Reduced Ergodox.

As an Ergodox user I couldn't ignore the few flaws of the original design and in a moment of arrogance I tried to fix them, thus the Redox features:
- Easier to reach thumb cluster.
- Additional easy-to-reach rotated 1.25u thumb key.
- Reduced size.
- Reduced costs (the Redox uses Arduino Pro Micro instead of the Teensy 2.0).
- Either half can be plugged in to the PC since each half can act as the master.
- Either half can work as a standalone keyboard to be u

## Measured from the board (withhold for a description-only test)

- 2 copper layers; outline 162.18 × 126.49 mm; 86 footprints, 57 nets.
- Corpus tags: 2layer, keyboard, legacy-format.
- Parts: ICs: ProMicro; relays: 35× KEYSW; also 2 resistors, 35 diodes.
- Title block: title: Redox keyboard PCB; comment 1: designed by Mattia Dal Ben (aka u/TiaMaT102).
- Text on the board: RIGHT.
