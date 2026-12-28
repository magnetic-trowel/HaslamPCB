# Signed offsets with finite via rings

**Both methods agreed on polarity for all 15 layouts and on all ten
changes from the input.** Seven edits lowered the magnitude and three
matched it. Of five sibling comparisons, both methods favored trial 01
on buck5 and buck6. The analog siblings overlapped and the boost pair
tied. The Cartesian check favored USB trial 01, while the three client
samples overlapped. Overall, 14 of 15 pairwise classifications agreed
and no direction reversed.

Values below are **µV** in the order **0.125 mm client / finer Cartesian
mean**, with positive pad minus negative pad. The tap adds no current.
A tapped pad may still carry its specified drive. The three USB layouts
have no vias on the probed net. The other 12 include via rings.

| Case | Net and ordered taps | Input | Trial 01 | Trial 02 |
|---|---|---:|---:|---:|
| analog1-211 | GND, U1.3 − R4.2 | +0.07061 / +0.07084 | +0.06364 / +0.06390 | +0.06364 / +0.06390 |
| buck5-347 | GND, R2.2 − U1.6 | +8.222 / +8.259 | +5.600 / +5.616 | +8.222 / +8.259 |
| buck6-211 | /FC_5V, R7.2 − J3.1 | +15,216 / +15,310 | +7,709 / +7,745 | +11,643 / +11,721 |
| up3-347 | GND, R2.2 − U1.2 | −913.52 / −923.02 | −913.52 / −923.02 | −913.52 / −923.02 |
| usb1-347 | +5V, R3.1 − U1.8 | +832.38 / +835.60 | +328.15 / +332.34 | +335.13 / +339.41 |

The USB distinction is easy to miss. Either adjacent pair of client
pitches favors trial 01. With all three, trial 01 spans 316.40–328.15 µV
and trial 02 spans 323.24–335.13 µV. Pooling the client and Cartesian
samples retains this overlap. Keep both alternatives when the choice
depends on that small difference. The screen measures shared DC
resistance only. It cannot establish pickup, regulation or noise margin.

## Numerical sensitivity

These are absolute discrepancies from the finer Cartesian mean.
Percentages use its magnitude. The largest discrepancy in µV on the
finest client pitch came from the buck6 input. The largest fraction
came from USB trial 01.

| Client pitch | Median, µV | Maximum, µV | Median, % | Maximum, % |
|---|---:|---:|---:|---:|
| 0.50 mm | 15.94 | 334.99 | 1.580 | 4.795 |
| 0.25 mm | 9.81 | 170.34 | 1.096 | 2.953 |
| 0.125 mm | 4.19 | 94.08 | 0.474 | 1.260 |

The largest shift between Cartesian pitch means was 21.76 µV and the
largest difference across the two finer origins was 4.84 µV. Relative
power and current residuals stayed below 3.54 × 10⁻⁹ and reciprocal
discrepancies below 3.50 × 10⁻¹¹ of the passivity bound. The 120 fresh
Cartesian solves including reversed drives took 471.86 CPU seconds and
484.73 elapsed seconds. These sampled spreads give no general error bound.

## Scope and reproduction

The [installed-client replay](tap_replay8.py) used 15 saved layouts.
The [independent check](sense8_rings.py) verifies file hashes, drives,
net names, terminal order, signs and the absolute samples used for
ranking. It reads the measured offsets from the installed 0.5.7 pilot.
The [0.5.6 study](sense8-results.md) describes the earlier ideal lands.

Both methods assume equipotential pads and a barrel wall at the drill
radius. The via rings conduct through the copper sheets. The methods
share a board reader, saved fills and physical assumptions. The Cartesian
solver builds its own face conductances and solves Kirchhoff's equations
independently. Each drive also runs in reverse with unit current between
the named taps. Reciprocity checks the transfer calculation.

Each of the 15 layouts produced three distinct pilot meshes. All 45
installed signed samples agreed with the direct pad differences within
5.83 × 10⁻¹⁶ V. The largest reciprocal discrepancy in the direct fields
was 1.54 × 10⁻¹⁰ relative to the passivity bound. Rechecking the fields
took 19.41 CPU seconds and 19.86 elapsed seconds.

The client retains the full 0.50, 0.25 and 0.125 mm range. The Cartesian
check uses two shifted grid origins at each pitch. Those pitches are
75 and 45 µm for analog1, 85 and 55 µm for buck5 and up3, and 50 and
25 µm for buck6 and usb1. A direction requires disjoint sample ranges.
Identical ranges tie. The combined range pools all seven observations.
A range crossing zero permits zero magnitude.

Run from this directory with the full research environment, the
0.5.7 pilot on `PYTHONPATH`, the private native host archive and fresh
output directories. The first replay needs the installed reviewer and
the fixed tap manifest used in the earlier study.

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMBA_NUM_THREADS=1
nice -n 17 python -B -m unittest test_sense8 test_sense8_rings
nice -n 17 python -B tap_replay8.py "$D/editorR8/tap-rings" "$D/r8sense/cases.json" run "$REVIEW" "$D/editorR8/host8"
nice -n 17 python -B sense8_rings.py "$D/editorR8" "$D/editorR8/tap-rings" "$D/r8sense/fields" --fields
nice -n 17 python -B sense8_rings.py "$D/editorR8" "$D/editorR8/tap-rings" "$D/r8sense/rings"
```
