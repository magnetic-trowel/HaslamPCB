<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Held-out test protocol

Scope: confirming a change on boards no experiment was tuned on: the two suites and how they were drawn, who may look and when, the test and its boundary, the ledger, retiring the pool. Not here: screening a change -> [experiment tiers](experiment-tiers.md); how to run a sprint -> [bench/suites/README](../../../bench/suites/README.md).
Keys: held-out boards, holdout, holdout-hard, holdout.py, confirm, confirmation test, held-out ledger, holdout-ledger, fresh seeds, --fresh-seeds, --control-commit, sequential boundary, O'Brien-Fleming, early look, winner's curse, pre-registration, retiring boards

## Two steps to a default

1. **Screen** on the sprint suites ([experiment tiers](experiment-tiers.md)). Outcome: promising or dropped. Not a default.
2. **Confirm** on `holdout.txt`: one new seed, one change (or one bundle of screened changes) against main, tested as below. Only a confirmed change is stated as an improvement; a bundle is split only when it fails.

Why the sprint cannot do both: its ~104 boards and seeds 0 and 1 had served a median of 93 experiments each by 2026-12-24, and one sprint finds a true +3.4-point clean effect about 40 % of the time while overstating those it finds 1.6-fold (null and power simulation on 16 stored starts of one method per board).

## Suites

| suite | boards | condition | read as |
|---|---|---|---|
| `holdout.txt` | main stratum, 566, one per owner | DRC-clean as drawn, 10+ footprints | the test |
| `holdout-hard.txt` | hard stratum, 60, one per owner | fully routed as drawn, 10-400 footprints, and 6+ layers, a BGA or over 150 footprints (each class in turn) | on its own, described, never pooled with the main stratum |

- Both: in no other suite list, no owner in a sprint suite, no owner twice over the two lists, not a copy of a suite board (same footprint, net, track and via counts).
- Draw: `tools/haslamres/holdout.py draw`, seed 20261224: owners shuffled; of an owner's boards one the public can fetch again before one it cannot, then one no experiment of up to 1,500 boards ran on, then at random. File order is the drawn order; the first half of the file is look 1.
- Check: each drawn board is prepared (task spec 12) and passes [`haslam.feasibility`](../architecture/feasibility-check.md) on its route and joint-fixed inputs; a main-stratum board's human layout must also pass the benchmark's own scoring (`qualified`), so a clean result is known to be possible. A board that fails gives its place to its owner's next one.
- Excluded on input facts only. No board was left out for a score, a CPU time or a crash of any method. `bench/suites/holdout-candidates.csv` lists every candidate, its place in the draw, and why it was left out.
- Drawn 2026-12-24 from 942 main candidates of 613 owners: 34 candidates left out because the human layout fails the benchmark's scoring, 26 because no part can move or no net needs copper, none that does not prepare, none infeasible. Hard: 533 candidates of 378 owners; of those checked 3 have nothing to place or connect and 1 is infeasible (`ball_grid_cannot_escape`).
- Main stratum: easier than the corpus; 520 of 566 have 2 layers, median 25 footprints (10-504). Its result is about such boards. 82 had been run in an earlier experiment (`exposed`), none in a suite.
- Hard stratum: 25 boards with 6+ layers, 24 with a BGA, 44 over 150 footprints; median 180 footprints. Only 1 of the 60 human layouts passes the benchmark's scoring, so read open connections and errors there, not clean.

## Rules of use

| rule | detail |
|---|---|
| Who may look | the session that owns the use, at the looks below. Nobody else opens a held-out board's runs, output, log or score, for any purpose, while the pool is in use |
| What may be learned | the pre-registered numbers. A held-out board is never debugged, rendered, or named as the reason for a change; a crash is reported by its error text and reproduced on another board |
| Before the first run | a ledger line, and a `PLAN.md` with the primary endpoint, the secondary ones, the margin of "not worse" and the decision rule |
| Seeds | `--fresh-seeds`: derived from the experiment's name, so none is chosen and none is used twice |
| Runs | both arms in one campaign; the control is not reused from another use |
| Failures | a run that fails or gives no board is not clean and stays in the denominator; a job lost to the host is run again |
| How often | one use per question. The same change is not tested again after "undecided", unless the change itself differs |
| Dropped boards | none after the draw. A board that turns out broken stays in, for both arms, and is replaced when the pool is retired |

## Test

One seed per board; more boards beat more seeds at equal cost. Primary endpoint: clean, exact McNemar on the boards where the arms differ.

| look | boards | stop when p ≤ | critical \|z\| |
|---|---|---|---|
| 1 | first half | 0.00516 | 2.797 |
| 2 | all | 0.0480 | 1.977 |

- O'Brien-Fleming boundary, 5 % two-sided over both looks (simulated: 5.05 % of 400,000 null trials). Two looks at 0.05 each would give 8.3 %.
- `holdout.py read EXPERIMENT --look 1` prints no effect when the boundary is not crossed. `exp report` and `compare.py` show effects at any time: not run before the last look.
- After the primary: the secondary endpoints of the plan, Holm over them; physics only on modules closed in both arms, open modules as their own endpoint.
- Detectable at 80 % power with 566 boards: 3.2 points of clean, 2.8 % of physics (scaled from a simulation at 600), if held-out boards are undecided as often as sprint boards [expected].
- Always shown: boards with identical output in both arms, the largest board's share of each total, failed runs per arm, counted work, the hard stratum.

## Commands

```bash
K="python3 tools/haslamres/haslamres.py"; H="python3 tools/haslamres/holdout.py"
# ledger line and PLAN.md first
$K sprint NAME --base staged --commit SHA [--set KEY=VALUE] --suite holdout --fresh-seeds \
   --allow-over-cap "held-out: no board is left out for its cost" --smoke 2
$H half 1 > half1; $H half 2 > half2
$K exp submit NAME --prio 0 --only @half1; $K exp submit NAME --prio 0 --only @half2     # the queue takes them in this order
$H read NAME --look 1      # when half 1 is done; crossed: cancel the rest
$H read NAME --look 2
```

## Retiring

After about 10 uses, or at once when somebody has looked at the boards outside the rules, half of the pool (the older half, else the first half of the file) moves to an ordinary suite and as many boards are drawn anew under a new seed. The ledger's pool is not repaired by deleting the board that was looked at.
