<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# System design, details of October 2026 (historical)

Scope: parts of the October 2026 [system design](system-design.md) that were not built and are written nowhere else: repository layout, promotion order of the research scripts, live-edit rules of the KiCad plugin, token economy, off-board unknowns, release gate. Not here: the design itself -> [system-design](system-design.md); what exists -> [STATE](../../STATE.md).
Keys: repository layout, rulepacks, schemas, validation directory, promotion order, provisional fill, "Why here, not there?", token budget, model tier, off-board unknowns, VOI, release gate, `haslam eval release`, staged spine fallback

Status: historical design text of October 2026, last checked 2026-12-25. None of it is scheduled. Untested design [I] unless tagged.

## Repository layout

```
haslam/              pyproject.toml; src/haslam/{units,board,store,intent,circuit,physics,critics,
                  engines,optimize,agent,mcp,eval}; tests/{unit,golden,kicad,mutation}
crates/haslam-fast/  Rust extension (from the joint-search milestone)
plugin/           KiCad IPC plugin for the PCM
schemas/          JSON Schemas: intent, ledger, findings, passports, DAG (CC0)
rulepacks/        rule records with regime predicates (CC0)
validation/       registered predictions, coupon and VAL board definitions, measurements
bench/            haslambench, unchanged and independent
tools/research/   research scripts, frozen as the evidence behind [C] tags
```

Built: `haslam/` (flat packages and tests), `bench/`, `tools/research/`. Not built: `crates/`, `plugin/`, `schemas/`, `rulepacks/`, `validation/`.

## Promotion order of the research scripts

Rewrite into packages with tests, do not move, so that citations of the scripts stay valid.

1. `pc2_core_skeleton` → units, physics types, K1, K4; its checks become tests.
2. `rb_board_passports` → snapshot reader, DC sheet, HF window model.
3. `pc_refplane` → board physics model, first critics, mutation self-test. (Ported: its s-expression parser, `haslam.board.sexpr`.)
4. `vo_ir_check` → intent validator; `vp_floors` → K5; `cd_conductor_passport` → passports and jobs.
5. `dr_noise_adjoint`, `dr_switch_cell_budget` → `circuit`.
6. PEEC and sheet scripts, merged into K3 and K2.
7. `hier_place`, `pathfinder_bench`, `jpr_joint_vs_sequential` → `optimize` baselines. (Ported: CP-SAT placement and legalization, `haslam.place.cpsat`.)

## Live edits in KiCad

- "Why here, not there?" becomes a constraint and a re-solve. In a planning study that form answered 89.8% of user questions ([explanations-and-alternatives](../ux/explanations-and-alternatives.md)).
- Until KiCad refills a zone, live physics uses its own provisional fill, tagged E3.

## Token economy

- Input is 81% of the spend in "Who Plans": keep views compact and prompt-cache the static board summary.
- Default to a mid-tier model; use a flagship planner only after a verified failure.

## Off-board unknowns

- Enclosure, cables, heatsink bonds, chassis and test setup enter as world conductors with E5 Beliefs. For each decision they affect (connector edge, heatsink bond, filter population), K8 ranks ask / compute / measure / robustify by expected value per cost.
- Ask only when asking beats robustifying, because a robust action caps the value of information: cables on one edge cut total VOI 30× in the worked case, if co-location buys the assumed 35–60 dB ([lens-in](../physics/lens-in.md)) [C].
- At most 10 questions per board, ordered by expected loss.

## Release gate

`haslam eval release` blocks a release on any of: a failed golden test; fewer cpk-clean boards on any split; more error-level DRC violations; an optimizer-term critic below its mutation gate; registry coverage below 80% for a model class used for compliance. These are fixed gates of October 2026; today's comparisons keep the non-dominated set instead ([experiment tiers](../verification/experiment-tiers.md)).

## Joint state vs staged spine

[hybrid-architecture-options](hybrid-architecture-options.md) builds a staged pipeline first. The design kept that substrate, ordered work by τ inside joint refinement, and fell back to a portfolio plus refiner if joint search failed its kill test.
