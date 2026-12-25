# haslam joint place-and-route loop

**Status:** undecided against staged. Best cp1 of the October merit comparison (0.305 on 213 boards), but undecided against [staged](haslam-staged.md) on clean boards (4 against 1) and with more opens on 50 boards, fewer on 21 ([merit-213](merit-213.md)). At equal compute, restarts of staged beat its windows on opens ([window-budget](window-budget-2611.md)). A synthetic precursor ties an equal-CPU restart portfolio.
**First published:** 2026-10-23, commit [7bd163f](https://github.com/magnetic-trowel/HaslamPCB/commit/7bd163f432a0ce4aeb115e0bc87f3777f70f4e2e) on branch `claude/vigilant-mayer-i91rrr` (feedback, windows and scorecard [c6ae9be](https://github.com/magnetic-trowel/HaslamPCB/commit/c6ae9be0d935bea6e481386ee2863f35a3c62206); theory and synthetic experiment [ba45def](https://github.com/magnetic-trowel/HaslamPCB/commit/ba45defde956f7d73cf07929345b86e4793cd1aa)).

Scope: measured numbers of the haslam joint loop (place, route, ask KiCad what went wrong, re-place and re-route small windows, keep a change only if a lexicographic scorecard improves), including the staged and human arms of the same A/B runs. Not here: loop design -> [joint-loop](../../topics/architecture/joint-loop.md); staged-only runs -> [haslam-staged.md](haslam-staged.md); synthetic setup -> [joint-place-route-experiment](../../topics/physics/joint-place-route-experiment.md); theory -> [joint-place-route](../../topics/physics/joint-place-route.md).
Keys: haslam joint loop, `haslam.joint`, joint-fixed, windows, feedback spots, congestion history, local re-place, local rip-up, `route_open`, lexicographic accept, per-item physics slack, finishing stage, `--route-parallel`, `--physics-fidelity`, cp1, cpk, module ratio, split C clock-bound, haslam joint loop (restarts)

Merit method **"haslam joint loop (restarts)"**: `joint-fixed`, 900 s base budget, 4-way restart wrapper with resume, haslam `78d3de7`. Results: [merit-213](merit-213.md).

## Idea and how it works

Starfish-style cell moves with partial re-route at PCB scale, judged by KiCad; worst case = staged result. Full design (parameters, rules): [joint-loop](../../topics/architecture/joint-loop.md). Component map:

| component | file | one line |
|---|---|---|
| iteration 0 | `joint/stages.py` | [`haslam place`](../placement/haslam-placer.md) → module stage (`haslam.route.critical_joint.optimize_modules`, guard pours `haslam-crit:`, [critical copper](../routing/haslam-critical-copper.md)) → [Freerouting bridge](../routing/haslam-freerouting-bridge.md) → judge (kicad-cli DRC + routed-physics recheck) = the staged pipeline |
| feedback spots | `joint/feedback.py` | unrouted corridors, DRC errors (placement-type with KiCad's shortfall), physics flags; weights 4 / 3 / 2 / 1 + rise + cover loss |
| windows | `joint/feedback.py` | spot parts + 2 mm margin, ≤ 6 parts and ≤ 35% of movable; re-route-only windows; growing retries (margin ×1.5 and +2 parts, ≤ 2×, within the 35% share) |
| congestion history | `joint/penalty.py` | PathFinder-style history on a 1 mm grid as static extra placer demand, u_b = (D_nets + D_escape + h_b S_b) / S_b |
| local re-place | `joint/replace.py` | annealer on the window, rest locked, 6,000 moves per part, `exact.repair(allowed=window)` ([haslam-exact-legality](../placement/haslam-exact-legality.md)); error-named parts bumped by shortfall + 0.15 mm, unrouted-named by 0.25 mm with a 0.3 mm routing margin (see below) |
| local rip-up | `joint/ripup.py` | only copper the move invalidates; window modules re-run |
| window router | `haslam/src/haslam/route/incremental.py` | `route_open` (open connections, ≤ 3 passes, optimizer off) + `lastmile.close` ([last mile](../routing/haslam-last-mile.md)) |
| acceptance | `joint/scorecard.py` | legality, unconnected, errors never rise; a board that becomes clean is always kept; another strict completion or DRC gain is kept if physics rises ≤ 10% of the incumbent per item gained; at equal completion and DRC, physics must fall > 0.5%; routed physics = Σ over modules of min(u, 5), missing module counted 3; rejected candidates still feed the history. `exact.configure("exact")` makes module values PEEC ([exact physics](../placement/haslam-exact-physics-before-routing.md)) |
| finishing stage | `joint/stages.py` | full bridge, critical copper locked; then the kept board's power copper, planes and return vias (`final_power_copper`, `haslam.route.finish.COPPER_PARTS`) in a budget of its own; with `--route-parallel P` the [restart portfolio](../routing/haslam-restart-portfolio.md) |
| budget | `joint/loop.py` | wall clock or counted work (`HASLAM_BUDGET=work`): 30% placer, 60% of rest first route, then windows, 20% (at least 120 s) kept for the finishing stage; no iteration cap; stop reasons via `tools/research/joint/joint_stops.py` |

**Bump and window margin are not the pnr dead ends.** [Bloat](forces-and-fields.md) inflated every part near a failed net and re-placed the whole board by HPWL; completion fell from 0.863 to 0.748 and dense boards stopped fitting. [`seq_margin`](sequential-controls.md) grew every keep-out a priori. Here the growth stays inside one window and is dropped before it costs legality; the result is kept only if acceptance prefers the re-routed board, so the worst case is a wasted iteration. Ablation `placement-decide-joint` (haslam `680c30e`, 71 boards the loop had left open, k = 3; the two arms finished only 45 of them): undecided, both stay on. All three attempts together lean against the extra room (opens, geometric mean per board: bump off ×0.90 [0.79, 1.00], window margin off ×0.91 [0.79, 1.03]), but the lean is all in attempt 0, where the default's run was reused from two to four days earlier; that run had more opens than the same method's own later attempts (later against earlier ×0.85 [0.74, 0.97]). Attempts 1 and 2, run side by side: bump off ×0.96 [0.85, 1.07], margin off ×1.00 [0.88, 1.12]. The 26 boards left out are the larger ones (median 469 pads against 274). Only the window repair reads the two settings; the staged flow (`--max-iters 0`) never does ([`placement-decide-ab.sh`](../../../tools/haslamres/experiments/placement-decide-ab.sh)).

**Acceptance thresholds have an absolute floor.** The 0.5 % tolerance and the 10 %-per-item slack scale by max(1, Σu), not by Σu: one unit of Σu is one module at its full allocation, so below that the thresholds are 0.005 and 0.1 per item in absolute terms (a relative tolerance with an absolute floor, as in Python's `math.isclose`, PEP 485: "no value is small relative to zero"). Σu is 0 on boards where no module was measured, and a purely relative rule would then reject any physics rise at all. In the 136 single-run joint reports stored in `~/haslam-baselines` (`haslam-joint-loop` 6145a3cd; restart-wrapped runs keep no loop report), 68 % of decisions that carried physics had Σu < 1, and 33 had Σu = 0. Scaling by Σu alone would change none of the 172 equal-completion decisions and 1 of the 56 completion gains (0.334 → 0.371, +11 %, for one item: kept now, reverted under the relative rule). The floor is kept.

**Copper is reported; the copper tie-break is off.** Each scorecard and iteration row carries `track_length_mm` and `vias`, the efficiency layer of [quality-metrics](../../topics/verification/quality-metrics.md). With `--set eff_tiebreak=1`, a candidate that ties on everything above is kept when its copper dominates: no more vias and over 1 % shorter, or fewer vias and no longer. PCBWorld's potential prices the same terms lightly (0.5 × WL / board size and 0.2 per via, against 1 per unconnected net). 157 of the 172 equal-completion decisions above were exact physics ties, which is where the tie-break would act. The A/B `eff-tiebreak-ab` (213 merit boards, haslam `680c30e`, k = 1) found no gain: cp1 0.305 → 0.300 (1 board won, 2 lost), opens ×1.00 [0.95, 1.06], and on the 133 boards both arms route fully a median change of 0 vias and 0 % length. It stays off.

**Synthetic precursor** (`jpr_joint_vs_sequential.py`; setup, arms and numbers in [joint-place-route-experiment](../../topics/physics/joint-place-route-experiment.md)). Diagnosis of staged failure: objective mismatch (HPWL or RUDY vs length and vias vs loop L), asymmetric authority (placer cannot see copper, router cannot move parts), physics observability (loop L, plane cuts exist only with copper). Lessons used in haslam (keep hard constraints hard, renegotiate drifting route state, joint search refines a converged sequential start) → [method lessons](../../topics/physics/joint-place-route-experiment.md#method-lessons-c).

## What we tried

- A+B at [4814e11](https://github.com/magnetic-trowel/HaslamPCB/commit/4814e11fbd34efeeaca6646f631083f54d9713df): 33 boards, k = 2, 9,000 s, score v7, KiCad 10.0.7, `joint` kind; arms staged, joint, human + Freerouting 2.5.0. Physics from [`joint_physics.py`](https://github.com/magnetic-trowel/HaslamPCB/blob/archive/research-prototypes-2611/tools/research/joint/joint_physics.py) (archived; Σu and module values from `critical_recheck.board_physics` on the scored board; unreliable where hops are open).
- Six split-C boards with switching cells at [a28bd84](https://github.com/magnetic-trowel/HaslamPCB/commit/a28bd84fca0c45f669f144479b004b674bacaa26), k = 1, 9,000 s.
- Local, 6 split-B boards, seeds 0/1, 900 s: with and without the last mile in the loop, `--physics-fidelity multi`; `--route-parallel 2` on the six split-C boards (2,400 s, seed 0).

## Results

| run | joint | staged | other | source |
|---|---|---|---|---|
| A+B, 9,000 s, cp1 / cpk | **0.909** / 0.909 | 0.879 / **0.939** | human + FR 0.455 / 0.455 | [joint-ab-4814e11](../../../bench/results/2026-10-24-joint-ab-4814e11.md) |
| A+B completion; errors per board | 0.989; 0 | 0.988; 0 | 0.896; 2.61 | same |
| A+B routed physics, attempt 0: module ratio vs human (median), sum u, worst rail | **0.78**, **1.011**, 56.8 mOhm | 0.824, 1.225, 64.0 | human layout 1.0, 1.292, 47.2; human + FR 0.926 | same |
| A+B loop behaviour | stops "clean" 53x, "no improvement" 11x; never > 77% of budget; 504 windows routed, 37 kept; 12 finishing tries, 3 kept | | | same |
| split C, 6 boards, 9,000 s: clean, legal, unconnected, errors; module value | 3/6, 6/6, 44, 0; 1.01x | 3/6, 5/6, 86, 6; 1.06x | human + FR 0/6, 6/6, 131, 121 | [portfolio-ab-0465818](../../../bench/results/2026-10-24-portfolio-ab-0465818.md) |
| split C loop behaviour | 4 of 6 stop on time; 52 window and 3 finishing router timeouts | | restart portfolio with the bridge: all 12 split-C attempts clean in ≤ 450 s (why `--route-parallel` exists) | same |
| 6 split-B, 900 s, last mile in loop (seeds 0/1): clean; module value vs human | 4 / 5; 0.75 / 0.88 | with last mile 5 / 5; 1.24 / 1.33 (without: 3 / 4; 1.18 / 1.39) | | [joint-last-mile-local](../../../bench/results/2026-10-24-joint-last-mile-local.md), earlier [joint-loop-b6](../../../bench/results/2026-10-24-joint-loop-b6.md) |
| same, haslambench cp1 / cpk | 0.667 / 0.833 | 0.833 / 0.833 | | same |
| same, completion gap | PMW3610 7 / 6 unconnected | 4 / 5 | | same |
| `--route-parallel 2`, 6 split-C boards, 2,400 s | 3/6 clean; iteration 0 took 1,214-1,471 s on four boards; window routers timed out 4 of 53 times (doubling budget); window restarts improved 7 of 21 windows; portfolio finish at P = 2 never beat the loop's board (libresolar 98 vs 44 open, canhw 49 vs 18) | | | same |
| synthetic precursor (N = 30/50, 5 seeds, equal CPU) | beats its own sequential start 10/10; ties an equal-CPU restart portfolio 5/10; proxies miss near-equal placements | | | [joint-place-route-experiment](../../topics/physics/joint-place-route-experiment.md#results-c) |

Per board, A+B: joint beat staged on olimex dcdc-50-5-12 (staged illegal → joint clean), paw3395 (9 → 2 unconnected), ch552g (sum u 3.71 → 1.03); worse on badjeff-pmw3610 (4 → 5 unconnected) and bipolar-power-supply (sum u 0.87 → 1.28).

Evidence behind design rules:
- Per-item physics slack: on ch552g a window made the board clean (1 → 0 unconnected) while sum u rose 1.17 → 2.88 (a flat 10% slack reverted it); on noisecard a strict physics-never-worse rule reverted 15 → 7 open at +33% physics.
- Window size cap: a 12-part window on a 15-part board was a global re-place (17 → 28 open).
- Shortfall bump: on olimex a fixed 0.15 mm bump had not cleared 7 hole-clearance errors of 0.19–0.63 mm.
- First route without last mile when a finishing stage follows: PMW3610 iteration 0 234 s without, 381–518 s with; `lastmile.close` on a window 16–24 s on PMW3610.
- Freerouting cost per open connection 1–2 CPU s (noisecard: 28 open, 17–19 CPU s): a window is cheap only while its rip-up stays local.

All A+B and split-C runs are one benchmark run each (k attempts); local runs are 2 seeds on 6 boards.

## Verdict

Undecided against staged on clean boards: on A+B cp1 0.909 vs 0.879 is one board of 33, and staged has the better cpk (0.939 vs 0.909). Module physics was much better there. The floor is the run's own iteration 0, not a separate staged run. Not shown on large boards: on split C iteration 0 takes most of the budget and windows with many open connections run out of router time. The synthetic study says joint search refines, does not cold-start, and does not beat restarts at equal CPU; real boards agree that it refines. The slack and "clean is always kept" rules are design choices (confirmed by the user after the first A/B). On the merit boards (2026-10) the physics advantage over staged is small (Σu lower on 33 boards, higher on 22) and the opens are higher. On 160 easier boards at equal compute the loop had 18 % lower module physics than restarted staged, 61 % more opens and 14 fewer clean boards ([window-budget](window-budget-2611.md#physics-at-equal-compute-on-boards-that-route-loop-physics-matched-2026-11-11)).

## Several starts (open branch, 2026-12)

One joint run places several seeds, routes each and keeps the best board. Branch `feat/joint-starts` (`haslam.joint.starts`), not on main on 2026-12-25; its 16-start study is on `exp/starts-16`. Measured there:

- **joint-starts-1** (104 boards, 4 starts against 1): clean 0.660 → 0.748 (+0.087 [0.039, 0.146]), opens −1.22 a board [−2.10, −0.55], physics −0.94 [−1.53, −0.34], CPU ×3.3. The single-start control drew a low seed: against the average single start the clean gain is +0.048 (0.683 → 0.731). No control at equal CPU was run.
- **starts-16** (102 boards): clean 0.618, 0.657, 0.672, 0.681, 0.699, 0.716 at 1, 2, 3, 4, 8, 16 starts. Choosing a start from its placement alone does not work (61 % right on completion, 53 % on physics, held out).

## Open questions

- The portfolio finish (`--route-parallel`) routes from scratch and loses the loop's work; its 9,000 s arm (`joint-pf`) was never run. Resuming the bridge from the kept board instead worked in the restart wrapper ([restart-last-slot](restart-last-slot-2611.md)).
- Boards with no room: PMW3610 sensor boards. Board 15 × 30 mm, 2 layers, no pours; the locked sensor U1 (PTH, 16 pins) fills the lower half; every small part sits at y ≈ 82–95 mm. Open connections run from that cluster to U1's pad columns (x = 144.7 and 155.3). Windows pick the parts that wall them off (C10, C7, C5, C2, R1 at y ≈ 91–92) and are the most-tried windows, but the band between cluster and U1 is full. Closing it needs a re-place that spreads the cluster upward, more than a window's 5–8 parts.
- Clean boards with a flagged module run to the clock (oasis, aftonsparv locally).
- Placement errors the placer leaves (libresolar: 2 clearance errors) are repaired first, but on a clock-bound board few windows run.

## Code

- `haslam/src/haslam/joint/{cli,loop,stages,feedback,penalty,replace,ripup,scorecard}.py` (about 2,100 lines when published); uses `haslam.place`, `haslam.route.{critical_joint,bridge,incremental,lastmile,portfolio}`.
- Run: `PYTHONPATH=haslam/src python -m haslam.joint.cli run IN OUT --time S --seed N [--max-iters N] [--no-modules] [--no-physics] [--start PLACED] [--route-parallel P] [--physics-fidelity fast|exact|multi] [--no-finish] [--set KEY=VALUE]`.
- Study tools: `tools/research/joint/{joint_stops.py,run_joint_ab.sh}`, [`tools/research/joint/joint_physics.py`](https://github.com/magnetic-trowel/HaslamPCB/blob/archive/research-prototypes-2611/tools/research/joint/joint_physics.py) (archived; successor `tools/haslamres/physics_board.py`); synthetic experiment `tools/research/physics/jpr_joint_vs_sequential.py`, `rt_jpr_stats.py` (instances from `tools/research/solver-bench`). Tests: `haslam/tests/test_joint_*.py`.
- First appearances: loop, stages, rip-up, CLI [7bd163f](https://github.com/magnetic-trowel/HaslamPCB/commit/7bd163f432a0ce4aeb115e0bc87f3777f70f4e2e); feedback, penalty, replace, scorecard [c6ae9be](https://github.com/magnetic-trowel/HaslamPCB/commit/c6ae9be0d935bea6e481386ee2863f35a3c62206); per-item slack [db05af5](https://github.com/magnetic-trowel/HaslamPCB/commit/db05af54d04792d0132b44e0ca33334d94f650d6); history hook [759f0e8](https://github.com/magnetic-trowel/HaslamPCB/commit/759f0e88554741e7b83c6c25f99279304c3be9a1); `route_open` [93f0f47](https://github.com/magnetic-trowel/HaslamPCB/commit/93f0f47504cd945ddf0022dc67bd26ede7b85989); `--route-parallel` [9ae9507](https://github.com/magnetic-trowel/HaslamPCB/commit/9ae95073129de4f4ff83ecfc8fb371872230b0e2); month-plan precursor (module stage -> routing -> recheck -> re-tweak) [beb47b4](https://github.com/magnetic-trowel/HaslamPCB/commit/beb47b41286f5628feffa88bad45ab691fc28375); synthetic study [ba45def](https://github.com/magnetic-trowel/HaslamPCB/commit/ba45defde956f7d73cf07929345b86e4793cd1aa), stats [0dfe51a](https://github.com/magnetic-trowel/HaslamPCB/commit/0dfe51aadd1968b83f8425a2197befc98c3d32ea).

## Related

[haslam-staged](haslam-staged.md), [haslam-placer](../placement/haslam-placer.md), [critical copper](../routing/haslam-critical-copper.md), [routing dead ends: re-tweak loop](../routing/haslam-routing-dead-ends.md), [status 2026-10-25](../../topics/architecture/status-2026-10-25.md).
