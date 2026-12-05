# Cypress small-7: synthetic placement benchmark netlist (no functional description)

Corpus id: `cypress-small-7-kicad7` · Source: https://github.com/NVlabs/Cypress @ `743b07c4e33d` (Apache-2.0) · Evidence: thin

## 1. Goal
A placement test case from the Cypress GPU-accelerated PCB placement project (NVlabs) [S]. It is a netlist of
anonymous footprints and nets (NET_n) without a stated function [B]. Success for a design pipeline is a compact,
legal placement with short total wirelength that routes on two layers [I].

## 2. Inputs and outputs
No ports or functions are identifiable; all nets are numbered [B].

## 3. Power
Unknown; no rail names [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Placement of all footprints without overlap | 50 footprints | [B] |
| REQ-2 | Routable on the stated layers | 2 layers | [B] |

## 5. What we care about (in priority order)
1. Wirelength and congestion only; no physical concerns can be derived from the data [I].

## 6. Constraints
- No board outline in the file; the outline must be chosen [B/A].

## 7. Parts
- Anonymous footprints [B].

## 8. Open questions and assumptions
- The netlist may be derived from a real board, but its function is not recoverable from the packet [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, no outline, 50 footprints, 95 nets; corpus marks it placement-only, unrouted [B].
