<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# R21 results

The designer needs a legalization step after receiving physics advice.
The coached author alone lost a working placement on Video. It never
recovered an otherwise failing start. Keep the feasible parent. Treat
author revisions, escape reservations and new copper as alternatives.

## Yield and resource accounting

The board, original schematic constraints, router settings and seed
are matched within each start. Sampling at Astra 6.3 is independent.
All 24 author calls returned valid pose packets. There are eight
opportunities per row. Generated boards must also keep physical mounts.
A submission means a saved board exists, regardless of its defects.

| Stage | Saved | Original gates | With mount check | Sum local s | Peak stage MiB |
|---|---:|---:|---:|---:|---:|
| First Astra | 7 | 4 | 3 | 1,037 | 2,118 |
| R20 fit | 8 | 6 | 4 | 1,372 | 1,497 |
| Same poses with reservations | 8 | 6 | 4 | 1,393 | 1,608 |
| Astra retry | 7 | 4 | 3 | 1,306 | 1,003 |
| Coached Astra retry | 5 | 3 | 2 | 1,019 | 1,064 |
| R20 deterministic revision | 6 | 6 | 4 | 1,312 | 1,186 |

Twenty of 48 opportunities across four of eight starts survive both
checks, including aliases. Time is accumulated stage wall time, not
elapsed campaign time or full grading cost. RSS is the largest observed
stage, not simultaneous campaign memory. An early failure runs faster.
The deterministic revision could not run on either Edge draft. Twenty-seven
of 36 distinct router jobs stopped at the internal Java budget. Five
saved submissions reused exact routed results. No router process was killed. These are bounded attempts,
not evidence that a failing board cannot be routed.

| Astra calls | Input including cached | Cached | Output | Sum model s |
|---|---:|---:|---:|---:|
| Eight shared starts | 196,270 | 50,816 | 9,018 | 232.9 |
| Eight native retries | 301,505 | 58,240 | 6,412 | 194.1 |
| Eight coached retries | 307,217 | 58,240 | 6,523 | 190.8 |

The common starts are charged once. Advice increased input tokens by
714 per call on average, or 1.9%. The observed output and model time
differences are too small for a speed claim. The eight coach invocations
cost another 10.9 s, excluding the measurements shared with R20.
Six included DC measurements and two used geometry only. Both revisions
passed the full initial gates on Socket. One Video start passed only
without feedback. Four boards cannot establish a complexity trend.

## What reached actual copper

All eight paired reservation trials used the fit poses. The host retained
117 of 136 individual segments by exact identity, 238.535 of 246.408 mm
by coincident centerline, and all 246.408 mm within copper of the same
net, layer and at least requested width. Yield stayed flat. Edge had 13
and 16 opens on the ordinary fit, 13 and 17 with reservations. The
revision attempts left 15 and 17 opens unaided, a preflight failure and
18 opens coached. Do not treat short local escapes as a differential
bus solution.

Nine local supply pours reached both new via lands after native refill.
Eight used In2.Cu and one In1.Cu. The smallest contact was 0.0941 mm².
The greatest observed ground area displacement was 1.83%. Area alone
cannot establish return impedance or coupling.

## Routing evidence on Video

With the same placed parts, reserving the proposed paths reduced both
loop and mutual inductance under the original host. Reference PEEC
pitches were 0.1125 and 0.14375 mm. Intervals are separated on each
seed for each quantity. These are generated-only comparisons.

| Seed | Loop nH, fit → reserved | Mutual nH, fit → reserved | Loop area mm², fit → reserved |
|---|---:|---:|---:|
| 41843 | 11.635 → 6.454 | 0.447 → 0.252 | 42.56 → 15.84 |
| 79357 | 2.569 → 1.627 | 0.0735 → 0.0428 | 14.38 → 15.94 |

For the second start, lower magnetic coupling coexists with a larger
loop area. Using area alone to reject this route would discard an
electrically useful option. Electric pickup capacitance to SDA decreased
on the first seed and remained unresolved on the second. Alternate DC
methods and PEEC agree on lower loss for 79357. They do not separate
41843. Area-distributed heat ranges overlap. The rerun with corrected
host metadata has different planes and only supports DC comparison.
Prewiring increased that cohort's first-seed DC loss.

## What the independent grader could rank

No primary start had enough support to award an overall winner against
the human reference. Of 40 prospective menu evaluations, 23 lacked
enough distinct candidates and 17 had numerical holds. Capacitance
checks on Video and Socket and fill precision on Socket blocked
selection. The skill retained candidates and provided DC diagnostics.
The following comparisons are retrospective. They cannot be counted as
automatic choices. Absolute results use hypothetical test loads, board
copper and imposed component heating.

The Socket 79357 subset shared 0.250 and 0.225 mm PEEC grids and a
steady thermal calculation. The separate contact-resolved finite-volume
loss comparison supports the same ordering.

| Metric, median | Human | Unaided revision | Same placement with combined edits |
|---|---:|---:|---:|
| Copper µW | 287.9 | 86.19 | 8.806 |
| Maximum drop mV | 1.760 | 0.7786 | 0.04077 |
| Loop nH | 2.468 | 1.145 | 0.845 |
| Mutual nH | 0.335 | 0.295 | 0.147 |
| Rise K | 8.725 | 8.089 | 7.910 |
| Supply to RX, panel fF | 19.71 | 0.454 | 0.644 |

The loop intervals for the two automatic versions touch or overlap,
so the smaller central estimate is inconclusive for that comparison.
The lower loss, drop, mutual inductance and rise separate on these grids.
Supply-to-RX capacitive coupling increases on both the panel and
coverage estimates, preserving a reason to prefer the untouched Astra
revision. The human panel range is wide at 2.58–36.83 fF. Combined is
inherited from R20. All 27 prior controls were independently reproduced
with physically matching refilled copper. Improvements from those edits
are not incremental R21 gains.

On Socket 41843 with identical combined edits the R20 parent beat the
coached one on loss (8.95 versus 14.28 µW), loop inductance (0.617
versus 1.047 nH) and steady rise (7.697 versus 8.153 K). The coached
one had lower magnetic coupling (125–143 versus 220–222 pH), electric
coupling (0.999–1.012 versus 1.875–1.881 fF on the panel model) and
shared resistance. Area-contact thermal intervals overlap. No rank
by loss alone can preserve all these tradeoffs.

Video's three localized bridges lowered loss and peak drop on matched
generated-only grids. Combined edits delivered a larger reduction in
all three. On 79357 the unaided retry fell from 137.7 to 17.2 µW on
the edit study grids, also from 131.1 to 15.6 µW on the refined land
contact method. That arm had no surviving coached peer in the original
study. The Video edit grids differ from the first-stage routing study.

## Diagnostic recoveries

Fixing the Camera mounts produced 12/12 independently conforming
submissions. It did not close the human advantage on copper loss.
The human comparison ranged from 74.9 to 84.2 µW on the supplemental
contact-resolved finite-volume models. Even the best generated Camera
start ranged from 273.4 to 286.3 µW. These are imposed stress loads.

The corrected Camera subset resolved nine generated placements and
the human reference on shared 0.200/0.1625 mm grids. The first coached
revision increased PEEC loss from 365 to 432 µW and loop inductance from
2.24 to 2.51 nH against the unaided retry. The second lowered loss from
324 to 304 µW, with overlapping loop inductance ranges. Mutual inductance
improved on both starts, 0.168 to 0.044 nH and 0.138 to 0.064 nH.
The human reference used 88 µW but its test loop was 25.95 nH. These
opposing results support offering the alternatives together.

Refitting all four rejected literal revisions then routing with the
complete host recovered both Video coached starts and the Video
unaided rejection. All three passed mechanical, native and connectivity
replay. The Edge attempt still had 15 opens. In the first matched Video
refit the unaided finite-volume envelope was 101.8–105.4 µW and the
coached one was 107.5–111.5 µW. Both beat the human reference's
197.5–204.3 µW under this probe. The combined changes in fitting and
host data prevent attributing this recovery solely to either one.

## Next experiment

Use automatic fitting after every model proposal, including retries,
and compare alongside the retained original. Measure the value of
reserving critical routes independently. Keep the ordinary route and
try deterministic copper changes on both. Give the author explicit
area and coupling counterexamples when the best-loss option worsens
pickup. Before another large trial, resolve contact and fill sensitivity
and ask whether a partial comparison can safely guide the next check.
Dense differential-pair escape planning and verification need their own
test. Do not use an absolute pickup target without a circuit requirement.

## Replication boundaries

The primary run includes two setup defects. The legacy reset treated
four Camera mounting holes as movable, and the cached host lacked
component metadata used in Video reference selection. Anchor checks
veto every displaced Camera candidate before winner credit. A separate
set of supplemental runs restores the mounts and host metadata. Keep
these separate because the underlying inputs changed. Human layouts are
conditional references. In particular, the original Edge layout has an
excluded clearance issue. Camera's body proxy crosses the outline. The
Video human reference splits fine differential pairs on the registered
field meshes. A solver split does not prove a physical open.

The scored coach used 0.19.0. The distributed 0.19.2 adds mounting-hole
recognition before sketching, holding and comparing poses and rejects
stacked mounts whose positions were lost by a reset. The isolated
distribution reproduced all eight original feedback objects exactly.
It rejected the damaged Camera blank and accepted the repaired blank
with all four mount locations unchanged. The entire campaign was not
rerun on 0.19.2. Its placement refit on the four rejected Astra
revisions removed all eight native placement errors. Additional routing
checks are diagnostic. The review suite passed 1,111 tests and 13
subtests. The skill ZIP includes the offline command. Numerical Python
dependencies, an external host router and native grading are separate.
