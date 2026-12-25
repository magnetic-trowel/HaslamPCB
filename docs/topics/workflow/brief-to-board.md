<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Brief to board: the pipeline for an LLM agent

Scope: the steps, commands, gates and failure modes for taking a new design from a person's brief to a placed, routed, physics-scored KiCad board with this repo's tools, and the gaps still open. Not here: haslamsynth's API and checks -> [synth README](../../../tools/research/llm-design/synth/README.md); the intent document's semantics -> [intent-driven-objectives](../architecture/intent-driven-objectives.md); the queue -> [haslamq README](../../../tools/haslamq/README.md).
Keys: brief to board, new design, end-to-end pipeline, pipeline.py, stage table, size search, local failure, outline_required, required outline, tj calc convention, independent review, Reviewer header, single-user machine, haslamsynth, sch_to_board, haslam_intent.json, board intent file, facts, run_ab, eval_ab, solar-small, bme280-array, gates, smoke run, placement smoke, layout.sh, physics scoring, fab_outputs, silk_refs, silkscreen, render.sh, kicad-cli pcb render, HASLAM_KICAD_PYTHON, check-board, friction log

Optional: a [power policy](../../../tools/research/llm-design/synth/examples/usb-led/README.md) sets per-net objective, drop and rise limits, via counts and via-in-pad permission for the copper pass after routing. Without one that pass runs its own policy (`power_copper` option `optimization`, default `auto`); write one only when the brief sets such limits.

**Results** (solar-small, 2026-11-17..20, 68 parts, 2 layers)
- First end-to-end pass: schematic clean on the first build; the first routed board took four queue rounds, each lost to a different gap (§P).
- 80 × 60 mm at 60 % courtyard density: 21 open connections, 10 of them caused by generated rules; 120 × 90 mm (27 %) with per-net-pair spacing: the default recipe routed clean in 22 min.
- Without facts haslam's brief guessed every converter wrong (V unknown, f_sw 2 MHz for a 500 kHz part, I 1.2 A for 0.05-0.6 A); with `<board>.haslam_intent.json` all three cells read the designer's values.
- bme280-array (2026-11-26, 90 parts, fresh container): 0 DRC errors / 0 unconnected after three 33-min layout rounds, two of them lost to a thermal floorplan the placer did not enforce (§P2).

## S. Stages, commands and outputs

The stage table, with each stage's command and gate, is [design-a-board](../../agents/design-a-board.md#stages) (canonical); `tools/research/llm-design/synth/scripts/pipeline.py` runs the stages in that order and refuses one while an earlier gate is unmet (obd-solar FRICTION.md #39). Setup and environment variables: [design-a-board Setup](../../agents/design-a-board.md#setup-ubuntu-no-sudo) (`bench/scripts/setup.sh --all`, `env.sh`, `haslambench doctor --pipeline`). Facts the table does not carry:

| Stage (table #) | Fact |
|---|---|
| Environment | `source $HASLAM_HOME/env.sh` (default `~/.cache/haslambench/env.sh`; `source bench/.venv/bin/activate` sources it too): `HASLAM_KICAD_WRAP` for KiCad in a container, or `HASLAM_KICAD_PYTHON` for apt KiCad, plus `KICAD10_SYMBOL_DIR`/`KICAD10_FOOTPRINT_DIR`. `$KPY` below: `$HASLAM_KICAD_PYTHON`, else `$HASLAM_KICAD_WRAP python3` (the PATH `python3` may lack `pcbnew`). Container KiCad: `export APPTAINER_BIND=<work dir root>` when the work dir is outside `$HOME`, `/tmp` and the checkout. `haslambench doctor` checks KiCad (that `kicad-cli version` runs), its Python, the libraries, the KiCad version and the Freerouting pin. A fresh unprivileged account (container path, 2026-11-26) ran setup ([bench/README.md](../../../bench/README.md#setup-ubuntu-22042404): time and disk), then S3, S5, S6 with `--probe` and S10 on bme280-array with no step beyond these. |
| Requirements (1) | Read a datasheet as text (`pdftotext`) and its figures as images (`pdftoppm`); every typed fact gets a source. `haslamsynth ds MPN\|Cnnn\|URL --section "Absolute Maximum"` (or `--grep RX`) fetches the vendor PDF, else LCSC's copy, once and prints it with page numbers (LCSC's may be the Chinese edition, where an English `--section` finds nothing: give the maker's PDF URL); `haslamsynth jlc --search MPN 'keywords' [--match '1.8V~5.5V'] [--min-stock N] [--basic]` or `haslamsynth parts search` give stock and basic/extended. Gate: every IC in stock for the build quantity. |
| Circuit as code (2) | Label every pin, rail, converter and net as [synth/README](../../../tools/research/llm-design/synth/README.md#label-what-every-pin-and-net-is-haslam-reads-the-board-not-designpy) requires. Operating intent: net `v_typ=`, part-card `haslam=`, then `d.haslam.net/part/cell/cable/term(...)` for design choices (§F); `python -m haslam.cli brief <board>` must show `facts.unmatched == []` and each cell's V, I and f_sw as declared. Placement intent per [layout-intent-from-datasheets](layout-intent-from-datasheets.md) (facts and terms, not datasheet distances). |
| Schematic (3) | `haslamsynth jlc` also looks up the stock and basic flag of every part card with an `LCSC` field (cached in `jlc.json`). The build writes `netlist.json` too, and `board.json` (from `d.board(...)` and `d.place.fixed(...)`) unless the design gives only an outline with holes, keep-outs or fixed mounting holes: older designs gave those y up, so it writes none and says `board.no_board_json`; set `d.board(..., board_json=True)` once they are in KiCad's frame (y down), else stage 4 finds no `out/board.json`. An outline that is not a rectangle from the origin is not written either, with a `board.geometry` warning: draw it by hand. Its errors include `bom.stock` against `d.board(quantity=)`, `layout.fab_minimums` (footprint drills too) and `board.geometry`; read `layout.density`, `bom.setup_fees`, `layout.region_crosses_slot`, `haslam_intent.supply_prior`. |
| Unplaced board (4) and pre-flight (5) | `$KPY synth/scripts/sch_to_board.py designs/<slug>/out` reads the build's `out/board.json` (a hand `board.json` given as 2nd argument must agree with the design), makes as many copper layers as `d.board(layers=)` says, writes the fab's stackup (JLC's standard one for 2 or 4 layers unless board.json `stackup` says otherwise) and adds every footprint library it used to the project's `fp-lib-table`. The gate is preflight alone (schematic parity and `board.fixed` and `board.edge` cover the fixed parts): a plain DRC of the unplaced board lists every unplaced part as unconnected plus edge and silk errors (obd-solar: 191 unconnected; FRICTION.md #24). Preflight's `intent.priors` lists parts whose draw is a class prior; its probe prints relations met, connections routed / open and `blocked:` lines; every converter must be a commutation cell with V, I, f_sw. |
| Feasibility (between 5 and 7) | `python -m haslam.feasibility check <board>` (from the haslam environment; exit 4 = blocked) proves in seconds that no layout meets the board's own rules; `haslam.joint.cli run` and `haslam.route.cli route` run it first and stop with exit 2. It reports, you decide: change the constraint in the design, or record it with `haslam.feasibility apply` ([feasibility-check](../architecture/feasibility-check.md)). |
| Placement smoke (between 5 and 7) | `python -m haslam.cli place <board> /tmp/p/<slug>.kicad_pcb --time 180` (project files beside the output, same stem) prints `relations: N of M met; unmet [...]` in ~80 s: every relation that restates a brief requirement (regions, keep-aways) must be met, else fix the intent before layout [M: bme280-array, F21-F28]. Preflight's probe names each unmet relation as `requested`, `design` or `auto` (the build's decoupling nears) and WARNs on an unmet requested or design one. `conflicts [...]` lists relations haslam proved cannot all hold on the board (before placing: e.g. three caps `tight` to one pin) or traded for physics place terms (`relations_vs_physics`); the placement report's `relation_conflict` hazards give the reason (the dcdc-50v-buck test). |
| Board size (6) | `size_search.py` classifies each attempt: `pass`; `local` (0 unconnected, width passes, DRC errors only `starved_thermal` and at most 3 `clearance`/`hole_clearance`: Freerouting leaves a connection open rather than break a rule it knows, so these come from steps after it at one or two spots); `width` (only too-narrow tracks, more room does not widen them: the next seed, then stop naming the net, the place, the limit and what power copper tried); `edge` (a part that belongs on an edge does not reach it, or something stands in its mating direction, `edge_check.py`: the next seed, then stop); `size` (anything else). Pass and local both *fit*: the search shrinks from the smallest fit and stops at the first non-fit after it; a smallest fit that failed only locally is routed again with the next seed (`--local-retries`, default 1), and stays the chosen outline if it fails locally again: the layout seeds must clear those errors (`--no-local` restores growing). doorman-bus-gw: 70 x 72 mm (1 `starved_thermal`, 2 router clearance) now fits, so the next try is 65 x 67 mm, where the old search grew to 76 x 79 and 83 x 86 mm. `pipeline.py size` passes `--start-density`, `--max-density`, `--shrink`, `--local-retries`, `--no-local` through; board.json `"outline_required": true` (or a reason string; a hand `designs/<slug>/board.json` key is merged into the build's) makes the stage try only that outline (the dcdc-50v-buck test). After a passing layout the stage line says how far the outline could shrink to the parts' courtyards + 1 mm (doorman-bus-gw test: 83 x 86 to about 70 x 86 mm). |
| Layout (7) | `pipeline.py layout` runs `synth/scripts/layout.sh` for any design; `designs/solar-small/run_ab.sh ARM SEED RUN` (which calls `eval_ab.sh`) is solar-small's A/B of layout recipes (§L), with solar-small paths in it. `layout.sh` options: `HASLAM_NO_INTENT=1` lays out without the intent (A0); `HASLAM_EVAL_INTENT=F` scores every arm under one file; `EVAL_ONLY=1` re-scores the board in the output folder; `HASLAM_TIME=600` is a script smoke (at 60 s a 90-part board writes no board). It writes `RESULT`, one `OK ...` / `FAILED ...` line: exit 0 and `OK` pass; exit 1 no board; exit 3 scoring crashed. |
| Layout (7), where | Single-user machine: run `pipeline.py … layout --seed N` directly, in the background. Shared host: through haslamq, priority 1 for a smoke seed, then one background `haslamq wait`. |
| Physics (8) | `pipeline.py physics` runs `haslam.excite.evaluate --cell-pitch 0.125` (`HASLAM_CELL_PITCH`) and `haslam.intent status --detailed` on every seed that passed the layout gate (`eval/excite.json`, `status.json`, reused only for the same board, intent and checker files, by content; `--fresh` re-runs) and keeps the seed with the best physics rank; `warnings` and `fab` use that seed. A `hard` term that matched no observation fails the gate, so give it `obs`/`where` the board can show or make it `report`. It also runs `haslam.physics.return_path` on each seed (`eval/return_path.json`) and prints, report only, return-path warnings on nets whose edge the intent states (`nets.<net>.t_r_s`); `--return-gate` makes them fail the seed (off until the thresholds are calibrated: [physics-critics §7](../physics/physics-critics.md#7-package-critic-haslamphysicsreturn_path)). The layout stage's `layout.sh` runs with `HASLAM_EVAL=0` (DRC with parity, width, edge-part and tombstone gates: `eval/drc.json`, `width.json`, `edge.json`, `tombstone.json`); `layout.sh` called directly scores physics in the same job. Calcs on the routed board: `haslamsynth check-board designs/<slug>/design.py ROUTED.kicad_pcb` re-evaluates every `d.calc(..., board=...)` over `d.measure(...)` (tracks across a `SlotBarrier`, copper of nets in an area); exit 1 when an as-built value breaks its limit [M: bme280-array bridge, F47]. Each seed's `eval/` outputs are written under a temporary name and renamed when complete, so a stage killed by a job limit keeps every finished seed (the doorman-bus-gw test); `status.json` shows `in progress: k of n seeds` meanwhile. Run one long stage per background command. A failing seed's line names each violated hard term (value, limit, margin, worst case); when every seed fails the same hard term within 10 % of its limit, the stage says it is a design issue, not a seed (the dcdc-50v-buck test). Calc convention: a `d.calc` named `tj_<ref>` or `tj_<ref>_<anything>` in C is that part's junction temperature; the stage WARNs when it differs from haslam's worst `temp.junction` of the part by more than 15 K, or when haslam has none (2026-12-05 tests: calc 107 C, haslam 151 C). |
| Seeds and variants | ≥ 3 seeds per arm; `synth/scripts/compare_ab.py RUN --md table.md` tabulates unconnected, DRC by type, intent tiers and term values; claim an effect with its interval, not from one seed. Every arm gets the same intent file and project rules. |
| Review (10) | `REVIEW.md` starts with `Reviewer: <who>` and `Independent: yes\|no` above its first `##` section; the gate passes only on `Independent: yes`. Independent means a reader who did not write the design: a fresh session or sub-agent given `design.py`, `parts.py`, `out/report.md` and the [review checklist](design-review-checklist.md), or a person. A designer's own review says `Independent: no` and fails (the dcdc-50v-buck test, the doorman-bus-gw test). |
| Fabrication (11) | `pipeline.py fab` carries the design's part fields onto the routed board (`sch_to_board.py --update`) and compares the plotted board's parts, values, footprints and nets with the design's netlist (`board_matches.py`). It refuses while a build warning that the circuit may be wrong has no reason in `designs/<slug>/circuit_warnings.json`; a reason holds for one circuit (the netlist's hash) and lapses when that changes, and a `d.waive` alone is not enough. Outside the pipeline run `$KPY sch_to_board.py --update out ROUTED BOARD2` before `fab_outputs.py`; every BOM line needs an LCSC number. `fab_outputs.py` exports every copper layer the board has and reads the zip back: one non-empty file per copper layer in order (L1 = F.Cu, `.g1`, `.g2`, ... inner, last = B.Cu), masks, paste, outline and the board's own hole counts, else the gate fails. For JLC's order form it prints the layer count, thickness and outer / inner copper weight (`fab-report.json` `layers`, `order`). It runs `silk_refs.py` (references beside their parts, else to F.Fab; gate `silk.drc_items` 0) and `render.sh` (top, bottom, isometric PNG, basic quality; 3D bodies need `kicad-packages3d`: `setup.sh --3d`): look at the renders. CPL rotation corrections: `synth/scripts/jlc_cpl_rotations_extra.csv` (cited rows) before haslamsynth's Fabrication-Toolkit table; JLC's zero orientation is the part's tape orientation, and `synth/scripts/jlc_tape_quadrants.csv` holds the pin-1 quadrants manufacturers state per package: SOT-23 is 180; QFN, DFN and SON parts differ within one package. `fab-report.json` `cpl.check_in_jlc_preview` lists, each with its reason, the parts whose rotation nothing confirms (leadless, QFP, SMA/SOD diodes, LEDs, connectors): look at each in JLC's placement preview before ordering. `finish_board.py` deletes a locked dangling track segment too when its removal opens no connection (the doorman-bus-gw test; `--keep-locked` to keep it). |

Design rules learned on bme280-array (FRICTION.md): declare board geometry once in `d.board(...)` (slots and isolation
breaks as `SlotBarrier`, which also writes the edge-strip copper keep-outs and named rule areas `area:A`/`area:B`);
place a block in a part of the board with `d.place.region(..., "area:NAME")`, never `"north"` (haslam reads a side as
the board's third); tie a relation that restates a requirement to it (`req="REQ-n"`: `requested`, so physics does not
outweigh it), or use `d.place.thermal_isolate(...)`; a `required` region is a hard keep-in for every member. State
every IC's supply draw (`I_A`, `I_sustained_A`, or `core_*`/`core: false`) so physics prices facts, not class priors.

Step ids of earlier write-ups (FRICTION.md, `fab_outputs.py`): S1-S2 = stages 1-2, S3-S4 = 3, S5 = 4, S6 = 5, S6b = the placement smoke, S7-S9 = 7-8 (S8b: check-board), S10 = 11.

## F. The board intent file

- Location: `<board stem>.haslam_intent.json` beside the `.kicad_pcb`, a project file like `.kicad_pro`/`.kicad_dru`: haslam and `restart.py` copy it with them, the step cache keys on it, `haslam.circuit.brief.build` applies its `facts` before priorities (`haslam/src/haslam/intent/facts.py`).
- Readers without `--intent` fall back to it: `haslam.excite.evaluate`, `haslam.excite.wideband`, `haslam.em.pnr`, `haslam.route.critical_cli`.
- Values: number, `[lo, hi]` (typical = geometric mean) or `[lo, typ, hi]`. State the typical operating point with the 3-element form: the brief's priorities and the placer's terms use it [M: 0.09 A from [0.01, 0.85] vs the intended 0.6 A].
- A cell's switched bus must not reach 0 V: give the cell `V_V` its operating range (solar-small: `(4.5, 18, 25)` V), not the net's dark-panel 0 V floor.
- Placement relations: `relations` (`d.place` writes near, keep_away, group, on_edge, region, side, row; `haslam.intent.relations.KINDS` also accepts order, orient, hold), in haslam's unified vocabulary, priced by the placer ([llm-relations](../placement/llm-relations.md), [relations-unified](../placement/relations-unified.md)); haslamsynth reports each relation it cannot write (`haslam_intent.relation_unused`). Every field and its haslam reader: [intent-file-fields](intent-file-fields.md).
- Benchmarks: corpus boards carry no intent file, so tasks and baselines are unchanged; a method under test that reads it must be given the same file as its baseline.

## R. Rules and board size

| Fact | Value | Source |
|---|---|---|
| IPC-2221B B2 (external, uncoated) spacing | ≤ 30 V: 0.1 mm; 31-50 V: 0.6 mm | `emit/project.py` IPC2221B |
| Per-domain functional rules at the domain pair's worst net pair | made LTC3130 pins 1-3 (0.5 mm pitch) unroutable at 30.9 V | [M] solar-small, first runs |
| Per-net-pair functional rules (`A.NetName`), haslamsynth since `ae506e5d` | only the pairs above 30 V get 0.6 mm | [M] |
| Geometric relaxation (`insideCourtyard(...)` exemption) | ignored by haslam's router (`route/rules.py` takes the strictest of both geometric outcomes) | `haslam/src/haslam/route/rules.py` |
| KiCad default min track 0.2 mm, clearance 0.2 mm | blocks 0.5 mm-pitch escapes; haslam's router necks down to the board minimum only | [M] `blocked:` lines |
| JLC standard 2-layer | 0.127 mm track, 0.15 mm clearance: set `BoardSpec(min_track_mm=0.127, min_clearance_mm=0.15)` | JLC capabilities |
| 2-layer board with a plug-in module, 60 % courtyard density | 21 open, 22 min to fail | [M] |
| Same at 27 % | clean in 22 min (default recipe, one seed) | [M] |

Rules for writing voltages: give switch nodes their datasheet swing (PVIN plus a diode drop), bootstrap nets their supply (`d.domain("BST1", ref=SW1)`, `v=(0, VCC)`); the overshoot is the hard `overshoot.peak` term, not a wider interval. Put connector-side nets that a reversed cable drives negative in their own domain so only they get wide spacing.

## L. Layout recipes (solar-small A/B)

| Arm | Command chain | Reads the intent file | One-seed result |
|---|---|---|---|
| A0 | main's default: `tools/haslamres/restart.py` completion-first, `haslam.joint.cli` (staged, then windows on an open board) | no (file absent) | clean, 22 min |
| A1 | A0 with the intent file beside the input | yes, through the brief | 1 open (congestion), 55 min |
| B1 | `haslam.cli place` → `haslam.em.pnr --lock` → `haslam.route.cli route` | yes (placer and pnr) | 6 open: 4 behind pnr's locked copper; pnr 2.1 h |

Exact commands: A0 and A1 for any design, `tools/research/llm-design/synth/scripts/layout.sh` (A0: `HASLAM_NO_INTENT=1`); B1, `tools/research/llm-design/designs/solar-small/run_ab.sh`. `restart.py` budget: harness timeout `8000 s × √(footprints/40)`, of which `--time` is 9/40; the open-alt phase runs `parallel × time` nominal seconds and may take `4 ×` that in wall time: give haslamq a timeout ≥ 5 × `--time`.

## P. Failures met on the way, and the check that catches each

| # | Failure | Lost | Caught now by |
|---|---|---|---|
| P1 | builder wrote pads without pin names: brief found no converters | a wrong brief, unnoticed | `sch_to_board.py` copies pinfunction/pintype; gate S6 |
| P2 | job script without `HASLAM_KICAD_WRAP`: every pcbnew stage failed | 9 jobs | run scripts source the env; pre-flight (§G2) |
| P3 | `ZeroDivisionError` in the cell duty when a bus range reaches 0 V | 3 jobs | fixed in `excite/params.py`; facts give the cell's operating V |
| P4 | greedy last mile kept and requeued no-progress passes forever (`SYS: kept, 4 -> 4`) | 6 runs × 4 h | fixed in `route/lastmile.py` (`4976bb92`) |
| P5 | `restart.py` killed in phase 2 wrote nothing | 6 boards | phase 1's board copied to the output at once |
| P6 | generated 0.6 mm rule inside an IC's pin field; 0.2 mm minimums | 10 of 21 opens | per-net-pair rules; `BoardSpec` minimums |
| P7 | antenna keepout over a header pad; module pads 0.42 mm from the edge; a hole on a connector | 16 DRC errors, 1 open | DRC of the fixed parts after S5 |
| P8 | XT60 polarity assumed (pad 1 = +); KiCad's footprint says pad 1 = − | caught in review | read the footprint's silkscreen and the maker's drawing |
| P9 | pnr's copper locked: the completion router cannot rip it | 4 opens in B1 | fixed (§G7) |
| P10 | committed with failing tests (the pipe hid pytest's status) | one bad commit | `pytest ... && git commit` |

## P2. Failures met on bme280-array, and the check that catches each

Ids are the [bme280-array friction log](../../../tools/research/llm-design/designs/bme280-array/FRICTION.md#log)'s; it has the full 49 entries.

| # | Failure | Lost | Caught now by |
|---|---|---|---|
| F1, F16, F43 | apt KiCad: no symbol/footprint libraries; the PATH `python3` had no `pcbnew`, so S5 and S10 failed | setup steps, retries | `setup.sh` installs the libraries and writes `HASLAM_KICAD_PYTHON`; scripts honour it; `haslambench doctor` |
| F2, F4 | no Freerouting pinned; the fork's ref named only in a README; Maven Central HTTP 429 | a build by hand | `setup.sh` builds and pins the ref in `bench/freerouting.ref`; the installer retries |
| F3 | KiCad 10.0.8, docs and drift tests written for 10.0.7 | drift tests by hand | `doctor` WARNs outside `KICAD_TESTED_VERSIONS` |
| F18, F41 | layout scripts hard-coded solar-small and `$USER`; a crashed scoring exited 0 | 1 launch; a result found by luck | `layout.sh` (any board; exit 3 and `FAILED eval:` in `RESULT`) |
| F21-F24, F27, F33, F42 | the thermal floorplan (power north of the slot) not enforced: `north` = northern third, no relation strength, physics demoted relations to weak, `required` regions soft, joint loop silent about relations | 2 of 3 layout rounds (~1 h) | S6b placement smoke (`relations: N of M met`); a `required` region is a hard keep-in (`haslam/src/haslam/place/relations.py`) |
| F35, F40 | `[lo, typ, hi]` intent values: typ dropped (6x current) or a crash in `excite/dc.py` | a 10-min evaluation | fixed: one shared parser, `haslam.intent.facts.interval` |
| F36, F48 | parts without a stated draw scored as 10 mA cores: a 2 µA switch became the hottest part | misleading physics | pre-flight `intent.priors` (`python -m haslam.intent priors BOARD`) |
| F6 | BME280: 1 in JLC stock for 16 needed | would have blocked the order | build error `bom.stock` against `d.board(quantity=)` (`haslamsynth jlc` caches stock in `jlc.json`) |
| F31, F45 | references left where the library put them: 32 silk_overlap + 16 silk_over_copper | unreadable assembly drawing | `fab_outputs.py` runs `silk_refs.py`; silk DRC counted and a gate warning |
| F57 | `silk_refs.py` sent 24 of 90 bme280-array references to F.Fab (courtyards hard, 0.8 mm only) and placed none on boards outlined by one Edge.Cuts rectangle | refs missing from silk | `silk_refs.py` rewrite: real outline, bodies not courtyards, unambiguous-nearest rule, text height 1.0 mm (JLC minimum; 0.8 mm only with `--min-size 0.8`); bme5 90/90 on silk, 0 silk DRC; 10-board before/after in its docstring |
| F32 | a track bypassed the thermal bridge along the board edge | thermal intent broken quietly | copper keepouts on the edge strips (board.json); no crossing constraint yet |
| F30 | no render step; no 3D models with apt KiCad | review by hand | `fab_outputs.py` / `render.sh`; `setup.sh --3d` |

## G. Gaps and improvements, in order of value

Open:

| # | Gap | Evidence | Where |
|---|---|---|---|
| G1 | Keep the placer's own physics scorecard as an artifact of the layout job (scoring itself is the `physics` stage) | B1's placement already printed the boost loop at 178 % of budget, unused | `synth/scripts/layout.sh` |
| G9 | A thermal-relief ring keeps out other nets' pads, so a fine-pitch zone pin's corridor can cover its neighbours (solar-small U302.7 over I2C pins 6 and 8). The fix was tested three times and stays **undecided** (confirming run: opens +0.63 per run [-0.12, +1.67]); not adopted, not in the code | [dead-ends-2611d § 13](../../research/dead-ends-2611d.md#13-thermal-relief-ring-that-keeps-out-other-nets-pads-gfix-thermal-ring) | `route/constraints.py` `thermal_corridors` |
| G18 | haslam's connectivity (`repair.net_clusters`) joins a track to a fill wherever it overlaps it; KiCad only at its ends, so the last mile "joins" parts KiCad still sees apart | solar-small: 4 joins per round, gap unchanged | its own experiment |
| G20 | haslam does not warn when a board has no project file: `.kicad_pro`, `.kicad_dru` and `.haslam_intent.json` are found by stem, so a renamed stage board runs on KiCad's default rules and no facts | B1's BAT_P track 0.26 mm from F201 under a 0.6 mm rule (`run_ab.sh` fixed) | stage inputs |

Closed, with the module that does it (ids are cited in code and friction logs):

| # | What | Result |
|---|---|---|
| G2, G3, G4, G6, G22 | pre-flight (`preflight.py`); `rules.pin_escape`, `rules.pad_gap`; `layout.density`; `layout.fab_minimums`; the fab's stackup in the board file | build and pre-flight checks |
| G5, G14 | facts derived from net `v_typ` and part-card `haslam=`; `intent.yaml` retired, relations priced by the placer | [intent-file-fields](intent-file-fields.md) |
| G7 | pnr's locked copper is soft for the last mile, under a physics guard (`route/bridge.py` `_add_soft`) | better: opens -1.00 per run [-1.33, -0.67], 16 better / 0 worse of 24 pairs, 3 boards (`gfix-pnr-soft-3`, 2026-11-24) [C] |
| G8 | the exact placement model reads net-conditioned clearance rules (`place/exact.py` `_net_clearances`) | better: DRC errors -3.0 per run [-6.6, -0.3], opens undecided, 36 pairs (`gfix-place-netrules`, 2026-11-23) [C] |
| G10 | DRC-judged through vias between a net's fill parts (`route/pour_stitch.py`) | merged undecided, leaning better: opens -0.07 per run [-0.21, +0.05], 152 pairs (`gfix-stitch-pours`, 2026-11-23) [C] |
| G11 | the last mile charges its searches to the work clock and stops without progress (`RETRY_NO_PROGRESS`) | 43 s charged for 58.6 s of wall time on the stuck board |
| G12, G13, G15, G17 | `fab_outputs.py`, `compare_ab.py`, `haslamsynth ds`, nearest basic E24 values in `haslamsynth jlc` | tools |
| G16 | haslamq snapshots the code with `--link` too (`--live` opts out) | [haslamq README](../../../tools/haslamq/README.md#many-repos-and-branches) |
| G19 | a net pnr leaves torn goes back to the input's state and is left to the completion router (`em/pnr.py` `route_whole`) | the `IndexError` on a board with no aggressors was not re-tested |
| G21 | the field mesh keeps nets apart and islands whole (`em/topology.py`, `BoardMesh(topology="repair")`) | re-score identical on 40 of 40 runs; solar-small's missing source computed; halving the pitch moved T-FB 398.6 to 393 mV, so a geometry-conforming solver was not built (`gfix-em-topology`, 2026-11-23) [C] |

## W. Working rules that held

1. Read the datasheet, not the summary: four of the decisive facts (LTC3130 MPPC forcing fixed-frequency at ~10 mA no-load, the 12 ms soft-start reset per RUN cycle, LTC2959 "do not solder the exposed pad", TPS62933 EN abs max 6 V) were in tables and figures only.
2. Check stock while choosing parts (JLC API), and ask the person about scarce parts early (two ADI parts at 0-3 in stock).
3. Run the design's own build, ERC and parity after every edit; commit only on a clean build and passing tests.
4. Smoke one seed per arm, read `blocked:` lines and the DRC by type, fix, then run the campaign.
5. Keep failed runs: a new run directory per round; the old boards reproduce the bugs (the stuck last-mile call was replayed from its saved board in 18 s).
6. A router's log is not a score: judge the re-opened board with `kicad-cli` and the physics evaluator, every arm the same way.
7. A haslam fix a design run exposes is tested as its own experiment: a branch off current main with that one change, `PLAN.md` in `$HASLAM_RESULTS/experiments/<name>/`, then `haslamres sprint` against main's control, or the mechanism suite of what it changes (`docs/topics/verification/experiment-tiers.md`). Re-check the bug on main first: two of the four solar-small haslam bugs (the last-mile loop, its undercharge) were already fixed there.
8. Score every arm under the same intent file and check the evaluation is complete (`haslam.intent status`: `complete`, `why_incomplete`) before reading its tiers: an incomplete one prices none of the terms its missing sources feed.

## Sources

- Design and scripts: `tools/research/llm-design/designs/solar-small/` (`design.py`, `parts.py`, `board.json`, `run_ab.sh`, `eval_ab.sh`); builder `tools/research/llm-design/synth/scripts/sch_to_board.py`; facts `haslam/src/haslam/intent/facts.py`.
- bme280-array: `tools/research/llm-design/designs/bme280-array/` (`DESIGN.md`, `FRICTION.md`, `fab/`); pipeline scripts `tools/research/llm-design/synth/scripts/` (`layout.sh`, `preflight.py`, `fab_outputs.py`, `silk_refs.py`, `render.sh`).
- Commits on branch `solar-small`: `389702e9` (intent file), `1bad350b` (duty clip), `4976bb92` (last mile, restart output), `ae506e5d` (per-net-pair rules, fab minimums, 120 × 90 mm).
