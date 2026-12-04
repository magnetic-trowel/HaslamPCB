# System design: physics-first, LLM-assisted placement and routing

Scope: target architecture of `haslam`: product surfaces, packages, data contracts, process model, main loops, LLM contract, built-in evaluation, technology, repo layout. Untested design [I] unless tagged. Not here: milestones and acceptance tests -> [system-design-build-plan](system-design-build-plan.md); engine internals -> [physics-engine-design](physics-engine-design.md); what was built -> [status-2026-10-25](status-2026-10-25.md).
Keys: copper doctor, joint optimizer, LLM physicist, `BoardSession`, `haslam serve`, `intent.yaml`, `ledger.json`, Belief, exactness E0–E5, Finding, Quote, `dag.jsonl`, `board_rev`, τ, VOI, human gates, token budget, physics scorecard, `haslam eval release`, promotion order

Status at HEAD (2026-12-03): target design, mostly not built. Built: `haslam.board`, `haslam.circuit`, `haslam.physics`, `haslam.intent` under other contracts, plus `haslam.place`, `haslam.route`, `haslam.joint`, `haslam.em`, `haslam.excite`, `haslam.sim`, `haslam.bus` ([Packages](#packages), column "At HEAD"). Not built: copper doctor (`haslam review`), session server (`haslam serve`), MCP server, KiCad plugin, `BoardSession`/IPC, store and decision DAG, `Belief` as the cross-package number type, passports, critic suite, mutation benchmark, `haslam eval`, Rust crate, any in-process LLM call. Product at HEAD = CLIs (`haslam place|brief|dru-check`, `python -m haslam.route.cli`, `haslam.route.critical_cli`, `haslam.joint.cli`, `haslam.sim.cli`, `haslam.intent`, `haslam.intent.session`, `haslam.excite.evaluate`, `haslam.excite.wideband`, `haslam.em.pnr`) reading and writing `.kicad_pcb` files and JSON reports; the commanding LLM runs outside haslam.

## Product surfaces

Input: schematic plus fixed constraints (outline, holes, connectors, antenna region, heatsink, keep-outs, fab profile, stackup options; enclosure and cables where known). Output: a DRC-clean layout whose unintended physics is invisible, known or designed within budgets ([foundations](../physics/foundations.md)); each piece of copper carries a passport saying what it does ([lens-cd](../physics/lens-cd.md)). All four surfaces read one physics core and one critic suite, so early surfaces become parts of later ones.

| Surface | Takes | Returns | Its claims are |
|---|---|---|---|
| (a) Copper doctor | any `.kicad_pcb` (human, router or ours); schematic and intent optional | scorecard, findings, passports, priced repair menu; each approved fix applied as one undo step; changes nothing without approval | E0 topology, E1 counterfactuals, E2 floors; budgets E3–E5 until calibrated |
| (b) Joint optimizer | schematic, fixed parts as boundary conditions, confirmed brief | 2–4 DRC-clean alternatives with scorecards and shadow prices | refined on exact quotes; legality judged by `kicad-cli` |
| (c) LLM physicist | netlist, datasheets, simulations, ledgers | brief (outputs, budgets, world model, questions), hypotheses, menu choices, explanations | E5 until code or a human checks them |
| (d) Harness | manifests, runs | cp1/cpk, completion, errors; separate physics scorecard; mutation and validation results | `kicad-cli` on re-opened boards |

**Ship the doctor first:**
- Value without trust: it helps on existing boards; practitioners want a reviewer before a router ([trust-requirements](../workflow/trust-requirements.md)). On a real open board its prototype found an exposed pad without vias, a capacitor island carrying 86% of the switching current, and the best of 511 via sites ([real-board-passports](../physics/real-board-passports.md)) [C].
- Lowest risk: it reads and proposes; its parts are prototyped: core identities to 4×10⁻¹¹, passports for a 111k-node board in 48 s, critics 1.4–2.7 s per board finding 31/31 planted faults ([physics-core-v2](../physics/physics-core-v2.md), [physics-critics](../physics/physics-critics.md)) [C].
- It teaches the optimizer: the optimizer's objective is the doctor's critics, its inner loop the doctor's quote → apply. Floor census and router audit show where geometry search can pay ([validation-program](../physics/validation-program.md), [suite results](../physics/suite-physics-results.md)).

## Packages

| Package | Responsibility (design) | At HEAD (2026-12-03) |
|---|---|---|
| `haslam.units` | quantities, dimension checks, `Belief`, `Exactness` | not built. `haslam.intent.units` parses intent quantities and rates; `haslam.physics.priors.Belief` = (value, unit, basis, class) for priors only |
| `haslam.board` | `BoardSession` (file, live IPC 10, headless 11); immutable snapshots with `board_rev`; CST splice; `kicad-cli` and DSN/SES helpers | built as a file model: `model`, `kicad_file` and `sexpr` loaders, `pcbnew_io` (SWIG bridge), `transform`, `dru_check`. No `BoardSession`, IPC, `board_rev`; DSN/SES and `kicad-cli` helpers live in `haslam.route` (`specctra`, `drc`) |
| `haslam.store` | revisions, decision DAG, content-addressed cache, run manifests | not built. Step cache only: `haslam.route.stepcache` (`HASLAM_STEP_CACHE`); results store = `tools/haslamres` |
| `haslam.intent` | `pcb-intent` 0.4 schema and validator; rule packs; compiler to `.kicad_dru`, classes, rule areas, optimizer terms | built with another schema: `haslam.intent/1` JSON (facts, terms, knobs, relations, sections; [intent-driven-objectives](intent-driven-objectives.md)). No `pcb-intent`, rule packs or `.kicad_dru` compiler |
| `haslam.circuit` | netlist import, MNA adjoints, ngspice and Xyce drivers, net passports, budget allocation | built as comprehension from the board netlist: roles, structures, brief (`haslam.brief/1`). MNA and adjoint observers are in `haslam.excite`, ngspice in `haslam.sim`; no Xyce, no net passports |
| `haslam.physics` | pieces, world conductors, kernels K1–K8, the `PhysicsCore` facade ([API](../physics/physics-core-v2-api.md)) | built as closed-form place terms (`place_terms`, `kernels`, `fastloop`) and PEEC on routed loops (`exact`). No `PhysicsCore`, K1–K8 or pieces; the field solver is `haslam.em` (uniform-raster PEEC, reduced model, router prices), circuit and harms `haslam.excite` |
| `haslam.critics` | board physics model views, critic registry, scorecard, mutation operators | not built. Nearest: `haslam.hazards`/`haslam.board_hazards` ([hazards](hazards.md)), `haslam.route.critical_recheck`, `haslam.excite.evaluate` |
| `haslam.engines` | adapters: Freerouting, PNS, KRT, CP-SAT, openEMS, Palace, FasterCap | no package. Freerouting in `haslam.route.freerouting` and `bridge`; CP-SAT in `haslam.place.cpsat`; ngspice in `haslam.sim.ngspice`. No PNS, KRT, openEMS, Palace or FasterCap adapter |
| `haslam.optimize` | joint state (P, T, C), seeders, legalizer, realizers, copper synthesis, search loops | no package. `haslam.place` (seed, annealer, CP-SAT legalizer), `haslam.route` (critical copper, bridge, last mile, portfolio, finish), `haslam.joint` (window loop, [joint-loop](joint-loop.md)) |
| `haslam.agent` | deterministic orchestrator, LLM contracts, brief builder, VOI questions, explanation renderer | not built: no LLM call inside haslam. File-based advice loop for an outside LLM: `haslam.intent.session`, `haslam.intent.advise`; brief builder: `haslam.circuit.brief` |
| `haslam.mcp`, `plugin/` | MCP server; KiCad IPC plugin with a local web view | not built |
| `haslam.eval` | physics report over haslambench runs, mutation benchmark, validation registry | not built. Physics per run: `tools/haslamres`; evaluators `haslam.excite.evaluate`, `haslam.excite.wideband`, `haslam.sim` |

- Imports run only down the table (an import linter checks it). At HEAD: no import linter.
- `haslambench` imports nothing from `haslam`: it judges methods, so it stays outside every write scope (CLAUDE.md; one practitioner's agent rewrote its own scoreboard, [trust-requirements](../workflow/trust-requirements.md)).
- `haslam.eval` reads attempt directories as files and writes only `attempt-N/physics/`.

## Data contracts

| Artifact | Writer → readers | Content |
|---|---|---|
| `intent.yaml` (`pcb-intent/0.4`), required | detectors, LLM, human (provenance per entity) → compiler, physics, critics, optimizer | what is required: roles, cells, ports with named returns, loop-named budgets, world conductors and open asks, hypotheses, waivers ([physics-ir](../physics/physics-ir.md)) |
| `ledger.json` + passport blobs, observed | code only → critics, agent, UI | per `board_rev` and epoch: Beliefs, spend, floors with τ, quotes, events, modes, VOI; passports sparse in JSON, dense per band in `.npz` |
| `Belief` | every kernel → everyone | value, unit, exactness E0–E5, `relative_to`, interval, spread, validity, lineage; the only number type crossing package boundaries |
| Finding | critics → agent, plugin, reports | `drc.v1` shape plus `measured`, `limit`, `budget_id`, critic id and version, rung, trust, fix quote ids; severity from budget utilization |
| `Quote`, `Candidate` | physics, optimizer → agent, human | edit, per-budget deltas, radius r, events, cost; a candidate applies only at its `base_rev` |
| `dag.jsonl` | orchestrator → replay, bisect | typed decisions (detect, adjudicate, confirm, budget, world fact, hypothesis, choice, engine run, apply, waiver) with actor, inputs hash, seeds, tool versions |

Required (intent) and observed (ledger) live apart, so critics diff them and no computed number enters intent.

## Process model

| Concern | Design |
|---|---|
| Shape | library first (batch review, bench adapters, tests in-process); for live and optimizer use one session server per board, `haslam serve`, owning the only KiCad IPC connection (KiCad answers on one UI thread; clients "should not open multiple connections", [ipc-api-10-vs-11](../kicad/ipc-api-10-vs-11.md)), the store, the orchestrator and one writer lock; stale `board_rev` writes refused |
| Physics service | actor workers own factorizations per (operator, band, epoch) key and answer solves, quotes, passports. Compiled factorization ≈ 1 s at 0.8M nodes (SuperLU 7–9 s); quote in a cached window 25–110 µs [C]. Optimizer workers receive exact window models and boundary Schur complements, quote and commit locally ([physics-core-v2](../physics/physics-core-v2.md), [physics-engine-design](physics-engine-design.md)) |
| Helpers | subprocesses for crash isolation: SWIG DSN/SES, Freerouting (`-mt 1`, hash-pinned), PNS, ngspice, openEMS |
| KiCad 10: four channels | IPC CRUD in commit groups (≤ 32 creates, one undo entry); direct `.kicad_dru` writes; `kicad-cli pcb drc --refill-zones` on a saved copy, the only legal referee; SWIG DSN/SES. Live snapshots from `SaveDocumentToString`. File mode writes by byte-preserving splice, never `SaveBoard`, and is refused once a board has been seen live ([file-format-and-version-hazards](../kicad/file-format-and-version-hazards.md#silent-data-loss-on-write), [10.x backend recipe](../kicad/ipc-api-10-vs-11.md#10x-backend-recipe)) |
| KiCad 11 | `HeadlessSession` on `kicad-cli api-server`, DSN/SES and structured `CustomRule` over IPC; DRC stays with `kicad-cli`; baselines re-run per version |
| Concurrency | one IPC queue with request IDs; refills polled through `AS_BUSY`; single-threaded workers; results merge in candidate-id order and budgets count moves, so runs replay exactly |
| Caching | kernel results keyed by geometry window, stackup, band, kernel version; engine runs by decision-prefix hash, seeds, tool versions ([S2](../../ideas/original/system-loop.md)); snapshot diffs invalidate within an interaction cutoff; topological events bump the epoch |
| Persistence | sidecar `<board>.haslam/`: `intent.yaml`, `stackup.yaml`, `dag.jsonl` committed; revisions, ledgers, caches git-ignored. Artifacts record versions, inputs hash, seeds, so any revision regenerates from its DAG prefix; LLM outputs live in DAG nodes, so replay never calls the LLM |

## Main loops

### Loop (i): review an existing board
1. `board` snapshots the board, refilling zones on a private copy.
2. `intent` drafts roles and cells with detectors; the LLM adjudicates ambiguous ones; a human confirms the top items by expected loss ([U3](../../ideas/original/workflow-ux.md)). Without a brief, budgets are labelled rule-pack priors or "unbudgeted".
3. `physics` factors once per band; passports computed lazily, binding budgets first.
4. `critics` emit findings and the scorecard.
5. Per binding finding, `physics` quotes candidate edits exactly (via sites, decap vias, plane order, bridges, tap moves, pour reshaping); `kicad-cli` checks each on a scratch copy first.
6. `agent` explains; on approval `board` applies at `expected_rev` as one undo step; the doctor re-runs; an observed change outside the quote's stated error becomes a finding.

### Loop (ii): design from schematic and constraints
Orchestrator = deterministic state machine calling the LLM at fixed points: bounded menus beat free generation (92.5% vs 6.6% in DRC-Aid, [agent-loop-patterns](../llm/agent-loop-patterns.md)), and a deterministic loop replays and bisects.

| Step | Who works | Result (exactness) |
|---|---|---|
| 1 Comprehend | detectors, layout cards, staged datasheet extraction; LLM adjudicates | roles, cells, ports (E5 until confirmed) |
| 2 Simulate schematic | `circuit`: operating point, cell transients, AC adjoints | net passports, susceptibilities (E1 in the models) |
| 3 Brief | `circuit`, floors, K8; LLM proposes outputs, budgets, hypotheses, questions | budgets with τ; τ < 1 → ECO menu. **Human gate 1** |
| 4 Compile | `intent` | `.kicad_dru` (linted), classes, rule areas, optimizer terms |
| 5 Diverse starts | `optimize`: sides, floorplan, micro-solvers for τ < 2, analytical placement, CP-SAT legalization | N legal starts |
| 6 Joint refinement | `optimize` on physics quotes; successive halving | refined starts, legal throughout |
| 7 Realize | PNS, Freerouting (critical copper locked), morphology, zone fill | candidate boards |
| 8 Referee | `kicad-cli` DRC on re-opened files; physics re-solve on realized copper | legal verdict; F2 Beliefs |
| 9 Judge | critics; F3 slices where margin < z·σ | scorecard per candidate |
| 10 Explain, choose | LLM explains binding budgets and shadow prices, proposes priced operators | 2–4 alternatives. **Human gate 2**, then apply and sign-off |

Steps 5–8 follow three results [C]:
- Joint search improved its own start on 10/10 toy boards (−18%) but tied an equal-CPU restart portfolio 5/10: it refines, it does not start ([joint-place-route-experiment](../physics/joint-place-route-experiment.md)).
- End-of-run legalization took one board's routed objective from 602.5 to 1163.5: legality stays inside the loop.
- Freerouting's log claimed "0 unrouted" where KiCad found 2 unconnected items: the optimizer's own route state is never the score ([harness](../verification/harness.md)).

### Loop (iii): interactive editing
KiCad sends no change notifications and IPC cannot create persistent markers ([U1](../../ideas/original/workflow-ux.md)). So the plugin bridges selection to a side panel; the session server polls item diffs, re-solves dirty regions by rank-k updates within the epoch, and refactors at topological events in the background. Selecting a piece answers `why_here`; a ghost drag, `what_if`. "Why here, not there?" becomes a constraint and a re-solve (answered 89.8% of user questions in a planning study, [explanations-and-alternatives](../ux/explanations-and-alternatives.md)). Until KiCad refills a zone, live physics uses its own provisional fill, tagged E3.

**Human approval points:** the brief (outputs, top budgets, world facts, contested choices); every ECO when τ < 1; every apply to the user's board; waivers; sign-off with a residual-risk list of what was assumed or not checked.

## LLM role and interface

| The LLM reads | It writes (schema-validated; refused otherwise) |
|---|---|
| detector outputs with evidence; layout cards; datasheet excerpts with pages | adjudications citing evidence ids |
| net passports, requirements | outputs and budget proposals (code checks dimensions and sums; a human approves) |
| binding budgets with τ, margin, P(pass), class; job verbs | mechanism hypotheses with registered predictions and falsifiers |
| priced menus (quotes with r, events, cost) | menu choices, allocations, symmetry declarations |
| VOI-ranked unknowns | question wording; world facts from answers |
| scorecards, DRC summaries, infeasibility certificates | explanations as templates citing Belief ids |

- **Never writes** coordinates, geometry, regimes, spend or classes. A renderer inserts each cited Belief's number, so the LLM cannot misquote one (as in OptiChat, [explanations-and-alternatives](../ux/explanations-and-alternatives.md)). Relations beat coordinates 90.9% to 23.2% ([interfaces-relations-vs-coordinates](../llm/interfaces-relations-vs-coordinates.md)); physics entities are relations in physical units.
- **Tool surface:** ≈ 22 MCP tools: read, propose and apply groups of [mcp-tool-surface-spec](../kicad/mcp-tool-surface-spec.md); physics facade (`why_here`, `what_if`, `where_add`, `explain`, `menu`, `binding`, `unknowns`, `regime`); `brief_get`, `brief_answer`; restricted `kicad_cli`. Twelve visible; the rest load as a toolset where the client honours `list_changed` ([mcp-server-lessons](../kicad/mcp-server-lessons.md)). Every response carries `{source, board_rev, kicad_version, outcome}`.
- **Token budget per board [I]:** comprehension 20–60k, brief and questions 10–30k, 3–5 refinement rounds 15–50k, explanation 10–30k → 60–170k per design (cap 250k, stop on stall), 15–50k per review; vs 0.4–1.9M for per-step routing agents ([pcbworld](../routing/pcbworld.md)). Input is 81% of spend in "Who Plans": keep views compact, prompt-cache the static board summary. Default mid-tier model; flagship planner only after a verified failure.
- **Off-board unknowns** (enclosure, cables, heatsink bonds, chassis, test setup) enter as world conductors with E5 Beliefs from product-class priors ([lens-ct](../physics/lens-ct.md)). For each decision they affect (connector edge, heatsink bond, filter population) K8 ranks ask / compute / measure / robustify by expected value per cost ([lens-in](../physics/lens-in.md)). Ask only when asking beats robustifying: a robust action caps VOI (cables on one edge cut total VOI 30× in the worked case, if co-location buys the assumed 35–60 dB [C]). Each question names the decision it changes and its default; ≤ 10 per board, ordered by expected loss.

## Evaluation built in

- **Benchmark:** haslambench unchanged (cp1, cpk, completion, per-type errors; same KiCad version, manifest, suite). A `joint` task kind (place-task input, route-task scoring, fixed-part integrity) enters as a separate harness commit with baselines re-run.
- **Physics scorecard,** never inside cp1/cpk: coverage, hard budgets, minimum margin, counts by root cause, deltas vs the human board; compared lexicographically, no blended number ([physics-critics](../physics/physics-critics.md)). Physics results appear only there and in `haslam eval physics` reports.
- **Mutation benchmark and red team:** DRC-equivalent planted faults with oracle deltas and benign twins, written by someone other than the critic's author. A critic becomes an optimizer term only after calibration, mutation and red-team tests ([physics-critics-validation](../physics/physics-critics-validation.md)).
- **Regression references:** `rt_*` scripts become golden tests and never import `haslam`; core identities, DC bounds and registered predictions are versioned golden values ([verification-and-limits](../physics/verification-and-limits.md)). They gate every merge; moving one needs a written reason and a version bump.
- **Pre-registered validation:** VAL-1 (rules arm vs physics arm) and coupons; predictions hashed in `validation/registry/` before fabrication ([validation-program](../physics/validation-program.md)).
- **Release judgement:** `haslam eval release` writes one report: tests; bench vs last release and Freerouting; scorecard vs human boards; critic validation status; registry scores; tokens, CPU, questions per board. Block a release on a failed golden test, fewer cpk-clean boards on any split, more error-level DRC violations, an optimizer-term critic below its mutation gate, or registry coverage < 80% for a model class used for compliance.

## Technology and licensing

| Concern | Choice | Reason |
|---|---|---|
| Core | Python 3.11+, numpy, scipy; CHOLMOD from M1, SuperLU fallback, Shapely 2, pyclipper | prototypes are numpy/scipy; 2-D factor and solve take ms to s ([solver-ladder](../physics/solver-ladder.md)) |
| Hot loops | Rust via PyO3 from the joint-search milestone: grid router, SA moves, kinetic topology, morphology | a Python routed move costs ~25× an HPWL move ([experiment](../physics/joint-place-route-experiment.md)); Rust gave ~10× in KRT ([performance-and-multifidelity](../solvers/performance-and-multifidelity.md)) |
| GPU | JAX for placement kernels and batched F1/surrogates; Palace or openEMS for finalists | 2-D solves gain little on GPU |
| Discrete solves | OR-Tools CP-SAT in windows | monolithic models fail beyond ~100 parts ([cp-sat-milp-smt](../solvers/cp-sat-milp-smt.md)) |
| Circuits | ngspice batch; Xyce from source for harmonic balance | `.noise` is the adjoint ([schematic-to-physics](../physics/schematic-to-physics.md)) |
| Routers | Freerouting 2.5.0; KiCad PNS via PCBWorld-Engine; KRT probe | baseline; realizer and repair ([recommended-stack](../solvers/recommended-stack.md)) |
| LLM, MCP | official MCP Python SDK; native function calling | coding-agent harnesses cost 2.2–5.4× the tokens |
| Storage | YAML, JSON, JSONL, `.npz`, SQLite index; no server | diffable, reproducible |

Licences: code GPL-3.0-or-later; schemas and rule packs CC0; data CDLA-Permissive-2.0; docs CC-BY-4.0. A bundle shipping Freerouting is GPL-3.0 as a whole. FastHenry: internal calibration only, never shipped. Ki-PIDA and Konnect (AGPL): reference only ([open-solvers](../physics/open-solvers.md), [reuse-matrix](../licensing/reuse-matrix.md)). CI runs REUSE lint and dependency licence gates.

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

At HEAD (2026-12-03): `haslam/` is flat (`src/haslam/{board,bus,circuit,em,excite,intent,joint,physics,place,route,sim}` plus `budget.py`, `hazards.py`, `board_hazards.py`, `cli.py`, `rank.py`; `tests/` flat); `bench/`, `tools/research/`, `tools/haslamq/`, `tools/haslamres/` exist; `crates/`, `plugin/`, `schemas/`, `rulepacks/`, `validation/` do not.

Research scripts are rewritten into packages with tests, not moved, so doc citations stay valid. Promotion order (design; at HEAD ported: the s-expression parser of `pc_refplane` → `haslam.board.sexpr`, and step 7's CP-SAT placement and legalization → `haslam.place.cpsat`; steps 1, 2, 4–6 not promoted):
1. `pc2_core_skeleton` → units, physics types, K1, K4; its checks become tests.
2. `rb_board_passports` → snapshot reader, DC sheet, HF window model.
3. `pc_refplane` → board physics model, first critics, mutation self-test.
4. `vo_ir_check` → intent validator; `vp_floors` → K5; `cd_conductor_passport` → passports and jobs.
5. `dr_noise_adjoint`, `dr_switch_cell_budget` → `circuit`.
6. PEEC and sheet scripts, merged into K3 and K2.
7. `hier_place`, `pathfinder_bench`, `jpr_joint_vs_sequential` → `optimize` baselines.

## Conflicts and open questions

- **Joint state vs staged spine.** [hybrid-architecture-options](hybrid-architecture-options.md) builds a staged pipeline first. This design keeps its substrate, orders work by τ inside joint refinement, and falls back to a portfolio plus refiner if joint search fails its kill test.
- **Live physics on KiCad 10** relies on polled diffs and asynchronous refills; provisional fills may disagree with KiCad's.
- **Piece ids under large edits** need an overlap matcher, or passport diffs misattribute.

## Sources

- [kicad_mcp_codebases.md § 6](../../../research_notes/LLM%20driven%20PCB%20placement%20and%20routing/kicad_mcp_codebases.md), [llm_for_eda.md § 8](../../../research_notes/LLM%20driven%20PCB%20placement%20and%20routing/llm_for_eda.md).
- [bench/README](../../../bench/README.md), [CLAUDE.md](../../../CLAUDE.md), [`tools/research/physics/`](../../../tools/research/physics/).
- Related: [physics-core-v2](../physics/physics-core-v2.md), [joint-place-route](../physics/joint-place-route.md), [design-reasoning-architecture](../physics/design-reasoning-architecture.md), [constraint-ir](constraint-ir.md).
