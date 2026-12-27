<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Dead ends 2026-12: placer lines and rail clear

Scope: placer lines and one post-route rail pass that ended without a page: what was tried, evidence, why each stopped, what would reopen it, the tag that keeps its code. Not here: other December lines -> [dead-ends-2612](dead-ends-2612.md); the channel term as adopted -> [channel-term-and-custom-pads-2611](placement/channel-term-and-custom-pads-2611.md).
Keys: dead ends 2612 placer, rail clear, rail_clear, corridor clearing, part moves off rails, exp_rail_loss, place_chan_unfit_gate, unfit_parts, not_fitting, place_chan_edge, edge band, pad-to-edge channel, pose transplant, pose_tier, pose_source, pose oracle, g_B, g_M, g_P, placement gap, room plan, cutflow, roomplan_localize

**Code:** each item names the tag `archive/<branch>` (= branch tip at archiving) that keeps it. [C] = computed by our scripts from stored runs.

## 1. Rail clear: other nets ripped out of the rails' corridors after routing (rail_clear)

**Works, gain too small for its cost (not adopted)**; experiments `rail-clear`, `rail-clear-3`, `-4`, `-5`, 2026-12-20..21 (`rail-clear-2` is invalid: it ran against an old harness).

- **Tried:** `haslam.route.rail_clear`, run by the bridge between hot-loop clear and finish. Every rail track below its width cap defines a corridor; other nets' tracks and vias in it are ripped, a guard zone holds it, the last mile and one repair round route them again. From `rail-clear-2` on also single-part moves (smallest legal step off the corridor, one level of shoving). An attempt is kept when KiCad's DRC is no worse and the rail loss of the finished copper (power copper and reference planes planned without their gate) falls. 104 boards × 2 seeds, staged, against main `2300457`.
- **Evidence** (`rail-clear-5`, 207 pairs):
  - On the 192 pairs whose power-copper pass ran in the arm: physics sum −0.06. Rail loss on boards fully connected in both arms: 318.5 -> 311.3 mW, −2.3 % [−9.2, −0.1], 19 boards lower, 0 higher (78 boards). These pairs are selected by an outcome of the arm.
  - The other 15 pairs lost their power-copper pass (below): physics sum +8.8 each, so all pairs together are worse, +0.57 [+0.17, +1.09]; unconnected +0.11 [−0.01, +0.26], errors +0.02.
  - CPU 2.2×.
  - Size of the gain [C, read from the arm's logs]: 60 of 395 corridor clears and 38 of 164 part moves kept. Sum over the 104 boards 12.9 mW per run, 7.1 mW of it on one board; 5 boards gain more than 1 mW, the median board 0.
  - 252 of the 395 clears failed because the ripped nets could not be closed again: where a rail is narrow, the space beside it is needed.
- **Three bugs on the way, all about the run around it:** the pass used wall time that the joint loop keeps for its power-copper pass (32, 15, 14 and 15 runs in the four valid experiments delivered without that copper); part moves were written back at their placement poses, under copper routed for the new ones (7 of the 8 clean boards lost in `rail-clear-3`; `HaslamStages._routed_poses` on the branch fixes it, and main needs it only if a route stage starts to move parts).
- **Why dead:** a few milliwatts on a few boards for the price of a second start, which gains on completion and physics.
- **Reopen if:** boards with high-current rails (watts, not milliwatts, of avoidable loss) enter the target set. Then run it once, on the delivered board, with a budget of its own after the loop, so that it cannot take the kept wall time.
- **Code:** `archive/feat/rail-clear` 32f4bcf3d (`haslam/src/haslam/route/rail_clear.py`, `tools/research/routing/copper_bench/exp_rail_loss.py`, `exp_move_screen.py`). Host-only: `~/haslam-baselines/experiments/rail-clear*/VERDICT.md`.

## 2. Channel term switched off on boards with a part that fits nowhere (place_chan_unfit_gate)

**Did not work (stopped before routing)**; `chan-unfit-plan` stage 0, 2026-11-26.

- **Tried:** a third gate for the channel term beside the utilization and header gates (`pipeline.unfit_parts`: a movable part whose courtyard fits the outline in no rotation), meant to remove the +10 between-part shorts of `chan-ladder`.
- **Evidence** [C], 85 of the 96 `chan-ladder` boards: it fires on 20, nearly all by decorations (logos, drawing frames, `U$` symbols). It does not fire on dodgeclock-ble-remote, the one board that made the +10 (utilization 0.36), and it does fire on two of the largest winners (protocentral-pulse, matrixportal-s3).
- **Why dead:** the shorts had another cause, a printed antenna the placer did not see. Custom pads modelled by their copper removed them (13 -> 0, [custom pads](placement/channel-term-and-custom-pads-2611.md#custom-pads-by-their-full-copper)).
- **Reopen if:** never as a gate of the channel term.
- **Code:** `archive/place/chan-util-gate-rollout-v2` af81dea17 (last commit; the others are on main as #186).

## 3. Channels between pads and the board edge (place_chan_edge)

**Not worth an A/B (offline bound)**; 2026-12-25. The setting is on main, off.

- **Tried:** `exact.channel_edge_term` prices a movable part's pad that is too close to the outline for a track to pass. It was built for tinkerforge motion-detector, where the router reported a pad walled in by the edge.
- **Evidence:**
  - The motivating case was wrong: no movable pad ends in the edge band there, in any seed. The open came from an `Edge.Cuts` shape outside the closed outline, which the term does not see (plan addendum of `chan-gated`, on the branch).
  - Bound [C]: 488 stored staged runs of main (`c47c7ad3bd9a`, `ed9b120de495`; 121 boards). 1,421 of 82,652 movable netted pads lie in the band (copper-to-edge clearance + track + clearance). 182 of them are open against 101 expected at the same boards' rate elsewhere: 1.8× [1.2, 2.6]. The excess is 2.2 % of all open movable pads, on 13 boards, most of them with module or edge-connector rows that belong at the edge.
- **Why dead:** at most 2 % of the opens, below what a sprint resolves, and part of it cannot move.
- **Reopen if:** a suite of boards with movable parts crowded at the edge shows a larger share.
- **Code:** on main (`haslam/src/haslam/place/exact.py`); plan with the addendum: `archive/chan-gated-m6` 41454fe41, `tools/kaeres/experiments/chan-gated/PLAN.md`.

## 4. Pose transplant: which parts carry the gap to the human placement

**Undecided diagnostic, parked**; experiments `pose-transplant` (invalid, [audit](audit-2611b.md)), `-2`, `-3`, 2026-11-20..26. No method, nothing to adopt.

- **Tried:** hold one tier of parts at the human poses and let the placer place the rest: big (≥ 16 terminals and connectors), mid (big and ≥ 3 terminals), small (2 terminals). `place/pose_tiers.py`, `--set pose_tier=TIER --set pose_source=DIR`; the poses come from an oracle built outside the sandbox and checked by KiCad's DRC. g = share of the gap K − H in log1p opens closed by the tier, K = staged main, H = bridge on the human placement.
- **Evidence** (18 boards, 16 owners, seeds 0-1, all three tiers): opens K 453, big 375, mid 336, small 348, H 183. g_B 0.21 [0.03, 0.50], g_M 0.27 [0.07, 0.53], g_P 0.33 [0.10, 0.60]; g_M + g_P 0.60 [0.27, 1.00], although the two tiers cover every part. On 27 boards K − H is 0.88 [0.23, 1.42].
- **What it says:** in November the human placement left 0.4× the opens of ours on these boards, and no single tier explained it.
- **Left to do:** the arm `pose_tier=all` (every part held, staged path) separates the staged path from the placement; it was not run. The placer has changed since (crossing term, channel term, custom pads, feed loss), so K has to be measured again first.
- **Reopen if:** a placer change is chosen by part size, or the gap to the human placement is re-measured on current main and is still large.
- **Condition met (2026-12-25):** the gap is still large on main 80f485b (`spec12-main2`, 2026-12-18): clean 0.695 on our placement against 0.821 on the human one, −0.126 [−0.150, −0.100]. It grows with size: Δ log1p(opens) 0.04 below 100 pads, 0.23 to 300, 0.64 to 1,000, 1.61 above. The arm `pose_tier=all` is still to run.
- **Code:** `archive/exp/pose-transplant-3` 3fc250a2b (contains `pose-transplant-fix` c50478c21): `kae/src/kae/place/pose_tiers.py`, `tools/research/diagnostics/pose_oracle.py`, `pose_tiers.py`, plans and verdict under `tools/kaeres/experiments/`. The sprint tooling of the same branch is on main.

## 5. Room plan: the cut-overflow planner with part outlines (place/cutflow, model "edge")

**Not finished, parked**; branch `room-plan`, 2026-12-05..08. The branch's elastic engine is on main (#229); this entry is about the planner that gave the branch its name.

- **Tried:** the planner of [dead-ends-2611 § 3](dead-ends-2611.md#3-cut-overflow-routability-term) with true pad edges and courtyard corners as vertices, per-connection paths, and demand measured from routed tracks. Aim: tell the placer or the elastic seed where the board runs out of room. `tools/research/place/roomplan_localize.py` tests on stored boards whether the plan names the nets left open and the cuts the copper fills.
- **Evidence:** none recorded for this version. The earlier version ranked placements no better than wirelength (Spearman 0.21-0.28, kill line 0.3).
- **Left to do:** run `roomplan_localize.py` on stored runs of main. It is worth building on only if the length-matched AUC for open nets (`mauc_nover`, `mauc_umax`) is clearly above 0.5.
- **Code:** `archive/room-plan` 3d620d157 (`haslam/src/haslam/place/cutflow.py`, `haslam/tests/test_place_cutflow.py`, `tools/research/elastic/NEXT-STEPS.md`: the elastic line's notes of 2026-12-08). The branch's stage budgets by need came from `budget/alloc`; its fresh attempts are `archive/fresh-attempts-2612`.
