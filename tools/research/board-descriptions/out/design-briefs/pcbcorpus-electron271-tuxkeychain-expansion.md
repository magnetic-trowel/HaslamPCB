# Tux keychain expansion: breakout board for an Allwinner F1C100s embedded-Linux keychain

Corpus id: `pcbcorpus-electron271-tuxkeychain-expansion` · Source: https://github.com/electron271/tuxkeychain @ `b04b8d2f5e35` (CC-BY-SA-4.0) · Evidence: partial

## 1. Goal
The expansion board of a Tux-shaped keychain that runs embedded Linux on an Allwinner F1C100s [S]. This board carries
the off-chip I/O: a TRRS audio jack with headphone and mic, a microSD card slot, and an FFC to the main board [B/I]. It
is shaped to the Tux outline [S]. Success: audio in/out, SD card boot/storage, and the expansion link all work in the
keychain form factor [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Expansion FFC | bidirectional | link to the main board: audio, SD/JTAG-muxed lines, I2C, 3V3/5V | 3.3 V | 15-pin 0.5 mm FFC | [B] |
| TRRS jack | out/in | headphone L/R (HPL/HPR/HPCOM), mic (MICIN) | audio level | 3.5 mm PJ-320D | [B] |
| microSD | bidirectional | SDC0 (CLK/CMD/D0-D3), muxed with JTAG | 3.3 V, up to ~50 MHz | microSD socket with detect | [B] |
| L / R headers | bidirectional | GPIO breakout | 3.3 V | 2 × 1x9 2.54 mm | [B] |

## 3. Power
- +3V3 and +5V from the main board over the FFC; low current [B/I]. No regulators on this board (5 footprints only) [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Form factor | Tux (Linux penguin) outline, keychain size | [S] |
| REQ-2 | Layers / finish | 4-layer (text says); ENIG finish for gold Tux colour | [S] |
| REQ-3 | I/O | TRRS audio, microSD, FFC to main board | [B] |
| REQ-4 | Assembly | JLCPCB assembly, LCSC parts | [S] |

## 5. What we care about (in priority order)
1. SD/JTAG muxed lines: SDC0 bus at up to ~50 MHz, short and grouped; the same pins double as JTAG so routing must suit
   both [B/I].
2. Analog audio nets (HPL/HPR/MICIN) kept clean, away from the SD clock [I].
3. Tux-shaped outline with the FFC and jack placed for the enclosure [S/I].

## 6. Constraints
- Fits the Tux keychain shape; ENIG required for appearance [S]. (Board file measured as 2 layers though README says 4) [B].

## 7. Parts
- Required or named by the source: F1C100s (on main board), JW5211 regulator (main board) [S].
- Used by the reference board (free to change): TRRS PJ-320D, Molex microSD, 15-pin FFC, 2 × 1x9 headers [B].

## 8. Open questions and assumptions
- Audio codec location (main board vs this one) [A].
- Layer count discrepancy between README (4) and the measured file (2) [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 25.4 × 39.37 mm, 5 footprints, 17 nets [B].
