# Meet Ferris, a minimalistic keyboard

Board `pierrechevalier83-ferris-ferris` from https://github.com/pierrechevalier83/ferris at `abc96ada2daf`, file `0.2/compact/ferris.kicad_pcb`. Licence Apache-2.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/pierrechevalier83/ferris/abc96ada2dafc403ef8a3b5031748954140980b5/readme.md.

## Description (upstream)

Named after the Rustlang mascot, Ferris is a 34-key split keyboard that tries to be about as cute as its namesake.

Ferris is a collection of minimalistic keyboards that each focus on delivering a small set of features (mostly, typing) well.

It is fully Open-Source: the kicad files are released under the solderpad license, version 2.1. The firmware, contributed to the QMK project is released under the GPL.
The software in this repository (mostly scripts) is released under the GPL. The documentation for this project has been released to the public domain under the Creative Commons terms, specifically CC0.

The Ferris is certified by the Open Source Hardware Alliance (OSHWA).
* Ferris 0.1: UK000013
* Ferris 0.2: UK000027

Status

Design philosophy

The Ferris was designed around this set of goals:
* Comfort
* Aesthetics
* Portability
* Ease of assembly
* Low-Cost
* Low-Profile
* 34 keys
* Hackable
* USB-C
* No compromise

and this set of non-goals:
* Reversible PCB used for both hands
* Pro-micro/Elite C/Proton C support
* Hot-Swap support
* Multi-switches support
* Support for any feature (RGB, OLED, encoders, ...) that is not of interest to the user

You may read more about how each feature (and mostly lack thereof) contributes to these goals in this write up once described as "overly long and almost pretentious" :)

Versions and variants

There are currently two versions of the Ferris:
* v0.1 used an atmega32u4 microcontroller.
 * Base variant (Choc switches with MX spacing)
 * Ferris Low (Choc mini)
 * Ferris High (MX switches)
 * Ferris Compact (Choc switches with choc spacing)
* v0.2 is in advanced prototyping stage and uses an Arm chip (STM32F072CBT6) which is more capable and cheaper than the atmega32u4. v0.2 also adds better ESD protection. The plan for v0.2 is to eventually offer full rust firmware as an alternative to qmk.
 * Ferris Bling (Choc, Choc spacing, packed with features)
 * Ferris Compact (Choc, Choc spacing, as minimalistic as the previous Ferris we all know and love)
 * Ferris High (MX switches)
 * Ferris Mini (Choc mini switches with choc spacing)

How do I print one?

* Decide which variant/version you want to print (refer to individual readme files in subdirectories for a short description of each variant).
* Download the {version}.{variant}.release.zip file from the latest GitHub release on this repo.

For a given version, you will find a release in this repository containing a zip file with the gerber files. This should be ready to send to a PCB manufacturer for assembly.
The repository also contains a bill of materials (bom.csv) with a list of the components you need and their reference number on LCSC.com. You may use another vendor for the components, as long as you make sure to get components that are equivalent.

How do I assemble one?

The zip files for each release contain a file named ibom.html.

Open this file in a web browser for the variant you are building. It contains all the information needed to assemble
a keyboard, and is able to present it nicely in a contextual manner.

A few tips:
* Be mindful of the orientation of components.
 * The interactive bom has an option to "highlight first pin". You should match the pin drawn on the component to the side of the PCB that is highlighted. For a diode, the "first pin" is indicated with the cathode bar.
* You can change the order in which the components are displayed by clicking the column headers.
 * I like to sort the components by decreasing quantity to start with the most tedious work and end with the fun :)
* Most of the components are SMD mounted and can be soldered with a soldering iron, solder wire and flux (optional but strongly recommended).
 * If you are assembling a Ferris 0.2 - Bling, you will need a hot air station to place the LED driver chip.

And here are some key pieces of advice about soldering from my experience assembling many Ferris keyboards.
* If possible, use a wedge tip or other tip with a large enough surface. Pointy …

## Measured from the board (withhold for a description-only test)

- 2 copper layers; outline 208.78 × 86.78 mm; 109 footprints, 107 nets.
- Corpus tags: 2layer, keyboard, legacy-format, usb2.
- Parts: ICs: STM32F072CBT6, MCP1700T-3302E/TT, SRV05-4, MCP23017-E/SO; connectors: TYPE-C-31-M-12 [USB_C_Receptacle_HRO_TYPE-C-31-M-12]; relays: 34× KEYSW; switches: B3U-1000P [SW_SPST_B3U-1000P]; also 8 resistors, 13 capacitors, 37 diodes, 1 transistors.
- Text on the board: by @pierrec83          illustrations from   @whoisaldeka / Ferris Compact - v0.2.1 by @pierrec83  Minimalism shall prevail :D  * Split, 34 Keys * Kailh Choc footprints: pg1350 * Choc spacing: 17x18mm * Microcontroller: STM32FO72 * IO Expander: MCP23017 * USB  / Ferris Compact v0.2.1.
