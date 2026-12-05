# Cypress small-8: anonymised placement benchmark netlist (no electrical function known)

Corpus id: `cypress-small-8-kicad7` · Source: https://github.com/NVlabs/Cypress @ `743b07c4e33d` (Apache-2.0) · Evidence: thin

## 1. Goal
The board comes from the benchmark set of Cypress, a GPU-accelerated PCB placement method [S]. Nets are anonymised
(NET_0, NET_1, ...) and no outline or part functions are given, so the board has no recoverable product purpose [B].
Its only usable goal is the placement/routing task itself: place the 115 footprints compactly and route all nets
without DRC errors [I].

## 2. Inputs and outputs
Not identifiable: no connector or net names [B].

## 3. Power
Not identifiable [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Connectivity | all nets of the given netlist connected | [I] |

## 5. What we care about (in priority order)
1. Wirelength and routability of an anonymised netlist; no physical concerns can be named [I].

## 6. Constraints
- None stated; the original has no board outline [B].

## 7. Parts
- Footprints only; values and functions withheld by the benchmark [B].

## 8. Open questions and assumptions
- Not usable for a description-only design test: the brief cannot state a function [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, no outline, 115 footprints, 199 nets (anonymised NET_n names), unrouted placement-only benchmark [B].
