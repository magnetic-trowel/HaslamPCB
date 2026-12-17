# Experiment tiers

Scope: the four experiment tiers, their board suites and per-board CPU limit, the weekly baseline tag, the rules. Not here: how the suites are built -> [bench/README](../../../bench/README.md#experiment-tier-suites); the guard's estimate -> [haslamres](../../../tools/haslamres/README.md#tiers).
Keys: tier overrides, total CPU-hour limit, experiment size, allow-off-tag, unpriced board, experiment tiers, tier, puzzles, sprint, ladder, canary, sprint-frontier, sprint-quality, tier guard, --tier, weekly tag, baseline tag, baseline/2026-w48, baseline/2026-w47, stored control, control-w48, control-w47, undecided, near-miss closure, signal per CPU-hour

## Why tiers

Measured on 45 two-arm A/Bs (5,087 board pairs):

1. The costliest 5 % of boards used 62 % of the CPU and never finished clean.
2. 320 of 601 boards never differed between arms; they took 17 % of the CPU.
3. Boards chosen by past response per CPU-hour kept 56 % of the responding boards for 20 % of the CPU (held-out).

## Tiers

| Tier | Boards | Limits | Used for |
|---|---|---|---|
| **puzzles** | windows cut from human-clean boards, the human routing as known solution (not built yet) | seconds each | does the mechanism work at all; every change |
| **sprint** | `sprint-frontier.txt` (60: cheap boards that responded in past A/Bs, a fifth random) and `sprint-quality.txt` (80: small human-clean boards with a converter, rich decoupling or a crystal) | no board over 0.5 CPU-h per method-run (priced from the stored control's own runs, else history, else killed runs or size; unpriced counts as over), unless the plan states why the question needs it (`--allow-over-cap`); arm commit built on the tag (`--allow-off-tag`); queue priority 5 or higher | every experiment |
| **ladder** | `ladder.txt` (300 human-clean boards by footprints and layers, up to 400 footprints) | `--tier ladder`; needs a sprint result (not checked by the tool; the tier is recorded with the session) | confirming what passed sprint |
| **canary** | `canary.txt` (28: merit boards over 1,000 pads, human-clean boards over 400 footprints) | `--tier canary`; weekly, one deep run per board | scaling regressions, router-engine work |

Suites: `bench/suites/`. `merit-213.txt` is an archived regression set, not a tier.

Task kind: an experiment that changes the whole flow reads its verdict from `joint-fixed` first (the headline task: from
the circuit, the outline and the fixed mechanical interface; task spec 12 gives no human copper or pours); `route` and
`place` results diagnose the router alone and the placer alone ([bench/README](../../../bench/README.md)).

Mechanism suites: an experiment on one mechanism (BGA escape, differential pairs, converters, pours, ...) runs on `bench/suites/mech/<name>.txt` ([list, tiers, tag checks](../../../bench/suites/mech/README.md)); the sprint suites are for changes that act on every board. Coverage per kind of circuit: [COVERAGE](../../../bench/suites/COVERAGE.md).

## Weekly tag and stored control

- Tag: `baseline/<year>-w<week>` on main, with its Freerouting fork pin and evaluators. Current: `baseline/2026-w48` = `dfbd333e` (first after the rename of #163; Freerouting fork `37b1a8b`). Before: `baseline/2026-w47` = `c2dd008a`.
- Fork pin file: `bench/freerouting.ref` holds the current tag's fork ref; `bench/scripts/setup.sh --all` builds and pins it, `bench/tests/test_fr_pin.py` fails when it and the line above disagree. Move both with the tag.
- An experiment is the tag plus one change. Queued or running work is not migrated when main or the fork pin moves. Adopted changes are confirmed again at the next tag.
- Stored control: experiment `control-w<week>` (`tools/haslamres/experiments/control-tag.sh`) holds two control methods at the tag on both sprint suites, one attempt per seed, no restart wrapper, no operating facts, counted-work budgets (`HASLAM_BUDGET=work`), so runs are paired per board and seed. Current stored control: `control-w48`, seeds 0-1, 140 boards: bridge on the human placement `288a499c28d9`; staged place-and-route `85993b60a886`. It is the first control scored after #169's scorer changes (own-load currents; unstated connector exports at 1 % of rating; physics evaluator `3814c9157282`), so physics values of w47-era runs are not comparable to it; its DRC scorer is unchanged since the rename. The previous control `control-w47` (`71e60a91475d`, `716e9b11e0f4`) is pre-rename and cannot be run by main's haslamres; experiments made against it keep their stored results.
- A sprint experiment (`haslamres sprint`) reuses the control's stored runs (`--reuse-runs`) and runs only its new arm.
- Ladder runs use the restart-wrapped recipes (`RECIPE=restart`); these need operating facts, which only the 213 merit boards have.

## Rules

1. Sprint first. Big boards run only in the canary.
2. `haslamres exp create` and `exp submit` print the estimated CPU-hours and refuse a board over the tier's per-board limit (default `sprint`), or one they cannot price; the refusal's second line says what to do. Every lifted limit (tier, over-cap boards, off-tag commit) is recorded with its session and reason and shown in the report header ([overrides](../../../tools/haslamres/README.md#tiers)).
3. No total CPU-hour limit: the session sizes the experiment from the printed estimate, large enough to get a result without bogging down the shared host. `--cpu-cap H` sets the session's own budget for the cost watchdog; without it there is no cap.
4. Verdicts: worked, did not work, or **undecided** ([status legend](../../research/README.md#status-legend)). Report near-miss closure (boards within 5 open connections of clean) and big-board open connections separately, paired per board and seed.
5. A trimmed or waiting experiment still gets a verdict from its kept boards.
6. State lives in the experiment's folder. No session-to-session messages; `haslamq note` only when a job's owner must act.

## Commands

Procedure: [bench/suites/README.md](../../../bench/suites/README.md).

```bash
K="python3 tools/haslamres/haslamres.py"
$K sprint my-ab --base bridge --commit SHA [--set KEY=VALUE]     # one arm against the stored control, priority 5
$K exp report my-ab && $K quality my-ab --control '<control name>'   # `quality` is on branch quality-report, not in haslamres.py at HEAD
$K exp create my-ab-ladder ... --boards @bench/suites/ladder.txt --tier ladder
```

## Sources

Results index of 2026-11-20. Code: `tools/haslamres/suites.py`, `tier_guard` in `tools/haslamres/haslamres.py`.
