<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Scan 58309 shared resistance, mesh translation diagnostic

Exploratory check of edit-scan-58309-fit. All rankings and frozen
referee records stay unchanged. Both proposed changes reduce the
magnitude of the signed PEEC DC transfer on all 20 accepted grids
tested per edit. This result does not resolve disagreement with
separate conductive sheet solvers. In particular, the projections
share contact definitions and are not independent physical votes.

## Sealed inputs and response

Use the three actual native outputs for parent, r14-first and
r14-forecast. The runner validates the frozen plan, job bindings,
input board and refill, and original stack and load hashes. Use every
net, pad and via, two subdivisions and the original equipotential pad
rules. Keep the ordinary loaded state and both complete unit excitations
from transient in their registered order. The four common ground
terminals are J3.16 (+) and IC1.37 (−) for drive, IC1.8 (+) and J2.5
(−) for the reciprocal receiver. Other loop legs remain included.
The cross-energy from all non-ground branches is zero in this check.

Translate both window corners by matched fractions of the pitch. Keep
the window size, trace geometry, stack, contacts, currents and solver
rules fixed. The original halo and topology checks must pass. The
registered pitches use the Cartesian product of 0, 1/3, 2/3 on both
axes. Extra pitches use the original origin. Withheld meshes supply
no electrical estimate. There is no routing or board editing.

At zero frequency, eliminate independent branch currents via Ohm's law
from the same frozen PEEC network. With incidence B and branch resistance
R, solve B R⁻¹ Bᵀ V = injection, then I = R⁻¹ Bᵀ V. One voltage datum
per connected component suffices because each excitation balances on
each component. The script calls the original port constructor, skips
the unused inductance evaluator, assembles the sparse real Laplacian
and uses one LU for the three right-hand sides. For each mesh check
component balance, KCL, source versus dissipated power, reciprocity,
passivity and transfer from the branch sum Σ Rᵢ Iᵢ,drive Iᵢ,receiver.
No electrostatic, thermal or frequency-domain calculations enter.

All six unshifted primary mesh digests matched. The largest signed
transfer difference from the original full results was 5.94e−11 µΩ.
An earlier direct original mixed-system replay produced identical
values to the archived parent and first edit at 0.125 mm. It reached
the process virtual memory cap during sparse factorization of the third
case. All reported rows instead use the same DC elimination above.
Maximum RSS was 772,092 KiB. On accepted unique meshes worst relative
KCL was 1.19e−11, relative power error 1.55e−11, forward/reverse
disagreement 2.53e−11 µΩ and branch cross-check error 1.25e−10 µΩ.
These assess linear algebra, not model accuracy.

## Measurements

Absolute transfer change equals |edited| − |parent| in µΩ.
Below, ranges span matched translations, never independent min/max
subtraction. The edits differ by at most 0.000593 µΩ.

| Pitch mm | Pairs per edit | First Δ range | Forecast Δ range |
| --- | ---: | ---: | ---: |
| 0.1625 | 9 | −0.233960 to −0.036545 | −0.233885 to −0.036709 |
| 0.125 | 9 | −0.248746 to −0.00358 | −0.248770 to −0.00366 |
| 0.100 | 0 | split | split |
| 0.080 | 1 | −0.144018 | −0.144018 |
| 0.0625 | 1 | −0.154566 | −0.154566 |

The two finer successful samples agree in sign but have no phase range.
The 0.100 mm split on all three boards is a mesh topology failure.
This is neither a declaration of a real open circuit nor evidence of
monotonic convergence.

### Mechanism

At 0.125 mm, the first edit changes signed transfer from −19.245570
to −19.036534 µΩ. Signed cross-energy differences decompose into
+0.22244 back ground, −0.11668 front ground and +0.10327 plated
sections, in µΩ. The front and plated contributions nearly cancel.
At phase (2/3, 1/3) the respective terms are +0.01126, −0.05104 and
+0.04336 µΩ. The inferred improvement almost vanishes. This is a
decomposition of the redistributed currents, not attribution to a
single design change.

At the registered 0.125 mm origin, two existing ground barrels near
(144.125, 97.700) and (141.925, 97.535) mm share receiver current after
the edit, switching from −1 and zero to −0.674236 and −0.325764 A per
unit excitation in the network orientation. Opposite drive currents
of about 0.308 mA create +0.20935 and −0.10115 µΩ contributions.
Layer partition and barrel records show why small differences matter.
PEEC via landing cells depend on drill radius plus half pitch, while
the independent finite-volume code clips incident edge lengths at
ideal electrodes. This is a candidate model difference. No contact
model was changed in this diagnostic, so the discrepancy cannot be
assigned uniquely to contacts. Keep the direction disputed.

### Cross-check against the two sheet models

Both cancelling ground vias have 0.800 mm lands and 0.400 mm drills.
All three models use a 0.020 mm wall and a 1.545 mm conducting span
(1.510 mm gap plus half of each 0.035 mm foil). The stated 1.600 mm
overall board thickness is not the barrel length. For the parent
at (144.125, 97.700) mm divide plated.csv cross_uohm by the product
of drive_A and receiver_A to recover 1009.419 µΩ at the first pitch.
This equals ρL/[π(d+t)t] using 58 MS/m, the PEEC conductivity.
Finite volumes and triangle sheets use 1.72e−5 Ω mm for all copper,
giving 1006.996 µΩ. Scaling all resistances equally by 0.9976 at
fixed currents scales the transfer too and preserves the sign of a
paired change.

The ideal electrodes differ. PEEC Mesh.via_landing at 0.125 mm ties
own-net cell centres inside 0.2625 mm at each end. The first via has
14 cells per side there and 44 at 0.0625 mm where the radius becomes
0.23125 mm. The portable triangle sheet receives
drill-width contacts. Snapshot.solve first calls _via_sheets to add
whole land discs to the conducting sheet and replace the effective
electrode diameter with the drill diameter. The radius used by
copper_sheet._mesh is thus 0.200 mm in the normal CLI. The ideal-land
sheet sensitivity is a separate control.
The cut-face reference (fv8.sheets and dc10.wall) uses the 0.400 mm
outer radius or the 0.200 mm wall radius with conducting annulus.
In the separate common_return14.py cut-face records across both
registered pitches, two translations and both changes, the paired
increase in magnitude is 0.08539–0.09577 µΩ for the land and
0.14787–0.15096 µΩ for the wall. Even switching electrodes on that
mesh does not reverse direction. This comparison leaves differences
in current spreading, pad boundaries and mesh connectivity unresolved.
No extra solver runs or changes to those reference models were used.

## Replay

Use the archived referee environment on a single pinned CPU and a
fresh writable scratch folder containing the scripts. The run used
a 1.2 GiB virtual address-space limit. The optional direct LU path
can require more. The setup below assumes the referee's normal
Python import paths and an isolated cache location.

```sh
source "$Z/grade/config.sh"
export G E="$G/edit-scan-58309-fit"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
export PYTHONPATH="$PYTHONPATH:$D/k/usr/lib/python3/dist-packages"
ulimit -v 1258291
python trace_barrels.py main.csv .125 .1625 --grid 3
python trace_barrels.py fine.csv .125 .1625 .1 .08 .0625 --barrels plated.csv
python summary.py
```

The second invocation repeats the two unshifted controls to record barrel
details. The summary verifies and merges identical repeats in paired.csv.
A signed column retains the network sign. A magnitude delta compares
absolute values. The detailed rows include hashes, energy diagnostics
and topology holds. CPU and memory reporting here is for the diagnostic,
not an end-to-end performance comparison.
