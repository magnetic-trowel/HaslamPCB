# Bus Pirate 5 (REV2b main board): RP2040 universal serial-protocol tool

Corpus id: `dangerousprototypes-buspirate5-hardware-6-rev2b` · Source: https://github.com/DangerousPrototypes/BusPirate5-hardware @ `acb9cd667ce6` (MIT) · Evidence: rich

## 1. Goal
A hand-held, USB-connected tool that lets hackers talk to unknown chips over common serial protocols (1-Wire, I2C,
SPI, UART, MIDI, serial LEDs) from a VT100 terminal, showing each pin's voltage live on a colour LCD [S]. Success: eight
I/O pins work at any logic level from 1.2 to 5 V, the programmable supply delivers 1-5 V with a current limit and
survives faults, and the voltage readings are accurate [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB-C | bidirectional | power and USB CDC/MSC | USB 2.0 FS, 90 Ω, 5 V | HRO TYPE-C-31-M-12 | [S/B] |
| I/O header (BPIO0-7 + VOUT + GND) | bidirectional | 8 buffered I/O, programmable supply output | 1.2-5 V logic; VOUT 1-5 V, 0-500 mA | 1x10 2.54 mm and 1x9 JST SH | [S/B] |
| LCD | out | 240×320 IPS colour display | SPI | 2.0 in TFT module (QT200H1201) on board | [S/B] |
| RGB LEDs | out | 16-18 SK6812 | 5 V serial LED | on board | [S] |
| Button | in | single user button | — | — | [S] |

## 3. Power
- From USB 5 V [S]. ME6211 3.3 V LDO for logic, RP2040 1.1 V core [B].
- Programmable supply: adjustable regulator (AP2127) set by MCU through VREG_ADJ, 1-5 V output with 0-500 mA
  current limit set by CURRENT_ADJ, current sense, resettable fuse and protection [S/B].
- I/O buffers (74LVC1T45 ×8) powered from VOUT so the pins follow the target voltage [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | MCU | RP2040, 128 Mbit program flash | [S] |
| REQ-2 | I/O | 8 pins, 1.2-5 V, optional 10 k pull-ups, analog measurement on each | [S] |
| REQ-3 | Power supply out | 1-5 V, 0-500 mA limit, current sense, resettable fuse, protection | [S] |
| REQ-4 | Storage | 1 Gbit NAND, appears as USB drive | [S] |
| REQ-5 | Display | 240×320 IPS colour LCD | [S] |
| REQ-6 | LEDs / button | 16+ SK6812 RGB, one button | [S] |

## 5. What we care about (in priority order)
1. Analog measurement: each I/O voltage reaches the ADC through a CD4067 mux and op-amp buffers; accuracy of tens of
   mV needs quiet references and short high-impedance nodes away from the LED data and SPI clocks [S/B/I].
2. Programmable supply and current limit: regulator, sense resistor and comparator loop (GS3xx op-amps); sense lines
   Kelvin-connected; fuse and protection on the output [S/B/I].
3. I/O protection: pins see user mistakes (over-voltage, shorts); series resistors and clamps at the header [I].
4. RGB LED power: up to ~1 A at full white for 16+ LEDs from USB 5 V; decoupling per LED [I].
5. QSPI flash (~133 MHz) short and matched; USB pair 90 Ω [I].

## 6. Constraints
- Board designed for an enclosure, with a v-groove break-off section [B]; display mounts on the board [S/I].

## 7. Parts
- Required or named by the source: RP2040, 128 Mbit flash, 1 Gbit NAND, 240×320 IPS LCD, SK6812 LEDs [S].
- Used by the reference board (free to change): 8× 74LVC1T45, 74LVC8T245, 74HCT245, CD4067, LMV321, GS324/GS321/
  GSV331 op-amps, AP2127, ME6211, W25Q128JV, MT29F1G01 SPI NAND, 12 MHz crystal, QT200H1201 2.0 in TFT [B].

## 8. Open questions and assumptions
- Accuracy target of voltage and current readings [A].
- Protection level on I/O pins (max tolerated voltage) [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 60.46 × 60.02 mm, 227 footprints, 202 nets; 60 resistors, 83 capacitors, 1 inductor, 27 diodes,
13 transistors; silk "v-groove cut here" [B].
