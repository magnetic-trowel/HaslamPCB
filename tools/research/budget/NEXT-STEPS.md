<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Stage budget allocation: state and next steps (2026-12-08)

Scope: branch `budget/alloc` (on main c381fc8a). Line still active: no verdict doc on main. Experiments, plans and
results under `$HASLAM_RESULTS/experiments/budget-alloc-*`; analysis scripts and tables under
`/var/tmp/$USER/budget-alloc/` (stage_profile.py and need_fit.py are committed here).

## Findings

- The staged run stopped after the first route at a median 0.57 of its budget (control-w48, 280 runs).
- Sweeps (budget-alloc-a2, 77 boards x 2 seeds before stopping): opens removed per extra CPU-h: finishing stage 16.6,
  route_share 0.95 11.0, 2 T 9.6, 4 T 6.8; place_share 0.6 unused; 0.5 T worse.
- Natural need (runs at 4 T where the stage stopped by itself): router 0.0092 pads^1.88 (R2 0.65), repair rounds
  0.0114 pads^1.87, placer 9.2 footprints^0.61; the budget grows as footprints^0.5. 16 % of staged runs starve the
  router or repair (median 486 pads): at 4 T they leave 8.6 fewer opens per run [4.8, 12.9].
- The placer's objective does not predict routing (18/39 boards right); the first route's opens predict the
  delivered board's (33 follow, 2 reverse). Best of 2 seeds by KiCad's rank: -1.09 opens per run [-1.51, -0.73].
- budget-alloc-a3's fresh attempts are invalid (a bug routed them as windows); tag archive/fresh-attempts-2612 and
  revert d814ca84 state a verdict that does not hold.
- budget-alloc-v (finishing stage on, all 280 runs): v1 -1.09 opens per run [-1.67, -0.66] but +0.36 DRC errors
  [-0.02, +1.04], failing the registered guard (+0.25); the errors are 3 runs on 2 boards (kbx81
  climatesprinklercontroller, atlantis: copper_edge_clearance, hole_clearance traded for opens). VERDICT.md there.

## Code on the branch (all default-off for the bridge alone; loop.split "need" is the joint default here)

7cfaf7c finishing stage in the staged run; 1b48a96 haslam.budget.NEEDS / stage_need / board_size / need_plan;
881b85a RateStop + haslam.budget.EXCHANGE (16.6 route, 5.0 finish opens per hour); fafe73e, 32426a6, 1d8d928
loop.branches (1 = off, bit for bit) and loop.branch_end, haslam.budget.Branches (CPU and measured-RSS limits);
b14f648 RateStop.round_cap; 5f9ecbc floors every stage at the old split of --time (small boards were starved:
hasanberkdasar). Tests: haslam/tests/test_joint_loop.py.

## Next steps

1. Finishing-stage errors (blocks the finish-on PR): find why the finish's repair / last-mile rounds lay copper at
   the board edge and at holes on kbx81 climatesprinklercontroller and atlantis; fix in the router, not the judge;
   rerun budget-alloc-v's v1 arm; PR 7cfaf7c alone when the guard holds.
2. budget-alloc-n6 (need, br2, ctl, v1; submitted at prio 4, unattended): analyse with
   `/var/tmp/$USER/budget-alloc/curve.py results.csv arms.json ctl` and against v1; report CPU-h and wall-h apart,
   br2's branches cut short / skipped (report handoff section) and peak RSS on vs off. Expect the same finish-error
   boards to show up in need too.
3. budget-alloc-nk6 (need at seeds 0-3): submit after n6 (`haslamres exp submit budget-alloc-nk6 --prio 4`; seeds 0-1
   are reused from n6), then best of K offline over each board's seeds (CPU = sum, wall = max).
4. Interfaces for the elastic and power-stage lines: haslam.budget.stage_need / register_need / Branches(branches=N);
   the M3 branch should take 7cfaf7c..5f9ecbc.
5. Open: the restart wrapper with the finish on (fewer attempts fit); route-only seed spread (no data); the placer's
   internal fixed shares (they do not bind today).
