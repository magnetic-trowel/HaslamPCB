# Intro

Board `azonenberg-starshipraider-akl-ad1` from https://github.com/azonenberg/starshipraider at `93b2d0d19ce3`, file `boards/probes/akl-ad1/akl-ad1.kicad_pcb`. Licence BSD-3-Clause (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/azonenberg/starshipraider/93b2d0d19ce35fa745e3cf6889a3ea70b23e41a1/README.md.

## Description (upstream)

This is the umbrella repo for a lot of my T&M projects. Some will end up in separate repos.

Boards, subsystems, etc are all named after famous electrical engineers who made major contributions to the field of test equipment design.

All instruments are planned to share the same basic platform. Generally speaking, this platform will be:

Mechanical form factor:
* 1U rackmount, depth dependent on the specific instrument.

Power:
* 48V DC power on 6-pin Molex Mini-Fit Jr connector (back left)
* Intermediate bus converter based on the trigger crossbar IBC design to produce 12V output.
* Possible changes from current design (as of 2024-03-31): switch to bigger MCU with flash space for A/B firmware images, consider swapping main DC-DC module to something with lower standby power (current IBC wastes ~3W no-load which isn't great)
* STM32L0 based power/reset sequencing supervisor with soft power on/off

Main chipset:
* STM32H7 as main processor running SCPI stack, sshd, and control plane functionality (low speed ADCs/DACs, GPIOs, etc)
* Xilinx UltraScale+ / UltraScale / 7 series FPGA as main datapath. Some instruments may have >1 FPGA.

Communications:
* KSZ9031 based 10/100/1000 baseT fallback Ethernet interface
* 10Gbase-R SFP+ / 25Gbase-R SFP28 interface for primary remote control path
* Twinlan transport, SCPI control plane socket plus bare TCP socket for binary waveform data
* 2.13" monochrome e-ink display with IP/version/status information
* RS232 console on rear panel RJ45 (Cisco pinout)

RF / signal interface:
* Front panel SMA/BNC probe ports. Number of channels dependent on PCB size.
* Rear panel SMA for 10 MHz reference in, level TBD
* May have reference out TBD
* May have PPS in/out TBD
* Rear panel trigger in/out if applicable

1. Trigger Crossbar 
Currently in progress. Not planning to make in volume, focus is on prototyping as much of the platform as possible to speed development and de-risk future projects. Prototype assembled, firmware dev in progress.

1. kup-lulz: One-off Kintex UltraScale+ test board on OSHPark 4 layers, using a sketchy reballed aliexpress FPGA. Intended as a low-risk validation for UltraScale+ based power, pcb footprint/schematic, and some RTL development. Schematic complete, fine tuning layout.

1. GROVER: Kintex UltraScale+ based 10/25G BERT. On hold until kup-lulz is brought up and working as it will essentially be a scaled-up version of the same design

1. VOLLUM (Howard Vollum, co-inventor of triggered-sweep oscilloscope)
 - No design progress yet, but can probably leverage some old frontend work. One 6 Gbps AD9213 is in inventory for a scaled down (7 series based) single channel prototype.
 - 2 GHz / 10 Gsps 12 bit oscilloscope, as many channels as I can fit in 1U
 - Per channel: 1x AD9213, frontend, XCAU25P-2FFVB676, 72-bit DDR4 LRDIMM
 - Top level: One more FPGA, details TBD, doing trigger sync and MSO channels
 - Will need to use parallel / bonded serial LVDS for waveform download since all 12 GTYs on the KU25Ps will be used for the JESD204

General:
* STARSHIPRAIDER: umbrella term for the entire project
* CLARKE (Edith Clarke, first female EE professor in USA): the original STARSHIPRAIDER project

## Measured from the board (withhold for a description-only test)

- 4 copper layers; outline 43.0 × 45.75 mm; 41 footprints, 28 nets.
- Corpus tags: 4layer, legacy-format, mixed-signal, rf.
- Parts: ICs: LMH6401, LT3042, MCP1703T-2502E/CB, TXB0104RUT, LT3093, STM32F031-QFN28; connectors: 2× BARREL [CONN_CUI_PJ-058BH_HIPWR_BARREL_NOSLOT], Conn_01x04 [CONN_HEADER_2.54MM_1x4], Conn_01x05 [CONN_HEADER_2.54MM_1x5], TESTPOINT [TESTPOINT_SMT_0.5MM], 901-10511-3 [CONN_SMA_EDGE_AMPHENOL_901_10511_3], 3211-60087 [CONN_SMPM_DUAL_AMPHENOL_3211-60087]; also 5 resistors, 19 capacitors, 2 inductors.
- Text on the board: AKL-AD1 v0.2 A. Zonenberg 2021-01-24 / SWDIO / SWCLK / -7VDC / +7VDC.
