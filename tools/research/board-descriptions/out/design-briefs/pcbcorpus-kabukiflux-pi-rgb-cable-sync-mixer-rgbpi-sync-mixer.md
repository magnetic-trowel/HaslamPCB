# RGBpi sync mixer mod: tiny passive board that removes DC bias from a SCART CSync line

Corpus id: `pcbcorpus-kabukiflux-pi-rgb-cable-sync-mixer-rgbpi-sync-mixer` · Source: https://github.com/KabukiFlux/pi-rgb-cable-sync-mixer @ `0b4273dd13ee` (MIT) · Evidence: rich

## 1. Goal
A very small passive mod board that fits inside a SCART connector shell on an "RGBpi" retro-gaming video cable, to fix
sync problems by combining the H and V sync into a composite sync (CSync) without the DC offset that upsets some TVs and
arcade monitors [S]. Success: a cleaner CSync output on more displays, with a minimal bill of materials, small enough to
fit the connector [S].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| HSYNC, VSYNC | in | separate TTL sync signals from the cable | ~5 V logic, 15-31 kHz / 50-60 Hz | solder pads | [S/B] |
| CSYNC | out | combined, DC-offset-removed sync | video sync level | solder pad | [S/B] |

## 3. Power
- No supply rail; a single transistor and resistors form the passive mixer [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Function | mix H/V sync to CSync, remove DC bias | [S] |
| REQ-2 | Size | fit inside a SCART connector shell | [S] |
| REQ-3 | BOM | minimal (1 transistor, few resistors) | [S/B] |
| REQ-4 | Compatibility | RGBpi cable V1 and V2 | [S] |

## 5. What we care about (in priority order)
1. Extreme size: the board must fit in the SCART shell (7.4 × 6.0 mm); every part placed to clear the connector [S/B].
2. Sync signal integrity: short traces, the transistor mixer near the pads; this is low-frequency video sync, so
   impedance is not critical but clean edges matter [I].

## 6. Constraints
- Must fit the SCART connector cavity [S].

## 7. Parts
- Used by the reference board (free to change): 1 transistor, 4 resistors [B].

## 8. Open questions and assumptions
- Exact resistor values and transistor type (set the mixing behaviour) [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 7.4 × 6.0 mm, 9 footprints, 7 nets; title "RGBpi ultracheap sync mixer mod"; silk "RETROARK KBK RGBPI-CS" [B].
