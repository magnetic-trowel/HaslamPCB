# Experiment tiers

Scope: the four experiment tiers, their board suites and per-board CPU limit, the control (current main), the rules. Not here: the smallest physics difference a run can read -> [evaluator resolution](evaluator-resolution.md); how the suites are built -> [suites README](../../../bench/suites/README.md#how-the-suites-were-built); the guard's estimate -> [haslamres](../../../tools/haslamres/README.md#tiers).
Keys: tier overrides, total CPU-hour limit, experiment size, allow-off-main, control is main, unpriced board, experiment tiers, tier, puzzles, sprint, ladder, canary, sprint-frontier, sprint-quality, tier guard, --tier, stored control, control-w48, control-w47, weekly tag, baseline tag, undecided, near-miss closure, signal per CPU-hour

## Why tiers

Measured on 45 two-arm A/Bs (5,087 board pairs):

1. The costliest 5 % of boards used 62 % of the CPU and never finished clean.
2. 320 of 601 boards never differed between arms; they took 17 % of the CPU.
3. Boards chosen by past response per CPU-hour kept 56 % of the responding boards for 20 % of the CPU (held-out).

## Tiers

| Tier | Boards | Limits | Used for |
|---|---|---|---|
| **puzzles** | windows cut from human-clean boards, the human routing as known solution (not built yet) | seconds each | does the mechanism work at all; every change |
| **sprint** | `sprint-frontier.txt` (60: cheap boards that responded in past A/Bs, a fifth random) and `sprint-quality.txt` (80: small human-clean boards with a converter, rich decoupling or a crystal) | no board over 0.5 CPU-h per method-run (priced from the control's own stored runs, else history, else killed runs or size; unpriced counts as over), unless the plan states why the question needs it (`--allow-over-cap`); arm commit built on origin/main (`--allow-off-main`); queue priority 5 or higher | every experiment |
| **ladder** | `ladder.txt` (300 human-clean boards by footprints and layers, up to 400 footprints) | `--tier ladder`; needs a sprint result (not checked by the tool; the tier is recorded with the session) | confirming what passed sprint |
| **canary** | `canary.txt` (28: merit boards over 1,000 pads, human-clean boards over 400 footprints) | `--tier canary`; weekly, one deep run per board | scaling regressions, router-engine work |

Suites: `bench/suites/`. `merit-213.txt` is an archived regression set, not a tier.

Task kind: an experiment that changes the whole flow reads its verdict from `joint-fixed` first (the headline task: from
the circuit, the outline and the fixed mechanical interface; task spec 12 gives no human copper or pours); `route` and
`place` results diagnose the router alone and the placer alone ([bench/README](../../../bench/README.md)).

Mechanism suites: an experiment on one mechanism (BGA escape, differential pairs, converters, pours, ...) runs on `bench/suites/mech/<name>.txt` ([list, tiers, checks](../../../bench/suites/mech/README.md)); the sprint suites are for changes that act on every board. Coverage per kind of circuit: [COVERAGE](../../../bench/suites/COVERAGE.md).

## The control is main

- Development is active, so every experiment compares against current main, not a frozen baseline. The control arm is origin/main when the experiment is created (`haslamres sprint` fetches it and records its sha as `control.main` and `change.base` in `experiment.json`), with the Freerouting fork `bench/freerouting.ref` names at that commit (recorded as `control.fork`). The arm under test is that main plus one change.
- `haslamres sprint` refuses a `--commit` that does not have that main as an ancestor (merge origin/main into the branch and push); `--allow-off-main "REASON"` runs it anyway, with the reason recorded. Queued or running work is not migrated when main moves: an experiment keeps the main it recorded.
- Control recipe (`SPRINT_BASES` in `tools/haslamres/haslamres.py`): one attempt per seed, no restart wrapper, no operating facts, counted-work budgets (`HASLAM_BUDGET=work`), seeds 0-1, so runs are paired per board and seed. `--base bridge`: the bridge on the human placement; `--base staged`: place, then the bridge.
- Stored control runs are reused only when their method is the same one: same haslam and harness commit, Freerouting fork build, recipe and KiCad (one method id; the fork build's bytes are checked before each run). A sprint on the same main reuses the control runs of earlier sprints on it; after main moves, the control runs fresh in the experiment's own campaign.
- Fork pin file: `bench/freerouting.ref` holds main's fork ref and moves in one commit with `CONTROL_FORK` (`bench/src/haslambench/tools.py`; `bench/tests/test_fr_pin.py` checks they agree). `bench/scripts/setup.sh --all` builds and pins it.
- Ladder runs use the restart-wrapped recipes (`tools/haslamres/experiments/control-main.sh`, `RECIPE=restart`, at origin/main); these need operating facts, which only the 213 merit boards have.
- Before 2026-12-17 the control was a weekly baseline tag (`baseline/2026-w48` = `dfbd333e`, Freerouting fork `37b1a8b`) with a stored control experiment (`control-w48`: bridge `288a499c28d9`, staged `85993b60a886`; before it `control-w47`). Those experiments keep their stored results; main's control recipe at `dfbd333e` with fork `37b1a8b` is exactly control-w48's methods.

## Rules

1. Sprint first. Big boards run only in the canary.
2. `haslamres exp create` and `exp submit` print the estimated CPU-hours and refuse a board over the tier's per-board limit (default `sprint`), or one they cannot price; the refusal's second line says what to do. Every lifted limit (tier, over-cap boards, a commit not built on main) is recorded with its session and reason and shown in the report header ([overrides](../../../tools/haslamres/README.md#tiers)).
3. No total CPU-hour limit: the session sizes the experiment from the printed estimate, large enough to get a result without bogging down the shared host. `--cpu-cap H` sets the session's own budget for the cost watchdog; without it there is no cap.
4. Verdicts: worked, did not work, or **undecided** ([status legend](../../research/README.md#status-legend)), from outcomes only: completion, DRC errors, physics. Several arms or metrics: keep the non-dominated set (no other arm is at least as good on every metric and better on one) instead of pass/fail gates; a limit counts by how far it is exceeded. Counts of what a mechanism did are diagnostics, not guards. Report near-miss closure (boards within 5 open connections of clean) and big-board open connections separately, paired per board and seed.
5. A trimmed or waiting experiment still gets a verdict from its kept boards.
6. Before a claim about physics, compare the difference with the evaluator's own noise per quantity ([evaluator resolution](evaluator-resolution.md#rules-of-thumb)); a pair does not cancel it.
7. State lives in the experiment's folder. No session-to-session messages; `haslamq note` only when a job's owner must act.

## Commands

Procedure: [bench/suites/README.md](../../../bench/suites/README.md).

```bash
K="python3 tools/haslamres/haslamres.py"
$K sprint my-ab --base bridge --commit SHA [--set KEY=VALUE]     # main plus one change against main, priority 5
$K exp report my-ab
$K exp create my-ab-ladder ... --boards @bench/suites/ladder.txt --tier ladder
```

## Sources

Results index of 2026-11-20. Code: `tools/haslamres/suites.py`, `tier_guard` in `tools/haslamres/haslamres.py`.
