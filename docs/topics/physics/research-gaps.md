# Open problems and limits of physics-first layout

Scope: ranked open problems of physics-first layout (Tier 1 blocking, Tier 2 thinly covered physics, Tier 3 method), limits of the thesis, next research order. Not here: measurement plan -> [validation-program](validation-program.md); verified claims and steelman -> [verification-and-limits](verification-and-limits.md); synergies -> [cross-workstream-synthesis](cross-workstream-synthesis.md).
Keys: research gaps, gap 1 ground truth, gap 2 slotted planes, ℓ_m return band, f_x, floors beyond self terms, levers before routing, immunity, ESD, large-signal co-simulation, system around the board, mission profile, altitude convection, lifetime reliability, platform noise, precision analog, robustness, reviewability, LLM physics competence, certification probability, cost model, regression suite, limits of the thesis

Tags: [P] primary, [S] secondary, [I] inference, [C] computed. The f_x values and the altitude estimate here are numpy computations (R_s = ρ_Cu/t; ISA air). Gap ranking is a judgement [I], ordered by how many results each gap unblocks.

Status at 2026-12-25: code paths under `haslam/src/haslam/`. Gap 1: nothing fabricated or measured by us ([record](../../research/physics/validation-program.md)); published measurements were tried in the 2026-12-24 audit: heat ranks 5 of 5 layouts right with −39…+17% absolute error ([thermal-physics](thermal-physics.md#ipc-22212152-as-a-thermal-model-vs-a-thermal-network)), planar-coil L 2–9% high; none exists for hot loops, planes or EMI. Gap 2: `em/kicad.py`, `em/mesh.py` and `em/solve.py` raster every net's copper (refilled zones with their slots, finite planes) and solve R + jωL from DC up; no complex-image kernel, no thin-sheet solver. Gap 3: no floor or dual-certificate code (prototypes [vp_floors.py](../../../tools/research/physics/vp_floors.py), [val_floor_census.py](../../../tools/research/physics/val_floor_census.py)). Gap 4: no lever catalog, stackup synthesis or frequency planning; inner reference planes are chosen per board (`route/ref_planes.py`). Gap 5: PEEC core and KiCad exporter exist (`em/`: partial inductance, `em/static.py` electrostatics, `em/thermal.py` heat; `em/kicad.py`); `haslam.elastic` (opt-in) plans bands over a per-layer mesh and slides parts under band tension, without kinetic certificates. Gap 6: ESD surge path as a placement term only (`physics/structures.py` `EsdComp`). Gap 7: passive reduced model (`em/reduce.py`) and routed-copper R, L, C, M decks in ngspice (`sim/extract.py`, `sim/evaluate.py`); no vector fitting, no transient or periodic adjoint. Gap 8: cables (`environment.cables`, `intent/objective.py`) and heat sinks (`place/heat.py`); no enclosure or mounting model. Gap 9: ambient temperature only (`excite/heat.py`). Gap 11: conducted pickup at a radio's RF or antenna pin (`excite/observe.py`, observer `victim:rf`); no near-field coupling. Gap 13: interval parameters sampled at corners (`excite/beliefs.py`); no chance constraints. Gap 19: fab capability classes without prices (`route/fab.py`). Gaps 10 and 12: no code.

## Tier 1: blocking or highest leverage

1. **Ground truth.** No open dataset links whole layouts to measured L, coupling or emissions; for temperature TI SLVAE85A (15 boards, every layer drawn) is the best public case. The common-mode and loop-radiation critics have no EMI ground truth. Two measurements anchor everything else ([validation-program](validation-program.md), [validation-coupons](validation-coupons.md)):
   - coupons placed only where rival predictions differ by 13× to 28 dB, led by the ℓ_m return-band coupon;
   - a pre-registered two-arm first board (rule-following vs physics-first), measured in its enclosure with real cables.
   
   Vendor EVM reports with both layout and measurements are the cheapest further source.
2. **Slotted, finite and low-frequency return paths.** The return spreads over a length band: half lies within ℓ_m/2 of the trace. Above ~300 kHz on 1 oz copper it closes within a few mm. At 100 kHz about 18% still flows beyond ±5 mm (h = 0.1 mm). Four to six complex images reproduce intact planes within 0.5–3.5% [C] ([lens-ls](lens-ls.md), [lens-vp](lens-vp.md)). Open:
   - slotted, perforated and finite planes, which need a thin-sheet RL solver validated against meshed-plane PEEC;
   - DC to tens of kHz near precision analog, where star grounds pay only below ~6 kHz at 10 mm on 1 oz ([derivation-audit](derivation-audit.md)).
   
   Frequency where the band crosses ℓ = h, f_x = R_s/(2π·μ0·h): 1 oz 830 / 622 / 311 kHz / 39 kHz at h = 0.075 / 0.1 / 0.2 / 1.6 mm; full table (0.5–2 oz): [copper-shape-synthesis](copper-shape-synthesis.md#one-operator-three-physics) [C].

3. **Floors and bounds beyond self terms.** Self terms (loss, loop L, thermal R) have certified floors from convex relaxation with dual certificates, on a given raster; the floor moves 2–13% between 0.2 and 0.1 mm grids ([lens-vp](lens-vp.md)) [C]. Open:
   - floors for couplings and EMI masks;
   - continuum bounds (refinement studies);
   - joint placement.
4. **Decisions made before routing, as variables.** Stackup, outline, connector edge, part and package, pinout, switching frequency and edge rate carry the most leverage; for example, one EMI case gives 24 dB for removing a slot against 3 dB for slower edges ([fields-emi-budget](fields-emi-budget.md)). Needed:
   - a lever catalog with physics leverage and cost;
   - stackup synthesis with a fab cost model;
   - frequency planning against radio bands and plane-pair resonances;
   - questions to the user chosen by value of information.
5. **Infrastructure.** Needed:
   - an open multi-layer topological router with kinetic maintenance (none known);
   - one PEEC and sheet core ([physics-core-v2](physics-core-v2.md));

   - zone-arc support checked in KiCad 10/11.

## Tier 2: physics covered thinly

6. **Immunity, ESD and transients.** Reciprocity covers linear coupling, not nonlinear victims: resets, latch-up, TVS snapback, op-amp rectification ([schematic-to-physics](schematic-to-physics.md)). An ESD strike carries ~30 A/ns, so 1 nH of shared path is 30 V. ESD, EFT and surge paths are designed loops with budgets, from the cable shield to the chassis or return, never through logic ground. Radiated immunity needs field-to-trace coupling models (Taylor, Agrawal).
7. **Large-signal co-simulation.** Linearized budgets fail for slow-edged bridges, and an undamped LC-step model gives near-100% overshoot almost regardless of L ([schematic-to-physics](schematic-to-physics.md), [physics-ir-examples](physics-ir-examples.md)). Needed:
   - extraction → vector fitting or PRIMA with passivity enforcement → a SPICE subcircuit;
   - transients with vendor models, and validated stand-ins for encrypted ones;
   - transient and periodic adjoints.
8. **The system around the board.** The heatsink is a ~22 pF feed to the outside ([worked-thought-experiments](worked-thought-experiments.md)). Cable common-mode impedance moves the EMI verdict by 13–21 dB ([fields-emi-budget](fields-emi-budget.md)). Mounting holes are mechanical anchors, chassis bonds, cavity shorts and CM paths at once. Needed: the minimal enclosure, cable and mounting description the system must ask for, and the optimum's sensitivity to it.
9. **Environment and mission profile.** Thermal and HV practice assumes sea level, 25 °C and still air. With h_conv ∝ ρ^0.5 (laminar natural convection) plus radiation, total h falls from ~12 W/m²K at sea level to ~4–5 at 20 km [C, rough]. Temperature rise per watt on an area-limited board then roughly triples, and the spreading length grows ~1.7×. Near 20 km, gaps sit near the Paschen minimum ([hv-and-manufacturing-physics](hv-and-manufacturing-physics.md)). Cold shifts MLCC capacitance and solder fatigue; vacuum removes convection. Regimes must carry pressure, temperature range, humidity and vibration as well as frequency.
10. **Lifetime reliability.** Thermal-cycling fatigue (part position relative to edges, screws and large packages), via-barrel fatigue, CAF and electrochemical migration under bias and humidity, creep corrosion, MLCC flex. Needed: a lifetime budget from a mission profile (Coffin–Manson or Engelmaier class models), with placement as the lever ([lens-th](lens-th.md)).
11. **Platform noise into radios.** The ground plane is part of the antenna. Needed: near-field coupling of digital and switching harmonics into the antenna port, per channel, as a placement objective.
12. **Precision analog beyond distance.** DC plane gradients and thermal EMF dominate a 24-bit front end ([worked-thought-experiments](worked-thought-experiments.md)). Leakage, humidity, dielectric absorption, guard design, MLCC microphonics and inductor stray fields need measured libraries.

## Tier 3: method problems

13. **Robustness to variation.** Process (Dk, etch, registration), part tolerances, temperature, ageing, alternate parts and model σ. The ledger needs σ propagation; the optimizer needs chance constraints or worst-case corners.
14. **Coupled physics and self-consistency.** Spectra depend on the layout (ringing sets GHz content), resistance depends on temperature, and warpage affects joints. Build a coupling-strength matrix, and iterate to a fixed point only where coupling is strong.
15. **Reviewability.** Organic pours, arcs and any-angle routes must survive review, CAM and later edits. Needed: a user study, and a regularity term that trades a little physics for a lot of readability.
16. **LLM physics competence.** Model choice, mechanism hypotheses (LA39) and anticipating results are unmeasured. Circuits that simulate can still be wrong. Needed: a benchmark of "find the coupling mechanism" tasks, drawn from the mutation benchmark and known respin causes.
17. **Physics-labelled data.** Synthetic boards with field-solver labels, real boards with known failures (git repair histories), and EVMs as references.
18. **Certification probability.** MREMC is a worst case. The goal is a probability of passing, which needs gap 1.
19. **Cost model.** "Lowest manufacturing cost" needs a fab and assembly cost oracle covering layer count, dielectric, via types, minimum features and panel use.
20. **Regression suite.** Every [C] number recomputed on each change, with overlapping scripts cross-checked, to the standard in [verification-and-limits](verification-and-limits.md).

## Limits of the thesis

- **The board can be a component.** Embedded capacitance, planar magnetics, PCB antennas, copper heat spreaders, trace inductance in filters and fusible traces are designed bodies with specs. The vocabulary allows them, but they need their own design methods [I].
- **The schematic is not fixed.** Edge rate, series R, heatsink bonding and frequency choice are often the strongest levers ([worked-thought-experiments](worked-thought-experiments.md)). The layout system proposes ECOs, with costs, to the circuit designer.
- **Worst-case budgets compound pessimism.** Statistical budgets (RSS, chance constraints) need calibration data to be defensible.
- **Near-optimality is provable only for self terms**, on a given raster ([lens-vp](lens-vp.md)).
- **Independent checks are required.** Critics and the faults that test them, and estimators and their references, must come from independent methods before any physics score becomes an optimization reward (RG40, V5).

## Next research, in order

| Work | Output | Why first |
|---|---|---|
| Validation program | VOI-ranked coupons and the two-arm first board; mined EVM data | Anchors every [C] number and gap 18 |
| Thin-sheet RL solver | Return maps for slotted and finite planes; precision-ground rules | Decides gap 2 |
| Levers before routing | Stackup optimizer with fab prices; ECO menu with leverage and cost | Largest leverage per decision |
| Immunity, ESD and transients | Path budgets, nonlinear victim models, macromodel pipeline | Uncovered physics with field-failure impact |
| System and environment | Enclosure, cable, heatsink and mounting model; mission-profile regimes; lifetime budgets | Practice assumes sea-level lab conditions |
| Bounds and duals | Floors for couplings, continuum bounds, duals with validity margins | Makes "near-optimal" and explanations exact |

## Open questions

- Altitude cooling figures are a rough model (laminar natural convection scaled by ρ^0.5, radiation to local air temperature, no sun, no forced flow); real boards in a closed enclosure at altitude need a finite-volume run with measured h.

## Sources

The "Conflicts and open questions" sections of the physics-first topic docs (linked inline), and [verification-and-limits](verification-and-limits.md).

Related: [ideas catalog](../../ideas/physics-first/README.md).
