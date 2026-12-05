# Ferris Compact v0.2: 34-key split keyboard with STM32F072 and I2C port expander

Corpus id: `pierrechevalier83-ferris-ferris` · Source: https://github.com/pierrechevalier83/ferris @ `abc96ada2daf` (Apache-2.0 per manifest; upstream states Solderpad 2.1) · Evidence: rich

## 1. Goal
A minimalist, low-profile 34-key split keyboard for comfortable, portable typing [S]. The left half carries the
STM32F072 controller and USB-C; the right half carries an MCP23017 I/O expander read over I2C, so there is no
second microcontroller [B/I]. Goals stated: comfort, low cost, low profile, easy assembly, USB-C, Choc switches with
Choc spacing [S]. Success: all 34 keys scan reliably with QMK firmware, robust ESD protection on the USB port [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB-C | bidirectional | host connection and 5 V power | USB 2.0 FS 12 Mbit/s, 90 Ω | USB-C receptacle (left half) | [S/B] |
| Key matrix | in | 34 Kailh Choc switches, 17 per half | 3.3 V GPIO | Choc PG1350 footprints at 17 × 18 mm spacing | [S/B] |
| Inter-half link | bidirectional | I2C (SCL/SDA), 3.3 V/5 V, GND to the right-half expander | 100-400 kHz | cable connector [A] | [B/I] |
| Reset button | in | bootloader entry | — | B3U-1000P | [B] |

## 3. Power
- USB 5 V → MCP1700 3.3 V LDO (250 mA) for MCU and expander [B]. Load is a few tens of mA [I].
- SRV05-4 TVS array on USB data lines (v0.2 adds better ESD protection) [S/B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Keys | 34, split | [S] |
| REQ-2 | Switches | Kailh Choc (PG1350), Choc spacing 17 × 18 mm, not hot-swap | [S] |
| REQ-3 | MCU | STM32F072CBT6 | [S] |
| REQ-4 | Right half I/O | MCP23017 I2C expander | [B] |
| REQ-5 | Connector | USB-C | [S] |
| REQ-6 | Non-goals | no RGB, OLED, encoders, reversible PCB, Pro Micro | [S] |

## 5. What we care about (in priority order)
1. Key positions are fixed by the ergonomic layout (column stagger, thumb cluster) and Choc spacing; switch
   footprints define the board [S/I].
2. Matrix wiring: rows/columns with one diode per key (37 diodes) on a two-layer board; low-profile, nothing tall on
   top [S/B].
3. Inter-half I2C over a cable: pull-ups sized for cable capacitance; ESD on exposed lines [I].
4. USB-C: 90 Ω pair, CC pull-downs, TVS at the connector [I].

## 6. Constraints
- Two separate halves (the corpus file holds both); outline follows the key layout [B/I].
- Hand-solderable SMD parts, low-cost fab with LCSC BOM [S].

## 7. Parts
- Required or named by the source: STM32F072CBT6, MCP23017, Kailh Choc switches, USB-C [S].
- Used by the reference board (free to change): MCP1700T-3302E, SRV05-4, HRO TYPE-C-31-M-12, B3U-1000P [B].

## 8. Open questions and assumptions
- Type of inter-half cable/connector on the Compact variant [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 208.78 × 86.78 mm (both halves), 109 footprints, 107 nets; 34 key switches, 37 diodes; silk
"Ferris Compact v0.2.1", "Choc spacing: 17x18mm" [B].
