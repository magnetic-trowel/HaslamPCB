# The Southerly: ergonomic split keyboard half for Choc switches with per-key addressable RGB LEDs

Corpus id: `pcbcorpus-wibblyghost-southerly-split-keeb-southerly-ca3258` · Source: https://github.com/WibblyGhost/southerly-split-keeb @ `c8bf7f883a94` (Apache-2.0) · Evidence: partial

## 1. Goal
A column-staggered split keyboard designed with Ergogen to relieve wrist strain, modelled on a ZSA Voyager key
layout with extra thumb keys [S]. This file is one (right-hand) half [B]. The PCB is reversible (parts can mount on
either side), sits under a switch top plate in a three-layer case, and chains addressable RGB LEDs per key [S/B].
Success: every key reads correctly through a Pro Micro-class controller, the LED chain works, and the PCB fits the
case [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Key switches ×28 (footprints; one half) | in | key matrix rows/columns via diodes | 3.3-5 V logic | Choc v1/v2 footprints | [B] |
| Controller | — | Pro Micro pin set (P0-P21, RAW, VCC, RST) | 5 V or 3.3 V | Pro Micro footprint | [B] |
| RGB LED chain | out | per-key addressable LEDs (di_/do_ nets) | ~800 kbit/s single-wire data, up to ~60 mA per LED at full white [I] | SMD LEDs | [S/B] |
| Split link | bidirectional | to the other half | — | TRRS jack (PJ-320A, reversible dual footprint) | [B] |

## 3. Power
- USB 5 V through the controller (RAW/VCC) [B]; LED chain current can reach hundreds of mA at full brightness [I].
- Thicker VCC/GND traces and ground planes on both layers [S].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Key layout | Voyager-like column stagger plus extra thumb keys; thumb cluster at 30° | [S] |
| REQ-2 | Reversible PCB | yes | [S] |
| REQ-3 | Addressable RGB LED string | data in/out chained per key | [S] |
| REQ-4 | Fit a three-layer case (bottom, top switch plate, PCB centred below the top plate) | — | [S] |

## 5. What we care about (in priority order)
1. Key positions are fixed by the ergonomic layout (mechanical, from Ergogen) [S].
2. LED power: VCC/GND to the LED chain sized for full-brightness current; LED decoupling [S/I].
3. LED data chain order and short hops between LEDs (fast edges) [B/I].
4. Matrix routing on 2 layers (horizontal on one, vertical on the other) with diodes per key [S].

## 6. Constraints
- Outline and switch positions from the Ergogen layout and case design; 2-layer, fabricated at JLCPCB [S].

## 7. Parts
- Used by the reference board (free to change): 28 Choc v1/v2 switch footprints, 56 diodes (key diodes and LED
  footprints counted as diodes [I]), Pro Micro-class controller, PJ-320A TRRS jack, side-actuated
  SMD reset switch [B].

## 8. Open questions and assumptions
- LED part (SK6812 mini-E class assumed) [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 151.85 × 149.12 mm, 87 footprints, 78 nets; 28 switch footprints, 56 diodes [B].
