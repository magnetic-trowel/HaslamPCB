# latentred

Board `azonenberg-latentred-switch-engine` from https://github.com/azonenberg/latentred at `c1cb6a079957`, file `pcb/switch-engine/switch-engine.kicad_pcb`. Licence BSD-3-Clause (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/azonenberg/latentred/c1cb6a079957fdbc0d2a1e5df4a0028df8988178/README.md.

## Description (upstream)

High level architecture:
* IBC (x1): 48V -> 12V intermediate bus converter. Not in this repo, see 
* Line card (x2): 24 10/100/1000 baseT ports, driven by two VSC8512 12-port PHYs
* Switch engine (x1): Kintex UltraScale+ FPGA (XCKU3P or 5P in FFVB676), STM32H735 (tentatively), packet buffer SRAM, 2x 25G SFP28 uplink

Open hardware 48x 1000baseT + 2x 25G SFP28 Ethernet switch

Originally located in azonenberg/latentpacket but moved out to avoid monorepo bloat.

High level architecture:
* IBC (x1): 48V -> 12V intermediate bus converter. Not in this repo, see 
* Line card (x2): 24 10/100/1000 baseT ports, driven by two VSC8512 12-port PHYs
* Switch engine (x1): Kintex UltraScale+ FPGA (XCKU3P or 5P in FFVB676), STM32H735 (tentatively), packet buffer SRAM, 2x 25G SFP28 uplink

## Measured from the board (withhold for a description-only test)

- 10 copper layers; outline 151.0 × 111.0 mm; 369 footprints, 681 nets.
- Corpus tags: 6plus, bga, ddr, diff-pairs, ethernet, mipi, pcie, rf.
- Parts: ICs: 7× 74LVC1T45, 2× MYMGK00504ERSR, 2× MYMGK1R812ERSR, 2× ESD224DQAR, AT24MAC402, MYMGK00506ERSR, STM32L431-QFN48, ADM3101E_QFN, ADP1740ACPZ-1.8-R7, STM32H735-UFBGA176-25, MT25QU256ABA8E12-0AUT, XCKU5P-2FFVB676I; modules: 4× SCREWHOLE, 3× LOGO, 960-27-23-D-AB-0, FAN; timing: 3× SIT9121AI-2BF-XXS156.250000G, 2× ECS-1612MV-250-CN; connectors: 6× ARF6-08-S-D-A-K-TR [CONN_SAMTEC_ARF6-08-S-D-A-K-TR], 3× CONN_01X10 [CONN_MOLEX_PICOBLADE_10POS_0532611071], 2× CORTEX_DEBUG_ETM [CONN_HEADER_1.27MM_2x10_SMT_SAMTEC_FTSH-110-01-L-DV-K], 2× SMPM [CONN_SMPM_AMPHENOL_C925-197J-51PT], 2× FAN_01 [CONN_MOLEX_KK_0470531000], 2× PMOD_HOST [CONN_HEADER_2.54MM_2x6_RA_PMOD_HOST], CONN_PCIE_PWR_8PIN [CONN_MOLEX_MINIFITJR_8POS_0039291087], RJ45 [CONN_RJ45_BELSTEWART_SS-7188S-A-PG4-1-BA-xx], CONN_01X03 [CONN_HEADER_2.54MM_1x3], XILINX_JTAG [XILINX_JTAG_PTH_MOLEX_0878311420]; switches: 2× SWITCH [SWITCH_RAFI_MICON_5]; also 93 resistors, 159 capacitors, 1 inductors, 4 diodes, 10 leds, 1 transistors.
- Text on the board: FPGA PMOD / MCU LED2 / FPGA LED1 / LATENTRED Switch Engine A. Zonenberg v0.1 / 2025-06-30 / LINE CARD 0 MGMT / SPARE GTY / SUPER UART / GTY_VCC / Chassis lip.
