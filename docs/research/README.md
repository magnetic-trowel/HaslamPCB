# Research: what we tried, what worked, what did not

Scope: map of every placement, routing and PCB-physics method this project built or planned. Each page gives mechanism (objective terms, algorithm steps, parameters), runs, numbers with sources, verdict. Not here: surveys of others' work -> [docs/ideas/](../ideas/), `docs/topics/` (linked, not repeated).
Keys: research map, status legend, worked, partial, did not work, not finished, undecided, untested idea, prior art, defensive publication, dead ends, cp1, cpk, headline findings

Purposes: (1) spare others dead ends: failures are written up as carefully as successes; (2) prior art: every page is a dated, public, enabling description, published so that nobody can patent these methods.

## Status legend

| Status | Meaning |
|---|---|
| **worked** | Beat its control on the benchmark, scored by `kicad-cli` DRC on the re-opened board |
| **partial** | Won on one axis or one split and lost on another, or won by less than seed noise |
| **did not work** | Built and run, no gain over its control or worse; or killed by a pre-registered test on stored data (the page says which) |
| **not finished** | Built; the deciding run is missing or still running |
| **undecided** | Run as planned; the effect's interval includes both a gain and none, so nothing is adopted or dropped. A valid final verdict: the page gives the estimate, its interval and the run that would decide it ([audit-2611b](audit-2611b.md#six-conclusions); [experiment tiers](../topics/verification/experiment-tiers.md#rules)) |
| **untested idea** | Mechanism written down; nothing built or run |

- Page headers give when and where a method first appeared (date, commit, branch).
- Most results are single-seed or small-n; each page says so.
- Results from different benchmark eras (task specs, score versions, engine versions) are not comparable; pages do not mix them. Benchmark: [verification/harness](../topics/verification/harness.md).
- `cp1` = share of boards clean on attempt 1; `cpk` = share clean on any of k attempts.

## How the pages are organised

- `docs/research/<area>/README.md`: area map, one table row per path (status, one-line result, page, code).
- `docs/research/<area>/<id>.md`: one write-up per path, or per group of small related dead ends.
- `docs/research/ideas.md`: untested ideas by theme.
- Code: `tools/research/<path>/`; the `haslam` package in `haslam/`; code not ported is cited by branch and commit.
- Archived code: prototypes that nothing in HEAD runs were removed on 2026-11-15 and stay public at tag [`archive/research-prototypes-2611`](https://github.com/magnetic-trowel/HaslamPCB/tree/archive/research-prototypes-2611/tools/research); their pages link there. Map: [tools/research/README.md](../../tools/research/README.md#archived-prototypes).
- Archived branches: experiment branches are deleted after their write-ups; each tried line keeps its code at tag `archive/<branch>` or `dead-end/<name>` (= branch tip). Index of every tag: [archive-tags-2611](archive-tags-2611.md).
- Dead ends: see the [table below](#dead-ends).
- Dated records, kept as history: [handoff solar-small](handoff-2026-11-solar-small.md), [merge-ready w48](handoff-2026-11-merge-ready.md), [canonical zone islands in DRC](2026-11-20-drc-zone-canonical.md).

## Dead ends

Each page gives what was tried, the evidence, why it stopped, what would reopen it, and the tag that keeps the code.

| Page | Covers |
|---|---|
| [dead-ends-2611](dead-ends-2611.md) | fifteen ideas dropped 2026-11-20 to 22 (placement physics hinge, stop rules, conflict-set closure, TraceMaker as only router, windows, seeds for big boards) |
| [dead-ends-2611b](dead-ends-2611b.md) | November lines: exact legality for windows, neck-down on dense boards, strip PEEC as cell quote, pairs first, array macros |
| [dead-ends-2611c](dead-ends-2611c.md) | November lines: session widths, bus escapes, soft wire types, fallback ladder, stress dial, escape pre-pass, layer directions |
| [dead-ends-2611d](dead-ends-2611d.md) | November lines: module copper, barrier weight, bus poses, layer oracle, thermal-relief ring, passive springs, neck rewiden |
| [dead-ends-2612](dead-ends-2612.md) | December, dropped: electrical gate, copper graphics, neck rewiden retry, rule folding, plane continuum, work shares by need, elastic hazard rank and RUDY seed room, V/t² edge coupling, `pnr` placement under haslam's router; parked: board-aware stage search, fresh attempts, stage push-and-shove variants, combined stage branch |
| [dead-ends-2612-router](dead-ends-2612-router.md) | December triage of router branches: ground-side price, pin-first access, router patience, last-mile undo |
| [dead-ends-2612-placer](dead-ends-2612-placer.md) | December triage of placer branches: rail clear, channel gate for unfit parts, pose transplant, room plan (parked) |
| [dead-ends-2612-trunks](dead-ends-2612-trunks.md) | December triage of the long-lived trunk branches: Freerouting end-of-job width sweep (parked), last-mile width steps, hand-set default current terms, open end-to-end findings |
| [dead-ends-2612-power-width](dead-ends-2612-power-width.md) | December triage of the power-width branches: placement term for power-pin approaches, move-and-repair of necks, width floors, class-width widening, bench-only router arms, chip-land copper balance (parked) |
| [dead-ends-2612-elastic](dead-ends-2612-elastic.md) | December triage around the elastic engine: wide default track rule, warm-start repairs (parked), pause and resume (parked), folding copper graphics into footprints |
| [dead-ends-2612-local](dead-ends-2612-local.md) | Never-pushed lines of November and December: copper variants of the power pass (undecided or small gain), jostle, samplers for the stage search (undecided), shrinking a routed board |
| [dead-ends-2612-stages](dead-ends-2612-stages.md) | December triage of the power-stage branches: board-aware stage search (parked, corrected evidence), switch-node coupling price, need-based budget split, rail narrowing before rip-up, precise transient cell (parked) |
| [dead-ends-2612-mask-only-pads](dead-ends-2612-mask-only-pads.md) | Pads that are only a solder mask opening, as keep-outs for router and pour: measured on 1,113 boards and closed |
| [dead-ends-2612-test-physics](dead-ends-2612-test-physics.md) | Two physics tests on stored boards: copper coupling around filter parts (dead), copper rings under inductors (undecided, rerun queued) |
| [dead-ends-2612-evaluator](dead-ends-2612-evaluator.md) | December triage of the evaluator branches: careful and parallel cell placement, bulk-capacitor pricing, bulk pull, accept guard (parked), preconditioner memory budget, control re-score plan |
| [dead-ends-2612-cells](dead-ends-2612-cells.md) | December triage of the inverting-cells line: restart portfolio (parked) |

## Areas

| Area | Covers | Headline result |
|---|---|---|
| [routing](routing/README.md) | Routing a fixed placement: Freerouting bridge, DRC repair, last-mile router, restart portfolios, critical copper, reference planes, finishing | Human placement, one attempt, 1,076 qualified boards: 0.821 clean (0.841 net of errors in the input), completion 0.965, 0.13 DRC errors per board (`spec12-main2`, main 80f485b, 2026-12-18, spec 12, score v17; before the reference planes and the first-pass bound, which cut unconnected items on 19 large boards 13,383 → 5,035) → [routing](routing/README.md) |
| [placement](placement/README.md) | The `haslam` physics-aware placer, `autoplace` annealers with the router in the loop, routability estimators | Placed by haslam with connectors and mechanics fixed, then routed by the same bridge: 0.695 clean (0.702 net) against 0.821 on the human placement; physics sum 20.98 against the human boards' 17.35 on 1,038 common boards (`spec12-main2`, as above). Low HPWL alone does not make a board routable; router-in-the-loop annealing 14/14 on a smoke suite, not on larger boards → [placement](placement/README.md) |
| [joint](joint/README.md) | Placing and routing together: layer collapse (`jc`), beam/repair/anneal, negotiation, exact windows, MCTS, gradients, the `haslam` joint loop | `jc` best family of the `pnr` line (v5 legal 0.879, clean 0.667, one seed); `haslam.elastic` (2026-12, opt-in) clean on 44 of 129 runs against the staged flow's 122 (`stage-vs-elastic`, 43 boards × 3 seeds); placement and routing not separable; exact windows, MCTS, Physarum, learned value and an LLM proposer did not beat simple controls → [joint](joint/README.md) |
| [physics](physics/README.md) | Physics models and critics: fast placement terms, exact solvers, rule genealogy, domain models, first-principles lenses | Closed-form loop inductance within 5% (median) of PEEC on 324 loops; PEEC within 1.3% of FastHenry on four loops. Rules with a physical origin held 80/91 times; rules from habit were wrong 10/15 times. First checks against published measurements (2026-11): track heating passes, AN-139 loop inductance fails as posed ([anchors](physics/anchors-2611.md)); no board of ours has been measured. → [physics](physics/README.md) |
| [llm-design](llm-design/README.md) | LLM-driven circuit design: typed circuit IR with checks, four designs with independent reviews, the LLM move proposer | Typed IR + deterministic checks: clean ERC and exact netlist parity on four designs; independent reviews still found 0–2 blockers and 4–7 major issues per design that no check caught. |
| [data](data/README.md) | The open-board corpus: licence audit, near-duplicate removal, import fixes, DRC statistics | 14,318 licence-audited open boards; 1,637 near-duplicates removed by content fingerprint; about 17% DRC-clean, as committed, under their own rules. |
| [ideas](ideas.md) | Untested ideas with mechanisms: original ideas, cross-domain transplants, joint place-and-route ideas, problem transformations | — |

Cross-cutting: [math audit (2026-12-04)](math-audit-2612.md): fourteen reproduced bugs in formulas, units and statistics, traced from the notes through the docs into the code, with what was verified correct and the commit that fixed each. [Where physics is missing, stage by stage (2026-12-04)](physics-coverage-2612.md): what each pipeline, placement, routing, joint and selection step consults, and the effects no evaluator computes. [Research not yet in the code (2026-12-04)](unbuilt-2612.md): thirteen ranked areas where the docs are ahead of the code, and the switches that are built but off. [Gap audit (2026-11-20)](audit-2611b.md): six conclusions, the beliefs the stored data corrects (pour-cut share, 10× budget, staged as best method, split-C figures, underpowered nulls), one-way stage boundaries. [Ideas dropped 2026-11-20..22](dead-ends-2611.md): fifteen dead ends of the design sessions, each with its evidence and what would reopen it. [Whole-codebase bug audit (2026-11)](audit-2611.md): about 50 bugs fixed across routers, placer, loader, physics inputs and scoring (score v8, v9; task spec 9). [Host-load drift (2026-11)](benchmark-drift-2611.md): the same run, days apart, left 13.9 % more open connections; compare only arms run side by side. [Counted budgets in practice (2026-11)](counted-budgets-2611.md): KiCad's DRC names open connections differently run to run (fixed by canonical pairs), Freerouting's work budget, the refitted prices, six places work ran unbudgeted, and the starved-thermal regression the budget caused.

## The 500-board comparison

Finished on 213 boards, not 500: the board list was cut on 2026-10-28 and the runs ended on 2026-10-30. haslam's staged flow (clean on 0.291) and joint loop (0.305) beat every pnr method (best 0.230); all results, setup and limits: [merit-213](joint/merit-213.md).
