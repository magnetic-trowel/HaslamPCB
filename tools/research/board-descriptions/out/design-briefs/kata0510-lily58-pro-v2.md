# Lily58 Pro V2: split 58-key keyboard with an on-board RP2040 in each half

Corpus id: `kata0510-lily58-pro-v2` · Source: https://github.com/kata0510/Lily58 @ `58c649797c18` (MIT) · Evidence: partial

## 1. Goal
A split ergonomic column-staggered keyboard of 58 keys (two halves), revised so that the controller is assembled on
the board (RP2040, "PCBA design") instead of a plug-in Pro Micro, with backlight support and QMK firmware [S]. Users
are enthusiasts building their own keyboard; the halves connect with a TRRS cable and one half connects to the PC by
USB [S/I]. Success: all 58 keys register, the halves communicate, OLEDs and backlight work [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB-C (each half) | bidirectional | USB 2.0 FS HID, 5 V power | 90 Ω diff, ESD protected | USB-C receptacle | [B] |
| TRRS (each half) | bidirectional | inter-half serial link (TX/RX), VDC, GND | 5 V / 3.3 V UART | 3.5 mm 4-pole jack (PJ-320) | [S/B] |
| Key switches | in | 29 per half, MX-style, hot-swap sockets | matrix 5 rows × 6 cols | MX sockets | [S/B] |
| OLED (each half) | out | 128×32 OLED, I2C | 3.3 V | 4-pin header | [S/B] |
| Backlight | out | LED string (LED net) | — | — | [S/B] |
| Reset / boot | in | tact switches | — | — | [S/B] |

## 3. Power
- 5 V from USB (VBUS), shared to the other half over TRRS (VDC) [B/I].
- AMS1117-3.3 LDO per half for the RP2040, flash and OLED; RP2040 internal 1.1 V core regulator [B].
- USBLC6-2 ESD on each USB-C data pair [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Key count | 58 (two halves) | [S] |
| REQ-2 | MCU | RP2040, assembled on board | [S] |
| REQ-3 | Firmware | QMK | [S] |
| REQ-4 | Backlight | supported | [S] |
| REQ-5 | Switches | MX (and Kailh low-profile in earlier versions; ALPS not supported) | [S] |
| REQ-6 | Mounting | M2 spacers to case plates | [S] |

## 5. What we care about (in priority order)
1. Mechanical: key pitch 19.05 mm grid with Lily58 column stagger and thumb cluster; mounting holes for M2 spacers;
   USB, TRRS and reset placed for the case [S/I].
2. RP2040 support circuit per half: 12 MHz crystal, QSPI flash (W25Q128, high-speed SPI up to ~133 MHz, keep traces
   short and matched), decoupling of IOVDD/DVDD [B/I].
3. USB 2.0 FS pair (90 Ω) with ESD at the connector [B].
4. Key matrix: rows/columns with one diode per switch [S/B].

## 6. Constraints
- Two halves (left and right) produced as one panel; one half mirrored (nets with _R suffix) [B].
- Case is laser-cut plates stacked with M2 spacers (6 mm and 10 mm) [S].
- 2-layer, PCBA (factory-assembled SMD) [S/B].

## 7. Parts
- Required or named by the source: RP2040; key switches, 1N4148 diodes, TRRS jacks, tact switches [S].
- Used by the reference board (free to change): 2× RP2040, 2× W25Q128JV, 2× AMS1117-3.3, 2× USBLC6-2SC6, 2× 12 MHz
  crystal, 2× HRO TYPE-C-31-M-12, 2× PJ-320 TRRS, 58 MX hot-swap sockets, 116 diodes (keys + backlight/other) [B].

## 8. Open questions and assumptions
- Backlight type (per-key LEDs or underglow) and its current [A].
- Whether both halves have USB-C or only the master is connected [S/I: both are fitted].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 290.06 × 130.0 mm (two halves), 312 footprints, 240 nets; silk "Lily58 Pro v2 PCB 24-07-28" [B].
