# Signed DC offsets at specified pads

**Version scope.** This is the 0.5.6 contact model. Both methods treat the
whole via landing as an ideal electrode. Replay these numbers with that
revision. The 0.5.7 pilot puts the ideal contact at the drill wall and
models the ring as sheet copper. See the [new offsets](sense8-rings-results.md)
and [via checks](annulus8-results.md).

**The finite-element and Cartesian methods agreed on polarity for all
15 layouts and on all 15 pairwise directions.** Seven trials reduced the
absolute offset from the input and three matched it. Among the five
sibling comparisons, both methods separately favored trial 01 three
times. The analog alternatives overlapped and the boost pair matched.
Combining the two methods' samples also left the USB alternatives
overlapping. Keep both when that distinction drives the choice.

These are **µV**, positive pad minus negative pad, averaged over the
two finest Cartesian grid origins. The probes add zero current. Each
board retained its declared drive, including current on a tapped pad.

| Host case | Net and ordered taps | Input | Trial 01 | Trial 02 |
|---|---|---:|---:|---:|
| analog1-211 | GND, U1.3 − R4.2 | +0.066593 | +0.058619 | +0.058619 |
| buck5-347 | GND, R2.2 − U1.6 | +8.1471 | +5.5605 | +8.1471 |
| buck6-211 | /FC_5V, R7.2 − J3.1 | +14,752.4 | +7,434.4 | +11,352.6 |
| up3-347 | GND, R2.2 − U1.2 | −767.58 | −767.58 | −767.58 |
| usb1-347 | +5V, R3.1 − U1.8 | +835.60 | +332.34 | +339.41 |

The first two pairs reprise the [earlier transfer checks](fv8-results.md).
The others sample an output divider with a split load, a boost divider
return and a pull-up supply. The sign describes polarity. Smaller
absolute voltage means less offset. A screen under ideal contacts and
specified DC currents cannot establish pickup, regulation or noise margin.

## Checks and reproduction

The [runner](sense8.py) reads exact, hash-verified native host copies.
The finite-element method subtracts pad voltages at 0.50, 0.25 and
0.125 mm on three distinct meshes per layout. The [Cartesian method](fv8.py)
uses two shifted origins per pitch. Its pitches were 75 and 45 µm on
analog1, 85 and 55 µm on buck5 and up3, and 50 and 25 µm on buck6 and
usb1. Only disjoint sample ranges support a direction. The primary
comparison uses the first two finite-element samples and all four
Cartesian samples separately. The combined range pools those six.
Refining the finite-element pair preserved every direction.

Median absolute discrepancies from the finest Cartesian mean were
5.31, 2.04 and 1.08 µV across successive finite-element levels. Maxima
were 295, 127 and 52.7 µV. The largest Cartesian pitch shift was
13.6 µV and the largest finest-origin difference 1.33 µV rounded up.
These observed spreads give no general error bound.

Reversing drive and sense gave maximum reciprocity residuals of
1.48 × 10⁻¹⁰ and 2.93 × 10⁻¹¹ relative to the passivity bound. An
[analytic strip](test_sense8.py) produced 1.376 mV at 1 A with a 2.8 mm
exposed length, 1 mm width and 35 µm copper. Aligned grids matched
within 0.5 nV. Shifted-grid error fell about fourfold per pitch halving.
Controls reverse leads and current, split a load at a probe, and reject
missing, duplicate, coincident and inactive taps.

Run in this directory with full research Python and the private R8
archive. The run reused 16 Cartesian solves on two exact original boards
and ran 104 fresh solves, counting reciprocal drives. Collection took
303.5 s elapsed and 255.5 CPU s on one worker. The output contains
`records.json`, `pairs.json`, `summary.json` and per-board diagnostics.

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMBA_NUM_THREADS=1
nice -n 16 python -B -m unittest test_sense8
nice -n 16 python -B sense8.py "$D/editorR8" "$D/r8sense/results"
```
