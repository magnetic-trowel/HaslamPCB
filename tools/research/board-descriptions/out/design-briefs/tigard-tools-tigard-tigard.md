# Tigard: FT2232H multi-protocol hardware-hacking interface with switchable target voltage

Corpus id: `tigard-tools-tigard-tigard` · Source: https://github.com/tigard-tools/tigard @ `0dd58e710374` (CC-BY-SA-4.0) · Evidence: rich

## 1. Goal
A USB tool for hardware hackers and embedded developers that connects a PC to target devices over UART, SPI, I2C,
JTAG, SWD, iCE40 programming and AVR ISP, built to be plugged into many different targets rather than adapted to one
[S]. It must work as-is with existing FTDI x232H tools (serial drivers, OpenOCD, flashrom, pyftdi, iceprog, avrdude)
[S]. Success: both FT2232H ports usable at once (one dedicated UART, one shared MPSSE port), signals translated to any
target level from 1.8 to 5.5 V, and safe to plug into powered or unpowered targets [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB | both | host link + 5 V | USB 2.0 HS 480 Mbit/s, 90 Ω | USB-C (USB 2.0) | [S/B] |
| UART | both | port A: TX, RX, RTS, CTS, DTR, DSR, DCD, VTGT, GND | 1.8-5.5 V | 1x9 0.1 in header | [S/B] |
| JTAG | both | port B: TCK/TDI/TDO/TMS/SRST (or I2C SCL/SDA) | 1.8-5.5 V; up to 30 MHz MPSSE clock [I] | 1x9 0.1 in header | [S/B] |
| SPI | both | port B SPI, laid out like an 8-pin SOIC flash for clips | 1.8-5.5 V | 2x4 0.1 in header | [S] |
| CORTEX | both | SWD / JTAG, ARM 10-pin | 1.8-5.5 V | 2x5 1.27 mm | [S/B] |
| I2C | both | Qwiic / STEMMA QT | target level | JST SH 4-pin | [S] |
| Logic analyser | out | device-side copies of the signals | — | 2x7 1.27 mm | [S/B] |
| VTGT | both | target reference or supply | 1.8 / 3.3 / 5 V out, or sensed from target | on headers | [S] |
| Switches | in | voltage (1V8/3V3/5V/VTGT), mode (SPI-JTAG / I2C-SWD) | — | DP4T slide, DPDT slide | [S/B] |
| LEDs | out | power, VTGT, TX/RX activity | — | 5 LEDs | [S/B] |

## 3. Power
- USB VBUS 5 V; AP7365 LDOs make 3.3 V and 1.8 V (300-600 mA class [I]) for the FT2232H and as selectable target
  supply [B].
- FT2232H internal 1.8 V core regulator (VREG) with filtered VPHY and VPLL [B].
- Level-shifter reference VREF from the voltage switch: on-board 1.8/3.3/5 V driving VTGT, or VTGT from the target;
  a cuttable jumper isolates VREF from VTGT [S/B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Bridge | FTDI FT2232H, dual port, port A UART, port B shared | [S] |
| REQ-2 | Level shifting | directional, 1.8-5.5 V | [S] |
| REQ-3 | Voltage select | 1.8, 3.3, 5.0 V on-board or VTGT | [S] |
| REQ-4 | Mode select | SPI/JTAG vs I2C/SWD | [S] |
| REQ-5 | Logic analyser port | device-level signals | [S] |
| REQ-6 | Software compatibility | standard x232H drivers and tools | [S] |

## 5. What we care about (in priority order)
1. USB 2.0 high-speed pair (90 Ω) from connector to FT2232H, short, continuous reference [I].
2. 12 MHz crystal and FT2232H PLL/PHY supply filtering (VPLL, VPHY) [B/I].
3. Level-shifted target lines (2× SN74LVC8T245): fast edges to the headers with series resistors; mode switch in the
   path adds stubs [B/I].
4. Target power switching: VTGT may be driven into an unpowered target or sensed from a powered one; prevent
   back-feeding between on-board rails and target [S/I].
5. ESD exposure: every header pin is user-touched [I].

## 6. Constraints
- Compact square board meant to live in a small case ("dens") [S/B]; headers on edges for cables and clips [I].
- Pinouts of SPI (SOIC-8 clip order), CORTEX (ARM 10-pin) and I2C (Qwiic) follow common standards [S].

## 7. Parts
- Required or named by the source: FTDI FT2232H [S].
- Used by the reference board (free to change): FT2232HQ, 2× SN74LVC8T245, AP7365-33, AP7365-18, 93LC46B EEPROM,
  12 MHz crystal, C&K DPDT and ALPS DP4T slide switches, JST SH I2C [B].

## 8. Open questions and assumptions
- The packet's product-page section describes the AND!XOR DC27 badge (a different board that embedded an FT2232H);
  it was ignored for this brief [B].
- Target supply current limit [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 46.0 × 46.0 mm, 92 footprints, 85 nets; 31 resistors, 26 capacitors, 5 LEDs, 1 transistor; silk
"Set MODE switch", "Cut ISO to isolate VREF from VTGT" [B].
