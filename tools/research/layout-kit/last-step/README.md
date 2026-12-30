<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Last step: a fresh LLM finishes a board another LLM laid out

Write-up, results, dead ends: [layout-last-step-2612](../../../../docs/research/layout-last-step-2612.md).

| File | What |
|---|---|
| `STEP.md` | the task text to use, version 11: version 10 plus one sentence (check the file as saved and refilled). That sentence is not tested by itself |
| `STEP-v10-tested.md` | the text exactly as in the sealed test |
| `CONTROL-1pass.md`, `CONTROL-3pass.md` | the control: plain passes without advice |
| `REVIEW.md` | instructions for the blind reviewers |
| `ask.py` | the measuring tool the text calls `bin/ask`: one question about a board's copper, a number with its assumptions. Needs `haslam` importable; caches in `cache/` beside it |
| `check/check.py` | KiCad's check of a finished run, as saved and refilled |
| `results/votes.jsonl` | every blind vote, X and Y resolved to the versions |
| `dropped/` | texts that lost or were replaced: v8, v9, and the calculation as a step of its own (E, E2) |

## Folder of a run

`TASK.md` (one of the texts), `in/` (read-only: `board.kicad_pcb`, `.kicad_pro`, `.kicad_dru` if any, `circuit.md`, `loads.json`; for the last step also `open.md`),
`out/`, `work/`, `bin/` with `kpy` (KiCad's Python), `kcli` (`kicad-cli`), `py` (Python with numpy, scipy, shapely), `ask`.
`open.md` holds, one per line, what the previous agents named in their replies as weak points; drop what a later pass has cured.

## Order

1. A first layout, then three plain passes by one agent, then one more by a fresh agent.
2. The last step by a fresh agent, with `STEP.md` and `open.md`.
3. `check/check.py RUN`: both lines must read 0 errors, 0 open.

Tell every agent to end processes by number only: two of them used `pkill -f` on a shared machine, and one hit another run.
