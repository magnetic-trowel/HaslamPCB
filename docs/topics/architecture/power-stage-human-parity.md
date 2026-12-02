# Power-stage synthesis: plan to reach and keep human parity

Scope: the development plan that takes power-stage synthesis ([power-stage-synthesis](power-stage-synthesis.md), PST1–PST9) from "beats the human on some boards" to "never worse than the human, on every converter", with what each step must show. Status 2026-12-01: **plan**, built on interim P0/P2 runs (interim numbers below, not verdicts). Not here: the architecture itself -> [power-stage-synthesis](power-stage-synthesis.md); what the evaluator computes -> [hot-loop-evaluation](../physics/hot-loop-evaluation.md).
Keys: human parity, never worse than the human, library dominance, chip library, leave-project-out, expert template, template retrieval, stage primitives, stage cells, constrained multi-objective Bayesian optimization, qNEHVI, SCBO, MORBO, quality diversity, MAP-Elites, SAIL, space mapping, adjoint copper sensitivity, CM drive, emission tolerance, legality contract, PST10, PST11, PST12, PST13, PST14, PST15, PST16, PST17, PST18

## 1. Where things stand (interim, 2026-12-01)

| Run | Shows [interim] |
|---|---|
| P0 scoreboard, 24 of 102 S1 boards | haslam control-w48 vs human: layout watts per cell median 3.3x (40 of 58 cells above 2x), L_loop 2.6x, R_loop 4.1x; board geomean 3.28x [2.24, 5.04]; worse on overshoot 44/58, pickup 26/45, radiated 17/34 cells |
| P2 on S2 (copper-only and joint, human boards) | where a candidate passed DRC and every limit, it beat the human: 0.48, 0.72, 0.79, 0.81, 0.82, 0.85, 0.89 x human layout watts, L_loop 0.55–0.93x |
| P2 failures | (a) legality: moved parts lose connections (canhat, shiogw, balthazar), a new starved_thermal error rejects every qubik copper candidate; (b) emission: the ADP2384 EVAL replica (expert vendor layout) is not matched on cable CM / radiated by any of 24 DRC-clean candidates; (c) 12 of 102 S1 boards need 17–41 GB per evaluation |
| 129 judged candidates | 12 ground vias 0.84x vs 4 vias 0.94x (median); most emission "breaches" are 0–6 % on a board-level quantity the model ranks at ±10–20 dB ([fields-emi-budget](../physics/fields-emi-budget.md)) |

Reading: the physics objective works; what loses is (1) legality and connectivity, (2) emission rules experts follow and the generator does not (TI SNVA886: "do not place first-layer GND copper under the power inductor or surrounding SW", which `haslam.stage.copper` does by construction), (3) a search that samples a fixed grid instead of starting from known-good layouts.

## 2. The parity principle

- **PST10** Library dominance: a stage is delivered only if it is at least as good as the best stage the chip library offers for that controller, mapped onto this board, on every PST2 term within the judge's resolution; that library stage is always a candidate, so the search can only improve on it. **The board's own human layout is never a candidate, a seed or a template**: future work lays out wholly new designs, where no such layout exists. The human layout is the yardstick only (the scoreboard and the gates compare against it).

| Situation | Reference stage (candidate 0) |
|---|---|
| Controller in the chip library | the best library stage for that controller (or the same pinout class), retrieved and mapped onto the new board (PST11) |
| Controller not in the library | the physics family's template instance (PST12), and the library stage of the nearest pinout class if one exists |

Library hygiene for any evaluation on a corpus board: the board itself, every board of the same repository or project, and every near-duplicate by content fingerprint ([data research](../../research/data/README.md)) are excluded from the library used for that board (leave-project-out).

"Within the judge's resolution" is explicit: losses and L/R compare directly; emission compares in dB with the model's stated resolution (below the limit line any value passes; above it, not worse than the reference by more than `emission_tol_dB`, default 1 dB, to be calibrated by P5). The current rule (no limit worse than max(1, human) at all) rejected stages 16–20 % better in watts for +0–6 % on whole-board radiated u.

## 3. Work items

- **PST11** Chip library and retrieval: one library per controller (and per pinout class), built from (a) the corpus's human layouts of that controller, (b) the datasheet's layout example, (c) vendor reference designs and EVMs. Each entry is a symbolic template, not copper: relative poses and rotations of the stage members, which net owns which pour region per layer, symmetry axis, SW copper area, via-array placement relative to pads (Xu et al. ISPD'18 constraint extraction; ASP-DAC'04 template retargeting), plus its own judged PST2 terms so entries rank against each other. The library data stays local (no hardware-specific layouts in the repo); the repo holds extraction, ranking and matching. Retrieval: by controller part number, then by pinout-function graph (VF2-style subgraph isomorphism on pin functions and net roles); mapping onto a new board by an offset-constraint-graph solve with the board's obstacles (PCB-Migrator, DATE 2026). Use: candidate 0 of PST10 and the trust region the search starts in.
- **PST12** Stage primitives: parameterised cells instead of free part poses (ALIGN/MAGICAL recipe: recognise, apply known-good primitives, optimise only the assembly and a few knobs). Cells: hot-loop cell (lateral, L2-return, split-symmetric), switch-node cell (IC SW pin to inductor start winding), output cell, input-filter cell, bootstrap/gate cell. Knobs per stage about 10–20: cell rotation and mirror, cap side and count, via-array pitch and count, SW width, pour margins, inductor rotation, GND keep-out under inductor/SW on/off.
- **PST13** Legality contract: (1) a topological state (member order and adjacency, pour ownership per layer, via-array ownership) that a move must keep valid; (2) geometry regenerated deterministically from it; (3) connectivity checked on KiCad's own fill inside the synthesizer (pcbnew refill + per-net connected components = 1), with repair moves (widen neck, add via, keep that net's human copper) before a candidate leaves the synthesizer; (4) the stage routes its own satellite nets (bootstrap, FB tap, EN) so moved parts are never left with the human's stale tracks; (5) part moves legalised by a minimum-displacement CP-SAT solve (`place/clusters.py`), topological order fixed; (6) existing zones' thermal reliefs re-checked (the qubik starved_thermal). Gate: a candidate that fails legality never reaches the judge, and the optimizer learns the failure as a constraint (SCBO), not as a penalty.
- **PST14** Emission side of the objective: (a) a CM-drive term from quantities the PEEC already has: Q_CM = C(SW copper and inductor SW pad → reference and I/O nets) × dV/dt, plus the hot loop's and SW copper's coupling into the input/output connector nets; (b) vendor rules as constraints or discrete knobs, each cheap to check before the judge: no top-layer GND pour under the inductor or around SW (TI SNVA886), filter caps reached through their pads (no bypassing copper), inductor start winding at SW (MPS: about 3 dB; Würth ANP047), solid L2 under the hot loop with no cuts (TI AN-2155: −6 dB with a cut), symmetric split C_in where the pinout allows (ADI Silent Switcher), quiet zone between converter and connector GND (MPS). Each rule enters as a knob the search may switch off if the judge says it costs more than it gives.
- **PST15** Search: constrained multi-objective Bayesian optimisation over the PST12 knobs (qNEHVI acquisition in BoTorch; SCBO-style constraint model for legality; MORBO if the knob count grows past a few dozen), batches of 4–8 judge calls through haslamq. Objectives: layout watts and CM drive / radiated margin; constraints: the other limits. Budget per stage about 100–300 judge calls (analog-sizing literature at this dimension). A quality-diversity archive (SAIL: MAP-Elites on the surrogate) keyed by SW copper area, symmetry mode and inductor rotation keeps distinct legal stages across the loss/EMI front, so the delivered stage is the one that dominates the reference on both axes, if one exists.
- **PST16** Copper refinement by adjoint sensitivity: one adjoint solve per objective on the judge's window gives ∂(loss)/∂(copper of each cell), ∂L_loop/∂cell, ∂C_sw/∂cell: a "where to add or remove copper" map per candidate (Scholz–Ackermann–Weiland PEEC derivatives; topology optimisation of busbars/modules). Local pour edits follow the map under the PST13 connectivity constraint (open/short prevention as in the 2019 SMO and 2026 ELEX papers). The loss and C_sw maps side by side show per pixel where copper buys watts and costs emission (the trade-off measured on the XL4015 board).
- **PST17** A judge that fits the loop: (a) space mapping: the cell quote and closed forms as the coarse model, the full evaluator as the fine one; a per-term affine correction refit after each fine call, trust-region steps accepted by actual/predicted improvement; (b) a learned screen: every judge call is logged as rasterised per-layer copper + part masks → per-term outputs (129 already, thousands after S1); a U-Net/CNN (CNN-Cap: <1.3 % total C, ~4000x faster) ranks and screens candidates, ensemble disagreement chooses the next judge calls; never used to choose the delivered stage; (c) memory: the cell-window memory work (branch `physics/cell-window-memory`) brings the 12 dropped boards back without coarsening.
- **PST18** Operating facts: per cell V_in, I, f_sw, edge times, C_oss/Q_oss, V_abs, inductor shield class from datasheets (haslamsynth pipeline) with CVaR over intervals, so overshoot, CM drive and pickup are judged in absolute terms (today: priors put even human layouts at 16x the overshoot line and 518x the pickup bound on the XL4015 board).

## 4. Tracks, milestones and gates (each pre-registered before it runs)

Goal: better than the typical human layout, not only equal. All approaches are pursued together as tracks that share
one judge, one legality contract and one scoreboard, so each track's contribution is measured against the same human
yardstick and against the others:

| Track | Approach | First deliverable |
|---|---|---|
| T1 Library | PST11: per-chip templates from corpus layouts, datasheet examples, vendor EVMs | ranked library for the controllers with the most corpus boards |
| T2 Primitives + search | PST12 cells, PST15 constrained multi-objective BO and a quality-diversity archive, starting from physics families with no template | Pareto front (watts, CM drive) per stage |
| T3 Copper refinement | PST16 adjoint sensitivity maps, local pour edits | before/after on every T1/T2 stage |
| T4 Emission | PST14 CM-drive term and vendor rules as knobs | emission-eligible stages where today there are none (ADP2384) |
| T5 Judge | PST17 space mapping, learned screen on logged judge calls, window memory | judge calls per stage, boards covered |
| T6 Legality | PST13 contract: KiCad-fill connectivity, satellite nets, min-displacement legalization | DRC-clean candidate rate |
| T7 Facts | PST18 operating facts from datasheets | absolute limits instead of priors |

| Milestone | Gate |
|---|---|
| M1 Legal and parity | on S1 boards with a converter in scope: DRC-clean delivered stage on ≥ 90 % of cells; median ≤ 1.0x human watts, no limit worse beyond tolerance (board's own layout used only as the yardstick) |
| M2 Beyond the typical human | median ≤ 0.8x human watts and CM drive ≤ human on ≥ 80 % of cells; per-track ablation shows what each track adds |
| M3 End to end | PST4 macro, PST9 ports, held copper, PST5 rank on place-and-route tasks: per-cell watts ≤ human median and routing guards not worse than control-w48 |
| M4 Measured | synthesized vs human vs vendor EVM boards built and measured (efficiency, overshoot, LISN conducted EMI, near-field scan); predicted ranking matches; emission tolerance and k_dev recalibrated |

## 5. Evidence pending

- Corpus coverage for PST11: 404 of 14,597 corpus boards carry at least one of 23 common controllers (XL4015, MP1584, LM2596, TPS5430/54331/563200/562200, AP6320x, MP2307, MT3608, TPS61023, LMR33630/14030, SY8089, RT8059, TLV62569, TPS62130, LTC3115, MAX17501, MP2359, AOZ1282, TPS5450; part-number grep, 2026-12-01); per-controller counts, and how many are DRC-clean human layouts usable as templates, are the next count.
- P0 on the remaining S1 boards, P2 on the last S2 jobs.

## 6. Dropped inside this line

### Fast pad-to-pad pose score (PST12 legalizer)

**Did not work** (2026-12-02). Code: tag `archive/pst-fast-pose-score` (`haslam/src/haslam/stage/cells.py`).

- **Tried:** the PST12 legalizer chose among legal poses by layout watts from a fast model: the hot loop as straight strips
  between the loop's terminals (pad centroids) at the narrower pad's width, `physics.fastloop` with plane images,
  ½ L I_pk² f + R at the loop's harmonics + ½ C_sw V² f + I² R of each member's connections. Fixed before dropping:
  pad widths from the real pad copper (custom pads had read their 0.1 mm anchor size), a ground hop that would overlap
  another net's hop (distance < (w₁ + w₂)/2 + the board's clearance) sent through vias to the plane, and every ground
  hop taking the cheaper of top copper and the plane.
- **Evidence:** Spearman of fast L against the evaluator's L_loop over the saved trial boards of the 7 S2 boards
  (149 boards):

  | Board | n | fast model (as first built) | fast model (fixed) | copper-aware quote |
  |---|---|---|---|---|
  | ADP2384 | 18 | −0.42 | −0.50 | 0.97 |
  | bq25306 | 33 | −0.27 | −0.17 | 0.95 |
  | feastorg | 8 | 0.76 | 0.69 | 0.86 |
  | XL4015 | 30 | 0.89 | 0.73 | 0.98 |
  | qubik | 14 | −0.94 | −0.52 | 0.98 |
  | murex | 16 | −0.51 | −0.56 | 0.94 |
  | canhat | 30 | −0.31 | −0.30 | 0.97 |

  On bq25306 it turned the PMID input cap 180° from the human's orientation (fast score 54.8 vs 65.3 mW for the
  human's, through a bowtie loop whose ground hop passed 0.01 mm from the PMID pin); the evaluator gave the human
  orientation 1.47 nH against 1.74 nH, and every one of 48 trials failed the overshoot limit.
- **Why dropped:** the loop L of a stage is set by its copper (pour widths, return path, vias), which a pad-to-pad
  model does not see; the quote, which runs on the synthesized copper, ranks trials at 0.86-0.98. The legalizer now
  keeps the legal pose closest to the knobs' pad targets, and the search chooses between knob settings with the quote
  and the evaluator.
- **Reopen if:** a fast model built on the copper the synthesizer will draw (pours, vias) reaches the quote's rank
  correlation at a cost a ring search can afford.
- **Source:** `/var/tmp/$USER/pst/fastcal/fastcal.json` (host), script beside it.

## Sources

- Repo: [power-stage-synthesis](power-stage-synthesis.md), [hot-loop-evaluation](../physics/hot-loop-evaluation.md), [fields-emi-budget](../physics/fields-emi-budget.md), [dead-ends-2611b §3](../../research/dead-ends-2611b.md) (strip quote), [audit-2611b](../../research/audit-2611b.md#one-way-stage-boundaries); experiments `~/haslam-baselines/experiments/pst-p0`, `pst-p2`.
- Analog layout automation at parity: MAGICAL 1.0, CICC 2021 (https://par.nsf.gov/servlets/purl/10271639); ALIGN, arXiv 2008.10682; GeniusRoute, ICCAD 2019 (https://par.nsf.gov/servlets/purl/10192510).
- Template extraction and migration: Xu, Basaran, Su, Pan, ISPD 2018 (https://par.nsf.gov/servlets/purl/10121012); analog retargeting, ASP-DAC 2004; PCB-Migrator, DATE 2026; PCB reference placement by subgraph matching, J. Supercomputing 2024.
- Adjoint and topology optimisation of conductors: Scholz, Ackermann, Weiland (PEEC sensitivities); Numelec 2017 busbar topology optimisation (https://orbi.uliege.be/bitstream/2268/242025/1/2017_Numelec_3DTopologyOpt.pdf); Struct. Multidisc. Optim. 2019, doi 10.1007/s00158-018-02187-2; Zhou, Nomura, Yamasaki, IEEE TEMC 2025, arXiv 2410.18459.
- Surrogates and space mapping: CNN-Cap, arXiv 2107.06511; Bandler, space mapping.
- Optimisation: TuRBO arXiv 1910.01739; SCBO arXiv 2002.08526; qNEHVI arXiv 2105.08195; MORBO arXiv 2109.10964; SAIL arXiv 1702.03713; USeMOC arXiv 2008.07029.
- Emission layout practice: TI AN-2155 / SNVA638 (https://ti.com/lit/pdf/SNVA638); TI SNVA886 (https://ti.com/lit/pdf/snva886); MPS EMC optimised buck layout (Hedrich 2020); Würth ANP044, ANP047; ADI Silent Switcher; ADI AN-136.
