# Cypress small-4: anonymised placement benchmark board

Corpus id: `cypress-small-4-kicad7` · Source: https://github.com/NVlabs/Cypress @ `743b07c4e33d` (Apache-2.0) · Evidence: thin

## 1. Goal
A benchmark case from the Cypress GPU-accelerated PCB placement research project, not a functional product [S].
Nets are anonymised (NET_n) and there are no part values, so the board's electrical purpose cannot be recovered
[B]. Success for this board is a legal, compact placement with short total wirelength [I].

## 2. Inputs and outputs
Unknown: nets carry no functional names [B].

## 3. Power
Unknown [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Place all 43 footprints without overlap within the board area | — | [I] |

## 5. What we care about (in priority order)
1. Wirelength and routability of the given netlist (no physical concerns can be stated without net or part
   meaning) [I].

## 6. Constraints
- 2 layers; placement-only, unrouted benchmark [B].

## 7. Parts
- No part names in the packet [B].

## 8. Open questions and assumptions
- No outline in the board file; the placement area must be assumed [A].
- Net count reported as 82 but the shown names run past NET_1000 (anonymised numbering) [B].

## 9. Reference board (withhold for a description-only test)
2 copper layers, no outline, 43 footprints, 82 nets, unrouted [B].
