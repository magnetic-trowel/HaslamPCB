<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Running an experiment: the sprint procedure

Every experiment starts here. Tiers and rules: [experiment tiers](../../docs/topics/verification/experiment-tiers.md); how the lists were built: [below](#how-the-suites-were-built).

1. Branch off current main, make one change, push it. The control is main when you run step 3 (its sha is recorded): if
   main has moved since you branched, merge origin/main into the branch and push again.
2. Write `$HASLAM_RESULTS/experiments/NAME/PLAN.md`: the question, the one change, the metrics it is compared on.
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
4. Stop. When the queue reports the end: `haslamres exp report NAME` (step 3 prints it).
5. Verdict: worked, did not work or undecided, paired per board and seed, on all outcomes together (completion, DRC errors,
   physics): keep the arms no other arm beats on every metric, and state each trade with its numbers. The report's physics
   guard flags an arm that bought completion with worse physics; it is a reading, not a gate. For a change to the whole
   flow, read `joint-fixed` first. Write the verdict into the experiment folder. Only a change that worked goes on to `ladder.txt` (`haslamres exp create ... --tier ladder`); `canary.txt` runs weekly, not per experiment.

Main's control (`SPRINT_BASES` in `tools/haslamres/haslamres.py`; one attempt per seed, no restart wrapper, no
operating facts, counted-work budget 900 s × sqrt(footprints/40)): `--base bridge` is the bridge on the human placement,
`--base staged` places, then bridges. At `dfbd333e` with fork `37b1a8b` these are exactly the methods of the former
weekly control `control-w48` (`288a499c28d9`, `85993b60a886`); experiments made against `control-w48` or `control-w47`
keep their stored results.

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

There is no CPU-hour cap by default. With `--cpu-cap H` at submit, `haslamres exp report` and
`haslamres exp watchdog NAME` project the total from finished jobs and cancel the queued jobs past the cap. The
reason goes to `WATCHDOG.md` in the experiment folder. To have it checked hourly: `haslamres exp install-timer NAME`.

## How the suites were built

Four lists for the [experiment tiers](../../docs/topics/verification/experiment-tiers.md), plus `merit-213.txt` (the 213
merit boards, an archived regression set). Built by `python3 tools/haslamres/suites.py --tags DIR` (seed 20261120) on
2026-11-20 from the results index (100,968 runs), the board-tag suites and the corpus manifest; the same inputs give
the same lists. Rebuild monthly, with a new seed for the random part.

| suite | boards | 4+ layers | footprints, median (range) | CPU-h per method-run of all | boards with own history |
|---|---|---|---|---|---|
| `sprint-frontier` | 59 | 22 | 61 (14-257) | 14 | 59 |
| `sprint-quality` | 80 | 40 | 64 (17-149) | 26 | 24 |
| `ladder` | 300 | 154 | 80 (5-400) | 198 | 94 |
| `canary` | 28 | 20 | 476 (195-2056) | 30 | 22 |

- Shared rules: one board per owner (the account of the board's repository in the corpus manifest), and no owner
  shared between the two sprint suites and the ladder. Human-clean: tag `human_drc_errors.clean` and a prepared task
  whose human layout is clean and complete (`usable_with_reference`).
- `sprint-frontier`: 48 boards that responded in past two-arm A/Bs (open connections differed in at least a third of
  3+ board-seed pairs; mean 0.73), ranked by response per CPU-hour, at most 0.5 CPU-h per run and 400 footprints, a
  quarter with 4+ layers; plus 12 boards drawn at random from the same cost and footprint range. All have run as
  route and place tasks. Built with 60; `acmo0-pedalboard-power-supply-diy-alim10o` was dropped on 2026-12-25 (from
  `merit-500.txt` and `sprint-manifest.csv` too): it has no board outline, in the board file, its archive, an earlier
  revision or its drawings, so every layout has KiCad's `invalid_outline` error and any outline would be invented. A
  rebuild that draws it again must leave it out (feasibility finding `no_board_outline`).
- `sprint-quality`: human-clean, 15-150 footprints, 2 or 4 layers, drawn evenly over the tags `pw_dcdc`,
  `pw_cell_buck`, `dec_rich`, `an_crystal` × layer count.
- `ladder`: human-clean, drawn evenly over six footprint bands (5-20, 21-50, 51-100, 101-150, 151-250, 251-400) ×
  (under 4 layers, 4+); 79 boards have over 150 footprints.
- `canary`: the 10 merit boards over 1,000 pads and the 18 human-clean boards over 400 footprints.
- CPU-h: the sum of each board's mean CPU-h per method-run in the index (corpus sweeps and the human reference left
  out); a board without history gets the mean of its footprint band. This mixes cheap and costly methods. At the
  rates of the restart-wrapped `s2-merit213` controls, one seed of `sprint-frontier` is about 54 CPU-h (bridge) or
  69 (staged place-and-route); `haslamres exp create` prints the estimate it uses.

### Mechanism suites and coverage

- `mech/<name>.txt`: one list per mechanism and per standard kind of circuit (60: `bga` and its ball-count and pitch
  bands, `fine-pitch`, `diffpairs`, `buck`, `pours`, `usb`, ...), for experiments on that mechanism:
  [mech/README](mech/README.md). Built by `python3 tools/haslamres/mechsuites.py --tags DIR`.
- [COVERAGE](COVERAGE.md): per kind, the usable boards, human-clean boards and owners in the corpus and
  the kind's boards in each suite, by size and layer count; the holes. Built by `python3 tools/haslamres/suite_coverage.py --tags DIR`,
  which also writes `sprint-quality-additions.txt` and `ladder-additions.txt`: boards of kinds the two suites held
  too few of. They are separate lists; the original suites are unchanged.
