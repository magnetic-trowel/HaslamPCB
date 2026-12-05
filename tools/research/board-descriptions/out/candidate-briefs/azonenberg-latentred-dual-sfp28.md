# latentred

Board `azonenberg-latentred-dual-sfp28` from https://github.com/azonenberg/latentred at `c1cb6a079957`, file `pcb/dual-sfp28/dual-sfp28.kicad_pcb`. Licence BSD-3-Clause (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/azonenberg/latentred/c1cb6a079957fdbc0d2a1e5df4a0028df8988178/README.md.

## Description (upstream)

Open hardware 48x 1000baseT + 2x 25G SFP28 Ethernet switch

Originally located in azonenberg/latentpacket but moved out to avoid monorepo bloat.

High level architecture:
* IBC (x1): 48V -> 12V intermediate bus converter. Not in this repo, see 
* Line card (x2): 24 10/100/1000 baseT ports, driven by two VSC8512 12-port PHYs
* Switch engine (x1): Kintex UltraScale+ FPGA (XCKU3P or 5P in FFVB676), STM32H735 (tentatively), packet buffer SRAM, 2x 25G SFP28 uplink

## Measured from the board (withhold for a description-only test)

- 4 copper layers; outline 89.0 × 19.5 mm; 50 footprints, 65 nets.
- Corpus tags: 4layer, diff-pairs, ethernet.
- Parts: ICs: TCA6424A; modules: 3× LOGO; connectors: CONN_SFP_HOST_DUAL [CONN_ZSFP_DUAL_MOLEX_1712241011], ARF6-08-S-D-A-K-TR [CONN_SAMTEC_ARF6-08-S-D-A-K-TR], CONN_01X10 [CONN_MOLEX_PICOBLADE_10POS_0532611071], SCREWHOLE [MECHANICAL_CLEARANCEHOLE_4_40]; also 20 resistors, 14 capacitors, 4 inductors, 4 leds.
- Text on the board: LATENTRED ARF6 to dual SFP28 A. Zonenberg / v0.1 2025-05-31.
