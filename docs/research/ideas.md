# Untested ideas, with mechanisms

Scope: our ideas that were written down but not built (or only partly tried), with the status of every partial test; mechanisms live in the linked catalog entries. Not here: tested methods -> [research map](README.md); surveys of others' work (about 1,700 one-line items, prior art by others) -> inventories [algorithms](../ideas/inventory-algorithms.md), [ecosystem](../ideas/inventory-ecosystem.md), [LLM, data and UX](../ideas/inventory-llm-data-ux.md), [practice and evaluation](../ideas/inventory-practice-evaluation.md), [rules: high-speed and EMI](../ideas/inventory-rules-hs-emi.md), [rules: power](../ideas/inventory-rules-power.md).
Keys: untested ideas, defensive publication, prior art, original ideas, transplants, joint place-and-route catalog, problem transformations, T1-T12, free part angles, edge-mate, physics-first catalog

**Status:** untested idea, unless an entry says otherwise.
**First published:**
- original ideas: 2026-10-21, commit [7ac84d6](https://github.com/magnetic-trowel/HaslamPCB/commit/7ac84d621fa687fb17ce63f0cb1f350594fa7ee9) on `main`;
- cross-domain transplants: 2026-10-21, commit [0ea98bf](https://github.com/magnetic-trowel/HaslamPCB/commit/0ea98bff673d70b65a5459dcdf547046dd3fac34) on `main`;
- joint place-and-route catalog: 2026-10-24, commit [44831ff](https://github.com/magnetic-trowel/HaslamPCB/commit/44831ff3f802b1758b9c1299e0ae0b212d581f9a) on branch `claude/keen-wright-mlkjv6`;
- problem transformations: 2026-10-24, commit [7ae90d8](https://github.com/magnetic-trowel/HaslamPCB/commit/7ae90d849fd4697b32ecd76ac579b9f7d2558059) on the same branch.

## Contents

- [Original ideas (58)](#original-ideas-58)
- [Cross-domain transplants (33)](#cross-domain-transplants-33)
- [Joint place and route: untested catalog ideas](#joint-place-and-route-untested-catalog-ideas)
- [Problem transformations](#problem-transformations)
- [Untested pieces of the haslam line](#untested-pieces-of-the-haslam-line)
- [Inventory items our experiments have answered](#inventory-items-our-experiments-have-answered)
- [The physics-first catalog (about 890 ideas)](#the-physics-first-catalog-about-890-ideas)

## Original ideas (58)

Catalog and one-line index: [docs/ideas/original/](../ideas/original/README.md); full mechanism per idea in its theme file (I intent, N negotiation, P placement, R routing, S system loop, V verification, L learning/data, U workflow/UX). Placement ids P1–P10 are not the P0–P7 ids of [strategy-candidates](../topics/placement/strategy-candidates.md). Of the "top 10 to try first" (P6, N8, N7, V2, V1, I4, I1+I2, R2, P1, R1) only two were tried, both in part: V2 as a fixed suite, P1 in a discrete form.

Partial tests and related results (every other original idea: untested):

| Id | Status | Result / related page |
|---|---|---|
| I1 Physics budget ledger, R2 Shadow return nets | untested; typed limits and an after-routing return-via pass exist | refined / generalized by the [physics-first catalog](#the-physics-first-catalog-about-890-ideas) |
| N1 Resource market | closest test partial | unified negotiated congestion of parts and wires partly worked ([negotiate](joint/jc.md)) |
| N7 Hot-loop nH micro-placer | own test not run; built in another form ([status](../ideas/original/README.md#status-at-head-2026-12-25)) | later physics work: estimate loop L from height × squares, not area ([physics](physics/README.md)) |
| N8 Decap-to-pin assignment | untested as an assignment by mounting inductance; caps are paired with pins in the brief | padne is DC-only, so it cannot validate this |
| P1 Router-probe pseudo-gradients | **partial** | discrete form tried twice: blame-driven re-annealing ([ap-sa-loop](placement/autoplace.md)), blocker-directed window repair ([blocker-repair](joint/anneal-and-repair.md)); continuous-force version untested |
| P2 Contracted floorplan + cut check | untested | cut-capacity bounds as layer predictors did not work ([collapse-obst](joint/layer-collapse-analysis.md)), a different use |
| P5 Verified motif distributions | untested | data step exists as measured decap priors ([measured-priors](../topics/data/measured-priors.md)); a related use, corpus served-distance priors as placer springs for 2-pad passives, did not work ([dead-ends-2611d § 14](dead-ends-2611d.md#14-served-pin-springs-for-2-pad-passives-from-corpus-priors-place_passive_springs)) |
| P7 Live topological sketch objective | closest test | lifted layer-collapse cost as a placement measure ranked placements at ρ 0.85 vs 0.51 for HPWL ([collapse-assign](joint/layer-collapse-analysis.md)) |
| R5 Router-portfolio bandit | untested | a fixed restart portfolio (not a bandit) worked ([restart-portfolio-and-budgets](routing/haslam-restart-portfolio.md)) |
| S6 Successive halving | **partial** | best-of-N ranked by in-loop DRC reached 12/14 ([ap-sa-best](placement/autoplace.md)); a QD archive did not beat `jc` ([qd-archive](joint/jc-extensions.md)); built as `restart.py --screen` and run on the joint method: did not work, inside replicate noise ([restart-screen-2611](joint/restart-screen-2611.md)) |
| V2 Red-team reward-hacker gate | **partial** | fixed hand-written red-team suite guards the benchmark ([redteam_cheats.py](../../bench/tests/redteam_cheats.py)); no adversarial agent |
| L5 Git-history repair pairs | untested | the [board corpus](data/board-corpus.md) pins single commits only |

## Cross-domain transplants (33)

Ranked table with mechanisms: [cross-domain-transplants](../ideas/cross-domain-transplants.md) (other fields' methods; the PCB mapping and the ranking are ours). Related results (all other rows untested):

| # | Transplant | Result / related page |
|---|---|---|
| 7 | Polygon-partition MCTS global router | related form: MCTS did not work at our budget ([mcts](joint/tree-search.md)) |
| 9 | QD portfolio with legalizer repair | tried: no gain over `jc` ([qd-archive](joint/jc-extensions.md)) |
| 11 | Silkscreen refdes by map labelling | the `haslam` placer has a related silk pass ([placement](placement/README.md)) |
| 15 | LLM as MAPF meta-controller | our grid router uses PathFinder without an LLM ([pnr-engine](joint/engine.md)) |
| 17 | SAT/ZDD local windows | tried as exact CP-SAT windows: no merit ([cpsat-windows](joint/anneal-and-repair.md)) |
| 26 | MCTS over coarse placement decisions | related result: [mcts](joint/tree-search.md) |

## Joint place and route: untested catalog ideas

Source: the 43-idea catalog [docs/ideas/original/joint-pnr.md](../ideas/original/joint-pnr.md) (first on branch `claude/keen-wright-mlkjv6`; mechanisms there) and its [literature survey](../../research_notes/joint-pnr/literature-survey.md). Tested (pages in the [joint area](joint/README.md)): 1–3, 6–8, 11–13, 16, 17, 19, 20, 22, 23, 26, 30, 32, 36, 43; 17 and 23 were folded into the differentiable-routing test ([soft-route-grad](joint/forces-and-fields.md)).

Untested: 4 congestion game (tests whether global prices matter), 5 auction for board area, 9 space-colonization growth, 10 dungeon-generator layout, 14 tabu over part swaps with route reuse (related tests, both did not work: tabu on failed window part sets, [window-choice-2611](joint/window-choice-2611.md); pair swaps in the placer, [pair-swaps-margin-2611](placement/pair-swaps-margin-2611.md)), 15 CMA-ES over poses, 18 copper as charge (only the overflow-pushes-pads part exists, inside [soft-route-grad](joint/forces-and-fields.md)), 21 homotopy continuation of clearance, 24 Tutte embedding seed, 25 crossing-number objective (tried only as a term inside other objectives: [collapse-cplace](joint/layer-collapse-analysis.md), [ap-crossing-halo-ablation](placement/autoplace.md); since built as a term of the haslam placer, on by default (`place_w_xing` 2, `haslam/src/haslam/place/crossings.py`): crossings ×0.62, opens −1.7 % [−7.1, +3.7], [placement-routability-2611](placement/placement-routability-2611.md)), 27 planar sub-netlist layering, 28 multigrid V-cycle, 29 channel reservation (= corridor contract S1), 31 LLM-evolved coupling policy, 33 diffusion on the joint state, 34 imitation of human routing order, 35 factory-game solvers, 37 chemical plant piping, 38 ship cable harness, 39 urban co-generation, 40 microfluidic biochip co-design, 41 protein side-chain packing, 42 origami and knot routing (literature review found no merit).

On real boards, the opt-in `haslam.elastic` combines the ideas behind 1–3 (priced market, price and tension forces on parts): 44–47 of 129 runs clean against 122 for place-then-route (`stage-vs-elastic`, 43 boards × 3).

## Problem transformations

Source: [research_notes/transformations/transformations.md](../../research_notes/transformations/transformations.md) (first on `claude/keen-wright-mlkjv6`); each entry there gives mapping, known results, what breaks, payoff, test plan, novelty note.

Built and run: T1 min-plus best-response maps ([minplus-maps](joint/jc-extensions.md)); T2 exact Green's-function physics maps ([exact-physics-maps](joint/jc-extensions.md)); T4 pour-damage maps ([pour-damage-maps](joint/pour-models.md)).

Untested:
- **T3 Coupling as an additive A\* edge cost.** Aggressors' vector potential over a plane A = G ⊛ J, kernel (μ0/4π)·ln(1 + (2h/s)²). |A·dl| along a candidate path bounds the mutual inductance, so coupling becomes an edge cost. Ranked 4th of the transformations. Status at HEAD (2026-12-25): a signed coupling term of this kind is a move cost in `haslam/src/haslam/em/route.py` (used by the standalone `haslam.em.pnr`); the bridge, last mile and joint loop do not call it, and no stored benchmark run tests it.
- **T5 Satellite assignment.** Decaps and pull-ups to tiled slots around each IC by exact Hungarian matching on a separable Σ1/L_i cost; Frank–Wolfe steps across groups.
- **T6 Homotopy class in the A\* state.** Carry the H-signature (a free-group word) in the A\* state to get per-class route alternatives.
- **T7 Legalization as optimal transport**, minimizing total displacement.
- **T8 LPA\*/D\* Lite incremental re-routing** after annealing moves.
- **T9 Frustrated plaquettes → via-forcing map.** Places where vias are forced, by min-weight matching in the dual graph.
- **T10 Lindström–Gessel–Viennot / Fomin determinant** as a one-layer routability score.
- **T12 Parametric min-cut** for splitting a region between two pours.

Tested in notes only, dropped: T11 extremal-length bounds on pour resistance (exact on rectangles, 2–200× loose on perforated pours); DCT-preconditioned CG on masked pours (did not converge). Checked and dropped without tests: braids, knots, Noether, Koopman, a tropical reading of `jc`, Minkowski sums, steerable filters, eikonal, Radon, Morse, spectral/SOS/QUBO, sheaves.

## Untested pieces of the haslam line

On main, off by default; no stored result found (2026-12-25). Tested parts of this line: [routing](routing/README.md), [placement](placement/README.md), [joint](joint/README.md), [physics](physics/README.md).

- **Free part angles.** `haslam place --angles STEP`: parts take any multiple of STEP degrees in the annealer; heatsink-mount packages keep right angles; CP-SAT stays on right angles. Paired test `tools/research/place/anglepolish.py`: both arms start from the same finished legal placement and get the same number of low-temperature moves (geometric schedule T0·hot → T0·1e-4, final legality weight, same seed), scored on HPWL and the physics scorecard. No recorded paired result. First appeared in [6a32272](https://github.com/magnetic-trowel/HaslamPCB/commit/6a322723ca7e85f6136de3655071a9c132c2b163) and [e171267](https://github.com/magnetic-trowel/HaslamPCB/commit/e171267e73ad11b230df15ac32a9ef9e2e832be0), 2026-10-23.
- **Edge-mate.** Footprints that carry Edge.Cuts (edge connectors, cut-outs) are placed by mating their outline segments to the board outline (`haslam/src/haslam/place/edges.py`, `--edge-mate`). The six outline-incomplete tasks stayed held out, so no result. First appeared in [1120fc0](https://github.com/magnetic-trowel/HaslamPCB/commit/1120fc039a1dbb970fe7f05bfe731f6513094e5d), 2026-10-22.

## Inventory items our experiments have answered

The six inventories list others' methods; these are the entries a stored result of ours speaks to (`alg` = [algorithms](../ideas/inventory-algorithms.md), `eco` = [ecosystem](../ideas/inventory-ecosystem.md), `llm` = [LLM, data, UX](../ideas/inventory-llm-data-ux.md)). Our form is seldom the published one.

| Items | Answer |
|---|---|
| alg 55 side choice | undecided ([physics-first status](../ideas/physics-first/README.md#status-at-head-2026-12-25), JPR23) |
| alg 165 cut capacity | did not work as a cut term, worked as a gated channel term (JPR14) |
| alg 124 corpus-calibrated distances | did not work as springs ([dead-ends-2611d § 14](dead-ends-2611d.md)) |
| alg 152 negotiated grid routing | worked, default last mile ([routing](routing/README.md)) |
| alg 190, eco 104 pin swaps | undecided ([dead-ends-2611 § 5](dead-ends-2611.md)) |
| alg 192 fanout first | undecided, opens −8.7 %, p 0.056 |
| alg 208–216 pairs first | did not work, opens ×1.34 ([dead-ends-2611c](dead-ends-2611c.md)) |
| alg 232, 299 tree search | did not work ([tree search](joint/tree-search.md)) |
| alg 303 quality-diversity archive | no gain ([jc extensions](joint/jc-extensions.md)) |
| alg 350, 351, 353 early stopping, recombining starts | did not work (`starts-16`) |
| llm 278–280 learned rankers | did not work ([dead-ends-2611 § 4](dead-ends-2611.md)) |
| llm 281 a real route as the gate | worked, the restart portfolio ([restart portfolio](routing/haslam-restart-portfolio.md)) |

## The physics-first catalog (about 890 ideas)

[docs/ideas/physics-first/](../ideas/physics-first/) (first on branch `claude/vigilant-mayer-i91rrr`): about 660 ideas in eleven theme files (rule replacements, a design language, reasoning and joint place-route; optimization and simulation; power, SI/EMI/RF, thermal, high-voltage and manufacturing; critics and cross-domain transplants) + 232 in seven first-principles lens files. Builds on original ideas I1, N7, N8, R2, V1, V2 without repeating them. What has code, a computed prototype or an answer from a later experiment, by id: [status tables](../ideas/physics-first/README.md#status-at-head-2026-12-25); for every other id nothing was found. Computed parts: [physics area](physics/README.md). Areas ranked by benefit: [unbuilt](unbuilt-2612.md).
