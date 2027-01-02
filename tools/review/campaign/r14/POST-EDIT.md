<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Can the routed operation close a gap to human copper?

This is an explanatory follow-up on the original material. We saw that
Lights and Scan favored the eligible original copper as saved, while
several routed edits on those circuits showed substantial savings
relative to the parent. This motivated a check of all fixed drafts.
We cannot count this experiment as a win on fresh model drawings.
The primary blank test ends after the two designated chances.

1. Include every one of the 27 enrolled parents. Keep the parent
   without a routed alternative explicit. For the remaining studies,
   use the original, parent and proposals within **one** independently
   graded edit cohort. Reconcile each with the earlier blank hashes.
   Use no pitch or numerical evidence from a different cohort.
2. First test the fixed default operation, unchanged across R13 and R14.
   Separately report an alternative if the compact, independently
   recorded portfolio identified a single minimum of total copper loss.
   No result from a held reply. Retain the parent when it has the lowest
   loss. These are two different tests. A visible minimum can occur on
   the same copper as the default. Do not sum the trials.
3. Check each selected layout against its parent and the original human
   PCB. Require the same joint evidence as the paired comparison, five
   loss methods, approved electrodes and all applicable variants. Keep
   human results both strict and conditional as saved. Distinguish a
   real change from already winning before the edit and from a missing
   direction. Countable reversals require a previously higher loss and
   a lower one after editing the same parent.
4. For every such reversal retain the other measured quantities and
   any costs that increased. A parent with an unavailable full thermal
   grade may still have a supported loss interval. Do not identify a
   general winner or treat missing axes as unchanged. A default edit
   shared with R13 gives no evidence of superiority over R13.

The parent set is a shared intervention selected across methods and
successes. A parent need not be a placement produced by R14. The
original ground-zone and refill caveats in [the main study](RESULTS.md)
also apply.

## What happened

Of 27 enrolled parents, one had no alternative. The [first edit and the
readback](post_edit14.py) both used copper that R13 could already draw.
The independent [loss check](verify_post14.py) matched every decision
against the raw paired intervals and checked each selected edit against
its R13 counterpart. This includes 26 default and 16 named operations.
The variants can have different file digests even when the physical
copper matches.

| Policy | Lower than parent | Unverified vs parent | Already ahead of original | Higher to lower vs original | Missing vs original | No human pair | Withheld | No edit |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Fixed default | 20 | 6 | 10 | 6 | 6 | 4 | 0 | 1 |
| Named loss minimum | 13 | 3 | 8 | 5 | 2 | 1 | 10 | 1 |

The two comparisons to the parent cover actual operations. The
remaining six columns partition the 27 starts. No supported choice
increased copper loss relative to the parent. All 16 named choices
were the forecast option. Ten readbacks withheld advice. Relying on a
suggestion alone would have missed one supported reversal. Four of the
ten already-ahead defaults and three of the eight already-ahead named
choices had a strict human reference. **Every reversal compares to a
human PCB that changed on refill.** Four defaults on Lights and two on
Scan crossed the original as saved. Those six refer to two published
boards. The reported grades refer to the drawings in the edit cohort.

### Why the original still matters

On Lights 12721, using the first R14 placement as parent, the
field loss intervals were 356.6–358.5 µW before editing,
54.81–55.54 µW with the default edit, 30.06–30.74 µW with the forecast,
and 172.2–174.7 µW for the original as saved. The current concentration
fell from 12.25–12.35 to 0.563–0.568 A/mm² on the forecast.
Clamped receiver coupling rose from 40–42 to 370–382 fF. The default
gave 125–128 fF, below the published 137–142 fF. The original also
had lower magnetic transfer than any of these three drawings.
All four default reversals on Lights increased coupling to the named
receiver compared with the parent.

On Scan 58309, starting from the first R13 placement, the forecast
also lowered loss. Mutual transfer increased. The two independent
models [disagree about the return](SHARED-RETURN.md).
Recheck fields and current concentration after editing and keep the
parent and intermediate copper available for physical comparisons.

```sh
python post_edit14.py "$GRADE" "$WORK" post-check
python verify_post14.py "$GRADE" "$WORK/controls.json" post-check/cases.csv edits/repeats.csv
```

Use the [normalized-copper report](marginal14.py) for `edits/repeats.csv`.
The stored axes include each named receiver once. The displayed
intervals are PEEC for loss. The decision separately requires agreement
of all four finite-volume variants.
