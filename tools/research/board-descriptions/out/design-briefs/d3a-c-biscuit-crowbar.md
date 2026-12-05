# C-BISCUIT 5 V crowbar: overvoltage crowbar that shorts a 5 V supply rail to protect a device

Corpus id: `d3a-c-biscuit-crowbar` · Source: https://github.com/PCBench/PCBench @ `dec3be75cbde` (GPL-2.0-only) · Evidence: thin

## 1. Goal
A tiny inline protection board between a 5 V supply and a device: if the supply rises above a threshold, a thyristor
(triac) fires and shorts the rail so an upstream fuse or the supply's current limit trips, saving the device [B/I].
The upstream text only describes the routing dataset [S]; purpose comes from the silk "5V Crowbar" and the parts [B].
Success: no action at normal 5 V, fast crowbar on overvoltage, survives the short-circuit current until the fuse
opens [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| SUPPLY | in | 5 V from supply | supply current [A] | large SMD solder-wire pad | [B] |
| DEVICE | out | protected 5 V to load | same | solder pad | [B] |
| GND ×2 | — | return | — | solder pads | [B] |
| LED | out | indication (powered / tripped) [A] | — | LED | [B] |

## 3. Power
No regulation; the board sits across the rail. A Zener-class diode with resistors sets the trip voltage and drives
the gate of the BT137S (8 A rms, ~65 A surge class triac) [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Nominal rail | 5 V | [B] |
| REQ-2 | Trip threshold | above 5 V, e.g. ~5.6-6.2 V | [A] |
| REQ-3 | Crowbar device | BT137S triac | [B] |

## 5. What we care about (in priority order)
1. Crowbar current path: SUPPLY → triac → GND must carry the surge (tens of amps) until the fuse opens; short, wide
   copper between the wire pads and the triac [I].
2. Gate trigger sensing: the threshold network must see the rail voltage at the device side and not false-trigger on
   noise [I].

## 6. Constraints
- Narrow strip board with wire pads for inline installation [B].

## 7. Parts
- Required or named by the source: none [S].
- Used by the reference board (free to change): BT137S, 4 resistors, 1 diode (Zener), 1 LED, 4 SMD wire pads [B].

## 8. Open questions and assumptions
- Upstream fuse rating and expected fault current [A].
- Exact trip voltage [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 13.0 × 37.2 mm, 13 footprints, 6 nets; silk "C-BISCUIT 5V Crowbar" [B].
