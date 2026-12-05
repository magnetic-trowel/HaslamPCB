# HackRF

Board `greatscottgadgets-hackrf-hackrf-one` from https://github.com/greatscottgadgets/hackrf at `468c5d93b660`, file `hardware/hackrf-one/hackrf-one.kicad_pcb`. Licence CERN-OHL-P-2.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/greatscottgadgets/hackrf/468c5d93b66032c892c95bbf9ff15ff1b803e84f/Readme.md.

## Description (upstream)

This repository contains hardware designs and software for HackRF,
a low cost, open source Software Defined Radio platform.

(photo by fd0 from 

principal author: Michael Ossmann 

Information on HackRF and purchasing HackRF:

Documentation for HackRF can be viewed on Read the Docs. The raw documentation files for HackRF are in the docs folder in this repository and can be built locally by installing Sphinx Docs and running make html. Documentation changes can be submitted through pull request and suggestions can be made as GitHub issues. 

To create a PDF of the HackRF documentation from the HackRF repository while on Ubuntu:
* run sudo apt install latexmk texlive-latex-extra
* navigate to hackrf/docs on command line
* run the command make latex
* run the command make latexpdf

Before asking for help with HackRF, check to see if your question is listed on the troubleshooting page.

For assistance with HackRF general use or development, please look at the issues on the GitHub project. This is the preferred place to ask questions so that others may locate the answer to your question in the future.

We invite you to join our community discussions on Discord. Note that while technical support requests are welcome here, we do not have support staff on duty at all times. Be sure to also submit an issue on GitHub if you've found a bug or if you want to ensure that your request will be tracked and not overlooked.

If you wish to see past discussions and questions about HackRF, you may also view the mailing list archives.

GitHub issues on this repository that are labelled "technical support" by Great Scott Gadgets employees can expect a response time of two weeks. We currently do not have expected response times for other GitHub issues or pull requests for this repository.

## Measured from the board (withhold for a description-only test)

- 4 copper layers; outline 120.0 × 75.0 mm; 437 footprints, 379 nets.
- Corpus tags: 4layer, diff-pairs, mixed-signal, rf, usb2.
- Parts: ICs: 7× SKY13453, 3× SKY13317, 2× MGA-81563, LOWPASS_FILTER, RFFC5072, HIGHPASS_FILTER, TVS, MAX2837, MAX5864, SI5351C, W25Q80, TPS62410; connectors: 10× GND [GSG-TESTPOINT-50MIL], 6× MOUNTING_HOLE [GSG-HOLE126MIL-COPPER], USB-MICRO-B [GSG-USB-MICROB-FCI-10103592-EXT], RF-SHIELD-FRAME [GSG-SHIELD-BMI-S-230], GND_CLIP [GSG-TEST-POINT-S1751-46R], CLKOUT [GSG-SMA-73251-2120], GND [GSG-HEADER-NOMARK-1x2], ANTENNA [GSG-SMA-73251-2120], LEDS [GSG-HEADER-2x3], GPO4 [GSG-TESTPOINT-50MIL]; switches: DFU [GSG-SWITCH-FSMRA], RESET [GSG-SWITCH-FSMRA]; also 87 resistors, 170 capacitors, 13 inductors, 10 diodes, 9 transistors.
- Title block: title: ${TITLE}; rev: ${VERSION}; company: ${COPYRIGHT}; comment 1: ${LICENSE}.
- Text on the board: P30  BANK2_AUX / https://greatscottgadgets.com/hackrf/.
