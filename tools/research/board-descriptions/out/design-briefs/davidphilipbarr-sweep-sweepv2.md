# Sweep 2: 34-key split ergonomic keyboard for Choc v1 switches with a Pro Micro-class controller per half

Corpus id: `davidphilipbarr-sweep-sweepv2` · Source: https://github.com/davidphilipbarr/Sweep @ `8ba72a256d62` (Apache-2.0) · Evidence: partial

## 1. Goal
A minimal split keyboard (17 keys per half, Ferris-derived) using Kailh Choc v1 low-profile switches at Choc
spacing, with each half driven by a plug-in controller board (Pro Micro, Elite-C, nice!nano for Bluetooth) [S]. The
halves link by a TRRS cable [B]; an on/off switch supports battery Bluetooth builds; tenting and optional Mill-Max
hot-swap sockets are supported [S]. Success: cheap 2-layer PCB, direct-wired keys (one GPIO per key), reliable
wired or Bluetooth operation [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Key switches ×34 | in | direct-wired to controller GPIOs (Switch1-18) | 3.3-5 V logic | Choc v1 footprints | [S/B] |
| Controller ×2 | — | Pro Micro footprint (USB on the controller) | — | 2x12 socket | [S/B] |
| TRRS ×2 | bidirectional | split link: VCC, GND, serial data | 3.3-5 V | PJ-320A jack | [B] |
| Battery | in | Li-Po for nice!nano (BT+) | 3.0-4.2 V | pads + power switch | [S/B] |
| Reset | in | reset button | — | tactile | [B] |

## 3. Power
- USB 5 V via the controller board; battery (BT+) via an on/off switch for Bluetooth builds [S/B].
- No regulators on this board [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Switches | Kailh Choc v1, Choc spacing | [S] |
| REQ-2 | Controller | Pro Micro footprint daughterboard (nice!nano for BT) | [S] |
| REQ-3 | On/off switch | yes (recommended for BT) | [S] |
| REQ-4 | Optional hot-swap | Mill-Max sockets | [S] |
| REQ-5 | Fabrication | 2 layers, 1.6 mm FR-4, 1 oz, two designs panelised (left/right) | [S] |

## 5. What we care about (in priority order)
1. Key positions are fixed by the ergonomic layout (columnar stagger, thumb cluster) — mechanics, not electrics [S/I].
2. Direct key wiring: one trace per key to the controller, no diodes; low-speed, but 17 traces per half on 2 layers
   need routing room between switch footprints [B/I].
3. Bluetooth builds: nice!nano antenna end should stay free of ground pour under/near it [I].
4. TRRS hot-plugging can short VCC; not a layout concern beyond pin assignment [I].

## 6. Constraints
- Board outline fixed by the key layout; both halves delivered as one panel 216.9 × 86.9 mm, 1.6 mm, 2 layers [S].
- "Face down" controller mounting (silk) [B]; tenting supported [S].

## 7. Parts
- Required or named by the source: Choc v1 switches; Pro Micro-class controller [S].
- Used by the reference board (free to change): PJ-320A TRRS jacks ×2, power switch, reset buttons [B].

## 8. Open questions and assumptions
- Split link protocol (single-wire serial assumed) [A].
- Board marked partially routed in the corpus [B].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 216.92 × 86.86 mm (two halves), 51 footprints, 45 nets; 34 switch footprints, 2 Pro Micro
footprints, 2 TRRS jacks; silk "Face down" [B].
