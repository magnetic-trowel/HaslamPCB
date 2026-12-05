# Main PCB for tiny monosynth

Board `pcbcorpus-jordanaceto-micro-pico-micro-pico` from https://github.com/JordanAceto/micro-pico at `db0dd1ef577c`, file `main_pcb/kicad_6/micro_pico.kicad_pcb`. Licence CC-BY-4.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/JordanAceto/micro-pico/db0dd1ef577c030f92178ce4661d8089da9d8e99/main_pcb/README.md, https://raw.githubusercontent.com/JordanAceto/micro-pico/db0dd1ef577c030f92178ce4661d8089da9d8e99/README.md.

## Description (upstream)

SCHEMATIC:
Open index.html in a web browser for easy documentation navigation.

Project context (repository README):

A lil' analog synth with::
- Two SSI2130 VCOs
 - sine, triangle, sawtooth, and pulse waves available
 - VCO B can by syncronized to VCO A (hard and soft sync available)
 - the VCOs share a single manual pulse width control
- Two minimoog style ADS envelope generators
 - These envelopes cycle through all four A, D, S, and R stages, but the Decay and Release stages share a single potentiometer
- Modulation LFO
 - triangle, square, and sample & hold waveforms
 - can be routed to VCO FM, PWM, or VCF modulation
 - MOD CV input controlls the LFO depth along with the LFO LEVEL knob, for mod-wheel antics
- Swappable VCF port
 - the VCF can be changed by plugging in a variety of VCF plug-in boards
 - you need at least one of the above VCF boards to finish the synth
- Final linear VCA
 - simple linearized SSI2162 VCA
- Extra patch points on the pcb for mods and experimentation
 - independent aux FM inputs for the VCOs [-5v, +5v]
 - aux PWM CV [-5v, +5v]
 - aux VCF cutoff CV [-5v, +5v]
 - aux VCA amplitude CV [0v, +5v]
 - white noise out [-5v, +5v]
 - patch points for most of the important signals
- Powered with a standard guitar pedal style 9VDC center negative adapter
 - current draw is approximately 220mA without a VCF plug-in board installed
 - expect another 100mA or so depending on the VCF board used
 - so use a 9v adapter with at least 500mA capacity or greater

The feature set is quite limited. The emphasis is on small, simple, and all-analog signal path. A fun little jammer to 

## Measured from the board (withhold for a description-only test)

- 4 copper layers; outline 134.62 × 113.03 mm; 333 footprints, 211 nets.
- Corpus tags: 4layer, audio.
- Parts: ICs: 8× TL072, 2× TLC555, 2× SSI2130, 2× LM4040C-2.5, 2× SSI2162, 2× CD4052B, L78L05_SOT89, CD4053, LT3467A, LF398_SOIC14; connectors: 7× PJ301M-12 [PJ301M-12], 2× aux_FM_in [TestPoint_Keystone_5000-5004_Miniature], PJ-011A [CUI_PJ-011A], VCF_plug_in_port [VCF_plug_in_port], aux_LFO_FM_in [TestPoint_Keystone_5000-5004_Miniature], aux_PWM_in [TestPoint_Keystone_5000-5004_Miniature], aux_AM_in [TestPoint_Keystone_5000-5004_Miniature], aux_VCF_FM_in [TestPoint_Keystone_5000-5004_Miniature], white_noise [TestPoint_Keystone_5000-5004_Miniature]; switches: 2× SW_SPDT_CO [SPDT_mini_toggle], 2× SR1712F-0204 [SR1712F_rotary_switch], SW_DP_on_on_on [DPDT_mini_toggle]; also 146 resistors, 80 capacitors, 1 inductors, 13 diodes, 1 leds, 3 transistors.
- Title block: title: Micro-Pico Tiny Monosynth; rev: 1.0; comment 1: creativecommons.org/licences/by/4.0; comment 2: Licence: CC by 4.0; comment 3: Author: Jordan Aceto.
- Text on the board: Quicky idea for tiny monosynth  Maybe it can fit in a Hammond 1590X? Or even an XX if the jacks are on top?.
