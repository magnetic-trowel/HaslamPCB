# 24-port non-PoE 10/100/1000baseT QSGMII line card

Board `azonenberg-latentred-linecard` from https://github.com/azonenberg/latentred at `c1cb6a079957`, file `pcb/linecard/linecard.kicad_pcb`. Licence BSD-3-Clause (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/azonenberg/latentred/c1cb6a079957fdbc0d2a1e5df4a0028df8988178/pcb/linecard/README.md, https://raw.githubusercontent.com/azonenberg/latentred/c1cb6a079957fdbc0d2a1e5df4a0028df8988178/README.md.

## Description (upstream)

Input: 12V at 1.25A max, fused at 3A to be conservative.

Expect ~15W max power consumption, less under typical operation

Needs:
* VDD (1.0V): 1.15A per PHY, 2.3A total
* VDD_A (1.0V): 180 mA per PHY, 360 mA total
* VDD_AH (2.5V): 1.37A per PHY, 2.74A total
* VDD_AL (1.0V): 190 mA per PHY, 380 total
* VDD_IO (2.5V): 60 mA per PHY, 120 mA total
* VDD_VS (1.0V): 90 mA per PHY, 180 mA total
* Plus a 3.3V standby rail for the management MCU

I2C address map:
* 0x80: INA230 on 3V3
* 0x82: INA230 on 2V5
* 0x84: INA230 on 1V0
* 0x86: INA230 on 1V0_2
* 0x90: AT30TS74 near PHY 0
* 0x92: AT30ST74 near PHY 1
* 0x94: AT30TS74 near power supply

Project context (repository README):

Open hardware 48x 1000baseT + 2x 25G SFP28 Ethernet switch

Originally located in azonenberg/latentpacket but moved out to avoid monorepo bloat.

High level architecture:
* IBC (x1): 48V -> 12V intermediate bus converter. Not in this repo, see 
* Line card (x2): 24 10/100/1000 baseT ports, driven by two VSC8512 12-port PHYs
* Switch engine (x1): Kintex UltraScale+ FPGA (XCKU3P or 5P in FFVB676), STM32H735 (tentatively), packet buffer SRAM, 2x 25G SFP28 uplink

## Measured from the board (withhold for a description-only test)

- 6 copper layers; outline 185.0 × 93.0 mm; 621 footprints, 791 nets.
- Corpus tags: 6plus, bga, diff-pairs, ethernet, pcie, rf.
- Parts: ICs: 48× ESD224DQAR, 4× MYMGK00504ERSR, 4× INA230, 3× AT30TS74_UDFN, 2× VSC8512, STM32L431-QFN48; modules: 8× SCREWHOLE, 2× 960-27-12-D-AB-0, WEEE, LONGTHING, OSHW; timing: 2× SIT9121AC-2B2-33E125.000000; connectors: 4× SMPM [CONN_SMPM_AMPHENOL_C925-197J-51PT], 3× LPJT476156AENL [CONN_LINKPP_LPJT476156AENL], 2× XILINX_JTAG [XILINX_JTAG_PTH_MOLEX_0878311420], 2× ARF6-08-S-D-A-K-TR [CONN_SAMTEC_ARF6-08-S-D-A-K-TR], CORTEX_DEBUG_ETM [CONN_HEADER_1.27MM_2x10_SMT_SAMTEC_FTSH-110-01-L-DV-K], CONN_ATX12V [CONN_MOLEX_MINIFITJR_4POS_0039291048], 0532611071 [CONN_MOLEX_PICOBLADE_10POS_0532611071]; switches: 2× SWITCH [SWITCH_RAFI_MICON_5]; also 101 resistors, 392 capacitors, 8 inductors, 3 leds.
- Text on the board: SUPER DEBUG / PHY 1 JTAG LVCMOS25.
