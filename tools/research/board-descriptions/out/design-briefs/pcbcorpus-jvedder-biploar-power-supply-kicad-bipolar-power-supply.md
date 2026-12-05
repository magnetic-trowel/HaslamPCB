# Bipolar power supply: linear ±15 V from a 24 V AC transformer

Corpus id: `pcbcorpus-jvedder-biploar-power-supply-kicad-bipolar-power-supply` · Source: https://github.com/jvedder/Biploar-power-supply-KiCAD @ `dbc2c6033f98` (CERN-OHL-P-2.0) · Evidence: partial

## 1. Goal
A simple linear bench or project supply producing +15 V and −15 V from a single-phase 24 V transformer [S]. It is for
powering op-amp and analog circuits that need a split supply [I]. Success: stable, low-ripple ±15 V at the rated load
with the regulators within their thermal limits [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| AC input | in | transformer secondary (24 V, likely centre-tapped [I]) | 24 V AC, 50/60 Hz | screw terminals (#6-32) | [S/B] |
| DC output | out | +15 V, GND, −15 V | ±15 V, current not stated (~0.5-1 A [A]) | 1x3 2.54 mm header | [S/B] |
| LEDs | out | rail indicators | — | 2 LEDs | [B] |

## 3. Power
- Rectifier diodes and reservoir capacitors make ±unregulated DC (IN_P/IN_N, ~±17-20 V [I]) [B/I].
- LM317 (positive) and LM337 (negative) adjustable regulators in TO-220, set by resistor dividers (ADJ_P/ADJ_N) [B].
- Protection diodes around the regulators [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Outputs | +15 V and −15 V | [S] |
| REQ-2 | Input | 24 V single-phase transformer | [S] |
| REQ-3 | Topology | linear regulation | [S] |

## 5. What we care about (in priority order)
1. Regulator heat: dissipation = (V_in − 15 V) × I per regulator, a few watts at 1 A; TO-220 needs heat sink or copper
   [I].
2. Rectifier/reservoir loop: charging current pulses of several amps; keep the loop from transformer to diodes to
   reservoir caps tight and the ground return star-connected so ripple does not enter the output sense [I].
3. Regulator stability: output capacitors and the ADJ divider at the regulator; ADJ bypass for ripple rejection [I].
4. Mains-derived AC wiring: low-voltage secondary only, but wide traces for AC current [I].

## 6. Constraints
- Screw-terminal inputs for the transformer [B]; mounting not stated [A].

## 7. Parts
- Used by the reference board (free to change): LM317, LM337 (TO-220), 6 diodes, 6 capacitors, 12 resistors, 2 LEDs [B].

## 8. Open questions and assumptions
- Output current and transformer rating; centre-tapped or two secondaries [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 100.0 × 70.0 mm, 37 footprints, 18 nets [B].
