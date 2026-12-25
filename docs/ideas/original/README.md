# Original ideas catalog

Scope: index of our 58 original ideas (one line each) plus the joint place-and-route, scorecard and layer-collapse files. Not here: the ~1,700 surveyed ideas -> [inventories](../../INDEX.md#idea-inventories); test status -> [research/ideas](../../research/ideas.md#original-ideas-58); assemblies -> [hybrid-architecture-options](../../topics/architecture/hybrid-architecture-options.md).
Keys: original ideas, I1-I7, N1-N9, P1-P10, R1-R8, S1-S6, V1-V5, L1-L6, U1-U7, top 10, joint-pnr, scorecard, layer collapse

Tags: **new** (not in the corpus), **combo** (novel combination), **sharp** (existing idea made buildable). Theme files give idea, mechanism, evidence, builds-on, test, effort/risk. All [I] until tested.

## Status at HEAD (2026-12-25)

Checked at `ff8ae7808`. No original idea was run under its own test protocol; per-idea test status: [research/ideas](../../research/ideas.md#original-ideas-58). Ideas with code or a closest test (every other idea: nothing in `haslam/`, `bench/` or `tools/research/`):

| Id | State | Code / page |
|---|---|---|
| I1, I2 | partly built: intent terms hold typed quantities (`"27 mV"`), limits, tiers, exchange rates, `source` and `why`; no ledger that objects spend | `haslam/src/haslam/intent/{units,objective}.py` |
| I4 | related: the advisor prices what-if changes (cost delta per edit), not constraints | `haslam/src/haslam/intent/advise.py` |
| I7 | not built: intent is a sidecar `<stem>.haslam_intent.json`, not KiCad-native objects | `haslam/src/haslam/intent/facts.py` |
| N7 | built in another form: commutation cells are CP-SAT micro-placed macros priced by the fast loop-inductance term; N7's 30-converter test not run | `haslam/src/haslam/place/clusters.py`, `haslam/src/haslam/physics/fastloop.py`, [haslam-physics-terms](../../research/placement/haslam-physics-terms.md) |
| N8 | partly built: the brief pairs caps with pins (`pin_caps`, ownership 74.7%) and CP-SAT picks among pin clusters; no L_mount assignment | `haslam/src/haslam/place/clusters.py`, [comprehension brief](../../research/placement/haslam-comprehension-brief.md) |
| N9 | partly built: `connector_chain` structures become placement macros | `haslam/src/haslam/circuit/structures.py`, `haslam/src/haslam/place/clusters.py` |
| N1 | closest test partly worked: parts and wires in one priced market (`negotiate`); prices and pressure in opt-in `haslam.elastic` | [jc](../../research/joint/jc.md), `haslam/src/haslam/elastic/{plan,price,negotiate}.py` |
| P1 | partial (discrete form, twice); the opt-in elastic placer turns routing prices into part forces, without a router probe's failure list | [research/ideas](../../research/ideas.md#original-ideas-58), `haslam/src/haslam/elastic/relax.py` |
| P4 | closest test undecided: sides by rule vs the human's sides (not a graph cut); code only at tag `archive/place-side-force-front` | [side-front-ab-verdict-2611](../../research/placement/side-front-ab-verdict-2611.md) |
| P6 | closest tests did not work: pair swaps of equal two-pad parts; Hungarian assignment on HPWL (no gain); code on branch `place-pair-swaps`, not on main | [pair-swaps-margin-2611](../../research/placement/pair-swaps-margin-2611.md) |
| P7 | related term built: ratsnest crossings `place_w_xing` (on by default, weight 2; effect on opens undecided); no rubber-band sketch objective | `haslam/src/haslam/place/crossings.py`, [placement-routability-2611](../../research/placement/placement-routability-2611.md) |
| P9 | parked, undecided: pin and gate swaps as a search variable | [dead-ends-2611 § 5](../../research/dead-ends-2611.md#5-pin-and-gate-swaps-as-a-search-variable) |
| R5 | fixed restart portfolio built; no bandit | `haslam/src/haslam/route/portfolio.py` |
| R2, R3 | related: layer changes without a return via are found and get one after routing (default finish part `return_vias`); the return is not a net the router sees, nor solved inside escape | `haslam/src/haslam/physics/return_path.py`, `haslam/src/haslam/route/return_vias.py` |
| R7 | related: each board gets no plane, ground, or ground and one rail (default); no plane splits | `haslam/src/haslam/route/ref_planes.py` |
| S4 | partly built: each advice decision stores haslam's prediction and its verification; no surprise-triggered replanning | `haslam/src/haslam/intent/session.py` |
| S6 | partial (best-of-N by in-loop DRC); `restart.py --screen` did not work | [research/ideas](../../research/ideas.md#original-ideas-58) |
| V2 | partial: fixed red-team suite, no adversarial agent | `bench/tests/redteam_cheats.py` |

## Intent and the "why" — [intent-and-why.md](intent-and-why.md)
- **I1 Physics budget ledger** (combo): dB/ps/nH/mV budgets the LLM allocates and objects spend.
- **I2 Dimensioned constraint types** (new): typed, symbolic values (3h, t_r/6) with derivation traces.
- **I3 Why-graph** (combo): a physics-mechanism layer between requirements and rules.
- **I4 Constraint price tags** (new): what each constraint costs, plus a cached foil.
- **I5 Criticality field** (combo): one confirmed score allocating solver time, order and simulation.
- **I6 Intent diff** (new): revision diffs over intents and verdicts, not geometry.
- **I7 Intent inside the board file** (sharp): ids and rationale stamped into KiCad-native objects.

## Priority submodules and negotiation — [priority-agents-and-negotiation.md](priority-agents-and-negotiation.md)
- **N1 Resource market** (new): domain agents bid for contested resources; PathFinder pricing, generalized.
- **N2 Iso-physics substitutions** (new): trade parameters that keep the physics constant.
- **N3 Veto-with-proof** (combo): only a failing deterministic check can block; capped objections.
- **N4 Contested-rule court** (combo): briefs, human rulings and reusable precedent.
- **N5 Reservation tokens** (new): tiers publish hardening reservations, not frozen copper.
- **N6 ε-lexicographic compiler** (sharp): tiered objectives with ε taken from budgets.
- **N7 Hot-loop nH micro-placer** (new): switching cells placed to minimize estimated inductance.
- **N8 Decap assignment** (new): caps matched to pins by mounting inductance.
- **N9 Ordered-chain embedder** (combo): I/O and RF chains placed along the pair path.

## Placement — [placement.md](placement.md)
- **P1 Router-probe pseudo-gradients** (combo): router failure attributions become placer forces.
- **P2 Contracted floorplan + cut check** (combo): block port contracts plus SURF cut check before placement.
- **P3 Physics-slack templates** (new): reference layouts deform only within budget slack.
- **P4 Side assignment by graph cut** (sharp): exact top/bottom choice with a second-side activation cost.
- **P5 Verified motif distributions** (sharp): relative-pose mixtures from clean open boards.
- **P6 Slot assignment** (sharp): Hungarian matching of interchangeable parts to slots.
- **P7 Live topological sketch objective** (combo): rubber-band length and cut overflow replace HPWL.
- **P8 Connector-voltage EMI proxy** (new): differentiable common-mode voltage between cable grounds.
- **P9 Pin-mux co-floorplanning** (combo): MCU/FPGA pin functions chosen together with placement.
- **P10 Variant-robust placement** (new): one layout valid for alternate parts.

## Routing — [routing.md](routing.md)
- **R1 Homotopy menus** (sharp): the LLM picks enumerated topology classes; SURF checks.
- **R2 Shadow return nets** (new): a virtual net on the reference plane makes return continuity routable.
- **R3 Joint signal+return via sites** (new): return and power vias solved inside escape.
- **R4 Regret-driven priorities** (sharp): re-prioritize by spend vs solo-optimal route.
- **R5 Router-portfolio bandit** (sharp): learned engine dispatch per context.
- **R6 Verified routing macros** (combo): PRC-tested copper generators per recipe.
- **R7 Plane-partition synthesis** (new): plane splits optimized away from fast nets.
- **R8 Physics-scored PNS beam search** (sharp): checkpointed PNS search scored by budget spend.

## Coupled loop and orchestration — [system-loop.md](system-loop.md)
- **S1 Corridor contract** (combo): bundle→corridor→layer contract binding placer and routers.
- **S2 Decision DAG + bisect** (new): replay LLM decisions; bisect regressions to one.
- **S3 Priced ECO menu** (combo): infeasibility mapped to costed changes.
- **S4 Predict-before-check** (sharp): forecasts, surprise-triggered replanning and earned autonomy.
- **S5 Refactoring operators** (new): layout edits with verified pre- and postconditions.
- **S6 Successive halving** (sharp): Hyperband over the placement × router candidate matrix.

## Verification — [verification.md](verification.md)
- **V1 Mutation-tested layout unit tests** (new): a check counts only if it kills near-miss mutants.
- **V2 Red-team reward hacker** (new): adversarial gate before optimization.
- **V3 Judge licensing** (sharp): the judge gates only categories it passed an exam on.
- **V4 Proxy trust radius** (sharp): proxies are usable only inside their calibrated region.
- **V5 Counterexample-guided rules** (new): sim/bench failures yield validated fast checks.

## Learning and data — [learning-and-data.md](learning-and-data.md)
- **L1 Planted-solution boards** (new): synthetic boards with a known-good layout give a gap to a planted reference (not a proven optimum).
- **L2 Evolve the conductor** (combo): evolve the orchestration policy DSL, not low-level heuristics.
- **L3 Inverse optimization from edits** (sharp): infer house-style weights from designer corrections.
- **L4 EVM as extraction oracle** (combo): check extracted rules against vendor eval layouts.
- **L5 Git-history repair pairs** (new): before/after/message fixes mined from open repos.
- **L6 Fab-query memory** (new): fab EQs become rules and doc checks.

## Workflow and UX — [workflow-ux.md](workflow-ux.md)
- **U1 Physics HUD** (sharp): live budget deltas while the human edits.
- **U2 Intent vs geometry locks** (new): a lock that preserves intent and lets geometry move.
- **U3 Expected-loss brief** (sharp): ask only the questions whose wrong answer costs most.
- **U4 Budget-slider explorer** (sharp): alternatives steered by physical-budget sliders.
- **U5 Semantic ratsnest** (sharp): renders that encode current, criticality, flow and return path.
- **U6 Sketch-to-intent** (combo): scribbles converted to typed relations, never to geometry.
- **U7 Intent-level merge** (new): concurrent human/agent edits merged on intents.

## Joint place-and-route — [joint-pnr.md](joint-pnr.md)
43 ideas for placing and routing together; verdicts in the [scorecard](scorecard.md), runs in [joint-pnr-experiments](../../topics/placement/joint-pnr-experiments.md).

## Scorecard of everything tried — [scorecard.md](scorecard.md)
Verdict and key number per tested joint-pnr and layer-collapse idea.

## Layer collapse — [layer-collapse.md](layer-collapse.md)
Every net on its own layer, collapsed into the board's L layers (pours maximize copper, sensitive nets minimize it), mapped to problems with exact answers (graph thickness, planar max-cut via minimization, minimal partitions and Wulff shapes, power diagrams, capacity isoperimetry); experiments and the `jc` method.

## Top 10 to try first (impact vs effort)
1. **P6 Slot assignment** (S): designer 0.56 vs 0.31–0.39 after swaps (one unreviewed study); days of work.
2. **N8 Decap assignment** (S): a contested slogan becomes an exact optimization.
3. **N7 Hot-loop micro-placer** (S–M): top rule in every source; no open tool.
4. **V2 Red-team gate** (S): required before RL or evolution; cheap.
5. **V1 Mutation-tested tests** (S–M): makes LLM-written checks sensitive to near-miss faults (not proof that their limits are right).
6. **I4 Constraint price tags** (S–M): numbers for explanation and negotiation.
7. **I1+I2 Budget ledger, typed units** (M): the shared "why" vocabulary.
8. **R2 Shadow return nets** (M): closes the route→physics-check gap.
9. **P1 Router-probe pseudo-gradients** (M): probe forces augment RUDY (KRT ~0.65 s on ≤31-pad boards; slower on larger ones).
10. **R1 Homotopy menus** (M): LLM on topology via a bounded menu.

Cheap runners-up: S4 predict-before-check, P4 side cut, U3 expected-loss brief.
