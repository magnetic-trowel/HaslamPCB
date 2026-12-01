<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Placement physics that steers: budgets, cap models, bulk pull, acceptance, ranking, recognition (plx, 2611)

Scope: the experiments that followed obd-solar's finding that haslam's placement physics barely steers placement
(FRICTION #45, #54, #55, #58): what each change did on the corpus and on obd-solar, and what that says about where the
leverage is. Not here: router track width -> [power-net-track-width](../routing/power-net-track-width.md).
Keys: plx, cell_budget, careful hot-loop budget, cell_parallel, mutual parallel caps, power_pull, bulk pull, I2R power
hop, accept_guard, rank-score, rankscore, worst_rail_mohm, PVOUT, converters_without_cell, name-to-function,
function-based recognition, pads-only boards, numbered nets, cell-model-check, field window validation

## 1. Results

Every change is a setting that defaults to the old behaviour (one commit per change, arms by `--set`), except the
recognition changes, which are on. Corpus experiments are staged place-and-route arms against the stored control-w48
(`85993b60a886`) unless stated; paired per board and seed; evaluators DRC `7577aea9d70e`, physics `3814c9157282`.
Folders: `$HASLAM_RESULTS/experiments/plx-*` (PLAN.md, VERDICT.md).

| # | change (branch) | test | verdict |
|---|---|---|---|
| 1 | acceptance guard `accept_guard` (plx/accept-guard, on main) | replay of obd-solar iteration 39; obd-solar 4 seeds at 4800 s; sprint-quality 80 boards, loop on | **undecided**: reverts iteration 39; 20 live refusals on obd-solar, final boards unchanged (112 vs 112 relations met); never fires on the corpus |
| 2a | careful hot-loop budgets `cell_budget=careful` (plx/cell-careful) | sprint + 4 converter suites, 286 boards | **worse**: routed cells u +0.16 [+0.03, +0.31], physics_total +0.13 [+0.003, +0.27] |
| 2b | parallel-cap model `cell_parallel=nearest/mutual` (plx/cell-parallel) | same suites, 279 boards; field validation 69 cells | **did not work**: nearest physics +0.10 [+0.001, +0.21]; mutual no change |
| 3 | bulk pull / I2R hops `power_pull` (plx/bulk-pull) | same suites, 279 boards; bulk distance; physics reasons (§4) | **bulk pull buys physics, costs rails**: hot-loop AC loss x0.80 [0.69, 0.93] (130 boards evaluated), stability decaps -0.20 [-0.35, -0.08], worst rail +3.2 mOhm [+0.07, +6.4]; PDN and entry damping unchanged; I2R term no effect. Replace the distance budget with those terms |
| 3b | physics bulk term `bulk_term=loop/rac/stab` and joins (plx/bulk-physics, on 3) | 130 converter boards; physics reasons on 25 | **worse**: none beats `power_pull=bulk`; worst rail +8.8 to +11.6 mOhm for loop, rac, rac+stab, loop+stab (bulk: +3.2); AC loss loop x0.81 [0.60, 1.11], rac x0.89 n.s.; rac raises PDN worst \|Z\| +0.06 [+0.01, +0.11]; stab barely moves placement. The rail cost is a routing problem, not a placement term |
| 4 | restart ranking by `--rank-score` (plx/rank-physics) | sprint-quality, 80 boards, restart bridge | **better**: worst rail -10.3 mOhm [-16.9, -5.3], physics_total -0.16 [-0.30, -0.04], decaps -0.09, routing unchanged, CPU +12 % |
| 5a | PVOUT pin name (plx/pvout-cell) | 5 suites (3 cancelled) | no corpus effect (no PVOUT pins); superseded by 5c |
| 5b | warning `converter_without_cell` (plx/nocell-warn) | whole-corpus brief scan | **worked**: 112 converters on 93 boards get no cell (6 % of converter boards), a lower bound |
| 5c | recognition by function (plx/cell-out-function) | whole-corpus brief scan; A/B on the 133 boards whose cells change | cells +261 on 177 boards, rails +1662, feedback +304; **better**: A/B on 120 boards: cells u -0.95 [-1.48, -0.51], physics_total -0.92 [-1.61, -0.29], decaps u -0.45 [-0.92, -0.03], clean 11 = 11 |
| 5d | recognition gaps (plx/cell-gaps, on 5c): fixed-output buck-boost output, diode backfeed, one-cap inputs fed by a power part, a converter's own output pins not a load | corpus rescan; A/B against 5c on the 71 boards whose structures change | **better where cells change**: cells +45 on 29 boards, 0 lost, converters without a cell 97 -> 69; cell boards (29): physics_total -1.52 [-2.88, -0.39], clean 6 -> 8; decap-only boards (42): no change; all: physics_total -0.70 [-1.40, -0.10] |
| 7 | joint loop: a re-route-only window that repeats its result is exhausted `exhaust_repeats` (plx/cell-gaps) | unit test | done; the staged recipe does not run the joint loop, so no corpus A/B |
| 6 | a bad relation drops only the relations (plx/relation-errors, on main) | unit tests; corpus intent count | **worked**; no corpus result can change (no corpus board has intent relations) |
| — | docs: LLM-made boards label pins, rails, converters, nets (plx/llm-labels-doc) | — | synth README section and brief-to-board S2/S4 |

## 2. Where the leverage is

1. **Recognition before pricing.** Changes that re-price structures the placer already has (2a, 2b, 3) did not improve
   routed physics. The change that gives the placer structures it was missing (5c) improved routed hot loops and
   physics on the boards it touches. On a corpus where 48 % of boards have no pin names and 32 % of nets are named
   `Net-(X-PadN)` (name audit, 200-board sample), recognising a converter by what is wired, not what it is called, is
   worth more than any budget.
2. **The placer's hot-loop estimate is weak.** On human-routed boards (69 cells), every closed form ranks cells only
   moderately against the evaluator's field window (Spearman 0.51-0.54) and reads about 2x high, with a factor 2.7
   spread per cell. Changing the budget (2a) or the cap combination (2b) on top of that estimate cannot reach the
   routed copper. obd-solar's U301 (4.0 vs 19 nH, five far caps on one shared path) is real but not the corpus's case.
3. **Bulk caps.** The baseline placer already places converter bulk caps like humans do (per-cap hop sum 16.4 vs
   15.7 mm, 104 boards). The bulk pull halves that, cuts the hot loop's AC loss by a fifth and improves the
   regulator-stability loops, and pays in rail resistance (§4). The control's AC loop loss is 2.2x the human boards'
   at the same distances: humans connect bulk caps better, not only nearer. A distance budget is also the kind of
   term the repo rules out for decoupling ("never promote a stated decap distance over the physics terms",
   [llm-relations](../../topics/placement/llm-relations.md)); whether closeness buys anything is measured against the
   physics reasons for bulk placement (§4), and a replacement would price those quantities, not a length.
4. **On obd-solar, stating works, pricing does not.** No placer physics change brought U301's input caps within
   20 mm (OBD.md); the design-side fix (hot loops as requested `near` relations) took C306 from 48 to 1.9 mm.
5. **Ranking is cheap leverage.** Attempts of equal KiCad rank differ in copper on most boards (124 of 158 scored runs);
   choosing among them by rail resistance and hot-loop quote improves physics at no routing cost.

## 3. Side findings

| finding | evidence | where to act |
|---|---|---|
| the joint loop retries windows with no movable parts | `window [] (0 parts)` 7 x 35 s on olimex-esp32-c5-evb | fixed (row 7) |
| the pinned physics evaluator predates PVOUT: obd-solar's U301 is not scored | out-rank, out-guard evals | a scorer fix with re-scored baselines |
| field window fails on some boards | `terminal bridge:eN:a: no copper under it` on 46 of 240 boards and on obd-solar here | haslam.em.mesh.bridge_gaps |
| the physics evaluator scores identical copper differently | mikoto 19.53 vs 19.10, watchy 25.80 vs 25.76 with identical track length | evaluator determinism (zone refill) |
| a regulator module's output caps go to it as a load once its cell exists | MPM3610 on arduino-abx00027 | fixed (row 5d) |
| converters still without a cell after 5d | 69 corpus-wide; TPS54339 (acubesat) has no input cap at all (warning right); TPS630701 (bfrigon, charger SYS in, no divider) ambiguous; Si3402 PoE controller gets a doubtful boost cell | next recognition gates |
| order of work | the PVOUT A/B ran on boards that cannot differ (about 40 CPU-h) before the scan said where the change acts | scan first, then A/B on the boards it changes |

## 4. Bulk caps against the physics reasons

Reasons from the physics docs, each with its observable, at the physics evaluator's code (4fb99765) on control, arms
and the human board, 130 boards with a converter cell (123 complete when written; tools/research/physics/plx/bulk_phys.py):

| reason | observable | bulk vs control | control vs human |
|---|---|---|---|
| 1 AC loop loss ([hot-loop-evaluation](../../topics/physics/hot-loop-evaluation.md)) | loss.loop_ac, closed cells, ratio | **x0.80 [0.69, 0.93]** (104 boards) | x2.18 [1.76, 2.71] |
| 2 PDN damping ([decoupling-pdn](../../topics/rules/decoupling-pdn.md) PDN-02) | worst \|Z\|/Z_t; highest peak Q | -0.07 [-0.23, +0.03]; -0.05 [-0.50, +0.37] | +0.19; -0.60 (n.s.) |
| 3 regulator stability (priors.L_STABILITY_NH, 10 nH) | regulator-output and bypass decap u | **-0.20 [-0.35, -0.08]** (41 boards) | +0.05 (n.s.) |
| 4 power entry, hot-plug ([motor-drivers](../../topics/rules/power/motor-drivers.md) MOT-06, [cross-domain](../../ideas/physics-first/cross-domain.md) XD49) | highest peak Q on connector-fed rails | -0.19 [-0.61, +0.19] | -0.05 (n.s.) |
| 5 human practice ([measured-priors](../../topics/data/measured-priors.md)) | per-cap hop sum to the converter | 8.1 vs 16.4 mm | 16.4 vs 15.7 mm |

The routed module sum (physics_total) contains none of reasons 1, 2 or 4, which is why the sprint report read "no
gain". The replacement is a term on the cell's AC loop resistance through its bulk caps and the stability loop, A/B'd
against loss.loop_ac and worst rail resistance together (plx-bulk-pull/VERDICT.md).

## Sources

- obd-solar: [FRICTION](../../../tools/research/llm-design/designs/obd-solar/FRICTION.md) #45, #54, #55, #58 (branch obd-solar-e2e).
- Tools: `tools/research/physics/plx/` (brief_scan, scan_diff2, cell_model_check, paired, bulk_dist, bulk_dist_human,
  bulk_phys, obd_eval, reg_loop, reg_restart); replay `tools/research/joint/iter39_replay.py` (branch plx/accept-guard).
- Experiments: `$HASLAM_RESULTS/experiments/plx-*`; field validation plx-cell-parallel/FIELD.md; obd-solar plx-obd-solar/OBD.md.
