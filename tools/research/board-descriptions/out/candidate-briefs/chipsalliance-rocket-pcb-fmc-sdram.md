# FMC_SDRAM

Board `chipsalliance-rocket-pcb-fmc-sdram` from https://github.com/chipsalliance/rocket-pcb at `471499206711`, file `fmc_sdram/fmc_sdram.kicad_pcb`. Licence Apache-2.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/chipsalliance/rocket-pcb/4714992067119424dbea621090cd0a6cf05b6eec/fmc_sdram/README.md, https://raw.githubusercontent.com/chipsalliance/rocket-pcb/4714992067119424dbea621090cd0a6cf05b6eec/README.md.

## Description (upstream)

FMC mezannine card with dual MT48LC16M16A2 SDRAM, organized as 16Mx32bit, with level shifters for VADJ.
Also includes USB to UART bridge, JTAG level shifter with ARM 20-pin JTAG header.

Preparation:
Install kicad 10, cmake, ninja, frugy.

Precautions:
When using it for the first time, it is necessary to program the IPMI FRU data
for the EEPROM so that the development board can identify the power supply
of the FMC.

Build:
If you only need to build the eeprom binary,

If you only need to generate a pdf of the schematic or pcb,

If you need to generate complete production data,

Program the FRU EEPROM:
Use a CH341A USB-to-I2C adapter (PID 1a86:5512, EPP/MEM/I2C mode) with
ch341eeprom. Wire SDA, SCL,
VCC (3.3V) and GND to the on-board M24C02, and pull WP to GND.

ch341eeprom truncates the 2 KiB bin to the 256-byte chip on write, and the
verifier passes end-to-end. To inspect the FRU contents semantically,
ch341eeprom -s 24c02 -r /tmp/dump.bin && frugy -r -d /tmp/dump.bin.

Project context (repository README):

This project includes the following sub-projects, please read the relevant
documents of sub-projects carefully before starting to use the corresponding
projects.

FPGA:
PROJECT | INTRODUCTION
FPGA_CANDELABRA | XCVU13P development board with DDR4, FMC and PCIE

FMC:
PROJECT | INTRODUCTION
FMC_BASIC_PERI | JTAG, UART, GPIO, USB, I3C FMC
FMC_SDRAM | FMC of SDRAM and JTAG

PMOD:
PROJECT | INTRODUCTION
PMOD_MICROSD | PMOD microSD card slot
PMOD_FT_LINK | FT2232HL USB JTAG and UART adapter for 3.3 V Pmod GPIO ports

## Measured from the board (withhold for a description-only test)

- 4 copper layers; outline 76.5 × 69.0 mm; 73 footprints, 214 nets.
- Corpus tags: 4layer, ddr, kicad10-format, memory, usb2.
- Parts: ICs: 4× SN74AVCH16T245GR, 2× MT48LC16M16A2P, 2× SN74AVCH2T45DCU, M24C02-FMN, TPD4E02B04DQA, TXS02612RTWR, CH343P; connectors: Conn_JTAG_20 [IDC-Header_2x10_P2.54mm_Vertical_SMD], SAMTEC_ASP-134604-01 [Samtec_FMC_ASP-134604-01_4x40_P1.27mm], TYPE-C-31-M-12 [USB_C_Receptacle_HRO_TYPE-C-31-M-12]; switches: TL3342F160QG [SW_SPST_TL3342]; also 10 resistors, 34 capacitors, 3 leds.
- Text on the board: Copper Layer Count: / Min track/spacing: / Min hole diameter:.
