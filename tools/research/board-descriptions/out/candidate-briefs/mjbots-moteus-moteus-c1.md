# moteus brushless servo

Board `mjbots-moteus-moteus-c1` from https://github.com/mjbots/moteus at `8f747f4ac448`, file `hw/c1/moteus_c1.kicad_pcb`. Licence Apache-2.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/mjbots/moteus/8f747f4ac448d117c1390b77ca2d80c27e751a56/README.md.

## Description (upstream)

This contains full designs for the moteus brushless servo actuator,
including firmware and PCBs.

WARNING: This is not just a software project. It includes designs
for moderately high power electronics. It has not yet burned down my
(or anyone's that I know of) house, but there are no guarantees.

Name | r4.11 | c1 | n1 | x1
Voltage Input | 10-44V | 10-51V | 10-54V | 10-54V
Peak Electrical Power | 900W @ 30V | 250W @ 28V | 1.3kW @ 36V | 1kW @ 36V
Mass | 14.2g | 8.9g | 14.6g | 23.8g
Control Rate | 15-30kHz | - | - | -
PWM Switching Rate | 15-60kHz | - | - | -
CPU | STM32G4 | - | - | -
Uncooled phase current | 12A | 5A | 9A | 25A
Cooled phase current | 32A | 14A | 26A | 62A
Peak phase current | 100A | 20A | 100A | 120A
Communications | 5Mbps CAN-FD | - | - | -
Dimensions | 46x53mm | 38x38x9mm | 46x46x8mm | 56x56x10mm

Assembled and tested boards can be purchased at:

* hw/ - hardware (mechanical and electrical designs)
 * controller/ - PCB design for moteus-r4.11
 * c1/ - PCB design for moteus-c1
 * n1/ - PCB design for moteus-n1
 * x1/ - PCB design for moteus-x1
* fw/ - firmware for brushless controller
* lib/ - client side software
* utils/ - diagnostic tools
* tools/ - bazel build configure
* docs/ - documentation

* Quick Start
* All Documentation
* Discord

The easiest way to support development the moteus hardware and firmware is as follows:

1) Buy things from 
2) Build awesome machines!

That's it! If for some reason you want to go above and beyond, you can sponsor mjbots through github:

All files contained in this repository, unless otherwise noted, are
available under an Apache 2.0 License:

mjbots Robotic Systems LLC owns and protects the "mjbots" and "moteus" trademarks in many jurisdictions.

If you want to use these names in your project or product, please read the Trademark Policy

## Measured from the board (withhold for a description-only test)

- 4 copper layers; outline 38.0 × 38.0 mm; 125 footprints, 100 nets.
- Corpus tags: 4layer, motor, power.
- Parts: ICs: DRV8323SRTAR, TLV70233PDBVR, STM32G474CEU6, MAX15062BATA+T, AS5047P-ATSM, TCAN1057AEV-Q1; connectors: 3× Conn_01x01 [POWER_M2.5], XT30PW-M [AMASS_XT30PW-M]; also 30 resistors, 49 capacitors, 1 inductors, 6 diodes, 2 leds, 6 transistors.
