<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# haslamres: results store for routing and placement methods

`haslamres.py` keeps every routing and placement any method has produced, keyed by board. For
each result it records the exact code that produced it, linked to the commits on GitHub, so it
can be rerun. Its jobs run unattended through the [haslamq](../haslamq/README.md) queue. The store
lives in the home directory: `~/haslam-baselines`, or `$HASLAM_RESULTS`.

## Schema

There are three kinds of record. Each is identified by a hash of what defines it.

| Record | Defined by (hashed) | Also stores |
|---|---|---|
| **method** | kind, runner (haslambench adapter + the sha256 of its whole Freerouting install, a `--command` template, or the human reference), parameters, KiCad version, code components (`repo` + `commit`) | a human-readable `name`, description, GitHub links, a copy of the binary, `installs` (each Freerouting install it runs: sha256, source commit), the build note, patches for uncommitted code |
| **run** | method id + board + attempt (+ task) | output board, logs, CPU and memory, the router's own report, the harness commit that ran it, the experiment that asked for it |
| **evaluation** | evaluator id: the content of the code that scores (git blob/tree ids of `score.py`, `tools.py`, `boardfiles.py`, `kicad_scripts/` for the DRC scorer; `haslam/src` and `physics_board.py` for physics; `haslam/src` and `rails_board.py` for rail physics) + KiCad version | the score of one run |

Consequences:
- The same recipe always gets the same method id, under any name. Changing any commit, flag, timeout, binary or KiCad version gives a new id. Names may repeat across versions; the id tells them apart.
- A harness commit that does not touch scoring keeps the same DRC evaluator, so its scores stay comparable. A scoring change makes a new evaluator, and runs gain a new evaluation beside the old one. Runs are never redone for that.
- An **experiment** is a view: methods × boards, plus reports. A run that already exists for a method on a board is reused. Comparing a new router against the baseline only runs the new router.
- A task spec bump gives every board a new task id, but a run still counts on the new task when the task it ran on had the same content (see [Task aliases](#task-aliases)). Only boards whose prepared input changed are run again.
- Code must be pushed when it is registered, so every link works (origin is asked, not the local tracking refs). `--allow-dirty` freezes uncommitted work as a local snapshot commit and saves its patch next to the method.
- What is recorded is checked. A job refuses a frozen checkout not at its commit or with a changed tracked file, and a method whose recorded Freerouting install (adapter: its copy under `bins/`; `--command`: each `haslam-freerouting-fork-<sha>` its template names) no longer hashes the same: launcher, jars, runtime and config all count. A fork rebuilt from the same commit differs byte-wise (build date), so it fails too; `method add` with the same arguments records it again (a `--command` method keeps its id). `run.json` records the installs and `env`, the `HASLAM_*`, `JAVA_*`, `OMP_*` and thread settings the job's harness got.
- Only the session that created an experiment rewrites its `experiment.json` (`exp submit` changing tier or cap, `rescore submit`, `rephysics submit`); another session needs `--override-session`.

## Layout

```
~/haslam-baselines/
  methods/<method-id>.json            name, recipe, code (repo, commit, link), binary copy, build note
  evaluators/<eval-id>.json           what scores: code ids, KiCad version, commits with links
  bins/<slug>-<sha8>/                 the exact router binaries methods run
  code/HaslamPCB@<sha12>/ frozen worktrees (+ .venv / .venv-haslam) the jobs run
  boards/<board-id>/
    board.json                        corpus row
    tasks/<task-id>/task.json         prepared task (board sha256, task spec, KiCad); human DRC
    tasks/<task-id>/input-drc.json.gz the task input's DRC report, strict-profile report and footprint refs (score 16+; see Re-scoring)
    tasks/<task-id>/input-blocking.json the input's errors no method can avoid or inherit (`winnable`)
    tasks/<task-id>/content.json      content hash of the prepared task, per harness commit that prepared it
    prepare-failures/<harness>.json   when a harness could not build the task
    overrides/<name>.json             recorded rule changes (haslam.feasibility.overrides) an experiment created with
                                      --overrides <name> runs the board under: another task id; the original stays
    incomplete/<slug>.<method-id8>.a<attempt>.j<haslamq job>/   a killed job's unfinished attempt, for diagnosis (see Killed jobs)
    runs/<slug>.<method-id8>.a<attempt>/
      run.json                        method, task, harness commit, timing, CPU, router outcome
      output.kicad_pcb.gz             the method's output board
      adapter.log.gz, router-report.json, board.ses.gz, artifacts/ (router input, kept when a bug was seen)
      restarts.json                   restart.py's per-attempt log; each route attempt's `fr` holds its Freerouting telemetry: `loops[i].unrouted` per pass, whole `fallback` attempts, `start_necked`, `pour_connected`, `pour_cut_off` (one entry per logged line), for the first routing and each repair round; top-level `fr_raw` says what fr-telemetry.tar holds and how much was dropped; since 2026-11-20 every attempt, kept or discarded, also has `trace` (about 1 kB: stage seconds, opens and errors after each stage, the nets still open), `budget_ledger` (its `[haslam.budget]` charged seconds by kind) and, with restart.py `--diagnose` (off by default), `diagnosis` (haslam.route.blocked on its board, 60 s of counted work, uncharged); top-level `diagnose` (`{"off": true}` without the flag) and `cpu_total_s` (the run's one CPU figure); a completion-first run has `phase_logs` (each phase's attempts)
      fr-telemetry.tar                every Freerouting run's whole log and result file, `<attempt>/<name>.gz`; attempts' telemetry together stay within 20 MB as stored per run on a board (restart.py, FR_RAW_LIMIT): past that the bulkiest raw parts go first, and `manifest.json` in the tar lists each one kept or dropped
      restart-report.json             the kept attempt's own report (a joint loop: iterations, windows, stop reason)
      restart-report-origin.json      when that board was resumed or had a final pass: the report of the fresh attempt it descends from
      evals/<eval-id>.json            score (DRC), physics or rail physics (`rails`), per evaluator; <eval-id>.drc.json.gz;
                                      <eval-id>.eval.json.gz: the raw haslam.excite.evaluate output of a rail evaluation
      bugs.json                       bug records of this run
  experiments/<name>/
    experiment.json, boards.txt       methods, harness and haslam commits, evaluators
    REPORT.md, results.csv            per method: cp1, xc, k, cpk, completion, not closed, DRC errors, timeouts, CPU, physics;
                                      paired tests against a baseline (below); column definitions in "Report columns"
    bugs/BY-SIGNATURE.md, index.jsonl bugs grouped by signature: the work list for a fixing agent
  index.sqlite                        rebuildable cache over everything (haslamres index)
```

Run folders read as `fr-fork-master.3f9a1c2e.a0`: the method's name, then its id, then the attempt.

## Killed jobs

A haslamq job that is killed (its `--timeout`, `haslamq cancel`, a memory or scratch overrun) gets SIGTERM and haslamq's
`kill_grace_s` before SIGKILL. The job passes it on: haslambench stops the running attempt (`haslambench.stopping`, outside the evaluator's files; its command gets
SIGTERM and 30 s) and records it as `killed` with its log and its board so far, unscored, and starts no more;
`restart.py` stops its attempts (10 s), judges none, and writes `summary.json` and `HASLAM_WORK` with `killed`; haslam exits
through `SystemExit(143)`, so its `finally` blocks and the budget report (`[haslam.budget]`; with `HASLAM_BUDGET_GAP`, the
gap lines in each attempt's log) still come out. Attempts that had finished are stored as runs (without physics if the
kill came first; `rephysics` measures them), so a retry is no second draw of them. Every other attempt (and one whose
scorer failed while stopping, which may be the stop itself) goes to
`boards/<id>/incomplete/<run>.j<job>/`: `run.json` (status `killed_<reason>`: timeout, cancelled, oom, disk,
preempted; `incomplete` says how far it got), the adapter log or the method's live `method.log`, `restarts.json` and
each attempt's log, `output.kicad_pcb.gz` (the board so far), `drc.json` if it was scored, and the job's log, within
20 MB per job (logs first, a big one only its tail). They are not runs: `exp status` and `missing` do not see them, so
a retry runs them again; `exp report` counts the attempt as `killed_<reason>`, not clean; `haslamres board ID` lists them. A SIGKILL leaves
no store entry, but the job's haslamq log has each step and attempt as it started (`[start] ...`, restart.py's
`[restart ...]` lines) and haslamq salvages the scratch's logs (`~/.haslamq/jobs/<id>/salvage/`).

A job that ends without being killed but leaves one of its own (method, attempt) pairs without a run (an attempt the
job's deadline starved, a preparation that was starved or failed, an attempt haslambench wrote nothing for, or a run
the experiment does not count) names each one and exits 1, so haslamq reports it failed rather than ok. A board's
attempts may be split over several jobs (`--method ID@N`); each job runs only its own attempts: haslambench runs
attempts 0..k-1, so the job gives every other attempt a stand-in `attempt.json` (status `other_job`) that
haslambench's resume skips.

A task's id is the hash of one recipe, built by `task_recipe` alone (the board file's sha256, the harness's task spec,
the kind, KiCad, the corpus's `dru_fix` and the experiment's constraint override): the experiment that looks for runs
and the job that stores them name the task the same way (`tests/test_task_identity.py` fails on a second construction).
`haslamres exp submit` (also with `--dry-run`) predicts, for every board and every task its job would prepare, the
recipe from the corpus row, the experiment's rule changes, the preparing harness's task spec and this host's KiCad, and
refuses to queue anything if one is not the task the experiment counts (naming board, kind and differing field). Right
after preparing, a job compares the tasks it actually prepared the same way and stops before any method runs.

## Commands

```bash
K="python3 tools/haslamres/haslamres.py"
$K method add human --reference
$K method add "freerouting 2.5.0" --binary ~/.cache/haslambench/freerouting-2.5.0-linux-x64/bin/freerouting \
   --code router=https://github.com/freerouting/freerouting@v2.5.0 --build "release asset freerouting-2.5.0-linux-x64.zip"
$K method add "fr-fork master" --binary ~/.cache/haslambench/haslam-freerouting-fork-37b1a8b/bin/freerouting \
   --code router=~/.cache/haslambench/src/freerouting --build "tools/research/routing/install_freerouting_fork.sh 37b1a8b"
$K method add "haslam bridge" --command "{py:haslam} -m haslam.route.cli route {input} {output} --seed {attempt} --time {timeout}" \
   --code haslam=.@origin/claude/vigilant-mayer-i91rrr        # place / joint: --kind joint; place adds --param probe=freerouting
$K method list
$K exp create NAME --method "freerouting 2.5.0" --method "fr-fork master" [--boards @ids.txt] [--tier ladder] --description "..."
$K exp submit NAME [--limit 20]       # one haslamq job per board that lacks a run; re-submitting resumes
$K sprint NAME --base bridge|staged --commit SHA [--set K=V]   # a sprint experiment in one command (below)
$K exp status NAME; $K exp report NAME [--baseline METHOD]; $K exp install-timer NAME   # report + index hourly
$K exp fresh NAME                     # exit 1 when results.csv may lack runs (jobs pending, runs newer); check before using it
$K board BOARD_ID                     # every method's run of this board, with its scores
$K rerun ~/haslam-baselines/boards/ID/runs/RUN [--submit]   # the code, binary and command; queue a reproduction
$K index                              # then e.g. sqlite3 ~/haslam-baselines/index.sqlite 'select ...'
```

A method runs with the harness commit recorded in it, and an experiment's jobs run the
experiment's frozen copy of `haslamres.py`. Code changes after `exp create` therefore change
nothing in that experiment.

## Tiers

`exp create` and `exp submit` print the experiment's estimated CPU-hours and refuse a board over its tier's per-board
limit ([experiment tiers](../../docs/topics/verification/experiment-tiers.md)). There is no total CPU-hour limit: the
session sizes the experiment by the estimate. `--cpu-cap H` (`exp submit`, `sprint`) is the session's own budget for the
cost watchdog; without it there is no cap.

- **Estimate.** Method-runs to make (boards × methods × attempts at `create`; the runs still missing at `submit`; the
  human reference not counted) times each board's price (`board_pricer`, the one pricing of the guard and
  `--skip-over-cap`), CPU-h per method-run, the first that exists:
  1. the control's own stored runs (a sprint: `cost_from` in `experiment.json`; exists once a sprint on the same main ran it);
  2. the board's mean in `index.sqlite` (`suites.history`: runs an experiment asked for, corpus sweeps left out; it
     mixes methods, so a restart-wrapped haslam method costs several times the estimate);
  3. killed jobs (`boards/<id>/incomplete/`, never in the history): the longest killed attempt's CPU, else its wall
     time, or the footprint band's mean if more; none recorded a time: unpriced;
  4. the mean of its footprint band in the index;
  5. none (no index, or one without history): unpriced.
- **Cost weight.** A method whose CPU ceiling (`timeout_s` × `parallel`) is above that of the method its boards are priced
  from counts as that many runs (`--param parallel=8` over a one-thread control: 8). `--set` settings are not priced
  ahead.
- **`sprint`** (default): no board over 0.5 CPU-h per method-run. An unpriced board counts as over. Without
  `index.sqlite` only boards with stored control runs can be priced: the rest are refused until `haslamres index` has
  built it.
- **`--tier ladder`, `--tier canary`**: no per-board limit. The tier is recorded in `experiment.json`; `exp submit NAME --tier T`
  changes it. An experiment created before the tiers counts as `sprint` when it is submitted again. Nothing checks that
  a ladder experiment passed sprint first; the guard says so.
- **Overrides.** Raising the tier (`--tier ladder|canary` at `create` or `submit`) goes to `overrides` in
  `experiment.json` (what, session, time); `--allow-over-cap "REASON"` (`create`, `sprint`) goes to `over_cap` (reason, boards), `--allow-off-main "REASON"` to `change.off_main`. A reason must not be blank. The report
  header lists them all, with the tier, the cap and the arm's diffstat over main.
- **`sprint NAME --base bridge|staged --commit SHA [--set K=V ...] [--arm NAME:K=V,K=V ...] [--suite S]`** is the one-command path
  ([procedure](../../bench/suites/README.md)). It needs `experiments/NAME/PLAN.md`; fetches origin/main and
  registers main's control of that base (`SPRINT_BASES`: haslam and harness at main, the Freerouting fork
  `bench/freerouting.ref` names there; recorded as `control` with `main` and `fork`), and the arm as that recipe with
  `haslam` and harness at SHA, the fork SHA pins (or `--fork`) and the settings appended; creates the experiment
  (harness and evaluators at main) on the two sprint suites, seeds 0-1, with `--reuse-runs`; submits at haslamq priority 5 (`exp submit --prio`); prints the
  verdict command. With `--reuse-runs`, `exp create` estimates only the runs still to make.
  - `--suite S`: one suite, a file in `bench/suites/` or `bench/suites/mech/` (recorded as `suite`). Default: both
    sprint suites.
  - `--arm NAME:K=V,...` (repeatable): several treatment arms in one campaign; `--set` applies to all of them.
  - Stored control runs are reused only when their method is the control's (one id: same haslam and harness commit,
    fork build, recipe, KiCad), i.e. from an earlier sprint on the same main. Boards without them get the control run
    in the same campaign; they are listed as `control_fill`, and later sprints on that main reuse those runs.
  - `--control-method ID`: a stored command method whose recipe, run at main (haslam, numba cache, fork), is the control
    instead of main's `--base` recipe (the BGA baseline, [procedure](../../bench/suites/README.md)).
  - `--skip-over-cap` leaves out the boards over the per-board limit or unpriced (`skipped_over_cap`). `--allow-over-cap
    "REASON"` keeps them because the question needs them; reason and boards go to `over_cap`. Without either, the guard refuses.
  - `--commit` must have origin/main (as fetched now) as an ancestor (`git merge-base --is-ancestor`): an arm missing
    some of main would count those changes as its own; merge origin/main into the branch. `--allow-off-main "REASON"`
    runs it anyway, recorded. Either way `change` records `git diff --shortstat MAIN COMMIT`, how big the one change is.
  - The cost watchdog runs when someone runs `exp report` or `exp watchdog`; `haslamres exp install-timer NAME` runs the
    report hourly (submit prints it). It cancels queued jobs only; running ones finish.
  - `--attempts N`: seeds 0..N-1 only. `--smoke N`: queue N cheap boards (one needing the control if any does); the
    rest later with `exp submit NAME --prio 5`.
- `tools/haslamres/suites.py` builds the tiers' board lists.

## Running an experiment without wasting it

Lessons from experiments that ran and measured nothing (2026-11):
- **One harness for the experiment and its methods.** A method prepares its boards and runs its restart
  wrapper from its own `--harness`. Pin every method's `--harness` and the experiment's `--harness` to
  the same commit (or commits with the same `TASK_SPEC` and `restart.py`): a method pinned to a harness
  of another task spec runs every job and writes nothing, because its runs land on another task
  (`exp create` now refuses it); a wrapper from a harness without a flag the method uses (`--resume`)
  fails every run at once.
- **Run every arm at the same time.** On this shared host the same code, seeds and time budget left
  13.9 % more open connections a few days later (zone-keepout-ab2's fresh base against zone-ab's,
  47 boards, p < 0.001): more than any effect the recent A/Bs measured. A run reused from another
  experiment was made at another time, so `exp create` refuses methods that already have runs on the
  experiment's boards. Register a replicate instead (`method add '<name> <tag>'` with the same recipe plus
  `--param replicate=<tag>`), so each board's job runs every arm side by side (a report shows methods that share a
  name with their id8, and never pools them); `--reuse-runs` overrides,
  and the report then warns about boards whose arms ran more than 12 h apart.
- **Smoke first.** One or two boards, 1 attempt, `exp submit` on that experiment, then read the runs
  (status, scores, bug records) before submitting the full one.
- **`results.csv` holds attempt 0 only** (cp1's attempt). A multi-seed comparison reads every attempt from
  the run folders (`boards/<id>/runs/<slug>.<method8>.a<k>/`).
- **Counted-work budgets.** With `HASLAM_BUDGET=work` and `PYTHONHASHSEED=0` in a method's environment,
  its `--time` is nominal seconds of counted work (`haslam.budget`): the same budget does the same work on any
  host, `restart.py` runs its attempts in batches judged in order, and wall time is only a ceiling (4× an
  attempt's budget; a run that hits it reports `ceiling_hit` and has failed). Keep `HASLAM_WORKERS=1`. Freerouting
  gets a pass cap and its job timeout stops mattering. See
  [counted budgets](../../docs/research/benchmark-drift-2611.md#fix-budgets-in-counted-work-not-seconds).
- **Timed jobs.** Runs budget on wall time, so their haslamq jobs must be class `timed` (never frozen).
  Before haslamq had classes, jobs frozen for memory ran shorter and worse, unevenly between arms;
  `haslamq`'s jobs table records `freezes` and `frozen_s` per job.
- **Big boards.** KiCad's DRC lists at most 499 unconnected items; the scorer, the restart judge and
  `haslam.route.drc` count past it with pcbnew. Freerouting stops on its own time limit, so on big boards
  its result moves with host load; compare arms on the boards where a control did not move.

Lessons from the decide-ab campaign (2026-11, 17 experiments; plan and analysis scripts on branch
`decide-ab`, `experiments/decide-ab/`):
- **No `{` or `}` in a method's shell.** `--command` goes through `str.format`, so the shell's
  `${in%.kicad_pcb}` is read as a template field: every run of area-cost-ab failed with `KeyError: 'in%'`,
  and the report shows 0 / 0 / 0 rather than an error. Use `$(echo {input} | sed ...)` and smoke it.
- **Size the haslamq timeout for the hardest board, and retry time-outs before reading results.** A job
  runs every arm of one board in turn, so a time-out drops its later arms, mostly on the dense boards
  where arms differ most. 58 of 224 ladder jobs timed out at 2 h and an interim read was misleading.
  `haslamq retry --owner exp-<name> --timeout 6h`, then analyse only boards every arm finished.
- **Know the noise before claiming a difference.** The A/A (`aa-joint`: one joint-loop method under two
  names, 213 merit boards, k = 1) moved cp1 by 0.5 pp, 95 % CI −1.4 to +2.8 pp, with 5 boards flipped.
  With about 200 boards, effects under about 3 pp are not visible in cp1.
- **Test determinism before relying on k = 1.** area-cost-ab assumed haslam-plain was deterministic, but
  only 22 of the ~53 boards that could not differ came out identical across arms: time-budgeted steps
  vary with host load.
- **Pick a metric close to the change.** Placement legality changes showed large effects in
  `legal_strict`, placement shorts per board and hazard counts, while cp1 did not move. Count boards
  with placement shorts per arm, not only totals; one board can dominate a total.
- **Reuse an arm only when its code path is unchanged.** A new arm at a later commit can be compared
  with older control runs only if the change cannot reach them (the ladder fix touched only the
  ladder path); otherwise rerun every arm at one commit.
- **haslamq's CPU column counts the job's own process.** A restart-wrapped job can show hours of wall
  time and seconds of CPU while its children work; check `ps` of the children before calling it hung.

## Re-scoring stored runs

After a scoring change (a new DRC evaluator), an experiment's stored runs can be scored again without running any
method:

```bash
$K rescore submit NAME --harness <pushed commit> [--only ids|@file] [--limit N] [--human] [--prio P] [--dry-run]
```

- **What runs.** One haslamq job per board with runs still unscored by that harness's scorer (`rescore-job`). Each run's
  stored `output.kicad_pcb.gz` is scored by `tools/haslamres/rescore_runs.py`, with `haslambench.runner._score`, the
  job's own scoring code. It is scored on the task the run was made on, prepared again by the harness that prepared
  it (from the task cache when it can).
- **The human layout** (`--human`; the `reference` method) is re-measured with the job's own harness, never the
  one that first scored it: no method code is involved, and many human runs were registered by pre-rename harnesses
  with no venv here. The job prepares the board's route task with its harness and scores that task's reference
  board once, as haslambench's `reference` adapter hands it to the scorer; every human run of the board made on the
  same board file gets that evaluation, with `human_from: "board"` and the `task_id` it was scored on.
- **Physics** (`$K rephysics submit NAME --harness H --haslam K`, `rephysics-job`) re-measures the same way: a
  method's output is rebuilt by the harness that scored it, the human layout by the job's harness
  (`rebuild_boards.py --reference-run`, the reference it rebuilds from the board), `human_from: "board"`. A harness
  with `rails_board.py` also measures rail physics on every run without an evaluation by its rail evaluator (each
  rebuilt board once; the run's kept DRC report goes with it), and the experiment gets `rails_current` /
  `rails_history` beside `physics_current`.
- **What is written.** A new `evals/<eid>.json` (`rescored: true`, `rescored_with`, `task_prepared_by`,
  `score_version`), beside the old one, never in its place. A place run keeps its old probe, labelled `probe_from`.
- **Reports.** The experiment's `evaluators.drc_current` points at the new scorer, and `drc_history` lists both.
  Reports read the current scorer and fall back to the older evaluation for runs not yet re-scored (flagged
  `foreign_evaluator`).
- **DRC reports kept.** Every job keeps the scorer's DRC reports beside the evaluation (`keep_drc_reports`):
  `<eid>.drc.json.gz` for route and place tasks, `<eid>.placement-drc.json.gz` and `<eid>.routing-drc.json.gz` for
  joint tasks. A later change to how a report is judged (not to the DRC itself) can then be applied to these files
  without KiCad.
- **Task input DRC kept.** Since score 16 a run's violations are judged against its task input's DRC report (inherited
  ones apart). The first job that prepares or re-scores a task keeps that report beside the stored task
  (`store_input_drc`, `input_drc.py`): `input-drc.json.gz` with the report, its strict-profile report and the input's
  footprint refs. With it and a run's kept DRC reports, a change to how reports are judged can be applied without
  KiCad. `input-blocking.json` lists the input's errors no placement can change that the scorer cannot inherit (an item
  without a uuid, or a type at the report's 199-per-type cap): `winnable` reads it, and a task without it is left out
  of the winnable set until a job keeps it.

## Screening a mechanism before choosing a suite

A suite picked by a broad tag can barely contain the situation a change acts on: gfix-thermal-ring ran on
`mech/pours.txt` and 113 of 116 board-seed pairs came out identical (undecided, CPU spent for nothing).
`mechscreen.py` counts, per board, how often a candidate change's situation occurs, statically, from the
prepared route input (no routing; about a second per board), so the suite is chosen by measurement:

```bash
PY=<main's haslam venv python>; export PYTHONPATH=haslam/src; source ~/.cache/haslambench/env.sh
$PY tools/haslamres/mechscreen.py --list
$PY tools/haslamres/mechscreen.py --screen thermal-ring --screen netrules --boards @ids.txt \
    --out screen.jsonl --info-cache DIR            # resumable; DIR keeps KiCad's export for later screens
$PY tools/haslamres/mechscreen.py --top screen.jsonl --screen thermal-ring -n 40   # boards by count
```

- Input: the route task's input from the local task cache (`$HASLAMRES_TASK_CACHE`), else a copy of the corpus
  board. One line per board and screen: `{board, screen, count, examples, source, s, ...}`; `count` 0 means
  the change cannot act there.
- A screen is a function of the board (`ctx.info`: KiCad's export without probes; `ctx.dru`: the custom rules)
  registered with `@screen(name, doc)`. To compare main's code with a candidate commit, load the
  candidate's module with `variant_module(commit, path, name)`: it is read from git, never put on the path.
- Screens: `thermal-ring` (other nets' pads that main's thermal-spoke corridors cover by 10 % or more and
  gfix-thermal-ring 3eb6a72f's do not), `netrules` (pad pairs near enough that a net-conditioned `.kicad_dru`
  clearance rule, evaluated with gfix-place-netrules' `haslam.board.dru_cond`, is stricter than their net classes).
- Pick the suite from the boards with the highest counts that fit the tier, and say in the plan how many
  boards of the pool have the mechanism at all.

## Profiling a smoke

Profile one smoke board per arm before a full run: the queue is shared, and an hour saved per job is
worth more than any tuning after the fact. Profile the method the way the job runs it (same template,
budget and environment), on one small and one medium board.

- **Python (haslam, restart.py, physics):** wrap the python process itself, not `sh`, `env` or `apptainer`:
  `py-spy record --nonblocking --idle -r 25 -f raw -o prof-$$.txt -- python -m haslam.route.cli ...`.
  `--idle` keeps samples where the process waits on a child (Freerouting, kicad-cli, pcbnew), so the
  profile adds up to wall time. A restart-wrapped method: put py-spy in the inner command, one file per
  attempt. py-spy around a shell under haslamq has killed the method silently.
- **Freerouting:** point `HASLAM_BRIDGE_FREEROUTING` at a wrapper that runs the same jar on a full JDK with
  Java Flight Recorder: `java -XX:FlightRecorderOptions=repository=DIR,maxchunksize=4m
  -XX:StartFlightRecording=filename=fr.jfr,dumponexit=true,settings=profile -jar freerouting.jar "$@"`.
  The bridge kills Freerouting at its hard limit, which leaves `fr.jfr` empty; the repository keeps the
  finished chunks (`jfr print --events jdk.ExecutionSample DIR/*.jfr`). Never install such a wrapper
  under the bridge's default build prefix.
- **Job steps:** `run.json` → `job_steps` has wall and CPU of prepare, run (method plus scoring) and
  physics; `work` has a restart wrapper's attempts, judge time and CPU; the haslamq job has peak memory,
  CPU and `cpu_peak` (threads).

Report, per arm: wall and CPU per stage (placement, module stage, escape planning, Freerouting, last
mile/repair, KiCad DRC and pcbnew calls, physics, imports and numba compiles, file I/O), the job's
measured peak memory and CPU threads, and the largest self-time functions of the biggest stage.
`prof_stages.py prof-*.txt` sums py-spy raw files into these stages.

A speedup must change nothing. Run the unfixed and the fixed code on the profiled boards with counted
budgets (`HASLAM_BUDGET=work PYTHONHASHSEED=0 HASLAM_WORKERS=1`) and compare the output board, the scorer's
`drc.json` and the physics JSON (dates, paths and timing fields aside). Give the harness the wall
ceiling: `haslambench run --timeout` kills on wall time, so pass the method `--time $(( {timeout} / 4 ))`, as
the work-mode methods do, or a loaded host cuts runs at different points. New copper gets random
uuids, so compare boards item by item without uuids and order. Run the unfixed code twice too: a step
that differs between two unfixed runs has to be named, not blamed on the fix. Examples: a solver with
a wall-clock limit, or the bridge keeping or dropping a dangling stub. A change that alters any
output beyond that A/A spread is a method change and needs its own A/B. Never change code under
methods that are queued. Size the job's `--cpus` and `--mem` from the smoke's measured peak.

## Per board job

1. **Preflight.** KiCad's Python must import pcbnew. If it can't, the job exits 75 and haslamq retries it; this is an infrastructure failure, not a board result.
2. **Prepare.** `haslambench prepare-dir` builds the route task once per harness commit. Its task id is the hash of its recipe (`task_recipe`: board file sha256, task spec, kind, KiCad, `dru_fix`, constraint override). The job records the task's content hash, and that of the older tasks the methods' runs were made on (see [Task aliases](#task-aliases)). From task spec 10 (deterministic preparation) a job copies the task folder another job prepared from the same board files, harness, inputs and KiCad, from a local cache (`$HASLAMRES_TASK_CACHE`, default `/var/tmp/$USER/haslamres-task-cache`, 20 GB or `$HASLAMRES_TASK_CACHE_GB`, least recently used first; `off` turns it off). The prepare step then records `cached`. The default is refused unless `/var/tmp/$USER` and the cache are real directories of the user that nobody else can write (made 0700). An entry is used only when its files match the checksum stored with it, else removed and prepared again; a content hash that differs from the one recorded for the same task and harness fails the job instead of replacing it.
3. **Run.** Every missing method runs in one `haslambench run` (built-in adapters, interleaved) or one run per `--command` method. The human layout (the `reference` method) is scored once per board. The haslambench score becomes the run's DRC evaluation.
4. **Physics.** `physics_board.py` runs haslam's routed module physics on each new run's scored board. The brief is built from the task input, so module ids pair with the human run.
5. **Archive.** Run folders are written atomically, with bug records. If another experiment's job wrote the same run meanwhile, the first one is kept.
6. **Rail physics.** `rails_board.py` runs haslam's full board evaluation (`haslam.excite.evaluate`, then `haslam.intent status` for mW_eq) on each stored run's scored board, one board at a time in a child process, with the scorer's DRC report and the task input's project rules, and stores it in the run folder (see [Rail physics](#rail-physics)). It runs after the archive, so a job stopped while measuring keeps its runs; `rephysics` measures them.

Settings for every job:
- KiCad runs with `MaximumThreads=2`.
- Freerouting gets `-Xmx` sized to the board (`java_heap=auto-v1`) and `-XX:ActiveProcessorCount=2`.
- The harness tree has a 40 GB address-space cap.
- Numba caches: a template that copies a warm cache before haslam runs (`cp -r $HOME/.cache/haslambench/numba-NAME
  numba 2>/dev/null; env NUMBA_CACHE_DIR=$PWD/numba ...`) only reads it. Warm it before submitting, for the commit the
  template runs (a sprint arm's is `numba-default-<commit7>`): `experiments/warm-numba.sh SHA NAME ROUTE_INPUT
  JOINT_INPUT WORKDIR`. Kernels are keyed by source path and mtime, so a cache serves only the checkout that made it.
  A cache nobody warmed makes every haslam process compile, about 110 CPU s per `haslam.joint.cli` run, inside its
  time budget. Jobs never fill a cache from what a method left in its work dir: a cache index is a pickle plus native
  code, so a method could plant code there that every later method naming the cache would load outside the sandbox.

## Step cache (A/B arms that share early steps)

`$K exp create NAME --method A --method B --env HASLAM_STEP_CACHE=/var/tmp/$USER/step-cache ...` gives the
experiment's jobs haslam's step cache (`haslam/src/haslam/route/stepcache.py`). The setting is in `experiment.json`
(`env`), not in any method, so method ids do not change; only result-neutral settings are accepted there. Methods
need a harness commit whose sandbox binds the cache directory (haslambench `Sandbox`) and whose `restart.py` charges
cached time.

- Each method has its own cache: the sandbox binds a subdirectory named by the hash of its command. An entry is
  trusted as it stands (outputs and the duration charged), so a shared one would let one arm plant a result or a
  duration for the other. A method replays its own identical Freerouting runs and kicad-cli DRCs: other attempts,
  repeats and runs in later experiments; arms of an A/B (different commands) no longer share them.
- Keys are content only (input bytes, tool, settings), never experiment or run paths, so any later run of the
  same method on the same input hits too. A Freerouting run that stopped by itself replays under any job timeout it fits in; one
  that stopped at its job timeout replays under that timeout. A DRC replays when it fits in its timeout. A
  hit costs its recorded duration: haslam's clock and `restart.py`'s budgets, holds and kills count it as if
  the step had run.
- Fork points: each attempt's board after Freerouting's import (with the raw session), after repair and last
  mile, and at its end, keyed by input, seed, budget, options and the haslam source (`stepcache.find_fork`).
- Size: at most `HASLAM_STEP_CACHE_MAX_GB` (default 50), gzip blobs deduplicated by content; past the cap the
  least recently used entries go, never one a job is reading. `python -m haslam.route.stepcache stats|prune`.
- `run.json` → `work.step_cache` holds hits, misses, uncacheable steps, charged and saved seconds and the
  real wall time; `wall_s` is charged time.
- Put the cache on local disk, never the NFS home. Delete it any time; nothing else depends on it.

## Task aliases

Before task spec 10, prepare drew random uuids for objects that a board file stores no uuid for (KiCad 5/6 files, generated boards). Then one task id could stand for several different inputs, and a stored output re-scored against a new preparation came out invalid. From spec 10 on, prepare is deterministic: the same board bytes give byte-identical task files.

- **Content hash** (`task_content`, `v1:`). It covers the files of `reference/` and of the kind's input directory (`drc.json` reports, which are dated, are left out) and the parts of `task.json` that the scorer and runner read: reference stats, pads outside, the kind's task entry, split and project rules. Local paths, the task spec and the round trip are left out. Each job stores it in `tasks/<id>/content.json`, under the harness commit that prepared the task.
- **Alias.** `find_run` counts a run made on another task of the same board file, kind and KiCad when that task's content, as prepared by the run's own harness (`task_prepared_by`, else `harness_commit`), equals a content recorded for the wanted task. Inputs that differ never alias. A spec-9 preparation of a board without uuids is random, so it never equals the seeded one.
- **Old tasks.** Their content is computed lazily. The first job on a board at a newer spec re-prepares the board with each older harness commit whose runs it could reuse (`fill_old_contents`, one prepare per commit), if that harness's code is in `code/`. `haslamres job --content-only --harness H --board B --method M ...` does only this, so the queue can do it ahead of an experiment.
- **Spec 12.** Boards with no net-carrying pour or copper graphic give the same task files as under spec 11, so their runs alias; boards whose pours or power polygons are now stripped get new inputs and their methods run again. The human reference of those boards is scored anew too: its pours reach the scorer as added copper.
- **Older-spec methods.** From spec 10 on, a method pinned to a harness of an older task spec runs, with its own harness, on tasks prepared by the experiment's harness (`prep_harness`), and `exp create` accepts it. Its stored runs on unchanged boards are reused; on changed boards it runs again, on a deterministic task. Runs keep the DRC evaluation of the harness that scored them, as before. A spec-11 harness scores with score v15, which judges added zones by their outline (a pour past the board edge or across a no-pour keepout is invalid) and treats copper graphics on a net as foreign; register controls at a spec-12 harness so method and human are scored alike.

## Report columns

`exp report` writes `REPORT.md` and `results.csv`. The columns below are report-only: they never change a score, a task or a stored evaluation, and they are not targets.

- **`xc`** (clean net of the input; beside `cp1`): valid, 0 unconnected, and no DRC error but those the task input already has, item by item (the same type between the same items by uuid: haslambench score 16's `errors` are the method's own, the input's are `errors_inherited`; a placing method inherits only violations no placement can change, so `xc` compares alike across task kinds). Before score 16 it compared counts per type with the route input's DRC, which passed a run whose errors were as many as the input's but elsewhere; runs scored by an older evaluator now show `—` until re-scored. `restart.py` still stops on the count test (method code: a change there makes new methods). `results.csv` has `xc`, `errors_inherited`, `errors_by_type_inherited`, `netless_shorts` and `kind`.
- **Winnable boards** (`### Winnable boards`; `winnable` in `results.csv`): `cp1` on the boards that can still be clean, beside `cp1` on all. A board is left out when the fixed input of its task (`tasks.place-fixed.input_drc` of the experiment's `joint-fixed` task, else its `place-fixed` task) has a placement-type DRC error (`score.py` `PLACEMENT_ERROR_TYPES`): `clean` needs a legal placement, so no method can be clean on it. The section gives the set's size. The set depends on the task spec: of the 213 merit boards, 95 at spec 8 and 100 at specs 9-10 are not winnable. "Can never be clean" is empirical: no method in any report so far is clean on such a board (the `clean on non-winnable` column would show it). Boards without such a task at the experiment's spec are `unknown` and left out, so route-only experiments on boards never prepared as joint tasks show no such set.
- **Physics, valued only** (`### Physics: valued only...`; `physics_valued_total`, `physics_observations`, `physics_valued_vs_human` in `results.csv`): `physics_total` beside the same sum over only the modules that have a value (`physics_total` adds a flat 3 for each module without one, about 36-56 % of the sum). `observations` counts the modules with a value; a board with none measured nothing and is left out of the per-board means. No module kind of this evaluator is layout-independent (on `baseline-2611b` none of 954 modules valued by three or more methods has identical values), so the valued total is also its layout-dependent total.
- **Intent physics** (`### Intent physics`, only with `exp report NAME --intent DIR`): haslamres does not store intent evaluations (`tools/research/physics/eval_intent.sh`, `haslam.excite.evaluate`); `--intent` reads them from `DIR/<board>/<run, method id or human>.{status,ev}.json`. Per method: mean cost (`tiers.cost`, mW_eq), the same without terms whose observation a layout cannot change (`LAYOUT_INDEPENDENT_OBS`: `loss.part`, a part's own dissipation; ratio 1.00 and sd 0 across layouts), the layout cost's median ratio to the human, and the number of boards with no observation, which are left out of the means.
- **Legal, not worse than the human** (`### Legal, and not worse than the human layout`; `legal_h` in `results.csv`; user decision 2026-11-22): valid, and every placement-type DRC error (`score.py` `PLACEMENT_ERROR_TYPES`) of the method's own is one the board's human layout has too, item by item (score 16's `placement_errors_beyond_human`, matched against the task's human layout DRC by type and item uuids; until score 16 it compared counts per type). On boards whose own human layout breaks the board's rules (courtyards overlapping, header pads inside the copper-to-edge clearance), `legal` asks more than the human met. `legal` and `clean` are unchanged. Runs scored before score 16 have none (`—`).
- **Router stop** (`### Router final states`; `final_state`, `router_stop`, `router_incomplete` in `results.csv`): `final_state` is Freerouting's job state, `router_stop` why its autorouter stopped (the fork's stop reason: COMPLETED, STAGNATION, WORK_BUDGET, TIMED_OUT, ...) and `router_incomplete` the connections it left unrouted. A work-budget stop ends the job normally, so `final_state` reads COMPLETED even when the budget ran out inside the first pass and most connections were never tried: `router_stop` is then `WORK_BUDGET in pass 1` (`TIMED_OUT in pass 1` for the clock), and the table counts such runs as `cut in pass 1`, not as COMPLETED. An adapter method's columns come from its router report; a command method's (haslam's bridge) from the first Freerouting run in its archived log: the route report, else a joint run's first `stops.autorouter` and the bridge's `freerouting:` line, which prints `stop=` and `passes=` since this change. Older joint logs give no pass count, so their cut is not detected; older bridge logs cut in pass 1 give no `router_incomplete`.
- **Manufacturability** (`### Manufacturability`; `mfg_*` columns in `results.csv`): see below. Computed only by `haslamres mfg submit`, never by `exp report`.

## Rail physics

Every run gets a full board evaluation (`haslam.excite.evaluate`) besides the module physics: the module physics
(Σu) never asks whether the rails meet the board's current, drop and heat needs, so an arm could look better while a
rail got worse. `tools/haslamres/rails_board.py` measures and judges; its evaluator id hashes `haslam/src` (the
evaluator, its priors and limits) and the script (extraction and pass/fail) with the KiCad version, so a change to
either is a new evaluator and runs gain a new evaluation beside the old (`rephysics`).

- **Values** (median corner, as the per-experiment analyses read them): rail and return copper loss (W; the DC copper
  loss's split by net: rails are the nets a load's drop is measured on, the rails the evaluator asks about and open
  rails; returns the other priced nets), DC and switching-harmonic copper, loop, switch-node and part losses, each
  rail -> load drop (V), the hottest track's rise (K), part junctions (C), the status cost tier (mW_eq).
- **Limit checks** at the typical point, u = value / limit, fail when u > 1: every rail -> load drop (`drop_share` x the
  rail's voltage), the hottest track's rise (`dT_max_K`, IPC-2221: the track's current capacity), the copper loss
  (`copper_loss_share` x the delivered power), each part's junction (its class rating), and every rail the copper
  leaves open (its loads get no current) as a failure. The limits are the evaluator's: the board's operating facts'
  `requirements` (the corpus board's `board.haslam_intent.json`, with the schematic's pin types as `pins`) when they
  state them, else `haslam.excite.dc`'s priors, labelled `prior`. A check whose limit is a prior, or whose values
  rest on class priors the evaluator asks about (its `questions`: a rail's current or voltage estimated from the
  parts, a part's rating, the ambient), is `assumed` and lists them; stating the fact settles it. An invalid
  observation or a DC band not computed counts as unknown, never as a pass.
- **Columns** (`results.csv`): `rail_W`, `return_W`, `rail_copper_W`, `rail_copper_ac_W`, `rail_drop_sum_V`,
  `rail_drop_max_V`, `rail_drop_max_u`, `rail_heat_K`, `rail_heat_u`, `rail_tj_max_C`, `rail_fail` (failed drops, track
  rise, copper loss and open rails), `rail_junction_fail`, `rail_limit_fail` (both), `rail_fail_assumed`,
  `rail_fail_worst` (over the limit at some corner), `rail_unknown`, `rail_checks`, `rail_dc_band`, `rail_mW_eq`,
  `rail_error`, `rails_scored`, `evaluator_rails`. `REPORT.md` has `### Rail physics` per method and `### Rail physics
  against <baseline>`: per metric B − A with a 95 % bootstrap CI over repositories, the sign-flip p and boards worse /
  better, as the physics guard; it flags an arm with more rail failures while cp1 or completion is better.
- **Memory and time.** Some boards need far more than others (deco025-resonare-p1-tx 23-89 GB and 2.5-22 h per layout;
  a median board 2 GB and 3 min). Nearly all of it is the switching cells' window solves (`haslam.excite.hotloop`): a
  window spans every part that carries 5 % of the cell's current, connectors and ICs far away included (deco025's
  bucks: 74 x 56 mm, 4.2 M cells at 0.0625 mm, 5.8 h and ~90 GB for one window), and by default its pitch is planned
  for 85 % of the memory free on the host at that moment, so the same layout was solved at 0.0625 mm on a quiet host
  and 0.125 mm on a busy one (different values, up to 11 % in L_loop). `rails_board.py` therefore runs the evaluator
  without haslam's environment settings and with `HASLAM_CELL_WINDOW_GB=0` (every window at `CELL_PITCH`): the
  evaluation is a function of the board alone, and its memory the layout's. The step has no address-space limit and no timeout of its own; each stored
  evaluation records its child's peak RSS, wall and CPU, and `exp submit` / `rephysics submit` declare the board's
  median measured peak as the job's memory (haslamq grows a job past its grant), and add its longest measured time
  to an experiment job's timeout.

## Manufacturability columns

Report-only and not targets (E72): no score uses them, and optimizing any one of them alone makes boards worse. `tools/haslamres/mfg_board.py` computes them per run and stores `evals/mfg-<id>.json` beside the run's other evaluations (attempt 0 only; the evaluator id hashes the script, `haslam/src/haslam/board`, `fab.py` and whether a refill was done). `exp report` only reads what is stored and prints nothing when no run has them.

```bash
$K mfg submit NAME [--refill] [--only ids|@file] [--limit N] [--prio P] [--dry-run]   # one haslamq job per board with unmeasured runs
```

**The refill.** Router outputs store no zone fills, so pour-dependent columns need one (`--refill`: pcbnew fills each output's zones, in a scratch copy next to the board's `.kicad_pro`/`.kicad_dru`). It costs most of the job (minutes on the largest boards; 2 CPUs per job), so it stays out of `exp report`, and a measurement made without it reports those columns as null (`pours_available` false, or `refilled` false for a board whose zones are unfilled). The Stage-1 pass measured 1,887 runs in 1.9 CPU-h with a refill (`stage1/geometry/REPORT.md`).

| column | definition | threshold, source | limits |
|---|---|---|---|
| `ca_short_per_m_pours` | Critical area for shorts per metre of track, pours included: sum over 0.25 mm track samples, both sides, of L x0²/s with x0 = 25 µm, s the gap to other-net copper up to 2 mm, floored at 0.02 mm | relative only; 1.2x the human flag (`tm_mfg_physics` section J, `dfm-fab-limits.md`) | needs a refill; gaps are measured every 0.25 mm, so minima are upper bounds; all-board medians are confounded by unrouted copper |
| `width_at_class_min` | Share of track length within 2 % of the smallest track width any net class asks for | informational | needs the board's own net classes (a `.kicad_pro` or legacy `net_class`; null otherwise, not KiCad's default) |
| `copper_pair_diff_pp`, `copper_flag` | Worst absolute difference in copper area share between mirrored layer pairs, percentage points, pours included; flag at >= 20 pp | about 20 % (DFM-27, read as points; source ambiguous) | needs a refill; pours dominate it |
| `vip_small_signal` | Vias inside a same-net SMD pad under 2 mm² on a signal net (name heuristic) | hazard candidate (R99) | net class by name only |
| `fab_class_jlcpcb` | Cheapest JLCPCB class (`haslam.route.fab`) that builds the smallest track, track gap, pad gap, via and via-in-pad use, or none | JLCPCB capabilities page | one fab; track and pad gaps are sampled minima |
| `phantom_share` | Share of track length on copper layers the human layout does not use (track or zone) | E4/R90 | needs the human run; a used layer is any layer with human copper |
| `exp_breakout_40um` | Sum over vias of Q(ring/40 µm), the expected via-pad breakouts at a 40 µm drill position error | `tm_mfg_physics` section I (sigma 25-40 µm) | vias only; through-hole pads not counted |
| `acute_per_m` | Same-net track junctions with interior angle under 90°, per metre of track | acid-trap proxy, no vendor line | endpoint matches only, straight segments only |


## Bug records

Each record has `board`, `method` (a method name, `harness` or `physics`), `category`,
`signature` (the grouping key), `detail` and `evidence` (paths relative to the run folder).

| Category | Meaning |
|---|---|
| `prepare_error`, `prepare_timeout` | KiCad or haslambench could not build the task (in `prepare-failures/`) |
| `run_error`, `score_error`, `attempt_missing` | harness failures |
| `adapter_error`, `ses_import_error` | the round trip failed: DSN export, the router, or KiCad's SES import |
| `router_crash`, `no_output`, `ses_incomplete` | no usable session file |
| `no_output_at_deadline` | the router ignored its own job timeout and was killed with nothing written |
| `java_exception`, `java_oom` | exceptions in the router log (`exception`, `frame`, `count`), even when output was written |
| `unconnected_mismatch` | KiCad finds more unconnected items than the router reported incomplete: connections lost in translation |
| `integrity` | the output changed something a route result may not |
| `drc` | DRC errors of one type (`drc_type`, `count`) beyond the human layout's on the same board. `human_baseline` says what they were compared with: the experiment's own human score (signature `...:drc:<type>`), else the human's newest evaluation (`...:human-fallback`), else none (`...:no-human-baseline`, `count` is all of the run's errors). `exp report` recomputes these from the run's scores, without changing `bugs.json` |
| `over_time` | the attempt overran its timeout by more than 5 % |
| `physics_error` | haslam's physics failed on a board or module |

Unrouted connections and timeouts are outcomes, not bugs: they are in `results.csv` and `REPORT.md`.

## Reading a report

- **cp1, k, cpk.** cp1 is attempt 0's clean rate. k is the most attempts any board has (the
  experiment's `--attempts`), and cpk is the share of boards with any clean attempt, so cpk = cp1
  when k = 1. A method named `… restarts` is wrapped by `restart.py`: one run is already the best
  of its internal seeds within one wall budget (the `restarts` column), so its cp1 is a best-of-N
  that a bare router's cp1 is not. Compare such methods with each other, or give the bare router
  the same CPU (the CPU column).
- **Paired against a baseline.** For each method against `--baseline` (default: the experiment's
  first method), on every board of the experiment: exact McNemar for cp1 and cpk, a sign-flip test
  for completion and for cp1_mean (the clean share over all attempts, the primary), Holm over the
  secondaries, a 95 % bootstrap CI that resamples repositories, and the boards that flipped. The
  code is `bench/src/haslambench/stats.py`, shared with `haslambench report` (which still leaves
  out `score_error` boards, and lists them).
- **Denominators** (since 2026-12-04). Every table runs over every board of the experiment's
  `boards.txt`, per arm. A failed run counts as not clean, and so does an attempt that did not
  finish: `not_run` (no run yet), `killed_<reason>` (its job was killed, `incomplete/`),
  `prepare_failed`, `score_error` (the scorer failed, on the method's output or on the host: the
  status cannot tell which). They are counted by reason in the `boards` cell of the method tables
  and in the paired table's "attempts not finished A / B"; none is left out, and `results.csv`
  has a row for each, with that status and no scores. Before, the paired table left out boards
  one arm had not run and boards with a `score_error`, and the method tables counted only boards
  with a run, so an arm that crashed the scorer, timed out or ran out of memory on its hardest
  boards looked better. Finish or rescore before concluding.
- **Physics guard against the baseline** (report-only; `physics_guard_table`). The score has no physics term, so an
  arm can gain cp1 or completion with worse loops. On attempt 0, over the boards where both arms have a valued physics
  total (`physics_valued_total`) over the same number of measured modules: valued Σu A → B, B − A with a 95 % bootstrap
  CI over repositories, a sign-flip p, the mean ratio B/A, boards ≥ 10 % worse / better, and the worst boards. The flag
  fires when physics is worse (p < 0.05 or mean ratio > 1.10) while cp1, cpk or completion is better. Read it before
  adopting a change; it changes no score or verdict. The stored control runs without operating facts, so the guard sees
  what the evaluator measures from the board alone.
- **CPU.** The method's own report (`restart.py`'s `work.cpu_s`) when it has one, else haslambench's
  rusage. Before the haslambench launcher became a subreaper, rusage lost everything inside the
  bwrap sandbox (bwrap exits without reaping its pid 1), so every `--command` run made with an
  older harness reads ~0; those show as no value, or as the job step's cgroup CPU
  (`job_steps.run.cgroup_cpu_s`, recorded from now on, which also includes scoring).

To reproduce a router bug without KiCad, run Freerouting on `artifacts/board.dsn.gz` with the
flags in `run.json` → `adapter_meta.rule_args`.
