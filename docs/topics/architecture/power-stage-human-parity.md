# Power-stage synthesis: plan to reach and keep human parity

Scope: the development plan that takes power-stage synthesis ([power-stage-synthesis](power-stage-synthesis.md), PST1–PST9) from "beats the human on some boards" to "never worse than the human, on every converter", with what each step must show. Status 2026-12-01: **plan**, built on interim P0/P2 runs (interim numbers below, not verdicts). Not here: the architecture itself -> [power-stage-synthesis](power-stage-synthesis.md); what the evaluator computes -> [hot-loop-evaluation](../physics/hot-loop-evaluation.md).
Keys: human parity, never worse than the human, dominance guarantee, human floor, expert template, template retrieval, stage primitives, stage cells, constrained multi-objective Bayesian optimization, qNEHVI, SCBO, MORBO, quality diversity, MAP-Elites, SAIL, space mapping, adjoint copper sensitivity, CM drive, emission tolerance, legality contract, PST10, PST11, PST12, PST13, PST14, PST15, PST16, PST17, PST18

## 1. Where things stand (interim, 2026-12-01)

| Run | Shows [interim] |
|---|---|
| P0 scoreboard, 24 of 102 S1 boards | haslam control-w48 vs human: layout watts per cell median 3.3x (40 of 58 cells above 2x), L_loop 2.6x, R_loop 4.1x; board geomean 3.28x [2.24, 5.04]; worse on overshoot 44/58, pickup 26/45, radiated 17/34 cells |
| P2 on S2 (copper-only and joint, human boards) | where a candidate passed DRC and every limit, it beat the human: 0.48, 0.72, 0.79, 0.81, 0.82, 0.85, 0.89 x human layout watts, L_loop 0.55–0.93x |
| P2 failures | (a) legality: moved parts lose connections (canhat, shiogw, balthazar), a new starved_thermal error rejects every qubik copper candidate; (b) emission: the ADP2384 EVAL replica (expert vendor layout) is not matched on cable CM / radiated by any of 24 DRC-clean candidates; (c) 12 of 102 S1 boards need 17–41 GB per evaluation |
| 129 judged candidates | 12 ground vias 0.84x vs 4 vias 0.94x (median); most emission "breaches" are 0–6 % on a board-level quantity the model ranks at ±10–20 dB ([fields-emi-budget](../physics/fields-emi-budget.md)) |

Reading: the physics objective works; what loses is (1) legality and connectivity, (2) emission rules experts follow and the generator does not (TI SNVA886: "do not place first-layer GND copper under the power inductor or surrounding SW", which `haslam.stage.copper` does by construction), (3) a search that samples a fixed grid instead of starting from known-good layouts.

## 2. The parity principle

- **PST10** Dominance guarantee: a stage is delivered only if it is at least as good as a reference stage on every PST2 term, within the judge's resolution; the reference is itself always a candidate. Parity then holds by construction and the search can only improve on it.

| Situation | Reference stage (candidate 0) |
|---|---|
| Board with a human layout (route tasks, corpus, re-layouts) | the human stage itself (copper and poses as drawn) |
| New design, controller seen before | the best expert stage for that controller or pinout class, retrieved and mapped onto the new board (PST11) |
| New design, nothing similar | the physics family's template instance (PST12) and the current haslam stage, whichever the judge prefers |

"Within the judge's resolution" is explicit: losses and L/R compare directly; emission compares in dB with the model's stated resolution (below the limit line any value passes; above it, not worse than the reference by more than `emission_tol_dB`, default 1 dB, to be calibrated by P5). The current rule (no limit worse than max(1, human) at all) rejected stages 16–20 % better in watts for +0–6 % on whole-board radiated u.

## 3. Work items

- **PST11** Expert-template retrieval: recognise the stage subgraph (cell, inductor, caps, bootstrap, FB divider) and match it against a local library of expert stages by controller part number, then by pinout-function graph (VF2-style subgraph isomorphism on pin functions and net roles). Library sources: the corpus's human layouts of the same controller (a corpus grep for 23 common buck/boost controllers finds the counts in §5) and vendor EVMs kept local (memory rule: no hardware-specific layouts in the repo; the repo holds extraction and matching only). Each library entry is a symbolic template, not copper: relative poses and rotations of members, which net owns which pour region per layer, symmetry axis, SW copper area, via-array placement relative to pads (Xu et al. ISPD'18 constraint extraction; ASP-DAC'04 template retargeting). Mapping onto a new board: an offset-constraint-graph solve with the board's obstacles (PCB-Migrator, DATE 2026). Use: candidate 0 of PST10 and the trust region the search starts in.
- **PST12** Stage primitives: parameterised cells instead of free part poses (ALIGN/MAGICAL recipe: recognise, apply known-good primitives, optimise only the assembly and a few knobs). Cells: hot-loop cell (lateral, L2-return, split-symmetric), switch-node cell (IC SW pin to inductor start winding), output cell, input-filter cell, bootstrap/gate cell. Knobs per stage about 10–20: cell rotation and mirror, cap side and count, via-array pitch and count, SW width, pour margins, inductor rotation, GND keep-out under inductor/SW on/off.
- **PST13** Legality contract: (1) a topological state (member order and adjacency, pour ownership per layer, via-array ownership) that a move must keep valid; (2) geometry regenerated deterministically from it; (3) connectivity checked on KiCad's own fill inside the synthesizer (pcbnew refill + per-net connected components = 1), with repair moves (widen neck, add via, keep that net's human copper) before a candidate leaves the synthesizer; (4) the stage routes its own satellite nets (bootstrap, FB tap, EN) so moved parts are never left with the human's stale tracks; (5) part moves legalised by a minimum-displacement CP-SAT solve (`place/clusters.py`), topological order fixed; (6) existing zones' thermal reliefs re-checked (the qubik starved_thermal). Gate: a candidate that fails legality never reaches the judge, and the optimizer learns the failure as a constraint (SCBO), not as a penalty.
- **PST14** Emission side of the objective: (a) a CM-drive term from quantities the PEEC already has: Q_CM = C(SW copper and inductor SW pad → reference and I/O nets) × dV/dt, plus the hot loop's and SW copper's coupling into the input/output connector nets; (b) vendor rules as constraints or discrete knobs, each cheap to check before the judge: no top-layer GND pour under the inductor or around SW (TI SNVA886), filter caps reached through their pads (no bypassing copper), inductor start winding at SW (MPS: about 3 dB; Würth ANP047), solid L2 under the hot loop with no cuts (TI AN-2155: −6 dB with a cut), symmetric split C_in where the pinout allows (ADI Silent Switcher), quiet zone between converter and connector GND (MPS). Each rule enters as a knob the search may switch off if the judge says it costs more than it gives.
- **PST15** Search: constrained multi-objective Bayesian optimisation over the PST12 knobs (qNEHVI acquisition in BoTorch; SCBO-style constraint model for legality; MORBO if the knob count grows past a few dozen), batches of 4–8 judge calls through haslamq. Objectives: layout watts and CM drive / radiated margin; constraints: the other limits. Budget per stage about 100–300 judge calls (analog-sizing literature at this dimension). A quality-diversity archive (SAIL: MAP-Elites on the surrogate) keyed by SW copper area, symmetry mode and inductor rotation keeps distinct legal stages across the loss/EMI front, so the delivered stage is the one that dominates the reference on both axes, if one exists.
- **PST16** Copper refinement by adjoint sensitivity: one adjoint solve per objective on the judge's window gives ∂(loss)/∂(copper of each cell), ∂L_loop/∂cell, ∂C_sw/∂cell: a "where to add or remove copper" map per candidate (Scholz–Ackermann–Weiland PEEC derivatives; topology optimisation of busbars/modules). Local pour edits follow the map under the PST13 connectivity constraint (open/short prevention as in the 2019 SMO and 2026 ELEX papers). The loss and C_sw maps side by side show per pixel where copper buys watts and costs emission (the trade-off measured on the XL4015 board).
- **PST17** A judge that fits the loop: (a) space mapping: the cell quote and closed forms as the coarse model, the full evaluator as the fine one; a per-term affine correction refit after each fine call, trust-region steps accepted by actual/predicted improvement; (b) a learned screen: every judge call is logged as rasterised per-layer copper + part masks → per-term outputs (129 already, thousands after S1); a U-Net/CNN (CNN-Cap: <1.3 % total C, ~4000x faster) ranks and screens candidates, ensemble disagreement chooses the next judge calls; never used to choose the delivered stage; (c) memory: the cell-window memory work (branch `physics/cell-window-memory`) brings the 12 dropped boards back without coarsening.
- **PST18** Operating facts: per cell V_in, I, f_sw, edge times, C_oss/Q_oss, V_abs, inductor shield class from datasheets (haslamsynth pipeline) with CVaR over intervals, so overshoot, CM drive and pickup are judged in absolute terms (today: priors put even human layouts at 16x the overshoot line and 518x the pickup bound on the XL4015 board).

## 4. Milestones and gates (each pre-registered before it runs)

| Milestone | Builds | Gate |
|---|---|---|
| M1 No loss | PST10 with the human stage as candidate 0, PST13 (1)–(4), (6), PST14 (b) rules as knobs, emission tolerance | on S1 human boards: delivered stage dominates the human on 100 % of cells (by construction) and is < 0.9x human watts on ≥ 60 % of cells; no new DRC error type on any board |
| M2 Parity without the answer | PST11 retrieval + mapping, PST12 cells; human copper and poses removed from the stage region (place task for the stage, rest of the board kept) | delivered stage ≤ 1.0x human watts at the median, no limit worse beyond tolerance, on S1 boards whose controller has ≥ 1 library entry other than the board itself (leave-one-out) |
| M3 Beyond parity | PST15 search, PST16 adjoint refinement, PST17 (a)–(b) | median ≤ 0.8x human watts and the CM-drive term ≤ human on ≥ 80 % of cells; judge calls per stage ≤ 300 |
| M4 End to end | PST4 macro, PST9 ports, held copper, PST5 rank, on place-and-route tasks | per-cell watts ≤ human median and routing guards of the sprint suites (opens, cp1) not worse than control-w48 |
| M5 Measured | P5 of the design doc: synthesized vs human vs vendor EVM boards built and measured (efficiency, overshoot, LISN conducted EMI, near-field scan) | predicted ranking matches measurement on efficiency and overshoot; emission tolerance and k_dev recalibrated |

M1 is the cheapest decisive step: everything it needs exists except the legality repairs and the rule knobs, and its outcome can only be "as good as the human or better" on every board it runs.

## 5. Evidence pending

- Corpus coverage for PST11: number of corpus boards per common controller (grep of 23 part numbers over the 14,597-board corpus) — the denominator of M2's leave-one-out.
- P0 on the remaining S1 boards, P2 on the last S2 jobs.

## Sources

- Repo: [power-stage-synthesis](power-stage-synthesis.md), [hot-loop-evaluation](../physics/hot-loop-evaluation.md), [fields-emi-budget](../physics/fields-emi-budget.md), [dead-ends-2611b §3](../../research/dead-ends-2611b.md) (strip quote), [audit-2611b](../../research/audit-2611b.md#one-way-stage-boundaries); experiments `~/haslam-baselines/experiments/pst-p0`, `pst-p2`.
- Analog layout automation at parity: MAGICAL 1.0, CICC 2021 (https://par.nsf.gov/servlets/purl/10271639); ALIGN, arXiv 2008.10682; GeniusRoute, ICCAD 2019 (https://par.nsf.gov/servlets/purl/10192510).
- Template extraction and migration: Xu, Basaran, Su, Pan, ISPD 2018 (https://par.nsf.gov/servlets/purl/10121012); analog retargeting, ASP-DAC 2004; PCB-Migrator, DATE 2026; PCB reference placement by subgraph matching, J. Supercomputing 2024.
- Adjoint and topology optimisation of conductors: Scholz, Ackermann, Weiland (PEEC sensitivities); Numelec 2017 busbar topology optimisation (https://orbi.uliege.be/bitstream/2268/242025/1/2017_Numelec_3DTopologyOpt.pdf); Struct. Multidisc. Optim. 2019, doi 10.1007/s00158-018-02187-2; Zhou, Nomura, Yamasaki, IEEE TEMC 2025, arXiv 2410.18459.
- Surrogates and space mapping: CNN-Cap, arXiv 2107.06511; Bandler, space mapping.
- Optimisation: TuRBO arXiv 1910.01739; SCBO arXiv 2002.08526; qNEHVI arXiv 2105.08195; MORBO arXiv 2109.10964; SAIL arXiv 1702.03713; USeMOC arXiv 2008.07029.
- Emission layout practice: TI AN-2155 / SNVA638 (https://ti.com/lit/pdf/SNVA638); TI SNVA886 (https://ti.com/lit/pdf/snva886); MPS EMC optimised buck layout (Hedrich 2020); Würth ANP044, ANP047; ADI Silent Switcher; ADI AN-136.
