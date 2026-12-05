# SMT ZVS driver: self-oscillating zero-voltage-switching driver for a small induction heater

Corpus id: `d3a-smt-zvs-driver-ih10-mc` · Source: https://github.com/PCBench/PCBench @ `dec3be75cbde` (GPL-3.0-only) · Evidence: thin

## 1. Goal
A surface-mount version of the classic two-MOSFET ZVS (Royer/Mazzilli) oscillator that drives an LC tank and work
coil for induction heating from a battery [B/I]. The title block names it SMT-ZVS Driver; the id suggests an
induction-heater project [B/I]. Success: the oscillator starts reliably and switches at zero voltage without
overheating the MOSFETs [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Battery | in | +BATT, GND | ~12-24 V, several amps [A] | pads [A] | [B] |
| Tank / work coil | out | resonant tank connection | tank voltage ~π × V_in, tens to hundreds of kHz [I] | pads [A] | [I] |
| Switch | in | on/off | — | SM2112L-class switch | [B] |

## 3. Power
- Battery input through a feed choke to the coil centre tap; two N-MOSFETs switch the tank ends to ground; gate
  resistors and diodes cross-couple the gates; zener diodes clamp gate voltage [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Topology | two-transistor ZVS oscillator | [B/I] |
| REQ-2 | Assembly | surface-mount parts | [B] |

## 5. What we care about (in priority order)
1. High-current loop: battery, choke, MOSFETs and tank carry several amps of circulating current; wide copper, short
   loops [I].
2. MOSFET heat: conduction loss in two transistors with only copper for cooling [I].
3. Gate drive network: cross-coupled diodes and clamps close to each gate [I].

## 6. Constraints
- Two-layer board [B]. Tank capacitor and work coil likely external [A].

## 7. Parts
- Used by the reference board (free to change): 2 MOSFETs, 2 inductors, 4 diodes, 4 resistors, SM2112L switch [B].

## 8. Open questions and assumptions
- Input voltage, power and tank frequency [A]. Upstream text is the dataset README only.

## 9. Reference board (withhold for a description-only test)
2 copper layers, 47.88 × 47.88 mm, 30 footprints, 7 nets; title "SMT-ZVS Driver" [B].
