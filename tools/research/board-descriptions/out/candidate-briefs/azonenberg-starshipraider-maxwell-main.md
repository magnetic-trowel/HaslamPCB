# Intro

Board `azonenberg-starshipraider-maxwell-main` from https://github.com/azonenberg/starshipraider at `93b2d0d19ce3`, file `boards/MAXWELL/maxwell-main/maxwell-main.kicad_pcb`. Licence BSD-3-Clause (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/azonenberg/starshipraider/93b2d0d19ce35fa745e3cf6889a3ea70b23e41a1/README.md.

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

- 8 copper layers; outline 280.0 × 195.0 mm; 997 footprints, 918 nets.
- Corpus tags: 6plus, bga, ddr, diff-pairs, ethernet, legacy-format, mixed-signal, pcie, rf.
- Parts: ICs: 24× INA233, 12× NCP45525IMNTWG-H, 6× OKL-T/3-W12P-C, 5× RCLAMP0542T, 5× SY56017R, 4× AT30TS74_UDFN, 4× ADCMP582, 3× IAF12020A007V-003-R, 2× LMH7322, 2× RT9088A, 2× S25FL128LAGNFV010, XC7K160T-2FFG676C; timing: ECS-.327-7-16-C-TR, 565BAA100M000ABG; connectors: 12× CONN_SFF8087 [CONN_SFF8087_MOLEX_75783-0140], 7× 901-10511-3 [CONN_SMA_EDGE_AMPHENOL_901_10511_3], 4× PCFAN_4WIRE [CONN_MOLEX_KK_22-23-2041], 3× XILINX_JTAG [XILINX_JTAG_PTH_MOLEX_0878311420], CONN_QSFP_HOST [CONN_QSFP+_TE_2110819-1], MOP-TFT480116-38G-BLH-TPC_HM_DISPLAY [CONN_FFC_0.5MM_1x40_H125755CT-ND], BEL_FUSE_0826-1G1T-23-F [CONN_BELFUSE_0826_1G1T_23_F], QSFP_CAGE [CONN_QSFP_CAGE_TE_2110487-1], Conn_01x02 [CONN_HEADER_2.54MM_1x2], VES180_MINIFITJR [CONN_MOLEX_MINIFITJR_39-30-1080]; switches: SW_Push [SWITCH_RAFI_MICON_5], SW_SPST [CONN_HEADER_2.54MM_1x2]; also 252 resistors, 443 capacitors, 4 inductors, 31 diodes, 4 leds, 6 transistors.
- Text on the board: MAXWELL v0.1 Antikernel Labs A. Zonenberg 2020-08-04 / KINTEX JTAG / TODO: impedance tweaks on QSFP footprint / MCU RESET / STM32 JTAG / REF OUT- / HOLD OVER / TODO: impedance tweaks on SMA center pins / INIT_B / GTX_1V8.
