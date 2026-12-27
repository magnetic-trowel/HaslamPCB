# haslambench

Benchmark harness for automated and LLM-driven KiCad placement and routing. It
fetches real boards from a manifest, turns them into place and route tasks, runs a
method (an "adapter") on each task and scores every attempt by re-opening the
saved board with `kicad-cli` under the board's own rules.

## Run one benchmark

Ubuntu 22.04 or 24.04, with or without sudo; about 10 minutes and 7 GB for the setup, a few minutes for the run.

```bash
git clone https://github.com/magnetic-trowel/HaslamPCB
cd HaslamPCB
bench/scripts/setup.sh                  # KiCad 10, the Freerouting fork (pinned), bench/.venv
source bench/.venv/bin/activate
haslambench doctor                      # every tool line "ok"; the "design pipeline" lines may WARN

M=bench/manifests/candidates.jsonl
B=d3a-kitspace-hum-temp-sensor          # a 12-part, 2-layer board (MIT)
haslambench fetch   -m $M --only $B     # download it at its pinned commit
haslambench prepare -m $M --only $B     # convert to KiCad 10, check the human layout, build the tasks
haslambench run --adapter reference         --kinds joint-fixed --only $B --name human
haslambench run --adapter human-freerouting --kinds joint-fixed --only $B --timeout 300 --name fr
haslambench report haslam-work/results/human haslam-work/results/fr
```

The report prints one table row per method. Read `cp1` (1 = fully connected with no DRC error of its own),
`completion` (share of the open connections routed) and `errors`. The human layout scores 1.0, 1.0 and 0.

**The headline task is `joint-fixed`**: from the circuit, the board outline and the fixed mechanical interface
(connectors, mounting holes, user controls), place and route the whole board, pours and planes included. The human
placement and copper are the reference it is scored against, never part of the input (task spec 12). Beating the
human counts as better. `route` (human placement, no copper) and `place` / `place-fixed` (no copper) are diagnostics
for the router alone and the placer alone.

## Where to go next

| You want to | Read |
|---|---|
| set up without sudo, in a container, on another OS, or save disk | [SETUP](SETUP.md) |
| run your own router or placer; the sandbox; the board manifests; known limitations | [METHODS](METHODS.md) |
| know exactly what a score means, or why a result is `invalid` | [SCORING](SCORING.md) |
| run an experiment on haslam: suites, control, verdict | [suites/README](suites/README.md), [experiment tiers](../docs/topics/verification/experiment-tiers.md) |
| see how the harness is built | [harness](../docs/topics/verification/harness.md) |
| read early dated results | [results](results/README.md) |

## Setup (Ubuntu 22.04/24.04)

`bench/scripts/setup.sh` as above. `--all` adds `haslam/.venv` and the synth venv ([design-a-board](../docs/agents/design-a-board.md#setup-ubuntu-no-sudo)); `--dry-run`
prints the installs and writes only `env.sh`. `haslambench doctor --pipeline` also requires the design pipeline's
pieces. Check the install with `pytest bench/tests`. Everything else: [SETUP](SETUP.md).

## Usage

```bash
haslambench fetch   -m $M -j 8                 # all 297 boards
haslambench prepare -m $M -j 8                 # 112 of them qualify on KiCad 10.0.7
haslambench run --adapter reference --kinds route,place --probe freerouting -j 8 --name human
haslambench run --adapter freerouting -k 1 --timeout 900 -j 8 --name fr-fork      # deterministic: one attempt
haslambench run --adapter myrouter --command "python my_router.py {input} {output}" --name mine
haslambench rescore haslam-work/results/fr-fork -j 8      # score saved outputs again after a scorer change
haslambench tasks --write-suite my-suite.txt   # the boards that qualified here
```

- Everything lives under `--workdir` (given before the subcommand; default `./haslam-work`): `cache/`,
  `tasks/<id>/{reference,route,place,place-fixed}/`, `results/<run>/<adapter>/<kind>/<id>/attempt-N/`.
- Runs resume: the same `--name` skips finished attempts.
- `fetch`/`prepare` filters: `--tiers permissive`, `--tags rf,ddr`, `--only id1,id2` or `--only @FILE`, `--limit N`.
- `run` filters: `--splits A,B` (A ≤ 31 pads, B ≤ 100, C larger), `--min-movable N`, `--all` to include boards whose
  human layout is not clean. The default `--kinds` is `route`.

## Suites

`bench/suites/*.txt` are board-id lists for `--only @FILE`: `qualified-kicad-10.0.7.txt` (the 112 qualified boards),
`pcbworld-d3{a,b,c}-test.txt` (PCBWorld's D3 evaluation splits, 99 / 10 / 10) and the lists below.

### Experiment-tier suites

`sprint-frontier` (59 boards), `sprint-quality` (80), `ladder` (300), `canary` (28), `merit-213` (archived) and 60
mechanism lists: [how they were built](suites/README.md#how-the-suites-were-built), [coverage](suites/COVERAGE.md).

### Reproducing PCBWorld's routing baseline

[METHODS](METHODS.md#pcbworlds-routing-baseline).

## Scoring

[SCORING](SCORING.md): the scorer rebuilds each board from the task input plus the method's allowed changes, installs the
reference rules, refills the zones and runs DRC in a fresh process. Current versions: score 18, task spec 14 (route tasks 13).

## Design rules

A task is judged by the design's own rules (task spec 13). `kicad-cli pcb import` writes no project, so before, a board
imported from Eagle or Altium, or published without its project, ran under KiCad's defaults (0.2 mm clearance and track,
0.5/0.3 mm via, 0.5 mm copper to edge) that nobody chose. `prepare.correct_rules` writes into every folder of the task:

| `origin` | Rules from | `basis` of a change |
|---|---|---|
| `source` | the Eagle (`.brd`) or Altium (`.PcbDoc`) file the board was imported from: `source_pcb` of a fetched board, `source.*` in a corpus folder | `source` |
| `recorded` | the board's `design-rules.json` (a change set, [feasibility check](../docs/topics/architecture/feasibility-check.md#rules-that-are-not-the-designs-haslamfeasibilitymismatch-stated)), where a value had to be inferred; it replaces the reading of the source | `source`, `human_copper` (no file of the design states the rule; its human copper keeps the value) or both joined by `+` |

- Only loosens, never below the fab's finest. `task.json` `design_rules` lists each change with basis, reason and edits
  (key, before, after), the source's stricter rules (`stricter`: Eagle and Altium state several values where KiCad has
  one; not applied) and the human layout's DRC counts before (`original_drc`).
- A source states minimums; the net class's track width and via stay as imported unless a recorded change sets them.
- `design-rules.json` is task data, not in this repository: beside the board for `prepare-dir`; `prepare` looks in
  `--board-facts DIR` (`DIR/<id>/`, default `$HASLAM_RESULTS/boards`, `~/haslam-baselines/boards`), for `pintypes.json` too.
- `--rules original` (`prepare`, `prepare-dir`) gives the task as imported.
- Not read: PADS, Cadstar and Allegro sources, binary Eagle files (version 5 and older), a KiCad 5 `.pro` of a board that
  has one.
