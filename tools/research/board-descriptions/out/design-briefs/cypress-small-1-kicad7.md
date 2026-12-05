# Cypress benchmark small-1: anonymised placement-benchmark board

Corpus id: `cypress-small-1-kicad7` · Source: https://github.com/NVlabs/Cypress @ `743b07c4e33d` (Apache-2.0) · Evidence: thin

## 1. Goal
A synthetic or anonymised board from NVIDIA's Cypress GPU-accelerated PCB placement benchmark suite [S]. It has no
stated electrical function; nets are numbered (NET_n) and the board is unrouted, placement only [B]. Success is a
legal, compact placement with short total wirelength and a routable result [I].

## 2. Inputs and outputs
Unknown; no named ports [B].

## 3. Power
Unknown; no named rails [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Placement of all footprints without overlap, inside the outline | — | [I] |

## 5. What we care about (in priority order)
1. Wirelength and congestion: with no electrical semantics, only connectivity drives placement [I].

## 6. Constraints
- 2 copper layers [B]; no outline recorded in the file [B].

## 7. Parts
- 57 footprints of unknown function [B].

## 8. Open questions and assumptions
- Function, rails and interfaces are unknown; the board is a placement benchmark, not a product [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, no outline, 57 footprints, 85 nets, unrouted [B].
