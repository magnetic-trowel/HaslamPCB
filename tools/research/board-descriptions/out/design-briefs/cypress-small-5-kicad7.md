# Cypress small-5: synthetic placement benchmark with anonymised parts and nets

Corpus id: `cypress-small-5-kicad7` · Source: https://github.com/NVlabs/Cypress @ `743b07c4e33d` (Apache-2.0) · Evidence: thin

## 1. Goal
A benchmark board from NVIDIA's Cypress GPU-accelerated PCB placement work [S]. Parts and nets are anonymised
(NET_n), the board is placement-only and unrouted, and no electrical purpose is given [B]. A brief cannot state a
functional goal; success is a legal placement and full routing of the given netlist with short wirelength [I].

## 2. Inputs and outputs
Unknown: no named connectors or nets [B].

## 3. Power
Unknown; no rails are identifiable [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Connectivity | route the given anonymised netlist | [I] |

## 5. What we care about (in priority order)
1. Wirelength and congestion: the netlist is the only information; no physical concern can be inferred [I].

## 6. Constraints
- No board outline in the file [B].

## 7. Parts
- Used by the reference board: 41 anonymised footprints [B].

## 8. Open questions and assumptions
- The original design and its function are unknown; this board is unsuitable for a description-only design test [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, no outline, 41 footprints, 49 nets (anonymised NET_n), unrouted [B].
