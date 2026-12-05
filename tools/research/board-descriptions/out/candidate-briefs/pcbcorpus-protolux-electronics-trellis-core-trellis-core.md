# Trellis Core

Board `pcbcorpus-protolux-electronics-trellis-core-trellis-core` from https://github.com/protolux-electronics/trellis_core at `db4fe71623c1`, file `src/trellis_core.kicad_pcb`. Licence CERN-OHL-P-2.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/protolux-electronics/trellis_core/db4fe71623c14bcea47d7457d0db4c99d3899124/README.md.

## Description (upstream)

This repo serves as a minimum hardware design for the Allwinner T113-S4 (part
number sometimes referred to as T113M4020). This is pin-compatible with the
T113-S3, but with 256MB of RAM in-package. Although generally software-agnostic,
this repo is designed to be used with Nerves and
nerves_system_trellis.

> [!NOTE]
> This hardware design has been extracted out of several proven designs that I
> have previously ordered and tested. While the schematic should be sufficient
> to minimally bring up Linux on this board, the routing and layout as is
> available in this repo has not been tested. You will almost certainly need to
> change it for your application. See the suggestions below.

Want to view the schematic and layout in your browser? Paste this repo's URL
into KiCanvas by
@theacodes.

Features:
- Allwinner T113-S4 processor
- Flash storage - up to 8GB
- USB-C (power and data)

Trademark and Logo Use:
The Protolux Electronics name and logo are trademarks of Protolux Electronics
SARL-S.

These marks are not licensed under the CERN-OHL-P license. You may not use the
Protolux Electronics logo or trademarks on any modified versions of this
hardware, on derivative products, or in any way that suggests endorsement or
origin from Protolux Electronics, unless you have received prior written
permission.

Projects Using this Design:
Feel free to open a PR to add your project here! These are some existing
projects that are based off of this design:

Name | Author | Description
Wisteria | Protolux Electronics/Gus Workman | Wisteria is the hardware for the 2025 Goatmire e-ink name badge. Read more about it here
Trellis Dev Kit | Protolux Electronics/Gus Workman | WIP! Check back soon :)
Nerves Getting Started Hardware Kit | Protolux Electronics/Gus Workman | WIP! Check back soon :)
Your board here | You | Share your design - open a PR!

Designed by Protolux Electronics:
Need help with your next embedded project? Interested in a customized T113-based
Nerves board? We're Protolux Electronics, a Luxembourg-based consultancy that
provides hardware and embedded software design services, as well as
manufacturing support. We specialize in embedded solutions using Nerves and
Elixir. Check us out at

## Measured from the board (withhold for a description-only test)

- 4 copper layers; outline 50.0 × 50.0 mm; 89 footprints, 126 nets.
- Corpus tags: 4layer, diff-pairs, pcie, power, usb-c, usb2.
- Parts: ICs: 2× TLV62569PDDCR, SN74AHC1G08, ZDSD08GLGEAG, T113-S3, USBLC6-2SC6; timing: 24MHz, 32.768kHz; connectors: USB_C_Receptacle_USB2.0_14P [USB_C_Receptacle_G-Switch_GT-USB-7010ASV]; switches: 2× SW_Push [SW_Push_SPST_NO_Alps_SKRK]; also 25 resistors, 44 capacitors, 2 inductors, 1 leds.
