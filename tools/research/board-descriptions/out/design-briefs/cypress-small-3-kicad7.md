# Cypress small-3: anonymised placement benchmark board (function unknown)

Corpus id: `cypress-small-3-kicad7` · Source: https://github.com/NVlabs/Cypress @ `743b07c4e33d` (Apache-2.0) · Evidence: thin

## 1. Goal
A small benchmark from the Cypress GPU-accelerated PCB placement research project [S]. Net names are anonymised
(NET_n) and the board is unrouted, so its electrical function cannot be recovered [B]. The only goal that can be
stated is a placement-and-routing one: place 63 footprints compactly on 2 layers and complete all 51 nets [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| unknown | — | no named interfaces | — | — | [B] |

## 3. Power
Unknown; no rails are named [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Place all footprints and route all nets | 63 footprints, 51 nets | [B] |

## 5. What we care about (in priority order)
1. Routability and wirelength: the only measurable physics without net semantics [I].

## 6. Constraints
- None stated; no board outline in the file [B].

## 7. Parts
- Required or named by the source: none [S].
- Used by the reference board (free to change): 63 anonymous footprints [B].

## 8. Open questions and assumptions
- Function, rails and interfaces unknown; a description-only design test is not meaningful for this board [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, no outline, 63 footprints, 51 nets, unrouted (placement-only benchmark) [B].
