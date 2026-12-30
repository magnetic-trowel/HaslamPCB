<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Layout kit: experiments beside `haslam.layout`

Write-up, numbers and dead ends: [layout-kit-2612](../../../docs/research/layout-kit-2612.md). Snapshots, not imported by the package.

| Folder | What | State |
|---|---|---|
| `power/` | power copper drawn from intent: `power.py`, and the versions of `copper.py`, `maze.py`, `kicad_side.py`, `design.py`, `intent.py`, `arrange.py` it was tested with | newer than the package's `power.py`; to be merged as variants of `kit finish`. Take from `copper.py`: `plan`, `_plan`, `starved`, `_ways`, `keep_spokes`, the keepout margin in `router`, `kept` in `stitch`, `prio None` in `result`, the options `power`, `give_way`, `power_off`. Not run against the package's other files |
| `search/` | code varies one floorplan and keeps what routing and simulation confirm | written for an earlier kit; as a second stage after intent untested |
| `polish/` | keeps parts and signals of a finished board, improves the copper around them | its dense ground vias and supply variants are in `kit finish` |
| `judge/` | `grade.py CASE BOARD OUT` (legality, simulated harm, copper loss), `drawing_facts.py BOARD` (KiCad's Python), `TASK.md` (what a solver is given) | needs `LAYOUT_LAB`, a folder with `tasks/CASE` (benchmark task) and `cases/CASE` (`in/`, `facts.json`), and `HASLAM_KICAD_WRAP`. The boards are not in the repository: some are copyleft |
| `last-step/` | task text for a fresh agent that finishes a board another LLM laid out, its control, reviewers' text, measuring tool, all blind votes | the current approach: [layout-last-step-2612](../../../docs/research/layout-last-step-2612.md) |
