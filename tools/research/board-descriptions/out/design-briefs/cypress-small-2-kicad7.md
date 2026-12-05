# Cypress small-2: anonymised placement benchmark (no functional description)

Corpus id: `cypress-small-2-kicad7` · Source: https://github.com/NVlabs/Cypress @ `743b07c4e33d` (Apache-2.0) · Evidence: thin

## 1. Goal
A synthetic or anonymised placement benchmark from NVIDIA's Cypress PCB placement work [S]. Parts and nets carry only
generic names (NET_0 …), so no circuit function can be recovered [B]. The only usable goal is to place and route the
given netlist with short, uncongested connections [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| unknown | — | no named interfaces | — | — | [B] |

## 3. Power
- Unknown; no rail names [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Implement the given netlist | 240 footprints, 184 nets | [B] |

## 5. What we care about (in priority order)
1. Wirelength and routability of an anonymous netlist [I].

## 6. Constraints
- None stated.

## 7. Parts
- No part values or names recoverable.

## 8. Open questions and assumptions
- Board function, power nets and outline are unknown; the corpus copy has no board outline [B].
- Unsuitable for a description-only design test.

## 9. Reference board (withhold for a description-only test)
2 copper layers, no outline, 240 footprints, 184 nets; placement-only, unrouted [B].
