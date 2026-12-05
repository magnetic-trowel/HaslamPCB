# Winterbloom Micronova: small Eurorack power supply from a DC adapter

Corpus id: `wntrblm-micronova-board` · Source: https://github.com/wntrblm/Micronova @ `263c7df7b15b` (CERN-OHL-P-2.0) · Evidence: partial

## 1. Goal
A compact power supply that powers a small Eurorack synthesizer case from an external DC adapter [S]. It produces
the standard ±12 V and +5 V bus rails on Eurorack power headers [B/I]. Users are synth builders with skiff or
travel cases [I]. Success: quiet, regulated ±12 V and +5 V at the rated currents without audible noise in the modules
[I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| DC IN | in | external adapter | ~15 V DC (+15V/+VDC nets) [B/I] | barrel jack (CUI PJ-102AH) or 3.5 mm terminal block | [B] |
| DC THRU | out | input passed to another device | same as input | barrel jack or terminal block | [B] |
| Eurorack power ×2 | out | +12 V, -12 V, +5 V, GND, CV, GATE bus lines | up to ~1 A +12 V, 1 A -12 V, 0.5 A +5 V [B/I] | 2×8 shrouded, locking | [B] |
| DC OUT ×2 | out | auxiliary DC outputs | rail [A] | 3.5 mm terminal blocks | [B] |
| ON/OFF | in | external switch | — | 2-pin terminal block | [B] |

## 3. Power
- +12 V: P78E12-1000 switching regulator module (1 A, drop-in 78xx format) [B].
- -12 V: second P78E12-1000 in inverting configuration [B/I].
- +5 V: VX7805-500 switching module (500 mA) [B].
- Input protection diode, power LEDs on each rail [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Output rails | +12 V, -12 V, +5 V on Eurorack 16-pin headers | [B/I] |
| REQ-2 | Input | DC adapter, with pass-through | [B] |
| REQ-3 | Headers | two Eurorack power headers | [B] |

## 5. What we care about (in priority order)
1. Rail polarity and connector keying: a reversed Eurorack cable destroys modules; headers keyed/shrouded and the -12 V
   stripe side clear [I].
2. Switching noise: the regulator modules switch at several hundred kHz; output filtering (LC on the inverting
   stage) so audio modules see low ripple [I].
3. Current paths: up to ~1 A per rail from regulators to headers and back on ground [I].

## 6. Constraints
- Long, narrow board sized for small cases [B/I]. Two-layer, through-hole friendly [I].

## 7. Parts
- Used by the reference board (free to change): CUI P78E12-1000 ×2, CUI VX7805-500, CUI PJ-102AH jacks, 4UCON
  3.5 mm terminal blocks, shrouded 2×8 Eurorack headers [B].

## 8. Open questions and assumptions
- Input voltage range and rated output currents [A]. Role of the CV and GATE nets (bus pass-through) [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 100.0 × 30.03 mm, 55 footprints, 17 nets; title "Micronova" rev v4, Winterbloom [B].
