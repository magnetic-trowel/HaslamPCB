# System76 Launch Heavy key PCB 1.2: extra key-matrix section with per-key RGB for the Launch keyboard

Corpus id: `system76-launch-launch-heavy` · Source: https://github.com/system76/launch @ `04dc963adad4` (GPL-3.0-only) · Evidence: partial

## 1. Goal
The Launch is an open-source configurable mechanical keyboard with hot-swap MX-compatible RGB switches, per-key RGB
lighting, N-key rollover and a USB 3.2 Gen 2 hub dock in a milled aluminium chassis [S]. This board ("launch_heavy")
is a small add-on key PCB that carries a block of extra key positions with their matrix diodes and RGB LED chain and
connects to the main keyboard PCB over a flat cable [B/I]. Success: every key reads independently, the LED chain
passes data through, and the board fits its chassis pocket [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Main board link | bidirectional | matrix rows (ROW6-ROW11) and columns (COLD/E/F/M), LED data in (LEDI), +3V6, GND | logic level; LED rail 3.6 V | 20-pin FFC/FPC connector | [B] |
| Key switches | in | MX-compatible RGB switches in hot-swap sockets | — | sockets | [S] |
| RGB LEDs | out | one addressable RGB LED per switch | serial LED data chain | per-key LEDs | [S/I] |

## 3. Power
- +3V6 LED/logic rail supplied from the main keyboard board over the FFC [B]; per-LED current tens of mA at full white,
  so the rail current scales with key count [I].
- Local decoupling capacitor per LED (10 capacitors) [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Switch compatibility | any MX-footprint RGB switch, hot-swap sockets | [S] |
| REQ-2 | Rollover | diode at every matrix intersection (N-key rollover) | [S] |
| REQ-3 | Lighting | independent RGB LED per switch | [S] |

## 5. What we care about (in priority order)
1. Mechanical fit: switch positions on the key pitch grid (19.05 mm keyboard unit) are fixed by the chassis and the
   keycap layout, not by the router [S/I].
2. LED data chain and +3V6 distribution: serial data passes LED to LED; supply drop and decoupling per LED [I].
3. Matrix rows/columns with one diode per key [S].

## 6. Constraints
- Fits a pocket of the milled aluminium Launch chassis (CC-BY-SA chassis model available) [S].
- 2-layer board [B].

## 7. Parts
- Required or named by the source: hot-swap MX switch sockets, per-key RGB LEDs, matrix diodes [S].
- Used by the reference board (free to change): 20-pin AFC07 FFC connector, 11 diodes, 10 capacitors [B].

## 8. Open questions and assumptions
- Which keys this board carries ("heavy" variant extra keys) and their layout [A].
- Switch sockets and LEDs may be footprints not counted in the parts summary [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 76.0 × 112.0 mm, 73 footprints, 56 nets; 10 capacitors, 11 diodes; silk "launch_heavy 1.2" [B].
