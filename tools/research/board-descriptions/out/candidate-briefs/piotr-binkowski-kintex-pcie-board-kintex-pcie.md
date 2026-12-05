# Kintex 7 PCIe board

Board `piotr-binkowski-kintex-pcie-board-kintex-pcie` from https://github.com/piotr-binkowski/kintex-pcie-board at `056792c009a8`, file `kintex-pcie.kicad_pcb`. Licence Apache-2.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/piotr-binkowski/kintex-pcie-board/056792c009a8920d4ef11e76ba3284ee58376078/README.md.

## Description (upstream)

This repository contains KiCad 6 project of XC7K160T-based PCIe/Transceiver test board.

Features:

* 8 GTX channels via PCIe x8 edge connector
* GTX clocking with PCIe clock or onboard 125MHz oscillator
* 2 TX and 2 RX LVDS lanes on J3 and J4
* 8-bit DDR2 memory interface
* QSPI configuration flash

Notes:

* Before board becomes operational the DC-DC converter MPM54304 must be programmed with correct feedback voltages:
 * 1.8V on channel 1
 * 1.1V with 1/3 FB divider enabled and overvoltage protection disabled on channel 2
 * 1.0V on channel 3
 * 1.2V on channel 4

## Measured from the board (withhold for a description-only test)

- 8 copper layers; outline 72.5 × 75.2 mm; 166 footprints, 546 nets.
- Corpus tags: 6plus, bga, ddr, diff-pairs, fpga, pcie.
- Parts: ICs: 2× TPD4E02B04DQAR, 2× OB3225125MLDB6SI-00, XC7K160T-FFG676, MPM54304GMN-0000, W25Q128JVS, MPM3683GQN-7-P, MT47H64M8SH; connectors: B2B_RX [PinSocket_1x04_P2.54mm_Vertical], B2B_TX [PinSocket_1x04_P2.54mm_Vertical], UART [PinHeader_1x03_P2.54mm_Vertical], Bus_PCI_Express_x8 [BUS_PCIexpress_x8], 1V_EN [PinHeader_1x02_P2.54mm_Vertical], I2C_LINK [PinHeader_2x02_P2.54mm_Vertical]; also 33 resistors, 90 capacitors, 12 leds, 3 transistors.
