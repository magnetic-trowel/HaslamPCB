# Cypress small-6: anonymised placement benchmark netlist

Corpus id: `cypress-small-6-kicad7` · Source: https://github.com/NVlabs/Cypress @ `743b07c4e33d` (Apache-2.0) · Evidence: thin

## 1. Goal
A small synthetic or anonymised benchmark case from Cypress, a GPU-accelerated PCB placement research tool [S]. It has
no stated electrical function: parts and nets carry generic names (NET_n) [B]. Success for this case is a compact,
routable placement with short wirelength and no overlaps [I].

## 2. Inputs and outputs
None identifiable; nets are anonymous [B].

## 3. Power
Unknown; no rail names [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Placement quality | minimise wirelength, no overlaps, routable on 2 layers | [I] |

## 5. What we care about (in priority order)
1. Routability and wirelength of the given netlist; no physical concerns can be derived from anonymous nets [I].

## 6. Constraints
- None stated; no board outline in the file [B].

## 7. Parts
- Required or named by the source: none [S].
- Used by the reference board: 46 anonymous footprints [B].

## 8. Open questions and assumptions
- The file is a placement-only, unrouted benchmark; any function would be guessed [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, no outline, 46 footprints, 26 nets (net list names run to NET_1177), placement-only and unrouted [B].
