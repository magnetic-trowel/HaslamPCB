# Physics-first ideas catalog

Scope: index of ~910 physics-first ideas (~680 in twelve theme files, 232 in seven first-principles lens files), build order, aliases. Not here: philosophy -> [topics/physics/README](../../topics/physics/README.md); principles -> [foundations](../../topics/physics/foundations.md); the [original-ideas catalog](../original/README.md) (I1 budget ledger, N7 hot-loop placer, N8 decap assignment, R2 shadow returns, V1/V2 verification gates), which these build on and do not repeat.
Keys: physics-first, idea ids, RG, LA, DR, JPR, OP, SIM, PW, PD, FE, TM, PC, XD, VP, CT, SY, LS, TH, IN, CD, build order, aliases, same idea several names
Where an idea quotes a number, the topic doc it links to is authoritative. Find an id: `grep -rn '\*\*XD113\*\*' docs/ideas/physics-first/` (one list line per id, starting with the id).

## Tags and effort

- Novelty: **new** (not in the corpus), **combo** (known parts, new combination), **sharp** (an existing idea made buildable or given a number).
- Effort: S (days), M (weeks), L (months).
- Evidence: everything is untested [I] unless a number is tagged [C] (computed by us) or [P], or the id is in the [status table](#status-at-head-2026-12-25); tags per [CONVENTIONS](../../CONVENTIONS.md#evidence-tags-and-links).

## Status at HEAD (2026-12-25)

Every entry was read in full and compared with the source at `ff8ae7808`, the research pages and the stored experiments; PD1–PD18 were added later and have [their own table](power-distribution.md#status-at-head-2026-12-25). The ids in the three tables have code, a prototype or a result on the same mechanism; **for every other id nothing was found in `haslam/`, `bench/` or `tools/`.** No stored run of an entry's own proposed test was found; prototypes were not run again. The code was mostly written without naming ids, so "related" means same mechanism, not the idea as specified. Modules are under `haslam/src/haslam/`; `T/` = `tools/research/physics/`.

| Ids | State | Code / page |
|---|---|---|
| OP21, OP22, PW25, SIM16, SIM21, XD109, SIM27 (RG13 partly: mounting loop, no spreading term) | built: loop L by image-plane filaments (vias from `barrel.py`), used by placer and critical copper; nested fine window with a two-grid correction in the evaluator | `physics/{kernels,fastloop,barrel}.py`, `excite/hotloop.py` |
| SIM15 | superseded by the row above | — |
| PC17, JPR26 | built: loops scored as routed, not from pins | `route/critical_physics.py`, `critical_recheck.py` |
| XD12, LA9 | built: a commutation cell is one placement macro | `place/clusters.py`, `stage/cells.py` (opt-in) |
| OP23, TM2, XD114; TM1 partly | built: thermal kernel with images at adiabatic edges and fin length | `physics/place_terms.py`, `structures.py` (`ThermalField`) |
| FE21, PC15, PC21, PW43 | partly: coupling as a mV budget, M·dI/dt + C·dV/dt | `physics/place_terms.py` (`CouplingComp`), [place-terms](../../topics/physics/place-terms.md) |
| RG22, RG23, DR47 | partly: ESD surge path in nH, crystal load in ppm | `physics/place_terms.py` |
| DR12, JPR29 | built: budgets in closed form; soft barrier on spend/budget | `physics/place_terms.py`, `priors.py` |
| VP6, RG14 | built, default on: rail copper needed for the drop budget from where loads sit; planned width from drop and IPC-2221 heating | `physics/distribution.py`, `feeds.py`, `route/constraints.py` (`width_drop`) |
| RG5, RG53 | built for one use: rails grow away from a signal by the crosstalk gap from D/h | `route/power_copper.py` (`victim_gap`) |
| PC6, PC10, FE1, FE5, FE8 | partly: finds void crossings and layer changes without a return via, adds vias; no price per path | `physics/return_path.py`, `route/return_vias.py` (default) |
| LS8, LS9, FE27, RG21, DR29 | partly: plane choice per board; stitching pitch from f_p = 0.5/t_r | `route/ref_planes.py` (default) |
| RG29, TM39, PC28 | built: tombstone judged by time constants; lands balanced only when named | `route/tombstone.py`, `pad_balance.py`, [tombstone-land-balance](../../research/routing/tombstone-land-balance.md) |
| RG28, TM42, OP9 | partly: thermal relief handled when power copper is laid | `route/power_copper.py` |
| TM48, OP34 | partly: shortest path in its homotopy class with arcs; length only, no stress or physics term | `route/taut.py` (default), [haslam-taut-arcs](../../research/routing/haslam-taut-arcs.md) |
| OP31 | built, called by nothing: A* with physics prices | `em/{pnr,route}.py` |
| JPR1, JPR2, JPR11, JPR14, JPR15, JPR18, JPR33 | partly, opt-in: band tension and pressure, trust radius shrunk on plan churn, outline that may shrink | `elastic/{relax,loop,plan,outline}.py`; elastic clean 44–47 of 129 runs against staged 122 (experiment `stage-vs-elastic`) |
| JPR19 | built: windows of up to 6 movable parts; **did not work** as built | `joint/`, [dead-ends-2611 § 13](../../research/dead-ends-2611.md) |
| JPR46 | protocol used; four whole starts beat one (`joint-starts-1`); an equal-work control was still running on 2026-12-25 (`starts-equal-cpu`) | `route/portfolio.py` |
| JPR31, OP38, XD31, SIM24, PW30 | partly: Pareto front of stage layouts; adjoint price of added copper for loss, loop L, switch-node C | `stage/{front,adjoint,terms}.py` (opt-in), `em/{fields,cprice}.py` |
| SIM33, XD28, LA22, RG17, PC22, PW13, OP1 | built: passive reduced model, static capacitance, well-type pad contacts, one sheet mesh for DC and heat; decap reach not included | `em/{reduce,static,strips,thermal}.py` |
| SY1, XD35, DR4, LA16 | built: victims as reciprocity observers | `excite/{observe,receivers}.py` |
| PC19, XD21, DR25, XD55, PC25 | built or partly: drop per load, ripple harmonics on copper, heat per part | `excite/{dc,ripple,heat}.py` |
| RG50, TM16, TM19, PW49 | built: copper loss and temperature solved to a fixed point | `excite/heat.py` |
| PC18, PW40, FE26 | partly, report only: rail impedance screen and cavity modes | `excite/pdn.py`, [pdn-screener](../../research/physics/pdn-screener.md) |
| IN1, SIM1 | partly: values carry source and interval; no propagation, no value of information | `excite/{beliefs,quantity}.py` |
| LA27, PW52, PC41, DR34 | partly: priced what-ifs, prediction stored against outcome | `intent/{advise,session}.py` |
| LA40 | partly: assumed values asked back as questions | `circuit/resolve.py` |
| LS5, LS7, FE15 | partly: edge-rate thresholds t_r/6 and t_r/2; no Z0 target | `circuit/edges.py` |
| DR10 | partly: ideal against routed in ngspice; no pipeline stage calls it | `sim/` |
| PC42 | built: the human layout is scored by the same evaluators; width against the human's | `bench/`, `route/width_human.py` |
| SIM46 | prototype [C]; the package has one raster core (`em/`) beside the fast filament kernels | `T/pc2_core_skeleton.py` |
| PC29, PC30, PC31 | prototype [C]: 31/31 planted faults found, 0/7 benign twins flagged | `T/pc_refplane.py`, [critics](../../research/physics/physics-critics-and-passports.md) |
| CD1 | prototype [C] | `T/{cd_conductor_passport,suite_passports}.py` |
| CT1, CT2, SY7, XD2 | prototype [C]: cut and edit prices | `T/{ct_cut_topology,rt_cut_law,vp_edit_pricing}.py` |
| VP1, VP2, VP3, OP2, OP3, OP47 | prototype [C]: floors and optimized pours | `T/{vp_floors,val_floor_census,op_topopt_pour}.py` |
| DR3, TH1, TH2, TH3 | prototype [C]: noise adjoint, damping ledger and snubber tuning | `T/{dr_noise_adjoint,th_damping_ledger,rt_damping}.py` |
| PW2, LA4, DR28, IN27, LS30 | predictions computed; no coupon or board made | `T/rt_impedance_match.py`, `T/val_*.py` |

Prototype [C] only (closed forms or small solves in `T/`; no pipeline stage uses them):

| Ids | Script |
|---|---|
| SIM7, SIM34, IN14, IN16–IN19 | `in_decision_quality.py`, `ex_{fidelity,surrogate}.py` |
| IN6, IN10; SIM26 | `in_emi_voi.py`, `rt_voi_sensitivity.py`; `eng_window_schur.py` |
| JPR41 | `jpr_joint_vs_sequential.py`: joint ties an equal-CPU restart portfolio, 5 of 10 ([experiment](../../topics/physics/joint-place-route-experiment.md)) |
| DR9, DR13; LA17; RG48 | `dr_switch_cell_budget.py`; `vo_ir_check.py`; `vo_return_spread.py` |
| FE11, FE20, FE24, FE25, FE27, FE30, FE40, FE41 | `fe_{emi_budget,field2d,geometry,cavity}.py` |
| PW3, PW20, PW22, PW24, PW26, PW33, PW34, PW37, PW41, PW42, PW46 | `pw_{cells,eddy,peec,sheet,xsec}.py` |
| TM20–TM22, TM30–TM41 | `tm_*.py` |
| XD22, XD39, XD47, XD52, XD53, XD113 | `xd_{sheet,power_tree,lengths,loop_coupling}.py` |
| LS1–LS4, LS12, LS15; SY6, SY8–SY12, SY14, SY18 | `ls_{thin_sheet,post_lattice,regime_map}.py`; `sy_*.py` |
| CT9, CT11, CT12, CT19, CT22, CT24 | `ct_cut_topology.py`, `rt_world_cm.py` |
| VP11, VP12, VP14, VP16, VP19 | `vp_*.py` |
| TH4–TH9, TH14, TH17, TH19, TH27, TH29, TH30, TH32 | `th_*.py` |

Answered, at least in part, by later experiments. They tested the nearest mechanism, not the entry's own form:

| Ids | Answer | Source |
|---|---|---|
| JPR14, JPR15 | channel demand as a placement term **worked** (no legalizer built): opens −13.6 % [−17.7, −9.4]; gated on margin −14.0 % [−23.4, −4.4]. As a cut-overflow term (JPR12) it did not | `chan-ladder`; [channel term](../../research/placement/channel-term-and-custom-pads-2611.md); [dead-ends-2611 § 3](../../research/dead-ends-2611.md) |
| RG20, XD122, VP22, CD24 | ground fill of plane-free inner layers **worked**, physics −17 % routed, −21 % joint-fixed; the coupling guard is not built | `plane-free-fill30` |
| OP4, DR29 | choosing planes by physics **worked**, 0.74 [0.66, 0.83], default; a continuous plane share did not | `plane-choice30`; [dead-ends-2612 § 5](../../research/dead-ends-2612.md) |
| PC43 | choosing among attempts of equal KiCad rank by physics **worked**, −0.162 [−0.300, −0.038] | `plx-rank-physics` |
| JPR1, JPR11, XD44 | forces and pressure on parts did not work in the research engine | [forces and fields](../../research/joint/forces-and-fields.md) |
| JPR19–JPR21, CD26 | small repair windows did not work, exact ones won 0; exact solves on a physics objective are untested | [dead-ends-2611 § 13](../../research/dead-ends-2611.md); [anneal and repair](../../research/joint/anneal-and-repair.md) |
| JPR22 | pin and pair swaps: undecided as a search variable, did not work in the placer | [§ 5](../../research/dead-ends-2611.md); [pair swaps](../../research/placement/pair-swaps-margin-2611.md) |
| JPR23 | side by rule: undecided, opens ×1.092 [0.989, 1.237] | `side-front-ab` |
| JPR24 | part slides in the last mile did not work | [§ 2](../../research/dead-ends-2611.md) |
| JPR25; JPR48 | tree search; LLM proposer: did not work | [tree search](../../research/joint/tree-search.md); [LLM proposer](../../research/joint/llm-proposer.md) |
| JPR42 | learned value and learned placement failure did not work; a net-level signal exists | [jc extensions](../../research/joint/jc-extensions.md); [§ 4](../../research/dead-ends-2611.md) |
| JPR45 | stopping weak starts early did not work | [restart screen](../../research/joint/restart-screen-2611.md); `starts-16` |
| JPR39, JPR51 | no basis for recombining starts: good placements are no closer to each other than bad ones (102 boards, replay 2026-12-24, not on main) | `starts-16` |
| OP44 | quality-diversity archive: no gain | [jc extensions](../../research/joint/jc-extensions.md) |
| OP45, SIM10, IN8 | exact physics before routing changed 0 of 50 decisions: nothing to escalate for at that stage | [exact physics](../../research/placement/haslam-exact-physics-before-routing.md) |
| OP37 | pairs routed first did not work, opens ×1.34; pairs and buses as one object are untested | [dead-ends-2611c § 3](../../research/dead-ends-2611c.md) |
| DR17 | nearest test, high-current classes first, did not work | [dead-ends-2611d § 17](../../research/dead-ends-2611d.md) |
| IN25 | priors were fitted from the corpus; as placer springs they did not work | [dead-ends-2611d § 14–15](../../research/dead-ends-2611d.md) |
| XD91 | done as a check: shuffles beat the human placement only on the thermal term | [physics terms](../../research/placement/haslam-physics-terms.md) |
| TM18, PW48 | chart check only: IPC-2152 reads 1.4–2.9× hotter than IPC-2221 at every tabulated point | [anchors](../../research/physics/anchors-2611.md) |

Named gaps, checked: no rank-1 update machinery (CD2, CD3, XD51), no guaranteed intervals (VP7, VP8), no value-of-information engine (IN8, IN9), no common-source inductance (PW45), no creepage or Paschen term. Ranked by benefit: [unbuilt research](../../research/unbuilt-2612.md).

## Theme files

| File | Ids | Count | Covers |
|---|---|---|---|
| [rule-replacements](rule-replacements.md) | RG1–RG53 | 53 | rule records, regime predicates, physics replacements for slogans, rule-retirement tests, rules as warm starts |
| [language](language.md) | LA1–LA52 | 52 | the vocabulary and `pcb-intent/0.3`: ports, loops, bands, budgets, operators, glyphs |
| [reasoning](reasoning.md) | DR1–DR56 | 56 | simulate the schematic, adjoint susceptibility, budgets from sensitivity, least-slack ordering, explanation |
| [joint-place-route](joint-place-route.md) | JPR1–JPR51 | 51 | simultaneous placement and routing, topology-carrying state, convergence, constraint prices |
| [optimization](optimization.md) | OP1–OP57 | 57 | physics spend models with gradients, adjoints, topology optimization of copper, legalization, search at scale |
| [simulation](simulation.md) | SIM1–SIM47 | 47 | fidelity ladder, proxies judged by decision quality, surrogates, caching, compute strategy |
| [power](power.md) | PW1–PW52 | 52 | waveform-derived copper roles, width optimum, commutation cells, PDN, Kelvin, inductor fields |
| [power-distribution](power-distribution.md) | PD1–PD18 | 18 | board-level distribution: Σ I·d² rail demand, stiffness I/V, cell ports, 2-layer and plane variants, plane assignment and partition |
| [si-emi-rf](si-emi-rf.md) | FE1–FE56 | 56 | return-path EMF ledger, EMI chain as a placement loss, cavities and stitching, pad voids, RF structures |
| [thermal-hv-mfg](thermal-hv-mfg.md) | TM1–TM54 | 54 | thermal kernels, HV inception margin, altitude, yield and σ-margin costs, solder and stress physics |
| [critics](critics.md) | PC1–PC44 | 44 | physics scorecard, DRC-equivalent mutation benchmark, return-path quality, calibration |
| [cross-domain](cross-domain.md) | XD1–XD58 | 58 | IC power grids, power modules, stream-function coils, flow networks |
| [cross-domain-fields-and-computation](cross-domain-fields-and-computation.md) | XD59–XD125 | 67 | topology optimization, harness practice, cavities, graphics, biology, multiscale |

## Lens files

| File | Ids | Count | Covers |
|---|---|---|---|
| [lens-vp](lens-vp.md) | VP1–VP30 | 30 | certified floors and dual certificates, avoidable-loss reports, convex-first continuation, via capacity, equipartition, objective classes |
| [lens-ct](lens-ct.md) | CT1–CT32 | 32 | cut prices, topological events, board–world charge ledger, cycle census per band, grounding synthesis, topological gates |
| [lens-sy](lens-sy.md) | SY1–SY32 | 32 | adjoints and lead fields, periodic adjoints, slit and bridge prices, node budgets in ∫V dA, mode-conversion ledgers, scaled coupons |
| [lens-ls](lens-ls.md) | LS1–LS32 | 32 | complex-image PEEC, impedance-level classifier, wire medium and f_p band plan, regime plane, non-perturbative trigger, coupons |
| [lens-th](lens-th.md) | TH1–TH35 | 35 | modal Q ledger, tuned snubbers, damper placement, fluctuation–dissipation noise, thermoelectric checks, electro-thermal margin, life maps |
| [lens-in](lens-in.md) | IN1–IN37 | 37 | belief ledger, VOI engine, decision invariance, evaluator nuggets, ranking vs compliance, pre-registered bring-up |
| [lens-cd](lens-cd.md) | CD1–CD34 | 34 | conductor passports, exact removal and addition costs, leverage, job verbs, cancellation index, cycle-rank budgeting |

## Start here: 30 ideas in build order

Order: each step gives the next one something to stand on; measurement and exact kernels before optimization.

**1. Anchor in reality** ([validation-program](../../topics/physics/validation-program.md))
- IN27: pre-registered bring-up as the measurement rung: predict every budget before the first board is built.
- LS30: the ℓ_m return-band coupon: highest value per cost, and it decides whether a transition-band solver gets built.
- PC29 + PC30: DRC-equivalent mutation benchmark with physics-labelled mutants.
- IN13 + IN17: report P(LII ≤ 1), and use separate evaluators for ranking and for compliance.

**2. Exact kernels** ([physics-core-v2](../../topics/physics/physics-core-v2.md))
- CT27 + CT28: topological gate first, metric weight second; physics events in the joint state.
- CD1 + CD2 + CD3: piece passports; the exact removal cost of every piece from one diagonal; Thevenin additions.
- SY7 / CT1: cut price for any objective (the same law follows from conservation, images, spanning-tree leverage and energy).
- VP2 + VP3 + VP7: certified floors with dual certificates, avoidable-loss reports, and evaluators that return guaranteed intervals.
- LS1: complex-image PEEC across the R–L band.
- SIM46: one PEEC core for every workstream.

**3. Understand the circuit as physics**
- DR1 + DR3: net passports from schematic simulation, and `.noise` as the adjoint susceptibility engine.
- SY2: periodic adjoint for switching and sampled victims.
- CT9 + CT16: board–world charge ledger; the world node made mandatory.
- LS5: impedance-level classifier with Z0 targets.
- TH1 + TH2: modal Q ledger and an alarm for modes damped only by copper.

**4. Replace slogans with budgets**
- RG2: regime predicates as dimensionless groups.
- CT22 / SY22: every voltage budget names its closed loop.
- FE1: return-path EMF ledger.
- PW25: height × squares instead of loop area (with MS2, SIM15).
- LS8 + LS9: wire-medium model and the f_p band plan, replacing λ/20 stitching.

**5. Optimize jointly with physics**
- VP4 + VP20: convex-first continuation; tag every term as self, interaction or mask.
- JPR1 + JPR14 + JPR41: band-tension placement forces, a channel-width legalizer, delayed acceptance.
- LS15: switch representation (to modes, lines or dampers) when the loop gain reaches 1.
- TH3: tuned snubber synthesis.
- OP38: adjoint copper advisor, with edits priced by their shape (polarization tensor).
- JPR46: joint-versus-portfolio protocol at equal CPU.

Runners-up worth a day each: PW2, PW41, PW46, XD2, XD22, XD39, XD47, TM20+TM22, TM30, TM39, LA7, OP29, FE40, CD10, CD18, SY11, TH14, TH24, VP11, CT19, IN8+IN9.

## Same idea, several names

Merge these when building; the ids stay valid as aliases. Independent rediscovery is evidence: these concepts carry more weight.

| Concept | Ids |
|---|---|
| Exact cut and edit pricing (four lenses) | CT1, CT2, SY6, SY7, SY9, CD2, CD3, CD6, VP (edit shape), XD2, SIM25, OP41 |
| The R–L return band as a length (four lenses) | VP16, VP17, SY25, LS1, LS2, LS12, CD17, CD19, RG19 |
| Impedance level, Z0 toward ΔV/ΔI (four directions) | LS5, LS6, VP19, PW2, XD19 (foundations T1) |
| World node and off-board conductors | CT9, CT16, IN6, SY27, TH11, DR28, FE14 |
| Designed dissipation | TH1–TH5, TH11, LS15, VP15, FE31, PW29, PW31 |
| Self vs interaction rows | VP20, VP23, CD9, CD11, SY23, LA45 |
| Budgets on closed loops | CT22, SY22, SY23, CD34, LA21 |
| Loop inductance from length × height / width, not area | PW25, OP22, SIM15, OP21, LA26 |
| One PEEC core | SIM46, SIM16, OP21, LS1 |
| One sheet operator (IR, pour L, heat, decap reach) | OP1, XD113, TM2, OP23, XD112, LS8 |
| Real physics kernels in an ePlace-style placer | XD112, OP24, OP23, VP21 |
| Keep-away halos from coupling curves | RG53, LA25, XD68, SY12, LS2 |
| Sense ports / Kelvin generalized | LA8, XD72, PW41, CD34, SY28 |
| Commutation cells as the placement unit | XD12, LA9, CT31, LS25 |
| Coupons chosen by decision value | IN28, LS30, LS31, SY31, PC37, SIM12, RG35, TM29, PW50 |
| Rules as priors and move generators | RG41, RG42, IN22, IN24 |
| Constraint and budget prices | JPR34, OP38, OP40, DR9, I4, VP9 |

## How these relate to the original catalog

- **I1/I2 budget ledger and dimensioned types:** made concrete by the basis set (RG), the vocabulary (LA), budgets from sensitivity (DR9) and closed-loop budgets (CT22).
- **N7 hot-loop nH placer:** should use MS2 or height × squares, not area (PW25, SIM15), and take floors from VP1.
- **N8 decap assignment:** should optimize cluster geometry and orientation (PW32, PW33, VP11) inside the wire-medium model (LS8).
- **R2 shadow return nets:** generalized by the return-path EMF ledger (FE1) and return words (CT29).
- **P1, P7 and S1 (router probes, live topological sketch, corridor contract):** subsumed by the joint state (JPR) and topological events (CT28).
- **V1/V2 gates:** instantiated by the mutation benchmark (PC29/PC30, CD16, IN36).
