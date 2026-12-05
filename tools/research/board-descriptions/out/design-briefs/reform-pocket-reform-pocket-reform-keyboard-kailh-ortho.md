# MNT Pocket Reform keyboard (Kailh, ortholinear): built-in keyboard PCB of a mini laptop

Corpus id: `reform-pocket-reform-pocket-reform-keyboard-kailh-ortho` · Source: https://source.mnt.re/reform/pocket-reform.git @ `dac3836e92c4` (CERN-OHL-S-2.0) · Evidence: thin

## 1. Goal
The keyboard board of the MNT Pocket Reform open-hardware mini laptop [S]. From its name it carries an ortholinear
key matrix of Kailh (low-profile, Choc-class) switches [I], scanned by a microcontroller that presents a USB HID
keyboard to the laptop's main board [I]. Success: every key registers without ghosting, the board fits the laptop
chassis, and it enumerates as a USB keyboard [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Key matrix | in | ortholinear Kailh switches with per-key diodes | scanned matrix | switch footprints | [I] |
| Link to main board | bidirectional | USB 2.0 full speed, power | 5 V, 90 Ω diff pair | board-to-board / FPC connector [A] | [B/I] |
| Backlight / indicators | out | key backlight LEDs | — | on board [A] | [A] |

## 3. Power
Powered from the laptop main board over the USB link (5 V), regulated to 3.3 V for the MCU [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Function | keyboard for MNT Pocket Reform | [S] |
| REQ-2 | Switches | Kailh, ortholinear layout | [S] (from board name) |
| REQ-3 | Host interface | USB 2.0 HID | [B/I] |

## 5. What we care about (in priority order)
1. Mechanical fit: switch grid, mounting holes and connector position fixed by the laptop chassis [I].
2. Key matrix routing: many row/column nets across a large, thin board; one diode per key [I].
3. USB 2.0 full-speed pair (90 Ω) to the main-board connector [B/I].

## 6. Constraints
- Shape and hole pattern set by the Pocket Reform enclosure [I].
- Low profile (Kailh low-profile switches) [I].

## 7. Parts
- Required or named by the source: none [S].
- Used by the reference board (free to change): not listed in the packet [B].

## 8. Open questions and assumptions
- MCU part (MNT uses RP2040 in recent keyboards) [A].
- Matrix size, backlight, and connector type to the main board [A].
- Packet lists no parts or nets; brief inferred from the board name and product only.

## 9. Reference board (withhold for a description-only test)
4 copper layers, 194.4 × 114.3 mm, 309 footprints, 185 nets [B].
