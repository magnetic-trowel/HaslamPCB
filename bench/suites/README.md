<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Running an experiment: the sprint procedure

Every experiment starts here. Tiers and rules: [experiment tiers](../../docs/topics/verification/experiment-tiers.md); how the lists were built: [bench/README](../README.md#experiment-tier-suites).

1. Branch off current main, make one change, push it. The control is main when you run step 3 (its sha is recorded): if
   main has moved since you branched, merge origin/main into the branch and push again.
2. Write `$HASLAM_RESULTS/experiments/NAME/PLAN.md`: the question, the one change, the endpoint that will decide it.
3. `python3 tools/haslamres/haslamres.py sprint NAME --base bridge|staged --commit SHA [--set KEY=VALUE ...] [--suite S]`
   registers main's control (origin/main now, with the Freerouting fork `bench/freerouting.ref` names there) and your
   arm (the control's recipe at SHA with those settings: each `--set` key is checked first by the arm's own
   `haslam.settings`, so a misspelt, ambiguous (`passes`: say `bridge.passes`) or mistyped key is refused here), creates the
   experiment on one suite (`--suite`:
   a file in `bench/suites/` or `bench/suites/mech/`; default `sprint-frontier.txt` + `sprint-quality.txt`) with seeds 0
   and 1, tier sprint, and queues it at priority 5. Stored runs of the control are reused only where its method matches
   exactly (same haslam and harness commit, fork build, recipe, KiCad: an earlier sprint on the same main); on the other
   boards the control runs in the same campaign and is stored for later sprints on that main. The arm runs the fork its
   own commit pins (`--fork SHA` for another installed build). Cost and the 0.5 CPU-h board limit come from the
   control's own runs, else board history. It prints the estimated CPU-hours (no total
   limit: size the campaign by it, large enough for a result without bogging down the shared host). It refuses a board
   over the limit, or a `--commit` not built on origin/main (`--allow-off-main "REASON"` if it must be), and says what to
   do: `--skip-over-cap` drops the boards over the limit, `--allow-over-cap "REASON"` keeps them when the question needs them (the plan says so). Two settings: `--arm A:K=V --arm B:K=V`, one campaign.
   `--smoke 2` queues two boards first; then `haslamres exp submit NAME --prio 5`. `--param parallel=8` reserves 8 CPUs per
   job for an arm whose router runs 8 threads; `--note TEXT` goes into each arm's method description.
4. Stop. When the queue reports the end: `haslamres exp report NAME && haslamres quality NAME --control '<control name>'`
   (step 3 prints it). `haslamres quality` is on branch `quality-report`, not merged yet: run it from a checkout of that branch.
5. Verdict: better, worse or undecided, paired per board and seed; write it into the experiment folder, with the report's
   physics guard (a flagged arm bought completion with worse physics: say why that is acceptable, or it is not better). Only a change that
   is better goes on to `ladder.txt` (`haslamres exp create ... --tier ladder`); `canary.txt` runs weekly, not per experiment.

Main's control (`SPRINT_BASES` in `tools/haslamres/haslamres.py`; one attempt per seed, no restart wrapper, no
operating facts, counted-work budget 900 s × sqrt(footprints/40)): `--base bridge` is the bridge on the human placement,
`--base staged` places, then bridges. At `dfbd333e` with fork `37b1a8b` these are exactly the methods of the former
weekly control `control-w48` (`288a499c28d9`, `85993b60a886`); experiments made against `control-w48` or `control-w47`
keep their stored results.

## Router test set: fixed placements for comparing routers

`router-set.csv` has 45 placed, unrouted boards on which the pinned Freerouting fork left opens: 11 human placements and
34 placements from the 16 starts of `starts-16`, one a board, each with its time budget, pad and layer count and the
hash of the board file. Use it to compare routers alone, with nothing else changed. Boards whose opens no router could
close (a pad no track can reach, a net tie walled off by its own copper, task rules tighter than the source design) are
left out. The rows were chosen because a stored fork run failed on them, so a second fork seed is the null and rates
are not corpus rates. It is a table, not a `--suite` list for `haslamres`.

The boards are other people's designs, so only their hashes are in the repo. `tools/research/routing/external/make_suite.py`
rebuilds the placements from the results store, and `--check` compares a folder with the table; the built folder is
`$HASLAM_RESULTS/experiments/router-trial/placements`.

## BGA and fine-pitch baseline: the CPU-limited TraceMaker hybrid

Experiments on ball grids or fine-pitch escape (`mech/bga*.txt`, `mech/fine-pitch.txt`) compare against the
TraceMaker hybrid, not the bridge: on `mech/bga-pitch-0.4` it left 15.2 fewer opens per pair than the bridge
[-29.7, -3.2] (experiment `tm-hybrid`). Its stored runs are in experiment `hybrid-bga-w47` (method `76e995d20a60`):

- Recipe: the bridge control plus `first_router=tracemaker, tracemaker=db5950f4-thread-cpu-clock,
  ball_escapes=false, tm_clock=cpu, tm_seconds=500`, `--param parallel=8`. Code: branch `hybrid-baseline-w47`, made before the
  rename (#163); keep it, the stored runs pin it. The same code is on main (`haslam.route.tracemaker`).
- Clock: each of TraceMaker's 8 variants stops after 500 CPU-seconds of its own thread, not wall time
  (`haslam.route.tracemaker`, tm_clock "cpu"). The build comes from
  `PATCH=thread-cpu-clock tools/research/routing/tracemaker/install_tracemaker.sh`.
- Repeatability: not exact. Two runs of TraceMaker alone at 500 CPU-s per variant gave identical boards where the
  search had converged (solokeys). Where it was still improving they differed by 1 open of 86, with the same vias
  (logicbone). On the old wall clock, how much search a variant gets depends on host load.
  Details: `$HASLAM_RESULTS/experiments/hybrid-bga-w47/REPEAT.md`. Exact repeats need TraceMaker's `--work` budget.
- An arm on top of it: `haslamres sprint NAME --base bridge --control-method 76e995d20a60
  --commit SHA --set ... --suite mech/bga-pitch-0.4 --param parallel=8 --allow-over-cap "BGA boards are the mechanism"`.
  The control is the hybrid's recipe run at main (haslam, numba cache and Freerouting fork of main); the arm is that
  recipe at your commit with your settings. The hybrid costs about
  1 CPU-h per run, so the per-board limit needs `--allow-over-cap`.
- `76e995d20a60` was registered before the rename (#163): its command runs `kae.route.cli` from kae paths, which main
  does not have, so it cannot run at main. Register the hybrid once as a method with main's bridge control command plus
  those settings (`haslamres method add ... --kind route`) and give that id to `--control-method`. The stored runs of `hybrid-bga-w47` are of w47 code and are not reused:
  the hybrid at main runs in your campaign and is stored for later experiments on the same main.

Every campaign records a CPU-h cap at submit (`--cpu-cap`, default 40; over it is recorded as an override). `haslamres exp report` and
`haslamres exp watchdog NAME` project the total from finished jobs and cancel the queued jobs past the cap. The
reason goes to `WATCHDOG.md` in the experiment folder. To have it checked hourly: `haslamres exp install-timer NAME`.
