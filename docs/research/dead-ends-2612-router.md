<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Router lines closed in the branch triage of 2026-12-25

Scope: router branches that ended without a page on main: what was tried, the evidence, why each stopped, what would reopen it, and the tag that keeps its code. Not here: other December dead ends -> [dead-ends-2612](dead-ends-2612.md); thermal-relief ring -> [dead-ends-2611d § 13](dead-ends-2611d.md#13-thermal-relief-ring-that-keeps-out-other-nets-pads-gfix-thermal-ring) (addendum in § 5).
Keys: dead ends 2612 router, ground_side_cost, ground-side price, ground_side_repair, ground-side-ab, ground-side-ladder, ground-side-ladder-s1, ground-side-repair-ab, ground-side-confirm, cov_opp, cov_any, return_board, return_check, pin_first, pin-first access, crowded end, walled-in pin, router_patience, router_min_passes, stagnation_pass_limit, stagnation_min_passes, last mile requeue, thermal ring puzzle

## 1. Ground-side price: signals kept off the pour side of a two-layer board

**Superseded (never merged)**; experiments `ground-side-ab`, `ground-side-ladder`, `ground-side-ladder-s1`, `ground-side-repair-ab`, 2026-11-21 to 2026-11-26. `ground-side-confirm` was planned and never run.

- **Tried:** on a two-layer board whose input carries a ground pour on an outer layer, a track on that layer costs k times a signal layer's per length in Freerouting (2k against the preferred direction); k = 2 or 4 (setting `ground_side_cost`). `ground_side_repair=0` drops the price in the repair rounds.
- **Endpoint:** `cov_opp`, the share of signal track length directly over ground copper on the other layer, on boards both arms finish. A geometric measure, not the evaluator's physics. Checked against KiCad's own fills on 5 boards x 3 layouts: mean difference -0.008, largest 0.040.
- **Evidence** [C], route task on the human placement, against no price, 95 % bootstrap over owners:

  | Experiment | k | `cov_opp` | clean, net of the input's errors: gained / lost |
  |---|---|---|---|
  | ladder, 84 boards, seed 0 | 4 | +0.156 [+0.122, +0.194] | +1 / -8, -0.083 [-0.155, -0.024] |
  | ladder, seed 0 | 2 | +0.094 [+0.067, +0.124] | +1 / -6, -0.060 [-0.119, 0.000] |
  | ladder, seeds 0 + 1 (168 pairs) | 4 | +0.160 [+0.126, +0.196] | +3 / -10, -0.042 [-0.095, +0.006] |
  | ladder, seeds 0 + 1 | 2 | +0.100 [+0.073, +0.129] | +5 / -8, -0.018 [-0.066, +0.024] |
  | repair-ab, 18 boards chosen as seed-0 losers and winners, 36 pairs | 2 | +0.046 [+0.014, +0.078] | +1 / -4, -0.083 [-0.167, 0.000] |
  | repair-ab, no price in the repair rounds | 2 | +0.043 [+0.012, +0.074] | +1 / -4, the same |

  - The last verdict (both seeds) was "in, at price 4" by its registered rule, which asked only that the clean interval not lie wholly below 0. Seed 0 alone had rejected price 4. The default was to follow a confirming run on then-current main, which was not submitted.
  - The cost sits on large boards: 4 boards over 1,000 pads, open connections 154 -> 334 (k = 4) and 154 -> 210 (k = 2) over two seeds. Freerouting's first pass leaves more unrouted there; the repair rounds are not the cause.
- **Why it stopped:**
  - Task inputs carry no net pours since task spec 12, so the rule finds no ground side and does nothing.
  - The gap it was to close is gone. Main pours the reference on both outer layers of a two-layer board after routing (`haslam.route.ref_planes`, 2026-12-17), which costs no routing room. Measured 2026-12-25 with the same `return_board.py` on 60 two-layer boards (58 or more with the pours) of `joint-starts-1`'s control (main 2300457c, place-and-route, seed 0) against the human boards, 95 % bootstrap over boards:

    | Boards | `cov_opp` ours / human | difference | `cov_any` difference |
    |---|---|---|---|
    | all 60 | 0.578 / 0.498 | +0.080 [+0.016, +0.145] | +0.165 [+0.095, +0.239] |
    | the 48 whose human ground fill covers >= 0.3 of the two layers | 0.623 / 0.612 | +0.010 [-0.043, +0.064] | +0.073 [+0.028, +0.119] |

    Limits: other placements than the human's, one seed, a pseudo-fill instead of KiCad's.
  - k is a hand-set multiplier; a price for the default flow has to come from the physics.
- **Reopen if:** the evaluator's physics, not coverage, is shown to improve with the price on finished boards. Then the layer to keep clear has to be chosen from the brief before routing (no pour is in the input), and k derived from what a cut in the pour costs the returns that cross it.
- **Code:** `archive/route/ground-side-gate-main` 565777e3 (price, `ground_side_repair`, plans, root cause, verdicts) and `archive/route/ground-side-default-on-main` af8c22ce (default 4, `ground-side-confirm` plan): `haslam/src/haslam/route/ground_side.py`, `tools/haslamres/{quality,return_board,return_check}.py`. Host: `$HASLAM_RESULTS/experiments/ground-side-*/`.

## 2. Pin-first access: walled-in pins led out before Freerouting

**No gain shown (not adopted)**; experiment `pin-first`, run 2026-11-23, read 2026-12-25.

- **Tried:** TraceMaker's crowded-end order in our own grid router: on dense parts (>= 16 surface pads, density as a 1.3 mm pitch or tighter), every walled-in signal pin gets a strict track out to free space before Freerouting, most crowded first (`pin_first=1`, at most 60 counted seconds, unlocked copper). Hypothesis: most of the gain of the TraceMaker hybrid (`first_router=tracemaker`) comes from this order.
- **Evidence** [C]: the 30 boards of `mech/bga-pitch-0.4`, seeds 0-1, route task, control c2dd008a (`control-w47`), 95 % bootstrap over boards:

  | Paired difference | pairs | open connections | better / worse | added DRC errors |
  |---|---|---|---|---|
  | pin-first - control | 53 | -0.64 [-3.92, +1.68] | 10 / 12 | +0.57 [-0.23, +1.92] |
  | hybrid - control | 60 | -14.50 [-28.97, -2.47] | 29 / 20 | -1.50 [-3.68, -0.20] |
  | pin-first - hybrid | 53 | +10.77 [+0.70, +24.22] | 16 / 26 | +1.43 [+0.23, +3.11] |

  Clean 6 in every arm. 7 of the 60 runs hit the 60 min limit set for the campaign, on 6 boards, and are missing.
- **Why it stopped:** undecided against the control by its own rule, but the hypothesis fails: the pass is worse than the hybrid whose gain it was to recover. The hybrid's gain comes from TraceMaker's routing as a whole, not from the order in which pins are led out.
- **Reopen if:** the led-out stubs can be kept from Freerouting's rip-up (never checked whether they survive), or our own router routes whole connections in that order.
- **Code:** `archive/pin-first-access` 26b7b78e (`kae/src/kae/route/pin_access.py`, design note `docs/research/routing/pin-first-access.md`, `tools/research/routing/pin_first/verdict.py`; names from before the rename).

## 3. Stopping the router sooner after its best score (router patience)

**No gain (not adopted)**; experiment `router-patience-1`, 2026-12-22.

- **Tried:** Freerouting stops 10 passes after its best score and tracks the score only from pass 8. Arms: 4 passes from pass 1 (p4), 6 from pass 1 (p6), 4 from pass 8 (p4late); bridge options `router_patience`, `router_min_passes`, fork setting `autorouter.stagnation_min_passes`. Control: main bccc0bda, fork 2f6c369.
- **Evidence** [C]: 102 boards, seeds 0-1, 203 pairs per arm, 95 % intervals:

  | Arm | counted work | CPU, corrected for host load | clean (control 0.714) | unconnected | physics, both clean |
  |---|---|---|---|---|---|
  | p4 | -4.3 % [-6.8, -1.9] | +0.6 % [-1.7, +2.8] | 0.704 | +0.03 [-0.09, +0.12] | -1.4 % [-2.9, -0.0] |
  | p6 | -4.1 % [-6.0, -2.1] | +0.5 % [-1.4, +2.2] | 0.709 | +0.02 [-0.07, +0.10] | -0.4 % [-2.0, +1.0] |
  | p4late | -0.9 % [-2.8, +1.1] | -2.6 % [-4.3, -0.7] | 0.704 | +0.03 [-0.06, +0.12] | 0.0 % [-1.3, +1.9] |

- **Why it stopped:** at most about 4 % saved, the two measures of it disagree, and the work moves to the repair rounds (192 -> 218-255 rounds). The 11-17 % predicted from the logs of `starts-16` was an error: the first route's passes are about 35 % of router CPU, not all of it. Every arm's point estimate has fewer clean boards; no loss is shown.
- **Reopen if:** the first route's share of the CPU grows. Router wall time over 408 starts: first-route passes 36 %, optimizer 34 %, repair runs 24 %.
- **Code:** `archive/exp/router-patience` 2a8eb99e; fork branch `haslam/stagnation-min-passes` eec56c0. Host: `$HASLAM_RESULTS/experiments/router-patience-1/`.

## 4. Last mile: undoing a greedy pass that closed and ripped nothing

**Superseded on main (no A/B)**; branch of 2026-11-19.

- **Tried:** in the repair loop's greedy last mile (`txn=False`) a pass that lowers no open count and rips nothing is undone, and its net is queued again only when its own count fell. Cause: solar-small alternated between two nets for 3.5 h, each pass adding dead copper.
- **Evidence** [C], logs of three stored controls: such a pass that also added copper occurs 0 times in 681 runs (joint-starts-1 at 2300457c 208 runs, router-patience-1 at bccc0bda 204, spec12-main2 route at 80f485b9 269). No-gain passes are common (2,041 of 5,494) but, apart from 154 that touched another net, they joined nothing, so there is nothing to undo. Repeats are bounded by `RETRY_NO_PROGRESS`.
- **Reopen if:** a log shows `kept, N -> N open on 1 nets` with 1 or more joins.
- **Code:** `archive/route/lastmile-no-requeue` f421cb5c.

## 5. Addenda to earlier entries (measured 2026-12-25)

- **Net-carrying copper graphics in the last mile** ([dead-ends-2612 § 2](dead-ends-2612.md#2-last-mile-joins-net-carrying-copper-graphics-lmgfx)): its reopen condition is not met. Of 6,265 open connections in 1,089 route runs of `spec12-main2` (main 80f485b9), none has a copper graphic on either end.
- **Thermal-relief ring** ([dead-ends-2611d § 13](dead-ends-2611d.md#13-thermal-relief-ring-that-keeps-out-other-nets-pads-gfix-thermal-ring)): on main ff8ae780 the spoke corridor of a zone pin still lies over its neighbours' pads (the branch's unit test fails). The puzzle its reopen condition asks for, a 0.4 mm-pitch row with one zone pin and a 0.5 mm zone clearance, was built: our grid router finds the way out of both neighbours with the old corridor too, so the condition is not met. Freerouting, which gets the corridors as keepouts, was not tested on it.
