<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Dead ends and parked work 2026-12: converter stages, power distribution, budgets

Scope: side lines of the converter power stage, of power distribution and of the work budget that were closed or left
unfinished in December 2026. Not here: the stage builder and stages held by default (PR #280), which is live work and
has no verdict; the design of the stage flow -> [power-stage-synthesis](../topics/architecture/power-stage-synthesis.md).
Results are paired per board and seed, 95 % intervals; "undecided" means that no endpoint passed the Holm test.
Keys: board-aware stage search, stage pick by board trial, sf-sprint, planned heat, stage_synth beam, switch-node gap, sw_gap_h, coupling.edge, swnode-coupling-3, edge pickup of rails, budget need split, loop.split, RateStop, EXCHANGE, loop.branches, budget-alloc-n6, narrow before ripup, narrow_before_ripup, narrow_cost, pdist-pd5, stage reference lane, precise lane, transient_cell, ngspice stage transient

## 1. Board-aware stage search with verified interfaces (PRs #236, #240)

**Parked**: worse in a partial run, two causes found, the version with both fixes not run as a campaign.

- **Tried** (elastic stage path):
  - `stages.pick` scores each stage alternative by a short board trial instead of port lines; the winning trial's poses
    seed `loop.run`.
  - `io.load` releases a stage module that misses interface exits back to ordinary placement.
  - `stage_synth` runs a beam search over cell cores, each candidate's ports reserved and checked in KiCad
    (`haslam.stage.interface`).
  - Behind a flag, off: `--planned-heat on|off`, heat sources from the intent's DC plan.
- **Evidence** (`sf-sprint`, control 570dba03d05c on main 90ef3cf2, stopped on 2026-12-11 with 39 paired runs per arm on
  20 boards):

  | arm | clean | unconnected per run | runs without a board |
  |---|---|---|---|
  | search (3dfaaa93af58) | equal | +36.2 [2.0, 84.1] | 7 |
  | search + planned heat (81808f28f0a0) | equal | +41.7 [6.8, 89.6] | 8 |

  Undecided by the Holm test (p 0.125 and 0.0625 before correction), with every sign against the search.
- **Causes found** on the boards with stages:
  1. The pick's trial poses were reused as the seed without the full relax, so decoupling and ESD parts stayed away from
     their loads (one sensor board: physics 23.6 -> 772.6).
  2. The synthesis dropped a cell when no core closed its interface, where main exports it without reserved exits.
- **After the fixes**: keeping the pick, not reusing its poses, and exporting such a cell gave a physics geometric mean of
  46.6, against 89.7 for the control and 1286 for the search as run: 6 runs on 3 boards, too few for a verdict. The branch head fixes cause 1 in another way (full relax of the reused poses) and adds a synthesis
  deadline; no campaign ran it. In the same 6 runs a full relax of the reused poses, with the export for cause 2, was not
  enough: geometric mean 124.7, and bme280-array seed 1 stayed at 759.6 (control 21.0). This suggests not reusing the
  poses; 6 runs are too few to settle it. Both versions, unreviewed: tag `archive/housekeep/saved-stage-no-reuse` 279e7bab0 (first commit:
  full relax; second: poses not reused, 46.6; both with the export).
- **Reopen if:** stage picking by board trials comes back. Apply both fixes, then run the `sf-sprint` boards that have
  stage cells against current main. `stage/interface.py` lives on in PR #280, whose head on 2026-12-25 still
  reuses the pick's poses with the full relax; whether that hurts there is not measured.
- **Code:** tag `archive/board-aware-stage-search` f34c0cde02253b5bb356f9b14104aec5e4fa1ef3 (#240); `archive/claude/board-aware-stage-search`
  4d5ecf705dea9adbf885ddc497e8c8672065d779 (#236, same work on an older base). Host-only:
  `~/haslam-baselines/experiments/sf-sprint/`, `2026-12-10-stage-fanout/DEBUG-physics.md`.

## 2. Searched switch-node gap, and edge coupling onto rails

**The gap search: no gain. The evaluator part: parked.**

- **Tried:** the stage copper search also chooses the gap between the switch-node copper and other nets' copper
  (`sw_gap_h`). It is priced by a new observation, `coupling.edge`: the charge the switching edge drives into victims
  through the coupling capacitance. Victims come from the circuit and include supply rails, beside the nets an intent
  names.
- **Evidence:** three rounds. Round 1 priced the coupling wrongly. Round 2 widened the hot loop (loop loss 1.75x on
  partial data). Round 3 left the hot loop's own area alone and was judged by main's evaluator, seed 0:

  | endpoint, new / main | ratio |
  |---|---|
  | mW_eq | 0.976 [0.920, 1.036] |
  | loss.loop | 1.010 |
  | loss.swnode | 0.929 [0.821, 1.032] |
  | clean (124 pairs) | equal |

  `coupling.edge` itself exists for round 3 on 4 pairs only, so the effect it was built for is not measured.
- **Why dead:** no measured endpoint moved beyond its interval, after three rounds of repricing.
- **What is parked:** main's wideband evaluator adds capacitive edge pickup only for observers of kind `victim`. The
  branch also observes supply rails and victims derived from the circuit, and limits the edge by the switch's di/dt.
  That changes what is scored, so it needs its own decision, apart from the gap search.
- **Reopen if:** a board shows edge pickup that decides its result (then score it first and search the gap second).
- **Code:** tags `archive/stage/swnode-coupling-price` 854e8dbaa4beae379a029443aa75190b3b51b754, `archive/stage/swnode-coupling`
  (round 2) and `dead-end/swnode-edge-vt2` 2541713554b54a57a6243e879a106fc0b1d268a6. Host-only:
  `~/haslam-baselines/experiments/swnode-coupling*/`.

## 3. Work split by measured need, rate stop, parallel branches (budget/alloc)

**Dominated by giving every stage twice the work.** The finishing stage of the staged flow came from this branch and is
on main.

- **Tried:** `loop.split "need"` gives each stage a budget fitted to the board's size (95th percentile of the measured
  need), never what an earlier stage left. `RateStop` ends a stage's rounds when they remove fewer opens per hour than the
  run's next use of the time was measured to (`EXCHANGE`). With `loop.branches=2` the first route keeps searching in a second process
  while the board goes on to finishing; one judge picks the board.
- **Evidence** (`budget-alloc-n6`, 140 boards, seeds 0-1, 280 runs per arm):

  | comparison | clean | unconnected per run | counted work |
  |---|---|---|---|
  | need split vs the old control | 0.379 -> 0.429, better | -1.66 [-2.85, -0.45], better | 8.4x |
  | need split vs the flow with finishing | +0.011, undecided | -0.57 [-1.76, 0.74], undecided | 6.7x |
  | need split vs finishing at twice the budget | -0.004, undecided | +0.46 [-0.49, 1.82], undecided | 3.9x |
  | two branches vs need split | undecided | undecided | |

- **Why dead:** the gain over the old control is the finishing stage's. Finishing at twice the budget ends in the same
  place for a quarter of the counted work.
- **Reopen if:** a stage is shown to starve under its own budget on current main, where the stages after routing have
  fitted needs.
- **Code:** tag `archive/budget/alloc` 3e7d051ba46bde6ca87b4eaa0654e8f821b42c9f. The stored `REPORT.md` of
  `budget-alloc-n6` calls the runs incomplete; they are complete. `budget-alloc-nk6` was never submitted.

## 4. Narrow a rail before ripping up (exp/pdist)

**No gain.** The rest of the branch, the distribution term of the placer and the rail widths, is on main.

- **Tried:** wide rails cost completion. With `narrow_before_ripup` (Freerouting fork at 47ae773) rails are routed wide
  first; a connection routed later takes room from a rail in its way by narrowing the rail along its own path, and rips
  up only where that is not enough.
- **Evidence:** wide rails against none (`pdist-pd4`): nets failing the rail check 53 -> 19, unconnected +1.91
  [0.31, 3.69] per run. Narrowing against wide rails (`pdist-pd5`, 40513af7a527 vs 468c55c7ce92, 71 boards, seeds 0-1):
  clean 0.444 -> 0.437, unconnected +1.46 [-0.53, 3.53], errors +0.07; all undecided, none of the lost completion won back.
- **Why dead:** it was built to recover those connections, and the measured sign is against it.
- **Reopen if:** a log shows the narrowing firing often on boards that lose connections to wide rails; how often it fired in
  `pdist-pd5` was not counted.
- **Code:** tag `archive/exp/pdist` 94b15f5599a9f4a492b1c11539152ee4364ea0d0.

## 5. Precise lane beside the stage search, and a transient cell (power/m3-reference)

**Parked:** prototype with tests, never connected to a run that decided anything.

- **Tried:** `haslam.stage.reference` re-judges some of a running search's designs precisely (evaluator at 0.125 mm,
  averaged over 4 mesh positions), tracks the fast / precise ratio and ranking agreement against the measured noise, and
  raises a signal on divergence. `transient_cell.py` simulates one commutation loop in ngspice with device corners.
- **Evidence** (from the campaign's hand-over note; the replay reports it cites were on scratch and are gone):
  - The 0.25 mm judge reads about 11 % high on total loss, up to 68 % on loop loss and overshoot, but ranks designs
    within the noise.
  - The search's quote ranks total watts worse than the noise on 8 of 23 cells: the one real divergence.
  - The lane takes about 250 s per design, too slow to follow a search of 5-35 minutes.
  - Extracted and field-solved loop inductance differ by up to 2x in both directions on three boards; cause unknown.
  - The replayed searches predate evaluator changes #214-#217, so the numbers need a rerun.
- **Left to do:** replay searches made with current code; judge a sample of quote-rejected designs; take the transient
  cell's voltage, current and switching times from the facts file (it guesses them); a persistent simulator worker that
  reports non-convergence as a result.
- **Reopen if:** the reworked stage search keeps a fast quote that rejects designs before the judge sees them.
- **Code:** tag `archive/power/m3-reference` 96310387d257be8f13bc6a33e43c6e94d89db420. Host-only:
  `~/haslam-baselines/experiments/pst-m3/NEXT-STEPS.md` § 3.
