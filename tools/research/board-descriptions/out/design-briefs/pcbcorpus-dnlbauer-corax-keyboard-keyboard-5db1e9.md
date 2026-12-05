# Corax54: reversible wireless split keyboard half with Choc switches and a scroll wheel

Corpus id: `pcbcorpus-dnlbauer-corax-keyboard-keyboard-5db1e9` · Source: https://github.com/dnlbauer/corax-keyboard @ `7e01724621f1` (MIT) · Evidence: rich

## 1. Goal
One half of a wireless ergonomic split keyboard with Choc-spaced hot-swap switches, strong pinky stagger and splay, and
a scroll wheel on each side, driven by a nice!nano running ZMK [S]. The same PCB is reversible to make both halves [S].
Success: all keys and the scroll wheel read correctly over Bluetooth, battery-powered, with an optional nice!view
display [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Key matrix | in | 27 keys per half (54-key version), diode per key | low speed | Kailh PG1350 Choc hot-swap sockets | [S/B] |
| Scroll wheel | in | quadrature encoder + push (EVQWGD001) | 3.3 V | footprint | [S] |
| MCU | — | nice!nano (nRF52840 Pro Micro footprint) | BLE | socketed module | [S] |
| Display | out | nice!view (SPI-like: CS, SDA, SCL) | 3.3 V | 5-pin connector | [S/B] |
| Battery | in | Li-po via RAW / power switch | 3.7 V | pads [I] | [B/I] |
| Reset | in | RST | — | button [I] | [B] |

## 3. Power
- Li-po battery charged by the nice!nano; a power switch on RAW [B/I]. No regulators on this board [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Switch spacing | Choc spacing, hot-swap | [S] |
| REQ-2 | Key count | 54 (27 per half) for Corax54 | [S] |
| REQ-3 | Stagger / splay | pinky stagger 0.66 u, 5° pinky splay | [S] |
| REQ-4 | Controller | nice!nano with ZMK, wireless only (no TRRS) | [S] |
| REQ-5 | Display | nice!view 5-pin | [S] |
| REQ-6 | Scroll wheel | EVQWGD001 | [S] |
| REQ-7 | Reversible PCB | one design for both halves | [S] |

## 5. What we care about (in priority order)
1. Key positions fixed by the ergonomic layout (Choc 18 × 17 mm spacing, stagger and splay) and the 3D-printed case/plate [S/I].
2. Reversibility: jumper pads select per-side connections (the many paired nets like NN_SDA_CS) [B/I].
3. Bluetooth antenna of the nice!nano must not sit over copper pours [I].

## 6. Constraints
- 3D-printed magnetic case, switch plate and MCU cover define outline and holes [S].

## 7. Parts
- Required or named by the source: nice!nano, nice!view, EVQWGD001, Choc hot-swap [S].
- Used by the reference board (free to change): 27 × PG1350 sockets, 28 diodes, 24 solder jumpers [B].

## 8. Open questions and assumptions
- Battery size and power switch type [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 135.97 × 110.94 mm, 97 footprints, 66 nets; title "keyboard" v1.0.0 [B].
