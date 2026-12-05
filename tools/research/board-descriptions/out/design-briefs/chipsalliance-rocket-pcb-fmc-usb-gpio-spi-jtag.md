# FMC_BASIC_PERI: FPGA mezzanine card with JTAG, UART, GPIO, USB, SD, SPI-flash socket and I3C sensor for SoC prototyping

Corpus id: `chipsalliance-rocket-pcb-fmc-usb-gpio-spi-jtag` · Source: https://github.com/chipsalliance/rocket-pcb @ `471499206711` (Apache-2.0) · Evidence: partial

## 1. Goal
An FMC (VITA 57.1) mezzanine card that plugs into an FPGA development board (such as the project's XCVU13P board) and
exposes the basic peripherals a prototyped SoC needs: JTAG, UART, GPIO, USB, I3C and similar [S]. Engineers use it to
verify an SoC's peripheral controllers on FPGA before tape-out [S]. The card carries an IPMI FRU EEPROM so the carrier
can identify it and set its I/O bank voltage [S]. Success: every peripheral works at the carrier's VADJ I/O voltage,
level translation is correct, and the FRU is readable [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| FMC connector | bidirectional | FPGA I/O at VADJ, 3.3 V / 12 V supplies, I2C for FRU | VADJ 1.2-3.3 V (set by carrier) | Samtec FMC connector (ASP-134604-01) | [S/B] |
| USB-C (2) | bidirectional | USB-UART bridge (CH9102F) and a USB 2.0 port to the FPGA via USB PHY/switch | 12/480 Mbit/s, 90 Ω | 2 × USB-C | [B/I] |
| JTAG | bidirectional | debug of the soft SoC | up to tens of MHz | 20-pin 2.54 mm IDC | [B] |
| PMOD (2) | bidirectional | GPIO | 3.3 V | 2 × 2×6 PMOD sockets | [B] |
| microSD | bidirectional | SD card | 3.3 V | microSD socket | [B] |
| SPI flash socket | bidirectional | removable SOIC-8 SPI flash | 3.3 V | SOIC test socket | [B] |
| I3C target | bidirectional | MMC5603 magnetometer on I3C/I2C | 1.8-3.3 V | on board | [S/B] |
| User I/O | in/out | 5 buttons, 4-way DIP switch, 17 LEDs | — | — | [B] |

## 3. Power
- From the FMC connector (3P3V, 12P0V, VADJ) [I].
- MT2492 buck (~2 A, ~600 kHz; confirm) for a local rail, likely 3.3 V or 1.8 V from 12 V [B/I].
- ESD protection (TPD4E02B04) on USB and external connectors [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Form factor | FMC mezzanine card | [S] |
| REQ-2 | Peripherals | JTAG, UART, GPIO, USB, I3C | [S] |
| REQ-3 | FRU EEPROM | M24C02 with IPMI FRU data, WP pin accessible for programming | [S] |

## 5. What we care about (in priority order)
1. Level translation between FPGA VADJ and peripheral voltages: eight TXS02612 translators and LVC1T45 buffers must
   sit on the right supply domains [B/I].
2. USB 2.0 pairs at 90 Ω from USB-C to the bridge/PHY, ESD at the connector [I].
3. FMC connector breakout: fine-pitch 1.27 mm array, signals referenced to continuous ground [I].
4. Buck converter switching away from the magnetometer (magnetic fields from the inductor disturb it) [I].

## 6. Constraints
- FMC (VITA 57.1) mechanical outline and connector position fixed by the standard [S/I].
- Designed in KiCad 10 [S].

## 7. Parts
- Required or named by the source: M24C02 FRU EEPROM [S].
- Used by the reference board (free to change): 8 × TXS02612, 2 × 74LVC1T45, CH9102F USB-UART, STUSB03E, MMC5603NJ
  magnetometer, MT2492 buck, 4 × TPD4E02B04 ESD, Molex USB-C, Molex microSD, Lotes SOIC socket, Samtec FMC connector [B].

## 8. Open questions and assumptions
- FMC variant (LPC vs HPC) and VADJ range supported [A].
- Function of the STUSB03E (USB transceiver for the FPGA USB controller) [A].

## 9. Reference board (withhold for a description-only test)
6 copper layers, 76.5 × 69.0 mm, 146 footprints, 282 nets; 54 resistors, 31 capacitors, 1 inductor, 17 LEDs [B].
