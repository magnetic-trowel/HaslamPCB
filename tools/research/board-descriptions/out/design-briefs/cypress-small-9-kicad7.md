# Cypress benchmark small-9: anonymised placement benchmark board (purpose unknown)

Corpus id: `cypress-small-9-kicad7` · Source: https://github.com/NVlabs/Cypress @ `743b07c4e33d` (Apache-2.0) · Evidence: thin

## 1. Goal
The source is a GPU-accelerated PCB placement research tool; this board is one of its placement benchmarks [S]. Its
nets are anonymised (NET_0 … NET_1512) and no part values or function are given [B], so the board's electrical
purpose cannot be inferred [I]. For this project it serves as a placement-only test: success is a legal, compact
placement with short estimated wirelength that routes on two layers [I].

## 2. Inputs and outputs
Unknown; no connector or net names identify interfaces [B].

## 3. Power
Unknown; no rail names [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Connectivity | keep the given netlist (476 footprints, 1513 nets) | [B] |
| REQ-2 | Layers | 2 copper layers in the reference [B]; not a stated requirement | [B] |

## 5. What we care about (in priority order)
1. Wirelength and congestion: with ~3 nets per footprint, a dense two-layer board; placement quality is measured by
   routability [I].
2. No physical concerns can be ranked without part identities [I].

## 6. Constraints
- No board outline in the file [B]; the placer must choose one [I].

## 7. Parts
- Required or named by the source: none.
- Used by the reference board (free to change): 476 anonymised footprints [B].

## 8. Open questions and assumptions
- Real function, rails and interfaces are unknown; a description-only design is not possible from this brief [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, no outline, 476 footprints, 1513 nets, placement-only and unrouted [B].
