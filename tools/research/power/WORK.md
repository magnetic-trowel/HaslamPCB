<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Power-stage synthesis: work breakdown (PST1-PST18)

Design: docs/topics/architecture/power-stage-synthesis.md (PST1-PST9), docs/topics/architecture/power-stage-human-parity.md
(PST10-PST18). Base branch: `power/stage-synthesis`. Every work branch starts from it and owns only the files listed.
Research code, opt-in: nothing in the default haslam flow calls it until a gate decides. No hardware-specific layout data
in the repo (library data stays local). The board's own human layout is the yardstick, not an input, for the stage it is
compared against.

## Status and owners

| Item | What | Status | Branch / owner | Files owned |
|---|---|---|---|---|
| PST1 | stage ledger (operating point, device facts, intervals) | built (merged): haslam.stage.ledger | `pst/facts` | `haslam/src/haslam/stage/ledger.py`, tests |
| PST2 | objective in physical units | built (haslam.stage.terms; K_DEV option); CM drive from PST14 pending | main thread + `pst/emission` | `tools/research/power/stage_terms.py` (main thread) |
| PST3 | synthesis (families, CP-SAT legalization, local refinement) | copper + pose search built | main thread | `haslam/src/haslam/stage/poses.py`, `p2_stage.py` |
| PST4 | stage macro in the placer, held copper | export to haslam.module/1 + placer hook built; M3 integration built on `power/m3` (haslam.stage.integrate: rigid macro, held hot-loop copper via haslam.module, soft zone last, joint settings stage_*); A/B pst-m3 pre-registered | main thread | `haslam/src/haslam/stage/macro.py`, placer hook |
| PST5 | physics in the delivered-board rank | built: haslam.stage.rankstage (for restart.py --rank-score, branch plx/rank-physics), rank.physics_board_rank (opt-in) | main thread | `haslam/src/haslam/rank.py` (behind a setting) |
| PST6 | converter scoreboard | done (pst-p0 RESULT.md) | — | `stage_scoreboard.py`, `stage_report.py` |
| PST7 | staged plan with gates | ongoing | main thread | experiment PLANs |
| PST8 | relation to active lines | doc | main thread | design doc |
| PST9 | port negotiation | primitives built (haslam.stage.ports); M3 loop built on `power/m3` (integrate.port_round: router-detour external price, attach windows, bounded rounds) | main thread | `haslam/src/haslam/stage/ports.py` |
| PST10 | library dominance | built in search.py: top-3 library stages (leave-project-out, legalized by the stage scene) judged first; Pareto members flagged dominates_library | main thread | `p2_stage.py` |
| PST11 | per-chip library and retrieval | built (merged): 252 templates / 281 boards, data local | `pst/library` | `haslam/src/haslam/stage/library.py`, `tools/research/power/library_build.py`, tests |
| PST12 | stage primitives (cells, knobs) | built: haslam.stage.cells (member poses from knobs, rigid fit, legalization to the pose closest to the pad targets; fast pose score dropped, human-parity doc section 6) | main thread | `haslam/src/haslam/stage/cells.py` |
| PST13 | legality contract | built (merged): KiCad-fill check + repair loop, jumpers, satellites, keepouts; 72/81 DRC-clean on 6 boards (shiogw moved: 0/9) | `pst/legality` | `haslam/src/haslam/stage/copper.py`, `haslam/src/haslam/stage/legal.py`, tests |
| PST14 | emission: CM-drive term, vendor rules as knobs | built (merged); keepouts await PST13's copper hook | `pst/emission` | `haslam/src/haslam/stage/emission.py`, tests |
| PST15 | constrained MO-BO and quality-diversity search | built: search.py (Optuna multi-objective TPE/NSGA-II with constraints); smoke queued; QD archive pending | main thread | `tools/research/power/search.py` |
| PST16 | adjoint copper sensitivity | built (merged): maps rank pixels at Spearman 1.0 (loss), 0.997 (L); magnitudes 2-4x off; refinement loop pending | `pst/adjoint` | `haslam/src/haslam/stage/adjoint.py`, tests |
| PST17 | judge speed: space mapping, learned screen, judge log | built (merged); quote-first space mapping in search.py | `pst/judge` | `tools/research/power/judge_log.py`, `tools/research/power/surrogate.py` |
| PST18 | operating facts from datasheets | built (merged): 64/146 S1 cells datasheet-backed | `pst/facts` | as PST1 |

## Interfaces (fixed; change only by agreement in this file)

- `haslam.stage.copper.synthesize(src, dst, cell, ..., keepouts=None)`: `keepouts` = `{net or "*": {layer: [Polygon]}}`
  regions where that net's stage copper must not go ("*" = any stage net). PST14 rules produce them; PST13 honours them.
- `haslam.stage.legal.check(board_path, cell, reference_drc) -> dict(ok, unconnected_nets, new_errors, repairs)`:
  connectivity on KiCad's own fill (pcbnew refill), per stage net one component, DRC no worse than the reference.
- `haslam.stage.emission.cm_drive(board, cell, fills=None) -> dict(C_sw_ref_F, C_sw_io_F: {net: F}, dvdt_V_per_s, Q_cm_C,
  i_cm_A)`; `haslam.stage.emission.rule_keepouts(board, cell, rules) -> keepouts` (same shape as above); rule names:
  `no_gnd_under_inductor`, `no_gnd_around_sw`, `filter_caps_through_pads`, `inductor_start_at_sw` (a pose check),
  `solid_return_under_loop`, `quiet_zone`.
- `haslam.stage.library`: `extract(board, cell) -> template` (JSON-serialisable, symbolic: member roles, relative poses,
  pour ownership per layer, symmetry, SW area, via sites relative to pads, source id and project key);
  `match(board, cell, library_dir, exclude_projects) -> [template]`; `apply(template, board, cell) -> {fp_uuid: (x, y,
  rot, side)}` plus copper parameters for `synthesize`.
- `haslam.stage.adjoint.sensitivity(board_path, cell, objectives=("loss", "L_loop", "C_sw")) -> {objective: {layer:
  (raster, x0, y0, pitch)}}`: d objective / d(copper present) per pixel of the cell window.
- `haslam.stage.ledger.stage_facts(board, cell, sources) -> dict` in `haslam.intent.facts` CELL_KEYS, each value with
  source and interval.
- Judge views: `tools/research/power/stage_terms.py` (main thread owns); PST14 adds `cm_drive` through `emission.py`.

## Rules for every branch

- Tests on synthetic fixtures or small corpus boards, local and short (< 2 min CPU); anything longer goes through haslamq
  at --mem the job really needs, at most a smoke, and is listed in the hand-back. No campaign submissions.
- Don't change scoring (`score.py`, evaluator observations used by the gates). New quantities are new functions.
- SPDX headers on new files; docs in reference style (docs/CONVENTIONS.md) when a doc is added.
- Commit on your branch, push, report: what was built, the interface as implemented, tests run, open problems.
