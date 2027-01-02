<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# R20 results

The model supplied every placement that subsequently became a separated
copper-loss leader. Five used combined copper, one guarded. The new planner
influenced candidate paths and placement rankings, but did not deliver
a unique strict placement improvement. Keep the model in the repair loop.

## Independent gates

| Attempts | Strict / 10 |
| --- | ---: |
| First Astra placement, common host router | 3 |
| R19 fit from the same poses | 3 |
| R20 fit from the same poses | 3 |
| Astra revision of the shared fit | 6 |
| R19 evolution of the shared fit | 2 |
| R20 evolution of the shared fit | 2 |

Of 60 assigned slots, 43 submitted layouts and 19 passed independent
native, connectivity, physical and identity checks. These represent 11
distinct qualifying placements across 7 starts. Nine had complete
primary numerical evidence. Both Radio placements have only the secondary
heat calculation. Four starts were rescued by the model revision. One
subsequent same-width bridge repair passed on Atten. Two other gaps
remained. Three timeouts were replayed in isolation with no new strict
success. Ten Modem submissions remained held because unconnected mounting
holes changed layer representation. The separate diagnostic checks the
isolated unplated holes and does not change the original results.

The ablation reproduced every one of five deterministic revision packets.
Plane pressure supplied 10 of 69 offers. Ranking changed the leader in
two of 20 intermediate pools. Predicted paths changed on 16 of 74 poses.
Only one final placement changed, on a held Modem. All 38 submitted
multilayer layouts retained two ground planes before the separate trial.

## Best available alternatives

| R20 copper loss against | Lower | Higher | Same set | Overlap | Missing or no pair |
| --- | ---: | ---: | ---: | ---: | ---: |
| R19 | 1 | 0 | 5 | 1 | 3 |
| Astra revision | 6 | 0 | 0 | 0 | 4 |
| Astra revision with the same edit tools | 0 | 0 | 4 | 2 | 4 |
| Human | 3 | 2 | 0 | 0 | 5 |

All 39 assigned copper submissions passed, including 13 parents, across
33 distinct files by geometry. Of 22 distinct edits, 21 reduced loss and
one gave mixed evidence across methods. Combined reduced loss on all ten
eligible parents and increased receiver capacitance on seven. The guarded
variant could be priced on two parents. Both showed lower receiver
capacitance than combined. Only the balancer was clearly lower than its
own unedited parent.

The lowest available loop inductance beat the Astra revision in all six
matched starts. Lowest clamped receiver capacitance beat the published
human original in seven comparisons. Those minima can come from different
boards. Human loss and loop inductance were better on both Radio starts.
The lower human loss estimate on Indicators was not independently confirmed
by all registered finite-volume methods. The separate active-cell check
does not replace that hold. Primary heat against human resolved one lower,
two overlapping and seven unavailable. No general cooling win is established.

| Application and seed | Published loss | Astra retry | Best hybrid | Source |
| --- | ---: | ---: | ---: | --- |
| Atten 37217 | 80.25 nW | 30.88 nW | 16.71 nW | Combined |
| Atten 81533 | 80.25 nW | 32.83 nW | 15.84 nW | Combined |
| Balancer 81533 | 5.881 mW | 6.036 mW | 1.401 mW | Guarded |
| Indicators 37217 | Held | 2.425 µW | 0.944 µW | Combined |
| Indicators 81533 | Held | 2.399 µW | 0.779 µW | Combined |
| Radio 37217 | 7.323 µW | 21.603 µW | 11.188 µW | Combined |
| Radio 81533 | 7.323 µW | Failed | 23.386 µW | Only fit |

Numbers are PEEC medians for specified board currents. Each published
original is reused across its seeds. No passing layout on the other
Balancer start or either primary Modem start. Rankings require corroboration
across the registered methods. Do not pool different probe conditions.
Sources, victims, warning counts and change maps appear in the copper tables.

## Decisions and cost

One joined screen offered a first choice, five held and four lacked distinct
alternatives. On Balancer the R19 screen chose balanced. R20 showed combined
first, plus guarded for lower loss and electric pickup. Guarded reduced
maximum drop and ISET capacitance but increased drive inductance and
source capacitance relative to combined. Its mutual inductance was
257–277 pH compared with the original human 11.9–15.7 pH. The skill
must preserve that disadvantage.

The quick DC queue included 18 of 32 candidate instances across the six
competitive starts. It included all six independently separated loss
minima. It did not preserve every overlapping drop or current-density
candidate, so the full set remains accessible. On 32 comparisons to
PEEC the median absolute relative errors were 9.02% for loss, 8.92% for
maximum drop and 3.01% for concentration. For loss it predicted 22
reductions, of which 21 separated and one overlapped on PEEC.
The preview ran in 5.63–19.39 s per menu. Full local reports plus
handoffs and preview took 1,361 summed seconds (R19 1,055), with peak
reported process RSS around 811 MiB for R20 and 810 MiB for R19.
Wall times overlap with other work and menus differ. No speedup claim.

Twenty fresh author calls used 523,423 input tokens including 107,392 cached,
19,726 output tokens, and 910 summed model seconds. Reuse of the initial
author answers across fits does not incur extra model cost. No additional
model calls for deterministic edits. The model chooses poses, the shared
host performs routing. See run-usage.csv for all route and placement charges.

The supplemental return-only widths changed two ground traces on each
of six distinct drawings. Loss overlapped in four cases and was mixed in
two. All six receiver capacitance comparisons overlapped. Treat this
fallback as exploratory.

## Additional layer trial

Four copies held component positions and traces fixed. Each supported
supply sheet gave lower loss and greater reference disturbance across
all five methods. Both electric methods gave higher clamped victim
capacitance and the PEEC loop inductance increased. On Indicators the
loss medians fell 2.372 to 0.579 µW and 2.483 to 0.526 µW. Reference
disturbance rose from 9.94 to 13.39 µV and 9.59 to 12.99 µV. Both heat
comparisons overlapped. On Modem the same intervention reduced 522 to
400 µW and 530 to 378 µW on the separate generated-only grids. These
comparisons do not establish shielding at RF or a universal preferred stack.

## Next test

Compare the same author revision with and without a compact physical
diagnosis, giving both sides the same route and copper tools. Deliver
candidate paths to the actual host router and verify their effect on saved
geometry. Test smaller local supply regions that avoid sensitive projected
areas against whole-sheet assignment. Retain an unaltered return control.
Validate short-open recovery and the post-observation guarded fallback
on a fresh panel before changing the default policy.
