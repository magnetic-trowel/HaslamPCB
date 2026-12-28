# Does the ideal via land change the choice?

The archived host used ideal via lands. Review through 0.5.6 shared that
assumption. The 0.5.7 pilot moves the contact to the drill wall and
conducts through the ring. The campaign scripts define each model
explicitly so a change of reviewer default cannot relabel an old result.

**No loaded DC loss or drop ranking changed on these 30 portfolios.**
In 59 trial versus input
comparisons and 29 sibling comparisons, all 176 aggregate and 568 per-net
directions agreed under both contact models and their combined ranges.
All 29 selected edits still lowered both probe loss and worst drop.
`motor3-local` still had overlapping probe losses and identical worst drop.
An extra solve is most useful near a user-specified budget.

The separate [control1-local bypass check](loop_check8-results.md)
uses different terminals. Its resistance ranges overlapped under the
finite-ring model, keeping the input on the reviewer's frontier. An
independent Cartesian check resolved a small improvement for trial 02.

The size of the change can matter even with a stable ranking. These are
the largest changes at 0.25 mm.

| Measurement | Largest relative increase | Largest absolute increase |
|---|---|---|
| One net's loss and drop | 28.85% on `buck5-569` trial 01 GND | 0.983 mW and 0.983 mV on `buck6-347` input `/V_sw` |
| Total probe loss | 8.69% on `up3-347` trial 01 | 1.777 mW on `buck6-347` input |
| Worst drop | 14.85% on `up3-347` trial 01 | 0.983 mV on `buck6-347` input |

The worst net stayed the same everywhere. On `up3-347` trial 01, GND
rose from 0.959 to 1.102 mV. Of 91 via-bearing net cases, 90 increased in
loss. `motor-569` trial 01 GND declined 0.016%, so the second model is no
guaranteed upper bound. Two individual comparisons changed sign within
overlapping ranges. These were `analog1-211` GND between siblings at
0.50 mm and `buck6-347` `/V_in` from input to trial 02 at both pitches.
Their absolute voltage differences stayed below 4 nV.

## 0.5.7 pilot replay

The [replay](annulus_verify8.py) checked the host manifests, 89 board
hashes and the prescribed currents, then called `Snapshot.solve` afresh
for each via-bearing net at both pitches. **All 182 results matched the
earlier finite-ring control exactly** on loss, drop, mesh hash, node count
and triangle count. All 744 comparison directions held when combined
with the archived no-via results. The largest relative power residual
was 7.91 × 10⁻⁹. The adapter and control share a numerical kernel.

The uncached calls took 151.03 CPU seconds and 261.46 elapsed seconds.
Including verification and snapshots took 243.42 CPU seconds and 430.00
elapsed seconds on one low-priority worker.

### Independent check on the largest changes

The [Cartesian solver](fv8.py) tested the largest change in one net,
the largest relative board effect and the largest absolute change.
It reconstructed both electrode models on each saved file with the same
injections and barrel conductance. All 24 solves completed. **Every
finite-ring result exceeded every ideal-land result** on both drop and
loss within each case.

Voltages are in µV, averaged across the two finer Cartesian grid origins.
The last column compares the finite-ring 0.25 mm pilot with that mean.
The relative changes in loss and voltage agree for these two-pad drives.

| Case and drive | Pitches, µm | Ideal land | Finite ring | Increase | Pilot difference |
|---|---:|---:|---:|---:|---:|
| `buck5-569` trial 01 GND, J2.1 → D1.2, 0.62 A | 60, 45 | 359.74 | 468.26 | 30.17% | −2.52% |
| `up3-347` trial 01 GND, U1.2 → J1.2, 0.5 A | 55, 35 | 962.11 | 1,119.32 | 16.34% | −1.59% |
| `buck6-347` input `/V_sw`, U7.2 → L1.1, 1 A | 25, 12.5 | 23,986.94 | 25,104.43 | 4.66% | −1.79% |

The largest shift in Cartesian mean loss between pitches was 0.126%.
The largest difference across the finer origins was 0.384% of their
mean. Relative current and power residuals stayed below 3.06 × 10⁻¹⁰.
The check took 342.24 CPU seconds and 523.49 elapsed seconds.

At 0.125 mm the pilot fell 1.61%, 0.96% and 0.87% below the Cartesian
means in table order. Requesting 0.0625 mm repeated the exact 13,492-node
mesh for buck5. The other two differences narrowed to 0.57% and 0.40%.
All three Cartesian ranges still lay above the finest pilot samples.
The six finer requests took 5.54 CPU seconds and 5.93 elapsed seconds.

When a choice depends on a margin this small, keep competing options
open until a finer independent check resolves it. Repeated meshes add
no evidence of convergence. Both methods use the same saved files,
physical stack assumptions and ideal pad model. The measured spreads
provide no general error bound.

## A counterexample outside the panel

Two 3 mm square sense pads have a 0.6 mm gap. A 1 A drive flows between
outer terminals on 0.3 mm traces. A 3 mm strap crosses the gap in the
first layout. The other uses a 0.3 mm trace with a 1 mm via centered
between the pads and a 0.3 mm hole. The annular ring touches both pads.
An ideal land collapses the taps into one electrode and credits a false
zero. **The finite ring reverses the choice on all three measures.**

The independent [Cartesian solver](fv8.py) used 50 and 25 µm pitches
and three grid origins per pitch. It defines the electrodes explicitly
for this control. The analytical strap offset is 98.286 µV.

| Connection | Offset, µV | Total probe loss, mW | Drop, mV |
|---|---:|---:|---:|
| Broad strap | 98.28–98.31 | 4.024–4.029 | 4.024–4.029 |
| Narrow trace with ideal via land | 0 | 3.925–3.931 | 3.925–3.931 |
| Same trace with finite via ring | 241.63–245.00 | 4.167–4.176 | 4.167–4.176 |

Both methods still assume ideal pads. A merged electrode cannot establish
zero offset between distinct physical taps.

## Method and cost

The [driver archives](driver8-results.md) supplied 28 host and two local
eligible starts, 89 board copies and 289 loaded net cases. All 506 file
hashes matched before and after. The [runner](annulus_host8.py) recomputes
both models on all 91 cases with vias across 62 boards in 21 portfolios.
It retains the 198 archived pairs without vias. At each pitch it sums
losses and takes the maximum drop. Lower or higher requires strictly
separated ranges over the two pitches, then over all four observations.
Identical ranges count as same. The rest overlap.

The [control](annulus8.py) adds the original via discs to the copper union,
shrinks the ideal electrode to the drill radius in memory and preserves
the barrel. A 35 µm sheet from radius 0.15 to 0.30 mm has analytic resistance
54.213 µΩ per face. Estimates were 29.06%, 5.90% and 0.094% low at 0.50,
0.25 and 0.0125 mm. The barrel reproduced 1321.682 µΩ. These observations
show sensitivity only. Independent geometry exclusions still apply.

| Uncached solves | Count | Triangle samples | CPU s | Wall s |
|---|---:|---:|---:|---:|
| Ideal land | 182 | 1,370,953 | 112.21 | 179.66 |
| Finite ring | 182 | 1,468,932 | 118.67 | 188.48 |

All 364 solves completed with distinct pitch meshes and maximum relative
power residual 7.91 × 10⁻⁹. Ideal samples matched the archive within
6.89 × 10⁻¹³ relative. Collection including parsing took 286.27 CPU
seconds and 458.82 elapsed seconds. The extra finite-ring solves took
5.89 seconds median wall time per affected portfolio, up to 41.54 on
`motor-569`. Shared machine load affects these times.

Run from this directory with the full research environment and private
native archives. Use a fresh output folder. The output includes measured
samples, `summary.json`, `deltas.json`, `pairs.json` and `changes.json`.

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMBA_NUM_THREADS=1
nice -n 18 python -B -m unittest test_annulus8
nice -n 18 python -B annulus8.py
nice -n 18 python -B annulus_host8.py "$D/editorR8/host8" "$D/editorR8/local/host8" "$D/r8contacts/host-annulus"
```

With the 0.5.7 pilot on `PYTHONPATH` and the preceding archive intact,
run the adapter replay and the independent Cartesian check separately.

```sh
nice -n 18 python -B annulus_verify8.py adapter "$D/editorR8" "$D/r8contacts/host-annulus" "$D/r8contacts/verify-pilot"
nice -n 18 python -B annulus_verify8.py cartesian "$D/editorR8" "$D/r8contacts/host-annulus" "$D/r8contacts/verify-cartesian"
nice -n 17 python -B annulus_verify8.py refine "$D/editorR8" "$D/r8contacts/host-annulus" "$D/r8contacts/verify-refine"
```
