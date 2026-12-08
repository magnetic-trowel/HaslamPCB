<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# elastic: test inputs for haslam.elastic

Scope: building and checking the unplaced boards `haslam.elastic` starts from; tabulating its runs.
Keys: make_inputs.sh, check_inputs.py, ground_table.py, haslam.elastic.io.

The engine starts from a schematic's netlist only. Its inputs are the repo's own designs
(`tools/research/llm-design/designs/*`) taken to an unplaced board by the design tooling: `haslamsynth build`, then
`synth/scripts/sch_to_board.py` (footprints with pads and nets, outline, holes, fixed connectors, pours, rules, intent).

| Script | What it does |
|---|---|
| `make_inputs.sh [slug ...]` | builds every design (or the named ones) into `${ELASTIC_INPUTS:-/var/tmp/$USER/elastic/inputs}/<slug>/` and appends a row per design to `summary.tsv` (status, parts, pads, nets, copper layers, or why not) |
| `ground_table.py RUNS [--sum]` | tabulates runs made with `python -m haslam.elastic IN OUT --metrics --report RUNS/<arm>/<board>-s<seed>/report.json`: KiCad opens and the ground metrics (`haslam.elastic.grounds.metrics`) per arm and board, seeds side by side |
| `check_inputs.py [DIR] [--info]` | loads each built board with `haslam.elastic.io.load`, checks pad positions against the board model, `--info` prints the Design summary |

Builds go to a work folder, never into a design's `out/` (its `report.md` is committed). Env: `HASLAMSYNTH_VENV` (a
haslamsynth venv; this repo's `synth/src` and `haslam/src` go first on `PYTHONPATH`, so any worktree's venv works),
`HASLAM_PY` (a Python with shapely for the counts), `HASLAM_HOME` (KiCad wrapper, `env.sh`). KiCad runs in its
container; the output folder is bound with `APPTAINER_BIND`. Run the full set through `haslamq` (the big designs take
minutes each):

```bash
haslamq submit --kicad --cpus 2 --mem 8G --timeout 120m --owner elastic-io -- \
  env HASLAMSYNTH_VENV=... HASLAM_PY=... tools/research/elastic/make_inputs.sh
PYTHONPATH=haslam/src haslam/.venv/bin/python tools/research/elastic/check_inputs.py --info
```

A design whose build reports unwaived findings still gets its KiCad project written; the board is built from it
and the row says so. Boards are never committed (they hold third-party footprints).
