<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# R19 results

## What survived independent review

Four previously unused circuits, two starts each. A seed repeats a circuit,
not the human sample. See README.md for arm definitions and version boundaries.
The full reference measurements used archived routes and common terminals,
with native refill and separate physical checks. Intervals span solver and
mesh variations, not statistical confidence or lab measurements.

| Scheduled arm | Strict layouts / 8 |
| --- | ---: |
| Literal Astra 6.3 first attempt | 7 |
| Fitted draft | 6 |
| First deterministic revision | 6 |
| Literal second attempt | 6 |
| Earlier hybrid revision | 2 |
| R18 revision | 6 |

All 33 submissions passed the independent route, open, physical and native
error gates, with 21 distinct layouts. The other 15 slots remain in the
denominator. Only four literal second attempts had a true shared draft
and an R18 revision. Two more were fresh blank retries on Dimmer.
Human PFET and Sensors were eligible. Bridge and Dimmer were held on
mechanical overlap even with clean native electrical error checks.

The full comparison on the edited set had 60/60 strict labels including
20 parents and 40 edits. Seven PFET primary heat results were missing.
A separate thermal sensitivity calculation covered those cases. Across the
primary and recovery studies 28 shared control records matched on common
electrical evidence. See evidence-data-grade-coverage.csv and the join table.

## Selection versus opportunity

The frozen R19 scheduler held all six available shared drafts. R18 gave one
screen-only lead. Neither of the two missing drafts counts as a selection.
There is no evidence for improved autonomous overall selection here.

| Best available R19 loss vs | Lower | Higher | Mixed | Overlap | Same | No pair |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| R18 gallery family | 1 | 0 | 2 | 3 | 0 | 2 |
| Literal second Astra | 6 | 0 | 0 | 0 | 0 | 2 |
| Second Astra with equal copper options | 2 | 0 | 1 | 1 | 2 | 2 |
| Human | 3 | 1 | 0 | 0 | 0 | 4 |

These are methodwise envelopes of different menus. R19 includes prior
options. On the four directly matched placements, combined against combined,
the R18 revision was lower once, higher once, overlapping once and mixed
once against Astra. On Sensors 29021 the placement order reversed after
copper optimization. The evidence supports editing the author's own route
before discarding it. It does not establish superior placement.

Of 20 eligible parents, both edits always reduced loss and concentration.
Median reductions across parents ranged from 86.6 to 87.2% for combined
and 29.7 to 36.8% for balanced. Combined increased receiver capacitance
19 times. Balanced reduced it relative to combined 18 times at higher loss.
Bridge reference voltage magnitude rose on 12 of 14 edits.

| Separated primary loss leader | Parent loss mW | Edited loss mW | Drive loop nH after |
| --- | ---: | ---: | ---: |
| Dimmer 29021, second Astra + combined | 49.810–52.160 | 5.190–5.234 | 6.21–6.38 |
| Dimmer 65413, second Astra + combined | 43.874–44.102 | 5.279–5.324 | 6.17–6.27 |
| Bridge 29021, R18 revision + combined | 13.505–13.621 | 1.019–1.020 | 9.65–9.69 |

Values show PEEC, with leadership requiring corroboration across methods.
On Bridge 29021 the modeled reference signal rose from 89.25–89.51 to
91.24–91.27 µV. Results for the loss axis do not settle that tradeoff.

## Iteration and cost

After observation, the placement fallback recovered both failed Dimmer
drafts. Five recovery parents qualified. Ten edits reduced loss, but every
one raised receiver capacitance. See COPPER.md for the mutual coupling
penalty. The new two-grid loss diagnostic agreed on all 40 primary and
10 recovery edit directions. It isolated the same three primary minima
and one recovery minimum as the referee. This is a retrospective test
on related edits. It should be repeated prospectively on independent
designs before relying on it for pruning.

The original 16 model calls consumed 365,550 tokens including cached input,
491.44 summed model seconds and 3,255.05 summed local seconds including
shared work. Recovery added 48,137 tokens. Copper generation required no
additional model calls. Median generation took 46.89 s per parent.
Local first-pass queue time summed to 831 s for R18 and 1,591 s for R19,
with peaks of 713,828 and 772,348 KiB respectively. Work ran concurrently
and the menus differed. These are neither end-to-end latencies nor an
equal-compute result. The independent field workers peaked at 942,900 KiB
per worker in the main and recovery audit.

## Generalization limit

Sensors was the only original four-layer circuit. Generated layouts kept
the layer stack but used two ground planes where the original used ground
and supply. None demonstrated inner signal routing. The other circuits
span a switch, a dimmer and an audio bridge. This sample cannot establish
a trend with complexity. The next blind test should vary plane assignment
and via access during placement, use actual multilayer switching designs,
and compare the same edits on each author's drafts with equal budgets.

## Supplemental stack experiment

All eight generated copies passed and retained identical poses, tracks
and vias. The two Bridge arms repeat the same physical result per seed.
The four-layer stack with ground and supply planes lowered PEEC loss,
drive inductance and modeled temperature rise throughout. Dimmer second
Astra median loss fell from 50.98 to 15.37 mW and 43.99 to 17.32 mW.
All five Dimmer DC methods agreed. Bridge medians went from 13.57 to
11.35 and 13.06 to 11.07 mW. Only PEEC was paired for Bridge loss.
See evidence-stack-delta.csv for all methods including missing pairs.
The dielectric stack and planes changed together. This is a controlled
sensitivity study, not additional independent designs.
