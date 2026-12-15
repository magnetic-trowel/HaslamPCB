<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Buck converter inverse design engine

Scope: build and qualify a geometry-native electrothermal optimizer for a synchronous buck, from an exact reference to measured board selection. Existing converter estimates live in [converter currents](../../topics/physics/converter-currents.md).
Keys: buck inverse design, buck reference orbit, physical ports, buck validation coupons, feasible frontier, geometry-native PEEC, buck engine milestones

2026-12-15 · `physics/buck-first-principles` from `main` a6d5d149 · **not finished**. M0 is executable. M1 covers aligned strip coupons only. M2–M9 are proposed work. Numerical thresholds below are initial experiment criteria, subject to preregistration before qualification. No measured board results yet.

## First deliverable and boundaries

Given a fixed outline, stack, connectors, electrical requirements and approved parts, return a set of routed, refillable KiCad boards with BOMs, per-case evidence, constraint margins and a reproducible comparison to controls. The first optimization changes the input capacitor location and feed/return geometry. Freeze every other choice until the engine predicts the effect of this change.

| Input | Initial research fixture | Required before hardware ranking |
|---|---|---|
| Power train | Single nonisolated synchronous buck, one phase, fixed PWM, positive CCM | Named controller, MOSFETs or integrated stage, package ports, drive timing, control law and operating modes |
| Operating points | 9, 12, 16 V crossed with 1, 3 A at 5 V mean, 500 kHz | Application line, load, transient, ambient and tolerance envelope, absolute and derated ratings |
| Passives | Ideal 4.7 µH, 44 µF effective output C. Ideal input source | Input network, actual part numbers, measured or vendor models, mounting plane and bias |
| Geometry | Start with two parallel copper strips and a defined return. Then one fixed board with the same connectors and stack for every variant | Fabricator stack and rules, copper tolerances, source and load fixture, thermal contacts, airflow |
| Observers | VIN at device pins, SW to local return, VOUT at load, quiet differential victim, input current, junction and case temperatures | Pin pairs, probe locations, termination, bandwidth, permitted excursions and measurement uncertainty |

These are synthetic regression inputs. An absent requirement stays unknown. A generic part or assumed cooling boundary can support exploration only. Initially defer DCM, burst mode, multiphase control, magnetics design, arbitrary schematic synthesis and enclosure radiation. Flag any required scenario outside the implemented domain.

## Data contracts and ownership

Keep experiments in `tools/research/buck/` until independently tested. Promote stable interfaces to a separate opt-in package under `haslam/src/haslam/`. Production placement, evaluator scoring and KiCad writers stay unchanged through M8. Use existing board readers, material constants, DRC, experiment storage and job budgets at the boundaries.

| Artifact | Mandatory contents and invariants |
|---|---|
| Study | Versioned requirements, units, source evidence, objective direction, hard/soft classification, cases, allowed variables and model validity. Reject missing references, duplicate IDs and nonfinite values |
| Geometry | Ordered physical layers, polygons with holes, arcs, widths, thickness, material IDs, plated barrels, pads and contacts. Preserve source feature IDs and exact manufacturing coordinates. Derive SI geometry once |
| Ports | Positive and negative contact sets, polarity, reference plane, load/source termination and orientation. Preserve separate return pins until tied by physical conductors or a documented package model |
| Operator | Geometry and stack hashes, basis and orientation, incidence, frequency and temperature domain, matrix application and transpose, residual estimator, field and loss recovery |
| Reduced model | Port order, passive realization, valid band, trained and withheld samples, signed transfer errors, loss recovery maps, neglected modes and boundary conditions |
| Evaluation | Board/refill hash, BOM/model hashes, case, solver version, mesh, residuals, convergence state, power ledger, objectives, uncertainty, missing evidence, CPU time and peak memory |
| Archive | Candidate ancestry, seed, controls, rejected designs and reasons, all case records, frontier membership, dominance witnesses, export hashes and verification scope |

Store raw case records before aggregation. Key caches by every input that changes the operator. A changed capacitor value can reuse fixed copper if footprints, terminal sets and boundary conditions match. Moving a pad invalidates its geometry and dependent reductions. Verify incremental reuse against fresh assembly on randomized edits.

## M0. Buck reference orbit

Run from the repository root with Python 3.11+. The M0 scripts use the standard library. M1 tests also require NumPy.

```sh
python tools/research/buck/reference.py
python tools/research/buck/study.py
python -m unittest discover -s tools/research/buck -v
```

[Reference](../../../tools/research/buck/reference.py) and [tests](../../../tools/research/buck/test_reference.py) define a lossless switched LC with constant current sink. For switch potential u equal to Vin or zero, L di/dt = u − v and C dv/dt = i − Iload. Over one period, inductor voltage balance fixes duty D = Vmean/Vin.

With Z = √(L/C), the pair (Z(i−Iload), v−u) rotates by angle Δt/√(LC). Let h = 1/(2f√(LC)), a = Dh, b = (1−D)h. Matching the two arcs at the switching instants gives high and low radii Vin sin(b)/sin(h) and Vin sin(a)/sin(h). Restrict h < π/2 and reject nonpositive valley current or minimum output voltage.

At 12 V and 3 A the valley and peak are 2.379189386 and 3.620810614 A. Vmin = 4.996276368 V and Vmax = 5.003331805 V. Tests check periodicity, both differential equations, a half-duty closed form, invalid inputs, zero net capacitor charge, inductor volt-seconds and power balance. This fixture has no parasitics, losses, input capacitor or controller.

### First product study

[buck-332.json](../../../tools/research/buck/buck-332.json) records the human brief, nominal circuit, unresolved requirements and allowed changes. [study.py](../../../tools/research/buck/study.py) evaluates the ideal orbit with a 5 W / 3.32 V = 1.506024 A constant current sink. The output voltage is the nominal mean. The study does not simulate a dynamic constant-power load or guarantee a tolerance.

The provisional [TI TPS62933DRLR](https://www.ti.com/lit/ds/symlink/tps62933.pdf) has integrated synchronous switches. RT and EN float for 500 kHz nominal and automatic enable. Use the 3.3 V row of Table 10-2 as a starting point for 3.32 V. The 31.5 kΩ upper leg (30.1 + 1.4 kΩ) with 10 kΩ lower sets 0.8(1 + 3.15) = 3.32 V. Independent ±0.1% resistors and the 0.784–0.816 V full-temperature FB limits alone give 3.2487–3.3915 V. This excludes FB leakage, trace drop, ripple, drift and load/line regulation.

| Input V | Duty | Valley A | Peak A | Ideal output mV pp |
|---:|---:|---:|---:|---:|
| 11 | 0.30182 | 1.013 | 1.999 | 6.168 |
| 13 | 0.25538 | 0.980 | 2.032 | 6.578 |
| 15 | 0.22133 | 0.956 | 2.056 | 6.879 |

The table uses 4.7 µH and assumed 40 µF effective. The 54 samples cross these three lines with 450/500/550 kHz, 80/100/120% L and 15/40 µF effective. The largest sampled peak and ripple are 2.271 A and 28.355 mV pp at 15 V, 450 kHz, 3.76 µH and 15 µF. The 44 µF nameplate bank still needs bias, temperature, ESR and loop stability checks. Select L1 against temperature, saturation, startup and fault current before hardware use. Only L and effective C enter the ideal plant. The other circuit branches are proposals for M3 and M5.

## M1. Geometry and dense electromagnetic reference

**Current coverage.** [strips.py](../../../tools/research/buck/strips.py) checks physical rectangular contacts, requires full end joins, rejects disconnected copper and solves a single DC drive. [coupling.py](../../../tools/research/buck/coupling.py) integrates aligned uniform bars over the triangular distribution of cross-section offsets. A Duffy transform handles self terms. A single uniform centre-plane charge panel per strip gives a coarse capacitance estimate in a homogeneous medium referenced to infinity.

The [coupon tests](../../../tools/research/buck/test_strips.py) compare order 24 with order 48 across the six orientations below. At 40 µm edge gap the differential partial inductance is 5.932 nH lateral and 4.036 nH broadside. These omit end connections. The 0.10 mm strips are regression coupons, not proposed power traces. Remaining M1 work includes skew and offset bars, independent integration checks, end connections, converged panels, dielectric interfaces and measured workspace checks.

1. **First change after M0** — define immutable strip, terminal and stack records. Implement rigid transforms and winding reversal. Specify SI units at the API boundary. Create 10 mm × 0.10 mm × 35 µm strips at 0°, 15°, 30°, 45°, 75° and 90° with rigidly transformed returns. Include lateral and broadside pairs, reversed terminal order, two separate nets with a sub-grid gap, and a true short.
2. **DC and connectivity** — derive incidence from physical contacts. Check open, short and floating components before solving. Fix one potential gauge per connected system. Test R = ρℓ/(wt), series/parallel identities, KCL, Joule heat and invariance under translation, rotation and subdivision.
3. **Dense magnetic operator** — start with finite cross-section uniform bars, signed basis directions, analytic parallel-bar terms and converged quadrature for skew pairs. Treat self and singular near terms explicitly. Compare against an independent quadrature implementation and published limits. Check Lloop = L11 + L22 − 2M for opposing parallel currents, including end connections when comparing closed loops.
4. **Charge operator** — solve for surface charge on conductor panels with explicit dielectric boundaries and a defined reference. Recover the Maxwell matrix by independent terminal excitations. Test parallel plates with controlled fringing, reciprocity, reference choice and electric energy. Preserve negative off-diagonal Maxwell coefficients.
5. **Exit** — analytic DC relative error below 1e−6 on straight uniform bars. Rigid transforms change reference loop L and C by less than 0.1% on nondegenerate fixtures. Check normalized reciprocity and smallest energy eigenvalue against solver precision. Use absolute floors near zero. Refuse dense jobs before allocation if predicted workspace exceeds the grant.

## M2. Adaptive field and circuit assembly

- Mesh pours with conforming triangles and current-continuous edge functions. Couple strips, pad faces and barrel shells conservatively. Verify split/merge invariance at T junctions. Resolve thickness or use validated frequency-dependent surface admittance where current crowds.
- Assemble a coupled current/charge system. Enforce branch voltage balance including R and magnetic flux, charge continuity, and potential from charge. In DC remove the displacement-current term explicitly. Avoid counting capacitance again as a lumped parallel path.
- Introduce a common operator interface for dense, hierarchical multipole and auxiliary-grid implementations. Use the dense backend first. An accelerator may change evaluation cost but cannot define the geometry or decide connectivity.
- Refine by contributions to load voltage, victim transfer and loss. Track discretization error separately from iterative residual and material uncertainty. Require two successive refinements with less than 1% change in significant outputs and bounded absolute change on weak transfers. A memory stop records unresolved evidence.
- Validate one via transition, plane slot, paired loops and a sensitive victim. Compare against a separate solver on fixed port planes. Check electrical size, propagation delay and resonance against the fastest modeled edges. Route out-of-band cases to distributed/full-wave verification or mark unsupported.

## M3. First coupled buck simulation

1. Build a switched modified nodal analysis reference. Split time steps at switch events, solve for periodic state, and check time-step refinement. With ideal switches and vanishing parasitics recover M0 extrema and mean powers within 0.1% across all six cases.
2. Add source R/L, input bank, winding DCR, switch conduction and loaded output. Introduce one loss at a time. Verify each resistive loss against independent RMS integration. Keep a terminal power ledger for source wiring, board copper, passives, switches and delivered load.
3. Introduce finite edges, nonlinear charge, gate loop, dead time, reverse conduction and control. Choose either a device model or measured event energy for each switching mechanism. Test against an independent SPICE deck with identical terminations. Check startup and load steps separately from periodic ripple.
4. Compare three fixed layouts varying only the input loop. Report loss, SW stress, load ripple and victim transfer with solver uncertainty. Require energy mismatch below 0.1% of throughput and below the smallest loss difference used to order designs. Escalate unresolved ties.

## M4. Passive reduction and acceleration

| Experiment | Control | Decision criterion |
|---|---|---|
| Passive projection of the coupled model | Direct terminal solves | Structure-preserving projection, stable passive port model, consistent DC limit. Test withheld frequencies, terminations, high-Q peaks, phase and victim transfer |
| Port selection | Full board with all relevant returns | Retain package pins, victim and exterior return modes until assembled and monolithic loaded responses agree. Include off-diagonal terms |
| Multipole or hierarchical low-rank blocks vs precorrected FFT | Identical physical basis with dense near integration | Select by measured end-to-end time and peak RAM at equal observable accuracy. Include setup and updates for changed geometry |
| Local edits | Cold rebuild after pad, via and pour edits | Match connectivity and loaded outputs within numerical tolerances. Record break-even number of evaluations per geometry |

Start with 1% relative tolerance on significant complex port responses and absolute noise budgets for small entries. Check loaded waveforms independently of matrix norms. Test DC, below-switching control band, harmonics, intervening modes and edge bandwidth. Increase the band until relevant outputs stabilize. Never claim convergence from a fit to training samples.

Measure dense memory as at least 8N² bytes per real N × N operator plus factors and scratch. Enforce a per-job memory grant, tile assembly, release full fields for passed checks, and cap simultaneous drives and threads. Benchmark sparse, plane-heavy and via-heavy boards separately. Report elapsed time, peak process-tree memory, iterations, basis count, rank and response error.

## M5. Components and heat

1. Store part number, source, revision, bias, temperature, frequency band, mounting plane and tolerance per model. Import complex capacitor impedance and bias curves. Reject double bias correction, overlap of package and land parasitics, and extrapolation beyond data. Fit passive causal transient models and withhold samples near resonance.
2. Include L(I,T), saturation, AC and DC winding losses, core loss, device Rds(on), charge and switching behavior. Compute individual capacitor heating from RMS harmonic currents and Re Z at each frequency for linearized operating points. Use time-domain dissipation for nonlinear models.
3. Map copper and component heat into a layered thermal model with contacts, package paths, convection and boundary conditions. Iterate temperature and electrical loss together. Refine near junctions and barrels. Test a known slab, heat conservation, source superposition in the linear limit, and a divergent feedback case.
4. Require repeatable convergence from hot and cold starts or report the ambiguity. Track model uncertainty where only family priors exist. Reject a design claim when a required rating, thermal boundary or device model is missing.

## M6. Exhaustive optimization control

Use the same board outline, footprint library, fill rules, harness and BOM accounting on every candidate. Start with four legal input capacitor sites, each empty or populated by one of two approved parts. Cross the 81 populations with two feed/return layouts. Keep every candidate ID including the all-empty cases and record invalidity explicitly.

1. Fix copper and pads for population sweeps. Re-extract each changed routing. Solve all named operating points for each legal candidate. Use direct solves to audit the reduced front and nearby losers. Before claiming an exact finite-set result, resolve every potentially competitive case by direct evaluation or sound exclusion bounds.
2. Reject DRC, assembly, connectivity and hard rating violations before feasible ranking. Separate failed, unsupported, unresolved, infeasible and feasible states. A candidate passes a bound only when the relevant uncertainty interval is inside the permitted side. Preserve a diagnostic archive even if none pass.
3. Minimize worst-case board loss, peak junction temperature, normalized victim disturbance and populated cost. Keep ripple and stress as constraints when limits are given. Compute total loss within each case before maximizing. Store raw R, L, C, coupling, component stresses and the worst-case witness for each metric.
4. Regression cases include an empty feasible set, changing a hard limit, a source resistor dissipating outside the board, nearly tied fronts, memory-limited solves and different worst cases per loss term. An infeasible solution cannot become the selected fallback.
5. Report the exhaustive Pareto set for the enumerated model and declared cases. With unresolved candidates label the front provisional. Continuous optimality and robustness outside sampled cases require separate evidence.

## M7. Geometry optimization and host integration

- Add continuous capacitor translations, trace widths and via positions inside a fixed topology. Derive adjoints for loaded objectives. Compare directional derivatives with centered finite differences over multiple step sizes away from topology changes. Target 1% agreement for significant smooth derivatives.
- Use constrained trust-region updates. Reject overlaps, preserve clearances and re-evaluate the actual objective after snapping, refill and remeshing. Reset gradients after contact or routing changes. Compare against equal-budget random and coordinate search.
- Add discrete orientation, layer, via count and routing alternatives. Explore copper topology only after legal shape edits work. Enforce minimum features and clearances on projected manufacturing polygons. Re-solve after removing slivers and islands.
- Reopen every finalist in KiCad, refill, run independent DRC, re-extract final geometry, and bind results to its hash. Repeat with the surrounding host and nearby victim. Compare isolated, composed and monolithic results. Reject mismatched port order or stale board evidence.

## M8. Physical qualification

Design coupons during M1 and capture measurement plans before inspecting predictions. Reserve independent geometries and at least one complete layout for blind validation. Use four-wire DC measurements, de-embedded impedance and transfer measurements, and identical source, load and probe fixtures. Log instrument settings, bandwidth, ambient, lot, stack measurements and uncertainty.

| Holdout | Initial comparison target |
|---|---|
| Rotated traces, return spacing, via pair and plane discontinuity | 5% DC R and loop L, 10% meaningful C and mutual terms |
| Mounted capacitor network and loaded transfer | 5% resonance frequency and 3 dB significant transfer magnitude. Check phase and absolute victim voltage separately |
| Converter controls and optimized alternatives | 10% board loss and 5 °C temperature rise error. Check ripple and stress against declared limits including uncertainty |
| Ranking | Report pair counts, confidence intervals and reversals outside measurement uncertainty. A single winner pair cannot establish population accuracy |

Compare a human layout, current main and generated alternatives under the same constraints. Include real component spread and multiple specimens. Separate calibration data from blind runs. Record failure causes and repeat on new holdouts after recalibration. Numerical convergence alone grants no hardware qualification.

## M9. Adoption and experiment protocol

M0 → M1 → M2 → M3 establishes the direct reference. M4 and M5 may proceed independently after M3. M6 validates decisions before M7 expands geometry. M8 closes the physical evidence gap. M9 admits the qualified domain behind an opt-in switch with the previous engine available for comparison.

- Freeze control commits, board hashes, seeds, numerical budgets, hardware, thread counts and time limits before running comparisons. Follow [experiment tiers](../../topics/verification/experiment-tiers.md) and record runs through haslamres. Include synthesis, failed attempts, export and verification in the clock.
- Compare feasible designs per hour, peak memory, missed feasible members versus enumeration, hypervolume with a fixed reference point, and ranking reversals. Audit a random sample of screened-out designs. Distinguish solver failure from physical failure and job timeout.
- Publish a supported-domain manifest with unresolved risks. Expand to other converters only after passing the buck controls and measured holdouts. Preserve the existing production path when no qualified model applies and identify the method used in every report.

## Method references

- [FastImp](https://www.rle.mit.edu/cpg/documents/pub209.pdf) and [FastHenry](https://www.rle.mit.edu/cpg/publications/pub53.pdf) motivate competing interaction backends.
- [PRIMA](https://ieee-ceda.org/media/prima-passive-reduced-order-interconnect-macromodeling-algorithm) describes passive reduction of RLC multiports.
- [PEEC–BIM measurements](https://www.pes-publications.ee.ethz.ch/uploads/tx_ethpublications/03_3-D_Electromagnetic_Modeling_01.pdf) and [PowerSynth](https://ieeexplore.ieee.org/abstract/document/8466047) provide precedents for measurement-backed qualification.
- [Earlier field accuracy](field-solver-accuracy.md) and [window memory](cell-window-memory.md) provide project controls.
