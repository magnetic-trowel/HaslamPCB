# Cypress small-10: anonymised placement benchmark board (no function given)

Corpus id: `cypress-small-10-kicad7` · Source: https://github.com/NVlabs/Cypress @ `743b07c4e33d` (Apache-2.0) · Evidence: thin

## 1. Goal
A synthetic or anonymised benchmark board from the Cypress GPU-accelerated PCB placement project [S]. It has
136 footprints and 403 nets named only NET_n, so no circuit function can be recovered [B]. Success for this board
is defined by placement and routing quality (wirelength, completion, DRC), not by electrical function [I].

## 2. Inputs and outputs
Unknown: no named connectors or nets [B].

## 3. Power
Unknown: no named power nets [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Place and route all nets on 2 layers | 403 nets | [B] |

## 5. What we care about (in priority order)
1. Routability: net connectivity and wirelength only; no physical concerns can be stated without part types [I].

## 6. Constraints
- None stated [S].

## 7. Parts
- Anonymised footprints only [B].

## 8. Open questions and assumptions
- Board is a placement benchmark ("placement-only, unrouted" in the corpus) with no outline in the file; it cannot
  be designed from a description [B/A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, no board outline, 136 footprints, 403 nets, unrouted [B].
