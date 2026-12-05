# Antmicro HDMI EDID Debug Board: HDMI pass-through that intercepts, injects or replaces the sink's EDID

Corpus id: `antmicro-hdmi-edid-debug-board-hdmi-edid-debug-board` · Source: https://github.com/antmicro/hdmi-edid-debug-board @ `615be304c1d2` (Apache-2.0) · Evidence: rich

## 1. Goal
A bench tool placed between an HDMI source and sink to debug video integration: it passes the HDMI link through, while
jumpers or slide switches route the DDC I2C (EDID) bus to the real sink, to an on-board EEPROM or to nothing [S]. A
USB-to-I2C bridge lets a PC read the sink's EDID or write a profile into the EEPROM [S]. Success: transparent video
pass-through, correct EDID served to the source, and safe power handling from HDMI or USB [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| HDMI source side | in | TMDS (3 data + clock), CEC, HPD, UTIL, 5 V, DDC | up to ~3.4-6 Gbit/s per pair, 100 Ω differential | HDMI type A | [S/B/I] |
| HDMI sink side | out | same signals passed through | same | HDMI type A | [S/B] |
| USB-C | bidirectional | USB 2.0 to FT4232H, power | 480 Mbit/s, 90 Ω; 5 V | USB-C | [S/B] |
| Qwiic | bidirectional | alternative I2C master | 3.3 V I2C | JST SH 4-pin | [S/B] |
| Selectors | in | I2C routing source/FTDI → sink/EEPROM/off | — | 2 × 2×3 jumper headers / slide switches | [S/B] |
| LEDs | out | HPD, HDMI power, USB power, EEPROM power | — | 4 LEDs | [S/B] |

## 3. Power
- HDMI 5 V from the source and USB-C 5 V [S].
- TPS2117 power mux selects HDMI-source 5 V or USB 5 V for the EEPROM [S/B].
- TLV70033 LDO for 3.3 V (FTDI I/O); FT4232H internal 1.8 V core regulator (VREGOUT, VPHY, VPLL filtered) [B/I].
- Level translation between 5 V DDC and 3.3 V FTDI I2C via NTS0102 [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Pass-through | TMDS, CEC, HPD, UTIL, 5 V | [S] |
| REQ-2 | EDID EEPROM | 2 kbit, 7-bit address 0x50 | [S] |
| REQ-3 | USB-I2C bridge | FTDI FT4232H-56Q on USB-C | [S] |
| REQ-4 | I2C routing | source I2C → sink, EEPROM or off; FTDI/Qwiic → sink, EEPROM or off | [S] |
| REQ-5 | EEPROM power | from HDMI source or USB-C (power mux) | [S] |
| REQ-6 | Indicators | HPD, HDMI power, USB power, EEPROM power LEDs | [S] |

## 5. What we care about (in priority order)
1. TMDS pass-through: four 100 Ω differential pairs connector to connector, symmetric and short, minimal via
   transitions, matched within and between pairs; any discontinuity degrades the link [I].
2. ESD on both HDMI connectors and USB [B/I].
3. USB 2.0 HS pair (90 Ω) to the FT4232H and its 12 MHz oscillator and PLL/PHY supply filtering [B/I].
4. Power mux / back-feed: the board must not drive 5 V back into the source or sink [I].

## 6. Constraints
- Prepared in KiCad 8 [S].
- HDMI connectors on opposite edges, USB-C on an edge, jumper selectors accessible [I].

## 7. Parts
- Required or named by the source: FTDI FT4232H-56Q, 2 kbit EDID EEPROM, USB-C, Qwiic connector [S].
- Used by the reference board (free to change): 24AA024 EEPROM, TPS2117 power mux, NTS0102 level shifter, TLV70033 LDO,
  12 MHz oscillator, Würth HDMI-A receptacles, GCT USB-C [B].

## 8. Open questions and assumptions
- HDMI version targeted (1.4 vs 2.0 rate) [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 55.0 × 45.0 mm, 110 footprints, 95 nets; 27 resistors, 28 capacitors, 2 inductors, 16 diodes,
4 LEDs, 1 transistor [B].
