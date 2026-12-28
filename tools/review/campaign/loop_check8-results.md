# Did the control1-local edit increase bypass resistance?

**Trial 02 had lower bypass resistance in all six independent comparisons.**
The 0.5.7 host still recommended trial 02. It kept the input on the
frontier because the two finite-element resistance ranges overlapped.
The earlier ideal-land replay excluded the input. The recommendation
and the set of alternatives are separate decisions.

The [check](loop_check8.py) pins the hashes of the exact refilled
`host8-rings/control1-local` input and trial 02. It uses the ordered
bypass drive on both layouts. Each leg carries a 1 A test current.

| Leg | Source | Sink | Input vias | Trial vias |
|---|---|---|---:|---:|
| VDD_RAW | `C2.1` | `U$1.1` | 0 | 0 |
| VSS | `U$1.2` | `C2.2` | 5 | 6 |

The DC resistance is the sum of the two copper resistances, with
ideal external links. The ordinary 25 mA loads have different endpoints.
The [Cartesian solver](fv8.py) independently builds face conductances,
uses two shifted origins at each pitch and checks power balance against
the terminal voltages. Grid origins and pitches match across both legs
before summing. Both methods assume ideal pads, 35 µm sheets and the
same two-layer stack. The finite via rings feed the barrel at its drill
radius.

## Independent results

All values are in µΩ. Each row averages two origins. The change is trial
02 minus input.

| Pitch | Input | Trial 02 | Change |
|---|---:|---:|---:|
| 85 µm | 1,288.389 | 1,274.810 | −13.578 |
| 65 µm | 1,290.309 | 1,276.898 | −13.411 |
| 50 µm | 1,291.562 | 1,277.885 | −13.677 |

The full ranges were 1,286.155–1,291.943 µΩ on the input and
1,273.565–1,278.188 µΩ on trial 02. Even across different grids the
gap was 7.967 µΩ. Paired reductions were 12.590–14.567 µΩ. At 50 µm
the decrease was **1.059%**. The return leg fell from 735.722 to
722.045 µΩ. The supply leg averaged 555.840 µΩ on both layouts.
The finest origin differences were 0.763 and 0.607 µΩ. Relative
current and energy residuals stayed below 2.72 × 10⁻¹¹.

### Why the earlier separation was larger

The Cartesian control then changed only the contact model on the
same two files. Ideal via lands gave finer means of 1,280.862 µΩ
and 1,184.011 µΩ. The apparent gain was 96.851 µΩ or 7.561%,
**7.08 times** the finite-ring gain. Including the ring resistance
added 10.700 µΩ to the input and 93.873 µΩ to trial 02. The
benefit persisted at every tested grid with both contact models.
These numbers isolate the contact assumption from changes in the
editor or saved layout.

## What the reviewer can resolve

The 0.5.8 loop checker reproduced the four archived 0.5.7 measurements
within 10⁻¹⁷ Ω. These are the measured totals in µΩ.

| Requested pitch | Input | Trial 02 | Change |
|---|---:|---:|---:|
| 0.500 mm | 1,226.710 | 1,215.620 | −11.090 |
| 0.250 mm | 1,263.783 | 1,248.923 | −14.860 |
| 0.125 mm | 1,270.712 | 1,256.882 | −13.831 |
| 0.0625 mm | 1,271.921 | 1,258.172 | −13.750 |
| 0.03125 mm | 1,272.395 | 1,258.736 | −13.659 |

The 0.25 and 0.125 mm pair alone separates the layouts. Retaining all
three initial pitches still leaves overlap. Both finer requests reused
the exact 0.125 mm VSS meshes, with 20,323 nodes on the input and 21,589
on the trial. The supply meshes kept changing. The 0.125 mm difference
was within 0.154 µΩ of the finer Cartesian mean difference, while the
individual absolute estimates were about 21 µΩ lower.

The independent check supports the smaller resistance on this pair.
Keep the reviewer's overlap visible when only its own samples are
available. The observed differences provide no general error bound,
and this DC check cannot establish switching performance or loop area.

## Reproduction

Run serially with full research Python, 0.5.8 on `PYTHONPATH`, a private
R8 archive and fresh output directories. Each command saves its input
hashes, ordered legs, observations and a summary. The finite-ring
Cartesian run took 75.96 CPU seconds and 76.01 elapsed seconds for
24 leg solves. Another 24 ideal-land solves took 71.79 CPU seconds and
75.08 elapsed seconds. The five finite-element pitches took 17.49 CPU
seconds and 17.51 elapsed seconds.

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMBA_NUM_THREADS=1
where="$D/editorR8/local/host8-rings/control1-local"
out="$D/r8sense/loopcheck"
nice -n 17 python -B loop_check8.py fv "$where" "$out/fv"
nice -n 17 python -B loop_check8.py fem "$where" "$out/fem"
nice -n 17 python -B loop_check8.py ideal "$where" "$out/ideal"
```
