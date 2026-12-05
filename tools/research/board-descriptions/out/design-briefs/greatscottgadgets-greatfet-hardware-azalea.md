# GreatFET Azalea: USB-connected hardware-hacking peripheral built on an LPC4330

Corpus id: `greatscottgadgets-greatfet-hardware-azalea` · Source: https://github.com/greatscottgadgets/greatfet-hardware @ `ecd3ca18efa2` (BSD-3-Clause) · Evidence: thin

## 1. Goal
The upstream text only says the repository is deprecated; the board's silk names it "Azalea", links to the GreatFET
project, and asks users to orient "neighbors" (add-on boards) with care [B]. Inferred purpose: a GreatFET-family
interface board that a security researcher or hardware hacker plugs into a PC over USB to drive and sniff target
hardware (GPIO, SPI, I2C, UART, ADC, USB) through two 2x20 expansion headers and a bonus row [I]. Success: enumerates
over high-speed USB, exposes the MCU's I/O on the headers, and can power or sense a target USB device [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB0 (host) | bidirectional | control link to PC, board power | USB 2.0 high speed 480 Mb/s, 5 V | micro-USB B | [B/I] |
| USB1 (target) | bidirectional | second USB port with switched VBUS (USB1_EN/FAULT) | USB 2.0, VBUS current-limited | micro-USB B | [B] |
| Neighbor headers | bidirectional | MCU GPIO, SPI, I2C, ADC, clocks | 3.3 V logic | 2x 2x20 0.1" headers | [B] |
| Bonus row | bidirectional | extra GPIO | 3.3 V | 1x20 header | [B] |
| JTAG/SWD | in | Cortex debug | 3.3 V | 2x5 1.27 mm header | [B] |
| Power header | in/out | 5 V, 3.3 V, VBAT access | — | 2x4 SMT header | [B] |
| RESET, DFU buttons; 4 LEDs | in/out | boot control, status | — | tactile switches, LEDs | [B] |

## 3. Power
- 5 V from USB0 VBUS (a VBUS bypass jumper exists); AP7333 LDO makes 3.3 V for the MCU and flash [B/I].
- AP2553 current-limited switch gates VBUS to the USB1 port [B].
- VBAT input for the MCU's RTC domain with a 32.768 kHz crystal [B].
- ESD protection (IP4220) on the USB data lines [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Host link | USB 2.0 high speed | [I] |
| REQ-2 | Expansion | GreatFET neighbor header pair plus bonus row | [B] |
| REQ-3 | Second USB port with current-limited VBUS | — | [B] |

## 5. What we care about (in priority order)
1. Two USB 2.0 high-speed pairs from the LPC4330 to the micro-USB connectors: 90 Ω differential, ESD at the
   connector, short and matched [I].
2. MCU clocking: 12 MHz-class main crystal and 32.768 kHz RTC crystal close to the MCU, guarded from digital edges [I].
3. Decoupling of the LPC4330 (LQFP144) supply pins and the USB PHY supplies [I].
4. SPIFI quad flash bus (up to ~100 MHz class) short [I].
5. Header mechanics: neighbor headers on a fixed pitch so add-on boards mate [I].

## 6. Constraints
- Neighbor header positions must match GreatFET add-on boards [I].

## 7. Parts
- Used by the reference board (free to change): NXP LPC4330FBD144, W25Q16DV SPI flash, AP7333 LDO, AP2553 power switch,
  IP4220CZ6 ESD array, 2x FCI micro-USB, crystals [B].

## 8. Open questions and assumptions
- Upstream text gives no specification; purpose and features are inferred from parts, nets and silk [A].
- Neighbor header pitch and position relative to the outline [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 70.61 × 53.34 mm, 103 footprints, 135 nets; 30 resistors, 25 capacitors, 5 diodes; copyright
2015-2018 Great Scott Gadgets [B].
