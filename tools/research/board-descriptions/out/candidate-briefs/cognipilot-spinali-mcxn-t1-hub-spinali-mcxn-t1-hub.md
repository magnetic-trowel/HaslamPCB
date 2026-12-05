# MR-MCXN-T1 Hub

Board `cognipilot-spinali-mcxn-t1-hub-spinali-mcxn-t1-hub` from https://github.com/CogniPilot/spinali_mcxn_t1_hub at `bbca5e358bdb`, file `kicad/spinali_mcxn_t1_hub.kicad_pcb`. Licence Apache-2.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/CogniPilot/spinali_mcxn_t1_hub/bbca5e358bdb747910c77dafe650c125d059a778/README.md.

## Description (upstream)

> [!NOTE]
> An MCXN947 based multi-purpose base board with a modular board-to-board connector interface. 
> The base board is supplied with the following features:
> - 3S-12S supply voltage
> - 100BASE-T1 Ethernet
> - 2x CAN
> - IMU (TDK InvenSense ICM-45686)
> - Magnetometer (Bosch BMM350)
> - Barometer (Bosch BMP581)
> - USB
> - 10-pin debug connector (Pixhawk standard)
> - Addressable RGB LED

> [!TIP]
> Possible use-cases for add-on boards:
> Camera, Microphone, Audio, SDIO, Mikrobus, Display, ADC, IO
> Please see the associated add-on boards here.

MR-MCXN-T1 Top view | MR-MCXN-T1 Bottom view

> [!NOTE]
> Designed with KiCAD
> All JST-GH connector pinouts follows the DS-009 Connector Standard.

> [!NOTE]
> If desiring to contribute please open all PRs here.

Board overview:
All pin data below comes from the KiCad design files in this repository.

Each card shows, per pin, the function, the net name in the schematic and the MCU pad
the signal ends up on. Parts in between, such as the CAN transceivers and the Ethernet PHY, are
shown too. Pin 1 is the square pad.

Bottom side: J1 VIN + T1 · J2 USB · J5 DEBUG · J13 RTC_BAT · SW1 ISP.

Bottom side, with the power and Ethernet connector, USB, debug port and the bottom CAN connectors:

New in the current revision, bottom right corner (the photo shows the old revision): J13 RTC_BAT.

Connector index:
Ref | Function | Connector | Details
Hub J1 VIN + T1 | Battery input 3S to 12S and 100BASE-T1 Ethernet on one cable | Molex Micro-Lock Plus 1x4 (505578-0421), 1.25 mm, side entry | 
Hub J2 USB | USB 2.0 high-speed device port | USB Type-C receptacle (USB4105-GF-A) | On USB1 of the MCXN947 (high speed). The board is always a USB device (CC pull-downs). VBUS powers the board through load switch U2 when no battery is connected. With SW1 held at power up the boot ROM listens here for ISP programming.
Hub J3 CAN0 | CAN FD bus 0 (TJA1462), two connectors in parallel | JST-GH 1x4, J3 on the bottom side and J4 on the top side | 
Hub J5 DEBUG | SWD, JTAG and console, DS-009 debug full layout | JST-SH 1x10 | 
Hub J6 CAN1 | CAN FD bus 1 (TJA1462), two connectors in parallel | JST-GH 1x4, J6 on the bottom side and J7 on the top side | 
Hub J8 B2B POWER + IO | Add-on board connector 1: power rails and FlexComm, I3C, analog and trace pins | Hirose DF40 50-pin header, 0.4 mm pitch, 3.0 mm stack (DF40TC(3.0)-50DP-0.4V) | 
Hub J9 B2B SDHC + IO | Add-on board connector 2: SDHC or FlexComm 9, SmartDMA or FlexComm 6/7, and more FlexComm pins | Hirose DF40 50-pin header, 0.4 mm pitch, 3.0 mm stack (DF40TC(3.0)-50DP-0.4V) | 
Hub J13 RTC_BAT | Backup battery for the RTC | JST-SH 1x2, side entry | 
Hub RGB LED CHAIN | Output of the on-board RGB LED, solder pads | Three pads marked CKO, SDO and G next to U14, 5 V logic |

Hub J8 B2B POWER + IO:
Together with J9 this is the interface for the add-on boards (camera, audio, SDIO, mikroBUS, display, ADC, IO). Odd pins are one row, even pins the other, pin 1 at the cut corner. Limits from the schematic: 300 mA per pin, 5 V rail 1 A, 3.3 V rail 500 mA, 1.8 V rail 200 mA. Pin 11 is the RTC backup supply, shared with J13. The FlexComm blocks (FC2, FC4, FC6) can each be a UART, SPI or I2C. The grey chips list the other functions of each pad.

> [!TIP]
> The add-on board designs are in the spinali_mcxn_t1_shields repository, linked from the main README.

Hub other connectors:
Ref | Function | Connector | Notes
J2 USB | USB 2.0 high-speed device port | USB Type-C receptacle (USB4105-GF-A) | On USB1 of the MCXN947 (high speed). The board is always a USB device (CC pull-downs). VBUS powers the board through load switch U2 when no battery is connected. With SW1 held at power up the boot ROM listens here for ISP programming.

## Measured from the board (withhold for a description-only test)

- 6 copper layers; outline 36.5 × 46.0 mm; 213 footprints, 247 nets.
- Corpus tags: 6plus, bga, diff-pairs, ethernet, pcie, usb2.
- Parts: ICs: 2× NX5P3363UKZ, 2× TJA1462ATK, LM74700, MPM3811GG-Z, MIC5504-1.8YMT, MCXN947VDFT, ICM-45686, BMP581, LM5160DNTJ, SK9822-EC20, TJA1103AHN, PCMF1USB3SZ; timing: 32.768kHz, 24MHz, 25MHz; connectors: 2× DF40TC(3.0)-50DP-0.4V(51) [DF40TC(3.0], CAN1B [JST_GH_SM04B-GHS-TB_1x04-1MP_P1.25mm_Horizontal], SDO [SolderWirePad_1x01_SMD_1x2mm], CAN0B [JST_GH_SM04B-GHS-TB_1x04-1MP_P1.25mm_Horizontal], GND [SolderWirePad_1x01_SMD_1x2mm], CKO [SolderWirePad_1x01_SMD_1x2mm], Debug [JST_SH_SM10B-SRSS-TB_1x10-1MP_P1.00mm_Horizontal], CAN0A [JST_GH_SM04B-GHS-TB_1x04-1MP_P1.25mm_Horizontal], RTC_BAT [JST_SH_SM02B-SRSS-TB_1x02-1MP_P1.00mm_Horizontal], CAN1A [JST_GH_SM04B-GHS-TB_1x04-1MP_P1.25mm_Horizontal]; switches: ISP [NanoTxxxAS]; also 52 resistors, 95 capacitors, 10 inductors, 9 diodes, 6 leds, 2 transistors.
- Text on the board: Rev ${BOARD_REV}.
