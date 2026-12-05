# FMC_BASIC_PERI

Board `chipsalliance-rocket-pcb-fmc-usb-gpio-spi-jtag` from https://github.com/chipsalliance/rocket-pcb at `471499206711`, file `fmc_basic_peripheral/fmc_usb_gpio_spi_jtag.kicad_pcb`. Licence Apache-2.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/chipsalliance/rocket-pcb/4714992067119424dbea621090cd0a6cf05b6eec/fmc_basic_peripheral/README.md, https://raw.githubusercontent.com/chipsalliance/rocket-pcb/4714992067119424dbea621090cd0a6cf05b6eec/README.md.

## Description (upstream)

The basic peripherals of the FPGA mezzanine card, including JTAG, UART, GPIO,
USB, I3C, etc., can be used for prototype verification of the basic peripherals
of the SoC.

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

- 6 copper layers; outline 76.5 × 69.0 mm; 146 footprints, 282 nets.
- Corpus tags: 6plus, kicad10-format, usb2, usb3.
- Parts: ICs: 8× TXS02612RTWR, 4× TPD4E02B04DQA, 2× AIP74LVC1T45GB236TR, MT2492, MMC5603NJ, STUSB03EQR, M24C02-FMN, CH9102F; connectors: 2× PM2.54-2x6 [PinSocket_2x06_P2.54mm_Vertical_PMOD], 2× USB_C_Receptacle [USB_C_Receptacle_Molex_105450-0101], ACA-SPI-004-K02 [SOIC-Socket_LOTES_ACA-SPI-004_2x04_P1.27mm], Micro_SD_Card_Det2 [microSD_HC_Molex_104031-0811], Conn_JTAG_20 [IDC-Header_2x10_P2.54mm_Vertical], SAMTEC_ASP-134604-01 [Samtec_FMC_ASP-134604-01_4x40_P1.27mm]; switches: 5× TL3342F160QG [SW_SPST_TL3342], DSHP04TSGET [SW_DIP_SPSTx04_Slide_KingTek_DSHP04TS_W7.62mm_P1.27mm]; also 54 resistors, 31 capacitors, 1 inductors, 17 leds.
- Text on the board: FMC_BASIC_PERI Rev: ${REVISION} 6buE6ZSQ.
