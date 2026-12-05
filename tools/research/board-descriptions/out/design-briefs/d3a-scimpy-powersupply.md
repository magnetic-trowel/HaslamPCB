# Scimpy power supply: ±15 V linear supply board from a 12 VAC transformer

Corpus id: `d3a-scimpy-powersupply` · Source: https://github.com/PCBench/PCBench @ `dec3be75cbde` (GPL-3.0-only) · Evidence: thin

## 1. Goal
A small dual-rail supply for an analog project (the "scimpy" speaker-design tool's hardware, by name), rectifying and
filtering a centre-tapped or dual 12 VAC transformer winding into ±15 V rails for op-amp circuits [B/I]. The board
came to the corpus via the PCBench routing dataset, whose text describes the dataset, not this board [S].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| AC input | in | +12VAC, -12VAC, GND (centre tap) | 12 VAC per side, 50/60 Hz | 3-pole screw terminal | [B] |
| DC output | out | +15V, GND, -15V | ±15 V (unregulated peaks ~±17 V [I]), ~100-500 mA [A] | 3-pole screw terminal | [B] |

## 3. Power
Rectifier (one diode part, likely a bridge) and reservoir capacitors per rail; 2 resistors (bleeder or LED) [B/I].
No regulator is listed, so the ±15 V may be unregulated or regulated off-board [A].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Output rails | +15 V and -15 V | [B] |

## 5. What we care about (in priority order)
1. Rectifier charging current loop: peaks several times the DC load each half-cycle through bridge and reservoir
   caps; keep the loop compact and the GND return to the centre tap direct [I].
2. Track width for the load current and capacitor ripple current [I].
3. Spacing for ~35 V between rails (low) [I].

## 6. Constraints
- Screw terminals for AC in and DC out [B].

## 7. Parts
- Used by the reference board (free to change): 2× Phoenix MKDS 1.5 3-pole terminals, 4 capacitors, 1 diode
  (bridge), 2 resistors [B].

## 8. Open questions and assumptions
- Load current and whether regulation is needed [A]. Purpose inferred from net names only [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 51.82 × 46.99 mm, 13 footprints, 5 nets [B].
