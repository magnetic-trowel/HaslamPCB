<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Test briefs for improving HaslamPCB: 1,283 board requests

**These are test inputs, not products or finished designs.** They exist to run HaslamPCB end to end, see where it fails,
and improve it. Nobody has built these boards; do not fabricate from them.

Plain-language requests for circuit boards, each meant to be handed to an LLM that designs the board with haslam
([design a board](../../../docs/agents/design-a-board.md)). They start from a need, not from an existing board.

**To use one: give the designer `briefs/<slug>.md` and nothing else.** Keep `meta/` and `coldreads/` away from it; they
hold the answers used for grading.

| Path | What it is |
|---|---|
| `briefs/<slug>.md` | the request (about 130-900 words) |
| `meta/<slug>.json` | withheld: sources, challenge tags, size estimates, `good_design_must`, `traps`, the sums checked, `left_open` |
| `coldreads/<slug>.json` | withheld: grades by a reader who saw only the brief, usually as found before that reader's fixes |
| `INDEX.md`, `index.jsonl` | all boards by domain; the same for scripts (tags, size, layers, difficulty) |
| `suites/*.txt` | slug lists, below |
| `GUIDE.md`, `SIMPLER.md`, `FAMILIES.md`, `REVIEW.md`, `COLDREAD.md`, `examples/` | how they were written and checked |

| Suite | Boards | Use |
|---|---|---|
| `simple-30` | 30 | mixed first run from the simpler round |
| `arduino-shields`, `pi-hats`, `motor-multi-axis`, `power-converters`, `other-simple` | 30, 36, 38, 76, 68 | the simpler round by type; `simple-all` is all 248 |
| `smoke-10`, `starter-50` | 10, 50 | easier boards from the whole set |
| `broad-200` | 200 | spread over all domains and challenges |
| `hard-50` | 50 | rated 5 of 5 |
| `families` | 50 | ten groups `<base>-v0` ... `-v4`, one requirement changed each time; meta says what should and should not change |

After an edit: `python3 validate.py && python3 build_index.py`.

Limits: written and reviewed by LLM agents (2026-12-25); no board had been designed from a brief at that date.
`est_parts`, `est_layers`, `difficulty` and stock remarks are estimates. In `sources`, "search result" means the page
itself was not opened. High-speed digital boards and biology lab equipment are thinly covered. The guides mention
`work/`, `ideas/` and `reviews/`: working files that are not kept here.
