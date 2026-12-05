# Olimex RVPC: one-euro RISC-V personal computer with VGA, PS/2 keyboard and audio

Corpus id: `olimex-rvpc-rvpc-rev-b` · Source: https://github.com/OLIMEX/RVPC @ `2b9675ba39c2` (CERN-OHL-S-2.0) · Evidence: partial

## 1. Goal
An educational, very low-cost (about 1 EUR) retro computer: a tiny RISC-V microcontroller generates VGA video, reads a
PS/2 keyboard and runs a Woz-style monitor so learners can write RISC-V assembly as on 1980s home computers [S]. Users
are hobbyists and students soldering a kit [S/I]. Success: a stable VGA picture on a monitor, keyboard input works,
simple sound out, all from a 5 V supply with a minimal part count [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| VGA | out | video (single-colour), HSync, VSync | video 0-0.7 V into 75 Ω via resistor divider; sync TTL; ~31.5 kHz H, 60 Hz V | VGA DE-15 female, through-hole | [B/I] |
| PS/2 keyboard | in | KBD_CLK, KBD_DAT | 5 V open-collector | PS/2 6-pin mini-DIN | [B] |
| Audio | out | PWM audio from a timer | drives a small on-board magnetic buzzer (QMB-09B-03, 2.7 kHz) | buzzer on board | [B] |
| Power | in | 5 V DC only | tens of mA | 2 mm DC jack | [B] |
| SWIO | bidirectional | programming (shared with KBD_CLK) | single-wire debug | — | [B] |

## 3. Power
5 V DC input only (silk "5VDC Only!"); the CH32V003 runs from 5 V directly [B/I]. One diode, likely reverse-
polarity or keyboard protection [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Target cost | about 1 EUR | [S] |
| REQ-2 | MCU | RISC-V (CH32V003, SOP-8) | [S/B] |
| REQ-3 | Video | VGA output | [S] |
| REQ-4 | Input | keyboard (PS/2) | [S/B] |
| REQ-5 | Supply | 5 V only | [B] |

## 5. What we care about (in priority order)
1. Cost and part count: the whole board is one 8-pin MCU plus a handful of passives on 2 layers [S/B].
2. Video output: resistor network sets 0.7 V into the monitor's 75 Ω; sync edges are timing-critical but low speed
   (pixel clock tens of MHz class from a 48 MHz MCU [I]) [I].
3. Decoupling of the single MCU supply pin [I].

## 6. Constraints
- Small 2-layer board, kit-friendly [B/I].
- 5 V only, no on-board regulator [B].

## 7. Parts
- Required or named by the source: RISC-V MCU [S].
- Used by the reference board (free to change): WCH CH32V003J4M6 (SOP-8), VGA DE-15 connector, PS/2 mini-DIN,
  2 mm DC jack, QMB-09B-03 buzzer, 5 mm power LED, 8 resistors, 1 capacitor, 1 diode, 1 transistor [B].

## 8. Open questions and assumptions
- Role of the transistor (buzzer driver likely [I], or keyboard level) [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 31.0 × 50.0 mm, 38 footprints, 33 nets; title RVPC rev B, OLIMEX LTD.; silk "Curtis Whitley",
"5VDC Only!" [B].
