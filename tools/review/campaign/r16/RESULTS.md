<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# R16 • Results and release recommendation

Use the deterministic placement safety net and the independent copper
alternatives. Keep R15 available for placement. R16 failed to demonstrate
a consistent improvement over R15. Four new circuits provide evidence of
specific mechanisms and failure cases, with too few families to estimate
a general success rate. See [protocol](README.md), [sources and limits](ENROLLMENT.md),
[authoring and costs](runner.md) and [copper experiments](COPPER.md).

## Routing and qualification

Each entry is passing attempts out of 16 followed by starts with at least
one such drawing out of eight. All arms share the first model proposal
per start. Each gets a fresh revision and the same router budget. The
unaided arm uses literal poses and native feedback. This measures the
benefit of assistance with a common routing backend.

| Qualification | Astra | R15 | R16 |
|---|---:|---:|---:|
| Original strict | 3, 3 | 8, 4 | 8, 4 |
| Installed-layer diagnostic | 9, 7 | 15, 8 | 15, 8 |

Six literal attempts failed placement before submission. A further
literal Tone revision put U1 outside the board despite clean native
checks. Both aided Mixer revisions at 58757 had one open. Mixer and
Bipolar source files contained disabled inner-layer declarations
that disappeared on native save. Independent comparison of the two
installed copper layers recovered 20 submissions with no change to
the native, geometric or electrical checks. Their primary holds stand.

## Physical comparisons

Lower / higher R16 values over eight starts. The first table uses the
original gates. The second table uses the independently verified installed
layer comparison for Mixer and Bipolar. Each arm can retain both drawings.
Unlisted results include no valid pair, missing measurements, overlap,
mixed solver directions and identical offers. A lower value on one row
can be achieved by a different drawing than the minimum on another row.
Only the separate joint column in the CSV requires one winning witness.

| Strict | Astra | R15 | Human as saved |
|---|---:|---:|---:|
| Copper loss | 1 / 0 | 0 / 1 | 2 / 0 |
| Drive inductance | 0 / 2 | 1 / 1 | 2 / 0 |
| Absolute copper mutual | 1 / 2 | 1 / 2 | 0 / 2 |
| Receiver capacitance | 1 / 1 | 0 / 3 | 4 / 0 |
| Temperature rise | 2 / 0 | 0 / 1 | 0 / 0 |

| Installed-layer diagnostic | Astra | R15 | Human as saved |
|---|---:|---:|---:|
| Copper loss | 2 / 1 | 1 / 3 | 4 / 2 |
| Voltage drop | 0 / 1 | 0 / 3 | 3 / 3 |
| Current concentration | 1 / 1 | 1 / 3 | 3 / 3 |
| Drive inductance | 2 / 4 | 1 / 3 | 6 / 0 |
| Absolute copper mutual | 4 / 3 | 3 / 2 | 3 / 3 |
| Receiver capacitance | 3 / 1 | 0 / 4 | 7 / 1 |
| Exterior capacitance | 4 / 2 | 1 / 3 | 8 / 0 |
| Absolute reference voltage | 1 / 1 | 2 / 0 | 2 / 4 |
| Temperature rise | 4 / 0 | 1 / 2 | 0 / 2 |

Only the human Sampler retained invariant fill. All other human boards
are conditional as-saved references. Human layouts repeat across seeds.
Tone lacks complete primary thermal coverage among the generated drawings.
Sampler's original coarse finite-volume grid missed an electrode contact.
The primary wrapper omitted additional human axes. The separate
[Sampler analysis](supplement16.py) binds raw signed terminals and the
0.15/0.125 mm FV checks to their actual jobs. These supplemental results
are excluded above. At 23017 Astra and R15 beat R16 for copper loss.
At 58757 R16 beat both. On both starts R16 beat the human for loss,
with higher mutual on the first R16 layout at 23017. Never infer actual
EMI certification or junction temperature from these idealized tests.

## What earned its cost

* All 11 copper edits passed native refill, DRC and readback. Five came
  from strict parents. All three Tone edits reduced matched loss and
  drop but only quiet also reduced receiver capacitance. Both Sampler
  edits reduced loss in separate finer-grid checks. Among six edits on
  diagnostic parents five reduced matched loss and drop. The remaining
  Mixer width edit had mixed loss. The quiet Bipolar edit lowered loss
  by about 76% and also lowered copper mutual and receiver capacitance.
  The combined edit lowered loss by about 82% but raised capacitance
  by about 76%. The edits introduce assembly flags requiring review.
  These results are additional experiments and receive no placement credit.
* Six automatic second attempts routed. The two Mixer attempts had four
  and two opens. All six routed automatic alternatives had higher receiver
  capacitance than the first R16 drawing, including the two diagnostic
  Bipolar pairs. The author revision had lower copper mutual than the
  automatic alternate on all four comparable strict pairs. Independent
  field meshes differed between some cohorts. These remain unpaired.
* Four pairs qualified for local selective refinement. Of 16 decisions
  the independent checks confirmed four, disagreed with four, could not
  resolve four and the skill abstained on four. All four contrary
  directions were on Tone loop quantities. Portable pickup can include
  ideal component closures whereas the referee measures copper mutual.
  These proxies cannot safely substitute for one another.
* Across 32 distinct model sessions there were 658,376 input and 37,028
  output tokens, with 233,088 cached input. Charging shared work per arm
  gives 329,379 tokens for Astra, 347,481 for R15 and 350,302 for R16.
  Model plus local stage sums were 1,955, 2,637 and 2,613 seconds
  respectively under concurrency. Local stage peaks were 636, 568 and
  828 MiB. The extra automatic route trials cost 1,089 summed seconds.
  Independent grading and copper experiments are outside those charges.
  These are not elapsed campaign times or an equal total CPU comparison.

## Next test

Separate choosing a placement from changing it. Keep the original and
R15 seed, test R16 copper alternatives on both, and use a cheap local
route check to reject opens before allocating a full solve. Compare
identical copper-only ports on both solvers before testing additional
package closure assumptions. Randomize one hint at a time and keep
the same routed draft across arms. The next holdout needs new circuit
families. The 0.14.1 retry patch has only the fixed-pose coverage replay
and regression tests, not another fresh author campaign.
