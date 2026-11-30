<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# PLAN: move the pinned physics scorer to integrate/2611 and re-score the stored baselines

Scope: the haslamres physics evaluator that scores every stored run (control-w48 and the sprints against it), and why
and how it moves to `integrate/2611`. Not here: the fixes it should carry ->
[dc-plan-defaults-2611](dc-plan-defaults-2611.md), [cell-window-memory](cell-window-memory.md); the re-scoring tool ->
[haslamres README](../../../tools/haslamres/README.md#re-scoring-stored-runs).
Keys: physics evaluator, physics_current, rephysics, control-w48, PVOUT, function-based recognition, evaluator id

## 1. What is pinned, and what it misses

1. A haslamres physics evaluation runs `tools/haslamres/physics_board.py` (`route.critical_recheck.board_physics`,
   `joint.scorecard.physics_total`) with a pinned haslam commit; its id covers `haslam/src` and `physics_board.py`.
2. control-w48 (the stored control for sprints): `physics_current` = `56dbacd4b38f` (harness and haslam 4fb99765,
   re-measured 2026-11-26 from `3814c9157282` at dfbd333e).
3. That haslam predates the circuit-recognition changes now on `integrate/2611`: `P?VOUT` output pins (obd-solar's
   LTC3115-1 U301 had no commutation cell, so its hot loop was not scored), converter output pins and unnamed switch
   nodes by function (plx), the topology rules for numbered nets. These change which modules `board_physics` finds,
   so module sets and values move together.
4. `board_physics` does not read `haslam.excite` except the PDN screener (`excite.pdn`): the DC-plan, heat and
   cell-window changes do not move stored haslamres physics. They move only intent evaluations
   (`tools/research/physics/eval_intent.sh`), which haslamres does not store; those were re-scored in
   [dc-plan-defaults-2611](dc-plan-defaults-2611.md).

## 2. Plan

| Step | What | Cost | Done when |
|---|---|---|---|
| 0 | Merge `fix/em-bridge-ends-2611` and `fix/em-precond-fallback-2611` into `integrate/2611` first, so the stored runs are re-measured once, by one evaluator | - | both merged; H = that pushed commit |
| 1 | `haslamres rephysics submit control-w48 --harness H --haslam H --prio 5` (dry run at 40667b83: evaluator `fb397b75379d`, 140 board jobs, 2 CPUs and 1.5 + 0.15 x size GB each) | 140 jobs | `physics_current` of control-w48 = the new id |
| 2 | The human reference layouts of the same boards, re-measured by the same job harness (`human_from: board`) | in step 1 | every board has a human row under the new id |
| 3 | Compare old and new per board: modules found (added/removed by kind) apart from value changes on unchanged modules; boards whose valued total moves > 5 % listed with the module that moved it | a script beside `rephys_cmp.py` | a table in control-w48's NOTES.md |
| 4 | Every sprint after this reads `physics_current`; arms scored by the old evaluator are re-measured, not compared across ids (one evaluator per in/out comparison) | per sprint | - |

Checks before step 1: `haslamres rephysics submit ... --dry-run` lists 140 jobs and the evaluator id; one board by hand
(`--only`) whose module set should change (a PVOUT or unnamed-switch-node converter) and one that should not.

## 3. Risks

1. Module ids pair method runs with the human run through the brief built from the task input: both are rebuilt by
   the new haslam, so pairs stay consistent; a board whose module set changes is reported in step 3, not hidden in a
   total.
2. Function-based recognition may add cells on boards that had none: their physics totals rise by construction.
   Step 3 separates that from value changes.
3. The two fixes change only inputs that crashed (bridge ends) or windows that would not fit (preconditioner): no
   stored physics value moves through them unless a mesh failed before.

## VERDICT

Pending: written before step 0. Undecided until steps 1-3 run.
