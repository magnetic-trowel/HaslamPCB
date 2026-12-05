# Antmicro Debug Toolkit: FT4232H USB adapter for UART, I2C, SPI, JTAG and SWD at selectable I/O voltage

Corpus id: `antmicro-ftdi-toolkit-debug-toolkit` · Source: https://github.com/antmicro/ftdi-toolkit @ `6e39ebff19d7` (Apache-2.0) · Evidence: rich

## 1. Goal
A small USB adapter for hardware bring-up and debugging, used by engineers on the bench [S]. An FTDI FT2232H/FT4232H
exposes its programmable I/O on 2.54 mm headers so one stick provides two UARTs with optional flow control, an I2C
initiator, an SPI initiator, and OpenOCD-compatible JTAG and SWD [S]. Every interface works at a selectable I/O
voltage of 5.0, 3.3 or 1.8 V, with JTAG/SWD also on a fixed 3.3 V port [S]. Success: correct level translation at
all three voltages and reliable operation with OpenOCD [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB-C | bidirectional + power | FT4232H USB, 5 V supply | USB 2.0 HS 480 Mb/s, 90 Ω | USB-C | [S/B] |
| UART ×2 | bidirectional | TXD/RXD/RTS/CTS | 5.0/3.3/1.8 V selectable | 2.54 mm headers | [S] |
| I2C | bidirectional | initiator | 5.0/3.3/1.8 V | header | [S] |
| SPI | out/in | initiator | 5.0/3.3/1.8 V | header (silk SPI/SWD) | [S/B] |
| JTAG | bidirectional | OpenOCD | selectable or fixed 3.3 V | 2x5 1.27 mm and 2.54 mm headers | [S/B] |
| SWD | bidirectional | OpenOCD | selectable or fixed 3.3 V | header | [S] |
| I/O voltage select | in | jumper | 5.0/3.3/1.8 V | 1x3 jumpers | [S/B] |

## 3. Power
- USB 5 V (+5V) [B]; TLV70033 LDO to +3V3 and TLV70018 LDO to +1V8 [B]; FT4232H core from its internal regulator
  (VREGOUT, VPHY, VPLL filtered) [B].
- Selected I/O rail (VCCIOA/VCCIOB/JTAG_VCC) chosen by jumper from 5 V, 3.3 V or 1.8 V [B/I].
- Load: < 100 mA plus target I/O [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Bridge IC | FT2232H or FT4232H | [S] |
| REQ-2 | UART | 2 independent channels, optional flow control | [S] |
| REQ-3 | I2C, SPI initiators | yes | [S] |
| REQ-4 | JTAG and SWD, OpenOCD-compliant | yes | [S] |
| REQ-5 | Selectable I/O voltage | 5.0, 3.3, 1.8 V; plus fixed 3.3 V JTAG/SWD | [S] |
| REQ-6 | Header pitch | 2.54 mm goldpin | [S] |

## 5. What we care about (in priority order)
1. Level translation: SN74LVC1T45/74LVC2T45 direction-controlled translators, TXB0104 auto-direction, NTS0302 for
   open-drain I2C; correct direction control and pull-ups per bus [B/I].
2. USB 2.0 high-speed pair (90 Ω, short, matched) from USB-C to the FT4232H [B/I].
3. FT4232H analog supplies (VPHY, VPLL) filtering and 12 MHz oscillator next to the chip [B/I].
4. Signal integrity of JTAG/SPI at up to 30 MHz (MPSSE) with series resistors at the translators [I].
5. ESD on the exposed headers [I].

## 6. Constraints
- Small stick form factor with USB-C at one end and headers at the other [I].
- KiCad 7 [S].

## 7. Parts
- Required or named by the source: FT2232H/FT4232H [S].
- Used by the reference board (free to change): FT4232H VQFN, SN74LVC1T45 ×4, 74LVC2T45 ×4, TXB0104, NTS0302,
  TS5A3359 ×2 analog switches, 74HC00, TLV70033, TLV70018, 12 MHz oscillator, GCT USB4105 [B].

## 8. Open questions and assumptions
- Current available on the I/O voltage pin to power a target [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 52.96 × 20.07 mm, 130 footprints, 110 nets; 40 resistors, 36 capacitors, 2 inductors, 4 diodes,
7 transistors; rev 1.3.7; silk "Debug Toolkit", "SPI/SWD" [B].
