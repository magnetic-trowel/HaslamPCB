# Rocket PCB FMC_SDRAM: FMC mezzanine with 32-bit SDRAM, USB-UART and JTAG

Corpus id: `chipsalliance-rocket-pcb-fmc-sdram` · Source: https://github.com/chipsalliance/rocket-pcb @ `471499206711` (Apache-2.0) · Evidence: rich

## 1. Goal
An FMC mezzanine card that adds 64 MB of 32-bit SDRAM (two x16 chips) to an FPGA development board, with level
shifters so it works at any VADJ bank voltage, plus a USB-to-UART bridge and a level-shifted ARM 20-pin JTAG header [S].
Used with the project's XCVU13P board for processor (Rocket) prototyping [S/I]. Success: SDRAM runs at its rated clock
through the level shifters, and the carrier reads the FRU EEPROM to set VADJ [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| FMC (LPC) | bidirectional / in | SDRAM bus, UART, JTAG, I2C to FRU EEPROM, 3.3 V, VADJ | VADJ 1.2-3.3 V class [I]; SDRAM up to ~133-166 MHz | Samtec ASP-134604-01 (LPC 160-pin) | [S/B] |
| USB-C | bidirectional | USB-UART | USB 2.0 FS, 90 Ω diff | USB-C | [S/B] |
| JTAG | bidirectional | ARM 20-pin JTAG | 3.3 V on header, VADJ on FMC side | 2x10 IDC | [S] |
| Button | in | reset / user | — | tactile | [B] |

## 3. Power
- 3.3 V and VADJ from the FMC carrier [I]; SDRAM at 3.3 V; level shifters span VADJ to 3.3 V [S/I].
- USB 5 V powers the CH343 bridge side [I]. ESD TPD4E02B04 on USB [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Form factor | FMC mezzanine (VITA 57.1) | [S] |
| REQ-2 | Memory | 2 × MT48LC16M16A2 SDRAM, 16M × 32 bit | [S] |
| REQ-3 | Level shifting | for VADJ on all FMC signals | [S] |
| REQ-4 | USB-UART | on board | [S] |
| REQ-5 | JTAG | level shifter + ARM 20-pin header | [S] |
| REQ-6 | FRU EEPROM | M24C02 with IPMI FRU data for VADJ selection | [S] |

## 5. What we care about (in priority order)
1. SDRAM bus timing through the AVCH16T245 level shifters: ~50 address/control/data lines at up to ~133 MHz; the shifter
   delay eats timing margin, so keep lengths short and grouped, clock matched to the group, 50 Ω single-ended [I].
2. Shared bus loading: two SDRAM chips share address/command (fly-by or T); data split 16 + 16 [S/I].
3. FMC connector is fixed by the VITA 57.1 mechanics (mezzanine outline, connector position, mounting holes) [S/I].
4. USB pair 90 Ω, short, with ESD [B/I].

## 6. Constraints
- FMC single-width mezzanine outline per VITA 57.1 [S/I]. Designed in KiCad 10 [S].

## 7. Parts
- Required or named by the source: 2 × MT48LC16M16A2, M24C02 FRU EEPROM [S].
- Used by the reference board (free to change): 4 × SN74AVCH16T245, 2 × SN74AVCH2T45, TXS02612, CH343P USB-UART,
  HRO USB-C, Samtec FMC [B].

## 8. Open questions and assumptions
- Target SDRAM clock and VADJ value [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 76.5 × 69.0 mm, 73 footprints, 214 nets; 10 resistors, 34 capacitors, 3 LEDs [B].
