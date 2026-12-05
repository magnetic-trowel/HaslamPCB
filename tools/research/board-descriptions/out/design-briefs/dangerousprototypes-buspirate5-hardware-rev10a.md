# Bus Pirate 5 (REV10a): RP2040-based universal serial interface tool with display and programmable supply

Corpus id: `dangerousprototypes-buspirate5-hardware-rev10a` · Source: https://github.com/DangerousPrototypes/BusPirate5-hardware @ `acb9cd667ce6` (MIT) · Evidence: rich

## 1. Goal
A hand-held bench tool that lets a hacker talk to an unfamiliar chip from a terminal: the user types commands over a
USB VT100 terminal and the tool drives 1-Wire, I2C, SPI, UART, MIDI or serial-LED protocols on eight buffered I/O
pins, while measuring the voltage on every pin and supplying the target from a programmable, current-limited supply
[S]. A colour LCD labels the pins and shows live voltages and supply current [S]. Success: the eight I/O work at any
target voltage from 1.2 to 5 V, the supply holds 1-5 V with a 0-500 mA limit and trips safely, and pin voltages read
correctly [S].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB-C | bidirectional / power in | VT100 terminal (CDC) and USB mass storage, 5 V power | USB 2.0 full speed | USB-C receptacle | [S/B] |
| I/O pins BPIO0-7 | bidirectional | protocol signals, analog voltage measurement, optional 10 kΩ pull-ups | 1.2-5 V, MHz-class serial | 1x10 header (8 I/O + VOUT + GND) | [S/B] |
| Programmable supply VOUT | out | target power | 1-5 V, 0-500 mA limit, current sensed, resettable fuse | on the I/O header | [S/B] |
| Auxiliary connector | bidirectional | secondary I/O / expansion | — | JST SH 9-pin | [B] |
| LCD | out | 240 × 320 IPS colour display, SPI | 3.3 V SPI | 2.0 in TFT module (QT200H1201) on board | [S/B] |
| RGB LEDs | out | 16-18 SK6812 addressable LEDs | 5 V/3.3 V serial | on board | [S] |
| Button | in | single user button | — | tactile switch | [S] |

## 3. Power
- 5 V from USB-C VBUS; ME6211 3.3 V LDO for logic [B].
- Programmable target supply: AP2127 adjustable LDO whose set point (VREG_ADJ) comes from the MCU via a DAC/PWM and
  op-amp, 1-5 V out [S/B/I]; current sensed by a shunt + LMV321 amplifier (CURRENT_SENSE) and compared by LMV331 for a
  firmware-adjustable 0-500 mA trip that latches the supply off (CURRENT_EN, CURRENT_RESET) [S/B]; PPTC resettable fuse
  and protection diodes [S].
- The RP2040 core 1.1 V comes from its internal LDO [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | MCU | Raspberry Pi RP2040 with 128 Mbit program flash | [S] |
| REQ-2 | I/O | 8 pins, 1.2-5 V, analog measurement, optional 10 kΩ pull-ups | [S] |
| REQ-3 | Target supply | 1-5 V, 0-500 mA current limit, current sense, resettable fuse, protection | [S] |
| REQ-4 | Storage | 1 Gbit NAND flash, appears as USB drive | [S] |
| REQ-5 | Display | 240 × 320 colour IPS LCD | [S] |
| REQ-6 | Indicators | 16 SK6812 RGB LEDs (18 counted) | [S] |
| REQ-7 | Controls | one button | [S] |
| REQ-8 | Protocols | 1-Wire, I2C, SPI, UART, MIDI, serial LEDs | [S] |

## 5. What we care about (in priority order)
1. I/O buffer chain: each pin goes MCU → 74LVC1T45 translator (VCC-B = VOUT) → pin with pull-up and protection; the
   B-side of every buffer runs from the programmable supply, so VOUT must reach all eight translators with low
   impedance and local decoupling [B/I].
2. Measurement accuracy: pin and VOUT voltages pass through dividers and a CD4067 16:1 analog mux (AMUX_OUT) into the
   MCU ADC; keep the mux output and the current-sense amplifier away from SPI/LED clock lines and the RGB LED data
   [B/I].
3. Current-limit loop: shunt Kelvin connection to the LMV321, comparator trip path, and the supply's output path
   (0.5 A) [B/I].
4. USB full-speed pair (90 Ω nominal) with ESD [I].
5. QSPI flash bus (up to ~133 MHz) short; 12 MHz crystal at the MCU [B/I].
6. LED chain: 16+ SK6812 draw up to ~60 mA each at full white; size 5 V copper and decoupling [I].

## 6. Constraints
- Board is made in a panel with a V-groove cut [B].
- Fits a case with the LCD on top and the I/O header on one edge [I].

## 7. Parts
- Required or named by the source: RP2040; 128 Mbit flash; 1 Gbit NAND; 240 × 320 IPS LCD; SK6812 LEDs [S].
- Used by the reference board (free to change): W25Q128JV flash, 8x 74LVC1T45, 74HCT245, 2x 74HC595, CD4067, 3x LMV321,
  2x LMV324, LMV331, AP2127 LDO, ME6211 LDO, 12 MHz crystal, HRO USB-C, QT200H1201 2.0 in TFT [B].

## 8. Open questions and assumptions
- How the NAND flash attaches (SPI with SD_CS) [A].
- Maximum I/O toggle rate per protocol [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 80.0 × 80.15 mm, 220 footprints, 198 nets; 59 resistors, 78 capacitors, 1 inductor, 27 diodes,
13 transistors; silk "Bus Pirate 5", V-groove marker [B].
