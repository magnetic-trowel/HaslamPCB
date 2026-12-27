<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Dead ends 2026-12: evaluator and cell planning

Placement-physics experiments of late November 2026 (`plx`) and evaluator branches that did not land: what was tried,
the evidence, why each stopped, what would reopen it. Code: tag `archive/<branch>`. Other lines: [dead-ends-2612](dead-ends-2612.md).
Keys: dead ends 2612 evaluator, plx, cell_budget, careful hot-loop budget, cell_parallel, nearest mutual caps, bulk_term, bulk pull, power_pull bulk, accept_guard, iteration 39, PRECOND_PATCH, PATCH1_SHARE, control-w48 re-score

The `plx` corpus runs are staged place-and-route arms against the stored control of the time, 2 seeds, paired by board
and seed, B − A with a 95 % bootstrap over boards. All numbers are measured; the evaluators are those of 2026-11, before
the plane-layer and open-loop corrections, so read signs, not decimals. Folders: `$HASLAM_RESULTS/experiments/plx-*`.

**What the line taught.** Giving the placer structures it did not recognize paid (converters recognized by function:
module physics −0.92 [−1.61, −0.29] on 120 boards; on main since #200). Re-pricing structures it already had did not:
its closed-form loop inductance ranks human-routed cells only moderately against the field solve (Spearman 0.51 on 69
cells) and reads about twice too high.

## 1. Tighter hot-loop budgets in the placer (`plx/cell-careful`)

**Worse.**

- **Tried:** `cell_budget=careful`: each cell's loop budget held between its critical inductance and twice that.
- **Evidence:** 286 boards. Cells' u +0.16 [+0.03, +0.31], module physics +0.13 [+0.003, +0.27], clean 269 -> 267,
  worst rail +3.0 mOhm [−1.1, +7.0] (`plx-cell-careful/VERDICT.md`).
- **Why:** budget and loop come from the same weak closed form, so a tighter budget pulls the wrong capacitors and
  costs other copper.
- **Reopen if:** the placer prices loops with an estimate that ranks cells well against the field solve.

## 2. Parallel input capacitors in the placer's loop model (`plx/cell-parallel`)

**No gain.**

- **Tried:** `cell_parallel=nearest` (the nearest capacitor alone) and `mutual` (parallel branches with mutual inductance).
- **Evidence:** 279 boards. Nearest: module physics +0.10 [+0.001, +0.21]. Mutual: +0.04 [−0.07, +0.16], clean 269 -> 273
  of 558 runs (`plx-cell-parallel/VERDICT.md`; field check of 69 cells in `FIELD.md`).
- **Why:** every closed form tried ranks the cells about equally (Spearman 0.51 to 0.54).
- **Reopen if:** as for 1. Mutual inductance between *routed* loops is another question, not answered here.

## 3. Pricing bulk capacitors by their physics reasons (`plx/bulk-physics`)

**Worse than the distance term it was to replace.**

- **Tried:** `bulk_term=` loop, AC resistance, regulator stability, and joins of them, instead of the plain pull of
  bulk capacitors to their converter.
- **Evidence:** 130 converter boards. Worst rail +8.8 to +11.6 mOhm for every arm with the loop or AC term; none lowers the
  hot loop's AC loss significantly (x0.81 to x0.98); AC resistance raises the PDN's worst impedance ratio by 0.06 [+0.01, +0.11]
  (`plx-bulk-physics/VERDICT.md`).
- **Why:** bulk capacitors pulled in take the room of the rail's copper.
- **Reopen if:** the term is priced together with the rail's feed loss, which `power_pull=i2r` now prices for every rail (#324).

## 4. Pulling bulk capacitors to the converter (`plx/bulk-pull`, the `bulk` half)

**A trade, not adopted.** The setting is on main (`power_pull=bulk`); its I2R half was reworked and is the default (#324).

- **Evidence:** hot-loop AC loss x0.80 [0.69, 0.93] (104 boards), stability loops' u −0.20 [−0.35, −0.08], worst rail
  +3.2 mOhm [+0.07, +6.4], module physics −0.01 (279 boards; `plx-bulk-pull/VERDICT.md`). The first I2R form did not help:
  module physics +0.14 [+0.007, +0.28].
- **Why not adopted:** it buys AC loss with rail resistance through a distance budget, not a price of either.
- **Reopen if:** `both` is measured on current main, where I2R is the reworked feed term. It has not been.

## 5. Refusing a joint-loop window that breaks a met relation (`plx/accept-guard`)

**Parked, undecided.**

- **Tried:** loop option `accept_guard`: on an equal KiCad rank, refuse a window that breaks a relation the incumbent met,
  or pushes a coupling victim further over its budget, before module physics decides.
- **Evidence:** replaying the window that motivated it (a feedback capacitor moved from 2.2 to 15 mm, the victim's u from
  2.2 to 52), it reverts it. Live on one board, 4 seeds: 20 refusals, relations met 112 -> 112, errors 16 -> 16. On 80
  corpus boards it never fires: they state no relations (`plx-accept-guard/VERDICT.md`).
- **What is left:** relations are also lost in windows kept for a better KiCad rank and in the placement itself, so the guard alone
  cannot hold them. Decide it on boards that state relations. It changes the accept rule that #337
  rewrote (`scorecard.physics_change`, open modules compared by name): port it on top of that.

## 6. A memory-saving preconditioner before a coarser pitch (`fix/em-precond-budget-2611`)

**Superseded by #266.**

- **Tried:** a hot-loop window over its memory budget kept its pitch with 1 x 1-cell preconditioner blocks when 0.77 of
  the estimate fitted.
- **Evidence:** one window: 62.6 GB measured against 82 GB estimated; L 7.57 -> 7.67 nH against the coarser pitch.
- **Why:** #266 cut the solver's peak by 22 to 64 % and took the host's free memory out of the budget, so a pitch is coarsened only
  under a limit set on the process or after a failed allocation, where the 1 x 1 blocks are already tried first. The
  0.77 is one measurement of a solver that no longer exists.
- **Reopen if:** windows are still coarsened (`window.coarsened` in an evaluation) on a host that could hold them.

## 7. Plans to re-score the November control (`docs/control-w48-rephysics`, `plan/physics-scorer-2611`)

**Obsolete.** Both describe re-measuring one stored November control with a corrected evaluator. Comparisons now run
against current main, so no comparison reads that control. The evaluator fixes themselves are on main.
