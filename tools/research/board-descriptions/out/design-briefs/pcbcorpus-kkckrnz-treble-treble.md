# Treble v1.0: 42-key low-profile column-staggered monoblock keyboard on a Pro Micro-compatible controller

Corpus id: `pcbcorpus-kkckrnz-treble-treble` · Source: https://github.com/kkckrnz/treble @ `8331d464c5ed` (MIT) · Evidence: rich

## 1. Goal
The main PCB of a 42-key low-profile (Choc v1) monoblock keyboard with mild column stagger and six thumb keys, driven by
a Pro Micro-compatible board, wired or wireless [S]. It forms a sandwich with a bottom plate and cover plate instead of
a case, about 15 mm tall, smaller than an Apple Magic Keyboard [S]. Success: every key reads, the board works with a
wireless (battery) or wired controller, and it sits flat on any surface [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Key matrix | in | 42 Choc switches, diode each | low speed | Choc v1/v2 footprints | [S/B] |
| Controller | — | Pro Micro-compatible (e.g. nice!nano) | USB / BLE | socketed module (nice!nano footprint) | [S/B] |
| Battery | in | BAT_P, RAW through a side-actuated SMD power switch | 3.7 V Li-po | JST PH 2-pin | [B] |
| Reset | in | RST | — | side-actuated SMD button | [B] |

## 3. Power
- From the controller's USB or a Li-po battery for wireless use; no regulators on the board [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Keys | 42, Choc v1 low-profile | [S] |
| REQ-2 | Thumb keys | 6 | [S] |
| REQ-3 | Layout | mild column stagger, rectangular outline | [S] |
| REQ-4 | Height | about 15 mm total | [S] |
| REQ-5 | Construction | PCB sandwich (bottom plate with cut-outs for TH pins, cover plate) | [S] |
| REQ-6 | Controller | Pro Micro-compatible | [S] |

## 5. What we care about (in priority order)
1. Key positions from the ergogen layout (Choc spacing, stagger) are mechanics, not placement choices [S/I].
2. Through-hole pins must fall in the bottom plate's cut-outs; plate mounting holes (H1-H8) align across the sandwich [S/B].
3. Wireless controller antenna clear of copper [I].

## 6. Constraints
- Generated with ergogen; plates are separate PCBs in the same sandwich [S].

## 7. Parts
- Required or named by the source: Choc v1 switches, Pro Micro-compatible controller [S].
- Used by the reference board (free to change): 42 diodes, nice!nano footprint, JST PH 2-pin battery connector,
  side-actuated SMD power and reset switches, 8 mounting holes [B].

## 8. Open questions and assumptions
- Battery capacity [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 252.0 × 97.75 mm, 141 footprints, 73 nets; silk "TREBLE v1.0 by Ken Choi" [B].
