<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# R13 paired layout results

**Keep the model's original. Use the reviewer to offer and measure
alternatives.** The benefit we can reproduce here is on saved copper.
The placement intervention alone still loses to unaided Astra on route
yield. Even the loss leaders have electrical costs.

## What changed

The [portable package](RELEASE.md) retains the author's proposal, estimates
competing pad exits before routing, offers independent placements and
model-guided edits, measures actual saved copper and returns alternatives
with uncertainty and holds. It leaves preference selection to the caller.
The final queue protects the original eligible proposal and avoids repeat
attempts. Ordering, feasibility filtering and anonymous copper support
changed during the investigation. The frozen trials below apply to the
[identified builds](runner.md), not a fresh test of the final package.
[Replay](REPLAY.md) uses development boards only.

## Starting with blanks

[Four new test schematics](ENROLLMENT.md), two starts each, two attempts
per method. The first Astra 6.3 response is shared. Each second author
sees its own feedback. The unaided control uses native diagnostics.
The router is shared and the model places components. This does not
test three models independently drawing tracks. See [protocol](PROTOCOL.md),
[run accounting](runner.md) and [referee](grade-replay.md).

| Circuit | Unaided | R12 | R13 | Historic layout |
|---|---|---|---|---|
| Humidity | 0/2 | 0/2 | 0/2 | Native clean |
| Flyup | 1/2 first | 0/2 | 0/2 | Native clean |
| Serial | 0/2 | 0/2 | 0/2 | Fixed mating interference |
| Touch | 1/2 retry | 0/2 | 1/2 retry | Native clean |

Use `python yield13.py` with [first](grade-first.csv) and
[second](grade-second.csv) receipts. Count one success per start if
either submitted board passed mechanical, ownership, native saved and
refilled checks including zero opens and errors and unchanged fill.
The independent placement ablation earned no extra primary successes.
All four historic boards passed native checks as saved. Refilling changed
copper, so use them as historical physical references and keep them
outside the strict automated yield comparison.

* Shared poses in five of six comparable first R12 and R13 attempts
  limit attribution. Router time stops and varying outcomes even at
  identical poses matter here. No size interaction can be established.
* Humidity 65519 R13 retry closed electrically. A courtyard rebuilt
  from reordered lines with corner gaps failed identity. A separate
  [line-level check](grade-replay.md) reproduced the original primitives.
  Serial has fixed interference even on the historical layout. Distinguish
  both conditions from open nets.
* [Late closure](close13.md) reduced 128 opens to 89 on 28 distinct
  artworks but rescued zero matched layouts. A separate pilot rescued one.
* The first Flyup trials exposed a fixed anonymous copper object silently
  getting a ground net in one literal submission. After correcting support,
  both R13 diagnostic starts passed independently. One duplicated the
  successful control. The other achieved 5.23 nH and 7.58 K versus the
  human 6.23 nH and 8.01 K but dissipated 6.93 versus 1.27 mW with
  91.94 versus 3.86 fF to feedback. No retroactive successes.

## Resources

56 matched slots including the independent ablation, 39 charged routes,
36 distinct executions. Equal nominal 210 s native opportunities, unequal
elapsed time. Costs per method include the shared first response. Do not
sum the method token column.

| Method | Gross model tokens | Median local two attempts, s | Max stage MiB |
|---|---:|---:|---:|
| Astra | 402135 | 200.3 | 601 |
| R12 | 463739 | 466.0 | 696.5 |
| R13 | 406110 | 413.1 | 596 |

42 actual calls including the six additional routed editors consumed
1,037,521 gross tokens including 303,232 cached and 42,770 output,
1,184 summed seconds. Local timings exclude model and independent
reference grading. Failed or refused work can return quickly.

## Editing saved copper

Conditional experiments on connected designs. Do not add these to the
blank comparison. The same design can have different reported medians
when different comparison sets require different common supports.
See [independent intervals](fields.csv), in SI except where the axis
specifies a different unit. Human refers to the saved copper. The
`humidity-alternate` study uses the separate identity check.

**Flyup 32417.** [Direct comparison](COPPER.md) on the successful
unaided output. The loss forecast reduced 4.465 mW to 0.756 mW,
below the human 1.267 mW. Sense magnitude worsened from 555 to 966 µV,
versus 5.2 µV human. Two blind author edits failed ownership checks.
Projecting feasible operations and separately extending those edits gave
four strict candidates. The first extension had 2.129 mW, 15.88 nH,
7.93 K and 0.160 fF to feedback. This trades loss for lower coupling
and rise against the software forecast. The human led these four-way
examples on loop inductance and sensing. The portable five-way mixed
report flagged polarity reversal on both projected offers. Keep that
report held even though the geometry passed.

**Touch 65519.** Same 0.150 and 0.125 mm field supports, including
separate software edits on both accepted placements. Seven-way medians.

| Layout | Copper µW | Drive nH | Effective A/mm² | Sense µV | +5 V to Y0A / Y0B fF |
|---|---:|---:|---:|---:|---:|
| Human | 15.656 | 15.920 | 1.049 | 2.36 | 288 / 90 |
| Astra retry | 5.710 | 2.095 | 1.054 | 12.61 | 87 / 59 |
| Astra + first | 5.091 | 2.095 | 1.019 | 12.61 | 87 / 59 |
| Astra + forecast | 5.008 | 2.095 | 1.023 | 12.61 | 87 / 59 |
| R13 retry | 5.938 | 0.727 | 1.045 | 13.84 | 99 / 65 |
| R13 + first | 1.187 | 0.458 | 0.285 | 13.84 | 111 / 69 |
| R13 + forecast | 0.868 | 0.444 | 0.191 | 13.84 | 210 / 220 |

The first R13 edit gives up 0.32 µW to reduce coupling to both
inputs. Its loop range overlaps the forecast. The unedited Astra
retry has lower electric coupling still. Both three-way portable
comparisons kept all choices. The primary thermal model was incomplete
on the automated Touch layouts. This prevents ranking a full primary thermal frontier.
The separate [split-cell sensitivity](../r12/referee/SUPPLEMENTS.md)
resolved all 19 packets. Estimated rise was 2.78 K human, 2.69 K
Astra, 2.57 K R13 retry, 2.49 K first and 2.38 K forecast.
This supplementary calculation does not change primary eligibility.

On the separate 0.20 and 0.15 mm Touch editor grids, Astra alone
lowered 5.728 µW to 5.133 and 5.091 µW. Projection matched these edits.
Extending either gave 4.997 µW. Drive inductance stayed at 2.093 nH.
These edits on the same parent cannot establish placement causality.

**Humidity 65519.** Under the alternate line check the R13 retry,
first and forecast give 10.63, 7.33 and 5.45 µW versus 5.92 µW human.
All three have 14.12 nH versus 12.96 nH human. The primary thermal
check was incomplete. No change to the headline denominator.

## Reliability and next experiment

[Export](intervals13.py) reads independent judgments and optional
portable comparisons. Run it with a fresh output directory and repeat
`--study name judgments.json [matched.json ...]` per comparison.
The [audit](directions.csv) compares only complete portable reports
to strict PCB hashes on corresponding reference supports. Across
127 dependent observations, 45 agreed, zero reversed, six local ranges
overlapped separated reference ranges, 56 reference ranges overlapped,
and 20 lacked matching thermal or shared impedance evidence. Includes
repeated editor ideas. This does not establish 100 percent accuracy.
The held Flyup mixed portfolio is outside these counts.

Portable multi-design comparison cost 118–260 s and about 670 MiB peak
per three-way Touch run. The four-way Flyup comparison took 182 s
and 677 MiB. Mixed runs took 234 s (Flyup, held) and 333 s (Touch).
Use the faster placement estimate for suggestions. Save detailed field
comparisons for the viable designs. Simulated prescribed loads and
coupling proxies do not certify emissions, leakage, controller stability
or hardware performance.

The largest remaining gap is route completion. On fresh boards, test
the protected original queue against a short actual pad escape trial
before final placement. Pair router randomness, account for the extra
trial time and track unreached pins and mechanical refusals separately.
Preserve the original when projections disagree. Then evaluate edited
copper on every eligible output, including no-change and held cases.
