# Recommended engine stack for LLM-driven KiCad placement and routing

Scope: which engine handles which subproblem, licences, the end-to-end loop, build order. Not here: per-engine evidence -> linked topic docs; measured numbers -> [solver benchmarks](benchmarks.md).
Keys: engine stack, division of responsibility, subproblem mapping, licence, GPL-3.0-or-later, excluded tools, end-to-end loop, build order, ablations, Freerouting v2.5.0, PCBWorld-Engine, kicad-python IPC

## Division of responsibility

- LLM owns intent: hierarchy, sides, relations/constraints with ordinal magnitudes, priorities, per-class engine choice, topology hints, pin-swap proposals. Solvers own geometry. KiCad DRC + domain checkers own legality [I].
- Placement pipeline: clusters/sides from LLM + netlist → per-cluster CP-SAT soft macros → Cypress-style differentiable global placement (or CP-SAT soft-macro floorplan) → CP-SAT min-displacement legalization → Rust SA + windowed CP-SAT LNS → multi-tier metrics + conflict list back to the LLM.
- Routing pipeline: escape by exact solvers → diff pairs/buses by centerline A* + PNS DP placer with reserved meander area → bulk by Freerouting (a pinned, tested build, today the project's fork; 2.6.0 final is clean on more of upstream's zoned fixtures than 2.5.0 but has not been compared with the fork, → [Freerouting](../routing/freerouting.md#nightly-benchmark); `-mt 1` in final runs) and/or in-house Rust A*/PathFinder → PNS shove repair/smoothing (+ search over PNS) → KiCad tuning → KiCad DRC + SI checks.
- Tuning/improvement: Optuna MOTPE (+ LLAMBO warm start); pyribs portfolios; offline LLM evolution of orders/costs/objectives through restricted APIs.

## Evidence behind the stack

- Decomposition is mandatory: NS-Place vanilla MILP none in 4 h on 9–10 of 14 boards; HiePlace ILP none at 308–404 parts; our monolithic CP-SAT (feasible to ~200 parts on synthetic solver-bench instances; haslam's production model is capped at 40 items) none at 300/1000 in 300 s; hierarchical CP-SAT + LNS feasible at 100–1000 → [benchmarks](benchmarks.md) [P/C].
- Cypress ran on boards up to 6,628 parts (≤2,152 movable) with MOTPE + Freerouting evaluation → [analytical](analytical-differentiable.md#cypress).
- Freerouting has the best clean-pass on medium real boards in PCBWorld (D3-B, 10 boards); KRT is fastest; LLM agents are not routers → [PCBWorld](../routing/pcbworld.md).
- Relations beat coordinates (RAC 90.9% vs 23.2%) → [LLM routing evidence](../routing/llm-routing-evidence.md); hierarchy matters most (ModuPlace) → [LLM-guided placement](../placement/llm-guided-placement.md).
- pyclipr lacks Linux wheels; pyclipper and jagua-rs are viable → [geometry](geometry-libraries.md).

## Subproblem → tool mapping

Licences re-assessed for GPL-3.0-or-later.

| Subproblem | Primary tool | Alternatives / notes | License | Fit |
|---|---|---|---|---|
| Board I/O, writing placements/tracks | kicad-python IPC (`create_items`/commit, `get_pad_shapes_as_polygons`); KiCad 11 DSN/SES RPCs | pcbnew SWIG; `.kicad_pcb` parsing | MIT (KiCad GPL-3+) | OK |
| Clustering, sides, constraints | LLM + netlist graph (rustworkx / NetworkX) + rules | Cypress assumes pre-assigned sides | Apache-2.0 / BSD-3 | OK |
| Cluster placement (≤50 parts, hard decap/keep-out/alignment) | CP-SAT formulation A, 0.5 mm grid in the solver bench (haslam: 0.025–0.25 mm ladder, [haslam-placer](../../research/placement/haslam-placer.md)), "opt2", ≥2 aspect variants ([CP-SAT](cp-sat-milp-smt.md)) | HiePlace-style MP with HiGHS/SCIP (not Gurobi) | Apache-2.0 | OK |
| Global placement 100–1000 parts | Cypress-style JAX/PyTorch loss (Gumbel orientation, two-sided density, net crossing, decap/keep-out/thermal/loop penalties) or CP-SAT soft-macro floorplan | Cypress itself (GPU); DREAMPlace (BSD-3, old toolchain); SA | Apache-2.0 | OK |
| Legalization | CP-SAT min-displacement with hard constraints: full board (`hier_place.py::legalize`) up to ~300 parts (solver bench; haslam windows ≤ 40 parts), per violation cluster (`legalize_clusters.py`) beyond, since the full-board model found no solution at N=1000 ([benchmarks](benchmarks.md), [legalization](../placement/legalization.md)) | Tetris + Abacus; sparrow GLS on jagua-rs; greedy (Rust) | Apache / MIT / MPL-2.0 | OK |
| Orientation/side cleanup | DEE + A*/ILP (transplant) | CP-SAT | own | OK |
| Detailed placement | SA (Rust, incremental HPWL/RUDY) + windowed CP-SAT LNS | tabu | own | OK |
| Weight tuning / Pareto | Optuna MOTPE / NSGA-II (+ OptunaHub LLAMBO first ~10 trials) ([tuning](bayesian-tuning.md)) | SMAC, BoTorch, pymoo | MIT / BSD / Apache | OK |
| Diverse alternatives | pyribs CMA-MAE / MAP-Elites over weights or layouts ([QD](metaheuristics-and-qd.md)) | pymoo fronts, QDax | MIT / Apache | OK |
| Algorithm self-improvement | ReEvo/EoH/AlphaEvolve/CoEvoP&R-style evolution against a sandboxed benchmark ([LLM-evolved](llm-evolved-heuristics.md)) | LLM4AD, OpenEvolve | own | OK |
| Escape / fan-out | Network-flow MILP (HiGHS/SCIP) or CP-SAT; MonoSAT for multi-layer ([escape](../routing/escape-routing.md)) | SAT ordered escape; CBS/ECBS (libMultiRobotPlanning) | MIT / Apache; MonoSAT MIT **only with `-DGPL=OFF`** (default links GPLv2 code: avoid unless "or later") | OK with flag |
| Topology tier | CDT (PythonCDT) + SURF cut check ([topological](../routing/topological-routing.md)) | gEDA toporouter code (GPLv2+) | MPL/BSD/Apache; GPLv2+ | OK |
| Diff pairs / buses | KRT-style pose-space centerline A* + KiCad PNS DP placer ([diff pairs](../routing/diff-pair-routing.md)) | PcbRouter median points | MIT / GPL-3 / BSD-3 | OK |
| Bulk routing | In-house Rust A*/PathFinder (VPR schedule, normalized base costs) ([PathFinder](../routing/pathfinder-negotiated-congestion.md)) + Freerouting headless, a pinned tested build ([freerouting](../routing/freerouting.md#use-in-haslam)) | KRT (MIT, reuse), tscircuit (MIT, Node), DeepPCB cloud (proprietary service, Apache-2.0 plugin; non-SI nets only) | own / MIT / GPL-3 | OK |
| Realization, repair, smoothing | KiCad PNS via PCBWorld-Engine-style bindings (engine pinned to KiCad 9.0.8), checkpoint/restore search ([PNS](../routing/kicad-pns-router.md)) | KiCad `qa/tools/pns` | GPL-3 | OK in-process |
| Length tuning | Reserved-area planning + PNS meander engine ([length matching](../routing/length-matching-and-buses.md)) | KRT trombones | GPL-3 / MIT | OK |
| Geometry | Shapely 2 (batch), pyclipper (offset, Minkowski), grid hash/NumPy inner loop, jagua-rs (Rust exact) | rtree, PythonCDT, CGAL (GPLv3+) | BSD / MIT / MPL / GPL | OK; **avoid `triangle`** |
| Verification | `kicad-cli pcb drc --format json --schematic-parity --severity-all --refill-zones --exit-code-violations` (add `--all-track-errors` in repair loops) + PCBWorld clean-pass metric + SI/practitioner checks ([skepticism](../routing/autorouter-skepticism.md)) | Freerouting `-drc` JSON | GPL | OK |

## Integrated at HEAD

Checked 2026-12-25. Dependencies: `haslam/pyproject.toml` = numpy, scipy ≥ 1.12, shapely ≥ 2.1, ortools (optional numba, optuna); `bench/pyproject.toml` = none. External programs: KiCad (`kicad-cli`, `pcbnew`), Freerouting fork, ngspice, TraceMaker (opt-in).

| Subproblem | Built in `haslam` | Recommended, not integrated |
|---|---|---|
| Board I/O | pure-Python `.kicad_pcb` reader/writer + SWIG `pcbnew` helper process (`haslam/src/haslam/board/`) | kicad-python IPC; KiCad 11 DSN/SES RPCs |
| Clustering, sides, constraints | deterministic brief (`haslam.circuit`), relations and intent files (`haslam.place.relations`, `haslam.intent`); sides kept from the input board | rustworkx / NetworkX; LLM side assignment |
| Cluster placement | CP-SAT macros (`place/clusters.py`, `place/cpsat.py`) | HiGHS/SCIP MP |
| Global placement | quadratic seed + spreading + CP-SAT floorplan (`place/seed.py`) | Cypress-style JAX/PyTorch loss, DREAMPlace |
| Legalization | windowed CP-SAT min-displacement + greedy grid legalizer + exact check (`place/legalize.py`, `place/exact.py`) | sparrow / jagua-rs, Tetris + Abacus |
| Orientation/side cleanup | none | DEE + A*/ILP |
| Detailed placement | simulated annealing in Python, numba when installed (`place/anneal.py`, `place/engine.py`); CP-SAT regional refine | Rust SA; tabu |
| Weight tuning, diverse alternatives, self-improvement | none in the placer; Optuna only in the power-stage search (`tools/research/power/search.py`) (QD only as the pnr-lab prototype `tools/research/qd_archive`, no merit) | Optuna, pyribs, LLM evolution |
| Escape / fan-out | Yan–Wong tile-network LP for ball grids, SciPy `linprog` HiGHS (`route/escape.py`) | MonoSAT, CBS/ECBS |
| Topology tier | none (taut post-pass keeps each route's homotopy class: `route/taut.py`) | CDT + SURF cut check |
| Diff pairs / buses | detection, hazards and a report-only scorecard (`route/pairs.py`, `haslam/src/haslam/bus/`); pairs routed by Freerouting | KRT centerline A*, PNS DP placer |
| Bulk routing | Freerouting fork as a subprocess, `-mt 1`, pinned in `bench/freerouting.ref` (`route/bridge.py`, `route/freerouting.py`); own exact grid search for the last mile and critical copper (`route/lastmile.py`, `route/critical*.py`); TraceMaker opt-in (`first_router`, default `freerouting`) | in-house Rust A*/PathFinder as bulk router, KRT, tscircuit |
| Realization, repair, smoothing | KiCad-DRC-driven repair rounds (`route/repair.py`), taut arcs (`route/taut.py`) | KiCad PNS / PCBWorld-Engine |
| Length tuning | none | reserved-area planning + PNS meanders |
| Geometry | Shapely 2 (STRtree), NumPy grids | pyclipper, rtree, jagua-rs, PythonCDT (pyclipper and rtree only in `tools/research/solver-bench`) |
| Verification | `kicad-cli pcb drc --format json --refill-zones --severity-all` (`route/drc.py`, `bench/src/haslambench/score.py`); physics evaluators `haslam.excite`, `haslam.em`; ngspice via `haslam.sim` | SI/practitioner checks as a gate |

Recommended pieces we have tested since [C]: an in-house negotiated grid router is a cheap probe, not a bulk router (2,749 vs 1,435 opens, [PathFinder](../routing/pathfinder-negotiated-congestion.md)); TraceMaker as a replacement engine did not work ([dead ends](../../research/dead-ends-2611.md#12-tracemaker-as-a-replacement-engine)); a differentiable loss did not work as a driver ([analytical](analytical-differentiable.md#formulation-b-differentiable-loss-with-domain-terms)); QD had no merit ([QD](metaheuristics-and-qd.md#pcb-qd-pipeline-warehouse-port)). Untested: sparrow, DEE, CDT topology tier, PNS search, MonoSAT.

End-to-end loop: steps 3 and 5 (bulk + repair) exist; no LLM runs inside `haslam` (the commanding LLM writes intent files; `haslam.intent.session`). Steps 2, 6 and 7 are not built.

## Excluded and restricted components

Gurobi (proprietary; HiePlace and Holodeck used it: substitute CP-SAT/HiGHS/SCIP); OptiMathSAT (research-only); Shewchuk Triangle (non-commercial); GPL-2.0-only components; AGPL reference-only; HiePlace text CC BY-NC-ND (reimplement from description; no code exists); DeepPCB cloud requires uploading boards (terms unreviewed). Apache-2.0 → GPLv3 compatible per the ASF; MPL-2.0 combinable per Mozilla FAQ; LGPL fine [P/I].

## End-to-end loop

[I]
1. LLM builds hierarchy (sheets → netlist clusters → named modules), assigns sides, writes a relation bundle (optionally a PCB-PSDL placement program) from skill-library macros; optional VLM region proposals as weak anchors ([scene transplants](../placement/scene-layout-transplants.md)).
2. Self-consistency and contradiction checks (ASP/clingo or pattern rules); compile relations twice (penalty + exact).
3. Global placement → legalization → detailed placement; silkscreen labeling by SA/MaxSAT.
4. Evaluation ladder L0–L4 ([multi-fidelity](performance-and-multifidelity.md#multi-fidelity-evaluation-ladder)); structured text conflict list with admissible relaxations → LLM revises commitments, not geometry.
5. Routing tiers: escape solver (may return "impossible" → stackup/pin-swap ECO) → topology sketch + cut check → pairs/buses with reserved meander area → bulk router with LLM-set priorities/costs → PNS repair/search → tuning → DRC + SI.
6. Rank candidates (VLM pros/cons judge + hard metrics); present a QD portfolio with metric histograms; persist relations as re-solvable intent for ECOs.
7. Offline: tune knobs (MOTPE), evolve heuristics (restricted API + cascade), learn negotiation schedules from logs; long-horizon diffusion prior.

## Build order and first ablations

- Build order: I/O + metrics/DRC harness → relation API + CP-SAT legalizer → analytical global placer → Freerouting integration → topology tier + escape solvers → PNS realization/search → tuning/QD → evolution [I].
- Ablations: (a) LLM relational planner + classical realizers vs Freerouting/DeepPCB on PCBWorld D3 with SI constraints; (b) LLM topology plan + cut check vs router alone; (c) VLM regions vs random-region control [I].

## Open questions

- No end-to-end open implementation of this stack exists; pieces are validated separately. Next: real-board validation of the placement half (PCBWorld D3, Cypress small suite); Cypress's KiCad files need synthesized outlines and rebuilt net tables first ([open board sources](../data/open-board-sources.md)).
- PCBWorld-Engine maintenance cost across KiCad 10/11 unknown; MonoSAT's GPL component version not confirmed.

## Sources

- [solver_toolbox.md § 9](../../../research_notes/LLM%20driven%20PCB%20placement%20and%20routing/solver_toolbox.md); [placement_algorithms.md § Q8](../../../research_notes/LLM%20driven%20PCB%20placement%20and%20routing/placement_algorithms.md); [routing_algorithms.md § Implications](../../../research_notes/LLM%20driven%20PCB%20placement%20and%20routing/routing_algorithms.md); [routing_classics_supplement.md § Implications](../../../research_notes/LLM%20driven%20PCB%20placement%20and%20routing/routing_classics_supplement.md); [cross_domain_ideas.md § Q11](../../../research_notes/LLM%20driven%20PCB%20placement%20and%20routing/cross_domain_ideas.md); [verification_papers.md § 3](../../../research_notes/LLM%20driven%20PCB%20placement%20and%20routing/verification_papers.md)
- See also: [algorithms digest](../../digests/algorithms.md) · [algorithm inventory](../../ideas/inventory-algorithms.md)
