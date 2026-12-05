# latentred

Board `azonenberg-latentred-pdu` from https://github.com/azonenberg/latentred at `c1cb6a079957`, file `pcb/pdu/pdu.kicad_pcb`. Licence BSD-3-Clause (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/azonenberg/latentred/c1cb6a079957fdbc0d2a1e5df4a0028df8988178/pcb/pdu/README.md, https://raw.githubusercontent.com/azonenberg/latentred/c1cb6a079957fdbc0d2a1e5df4a0028df8988178/README.md.

## Description (upstream)

Project context (repository README):

Open hardware 48x 1000baseT + 2x 25G SFP28 Ethernet switch

Originally located in azonenberg/latentpacket but moved out to avoid monorepo bloat.

High level architecture:
* IBC (x1): 48V -> 12V intermediate bus converter. Not in this repo, see 
* Line card (x2): 24 10/100/1000 baseT ports, driven by two VSC8512 12-port PHYs
* Switch engine (x1): Kintex UltraScale+ FPGA (XCKU3P or 5P in FFVB676), STM32H735 (tentatively), packet buffer SRAM, 2x 25G SFP28 uplink

## Measured from the board (withhold for a description-only test)

- 4 copper layers; outline 105.0 × 47.0 mm; 46 footprints, 54 nets.
- Corpus tags: 4layer, diff-pairs, ethernet.
- Parts: ICs: 3× NCP45560IMNTWG-H, 3× INA230, AT30TS74_UDFN, TCA6424A; modules: 4× LOGO; connectors: 2× MOLEX_0039291048 [CONN_MOLEX_MINIFITJR_4POS_0039291048], CONN_IBC_MGMT_DEVICE [CONN_MOLEX_PICOBLADE_5POS_0532610571], CONN_IBC_MGMT_HOST [CONN_MOLEX_PICOBLADE_5POS_0532610571], MOLEX_0039291087 [CONN_MOLEX_MINIFITJR_8POS_0039291087], CONN_PCIE_PWR_8PIN [CONN_MOLEX_MINIFITJR_8POS_0039291087]; also 12 resistors, 12 capacitors.
- Text on the board: 12V from IBC / 12V to line card 1 / 12V to line card 2.
