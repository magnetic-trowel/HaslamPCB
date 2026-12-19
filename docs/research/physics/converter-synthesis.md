<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# M13–M18. General-purpose switching converter synthesis

**Proposed implementation plan.** Keep development in the physics submodule. The existing M12e buck remains a reproducible control. The next deliverable is one complete research handoff for a family of parts, followed by deterministic exploration of multiple converter implementations. No new runtime capability is implied by this plan.

**Model status.** Read the [post-M16b corrections](#post-m16b-model-corrections) before interpreting historical performance or thermal rankings.

## Division of responsibility

| Decision | Owner | Output |
|---|---|---|
| What must work, mandatory parts, constraints, priorities and permitted assumptions | Human, interpreted by LLM | Verbatim brief, traceable requirements, one grouped clarification if essential |
| Which orderable parts and application circuits deserve evaluation | LLM using catalog tools and original manufacturer evidence | A diverse candidate portfolio and supporting records in one submission |
| What data is needed, its units, dependencies, uncertainty and effect on verification | HaslamPCB | Complete project-specific [research request](converter-research-request.md) before research begins |
| Evidence acceptance | Deterministic checks plus independent engineering review where needed | Versioned facts, model validity domains, unresolved gaps |
| Which family, chip, switches, magnetics, passives, clock, control network, stack and geometry win | HaslamPCB | Feasible circuits, verified layouts, margins and Pareto frontier |
| How to explain the result and choose among trade-offs | LLM with the human | One recommendation with limitations, optional alternatives or filtered frontier |

A useful test is to disconnect the LLM after submission. The same packet should drive synthesis, repair, placement, routing, optimization, verification and export without a model call. A missing control model may prevent a stability claim. It must never silently enable ideal behavior. Return all remaining limitations together.

## Reuse the main workflow

Reviewed [main at 36c90d30](https://github.com/magnetic-trowel/HaslamPCB/tree/36c90d301f96befe785cc64ebdd13be60ee1d0e2). Its [stage table](https://github.com/magnetic-trowel/HaslamPCB/blob/36c90d301f96befe785cc64ebdd13be60ee1d0e2/README.md), [synth API](https://github.com/magnetic-trowel/HaslamPCB/blob/36c90d301f96befe785cc64ebdd13be60ee1d0e2/tools/research/llm-design/synth/README.md), [solar-small example](https://github.com/magnetic-trowel/HaslamPCB/tree/36c90d301f96befe785cc64ebdd13be60ee1d0e2/tools/research/llm-design/designs/solar-small) and [pipeline runner](https://github.com/magnetic-trowel/HaslamPCB/blob/36c90d301f96befe785cc64ebdd13be60ee1d0e2/tools/research/llm-design/synth/scripts/pipeline.py) are the compatibility target. Main starts with a design directory and explicit circuit code. The LLM or designer supplies part cards, circuit and intent. Here the LLM supplies the portfolio and the engine generates the circuit variants. Keep the existing human-authored route available.

1. Reuse main's part search, source capture, custom footprint verification and JLC reconciliation. Import reviewed `PartDef`, `PinDef`, ratings, footprint and source fields through an adapter. Retain additional device curves and validity metadata by stable part ID. Avoid loading arbitrary agent Python as evidence. Generate trusted Python from validated records, or use existing reviewed modules.
2. Compile each selected circuit into main-style `parts.py`, `design.py`, requirements, blocks, functional nets, calculations, unresolved questions and board constraints. Bind pad numbers to actual pins. Retain one source per fact, including assumptions. Emit candidate files only when needed. Avoid a directory per speculative combination.
3. Use [d.converter](https://github.com/magnetic-trowel/HaslamPCB/blob/36c90d301f96befe785cc64ebdd13be60ee1d0e2/tools/research/llm-design/synth/src/haslamsynth/converter.py) for representable cells. Map controller, topology, rails, declared operating envelope, transient peak, computed inductor current, frequency, efficiency evidence, feedback, junction limits and thermal paths. Write lower-level facts explicitly where needed. Generate hot loops from changing current paths and validated terminal roles. Preserve physical constraints and label recommendations separately. Avoid translating every datasheet proximity suggestion into a hard distance.
4. Cross-check the [main current model](https://github.com/magnetic-trowel/HaslamPCB/blob/36c90d301f96befe785cc64ebdd13be60ee1d0e2/haslam/src/haslam/physics/converter.py) in overlapping modes. Main's declaration supports a narrower set of families than its current calculations. A boost stage needs explicit inductor current. A missing clock can fall back to a class prior. Audit the emitted `<slug>.haslam_intent.json` against solved states. Never collapse multiple operating modes into an apparently universal typical value. Keep per-scenario results alongside the host summary. Surface default overshoot allowance and feedback targets as host policies, separate from human hard requirements.
5. Preserve main's build, board, preflight, size, layout, physics, warnings, independent review and fabrication gates. Replay finalists in a separate compatibility harness. Require schematic round-trip parity, correct footprint and net mappings, consistent intent, explicit routing policy, DRC and warning disposition. A provisional result stays provisional. No research output can mark those gates passed by itself.

## M13. Request once and compile evidence

### M13a. Contract and offline authoring kit

- [x] Add a sibling interface to [design12.py](../../../tools/research/buck/design12.py). Keep `haslam.design/1` stable. Commands are `converter request BRIEF --out JOB`, `converter check JOB`, `converter solve JOB` and `converter status JOB`. They never invoke an LLM. `request` emits the complete assignment, manifest, templates, relevant catalog entries and examples in one bundle. `check` reports every gap with the exact repair location in one pass.
- [x] Define versioned schemas for intent, ports, scenario constraints, candidates, applications, sources, tables and evidence review. Preserve original human wording and bind each extracted clause to a requirement ID, assumption, preference or gap. Validate contradictions across units, polarity, interval endpoints, power/current, correlated cases and mandatory devices. Do not impose a ripple, cost or temperature target by default.
- [x] Build the manifest from a registry shared by model consumers and intake. Each consumer declares input fields, applicability, units, allowed provenance, validity axes and affected outputs. Compute the union across possible architectures, including external drivers, compensation and alternate modes, before candidate names are known. Include every branch in the kit with conditional labels. Reference common records by digest. Prepopulate trusted data, exposing only unresolved entries for authoring. Do not require a preliminary chip list before issuing the full request.
- [x] Separate evidence owners. Humans decide product intent. Fabricators provide process envelopes. Measurement and review tasks stay explicit. The LLM locates and interprets available evidence. The engine derives circuit operating points, parasitics and admissible combinations. A genuinely absent datum is a valid research response. Collect all outstanding work in one report, with no automatic question per part.
- [x] Test a mixed integrated and discrete portfolio, a crossing-range request, an incomplete vendor record and an unsupported family. Instrument solver field reads. Fail a contract test if any external input read was undeclared, if a chip swap reveals a new mandatory question or if synthesis calls an LLM. Mutate each field in turn and check for a precise diagnostic or a documented fallback.

**M13a results.** See the [CLI and reproduction instructions](../../../tools/research/converter/README.md) and [machine-readable audit](converter-m13a-audit.json). The mixed submission contained the TPS62933DRLR and LM27402MH/NOPB research fixtures plus one deliberately incomplete regulator. The validator reported 100 unavailable fields and one pending model review for the latter. Both existing models were eligible. The audit exercised 77 declared adapter inputs. Removing each of the 177 research fields in its applicable scope produced a field-level diagnostic. The registry describes the union of possible authoring inputs. Those 177 fields are not all physical model parameters in use today.

With Python network calls and interactive input guarded, two replays took 13.10 and 12.34 seconds on this machine. Both returned identical reports and condition rows. The independently invoked M12 worker and nominal completion path regenerated the same tracks, vias and fabricated geometry and matched every compared metric exactly for six discrete networks and one integrated network. There were 60 operating points and 210 network-condition comparisons, with shared physics across configurations. The file audit found a dependency on the board header in banks5.kicad_pcb. The frozen library now carries the header, which eliminated that read in both replays.

The guard monitors Python calls and selected project data formats during replay after dependency imports. It allows KiCad as a child and does not inspect native traffic or establish OS-level isolation. This verifies the handoff for the two pinned paths. It does not validate the physics independently, prove that every human constraint can be recognized from prose or qualify arbitrary devices. The original M12 command remains available. A solver revision change invalidates older cached runs as before.

### M13b. Reviewed catalog and compatibility

- [x] Generalize [intake.py](../../../tools/research/buck/intake.py) and [review5.py](../../../tools/research/buck/review5.py). Key records by manufacturer, exact order code, package, source revision and model revision. Validate dimensions and unit conversions, pin uniqueness, footprint pads, absolute versus recommended ratings, curve coverage, duplicated losses, impossible values and conflicting evidence. Approval is external to the reply. Record which claims are permissible for screening, ranking and verification.
- [x] Compile application circuits as typed networks of functional terminals, fixed connections, switches, optional networks and configurable values. Check every pin mode, startup supply, return reference, sense pair and programmable range against cited rules. Admit new variants of supported families through data. A new control law or switch sequence requires an implementation and qualification.
- [x] Represent uncertainty per parameter and per predicted output. Allow bounded screening when defensible. Keep missing performance on a distinct unresolved list. An unbounded value cannot win by being treated as zero or eliminate a better evidenced candidate. Prevent extrapolation outside reviewed model support. Detect loss double counting across measured IC maps, device models and PCB parasitics. Separate commercial freshness from physics cache validity.
- [x] Reconstruct both existing buck implementations from cards. Compare netlists, pad numbering, modeled operating points, evidence gaps and BOM against the fixtures. Introduce a third supported-family controller without branching on its part number. Reject wrong suffixes, mismatched pads, stale approval and unqualified substitutions.

**Implemented for the two frozen application families.** The [offline library and usage guide](../../../tools/research/converter/README.md#optional-reviewed-library) covers three exact controllers, four companion parts and two fabrication capability snapshots. An LLM can look up a single record, reuse selected application references or return independent research. The [catalog](../../../tools/research/converter/catalog13.json) records the source, units, conditions and gaps. [Repository decisions](../../../tools/research/converter/reviews13.json) bind the modeled application to its device, source revision, companion records and solver revision. No packet can grant itself review. These initial decisions are assistant checks for research screening. No ranking, procurement, safety or release approval is implied.

The [compiler](../../../tools/research/converter/catalog13.py) binds functional terminals, optional modes and bridge ownership to the qualified M12 circuits. It rejects changes outside these two templates, including unsupported values, sense or return rewiring and unreviewed clock modes. A new supported variant can use a card and a review entry. Additional control laws, circuit generators and footprint types require further engineering. Cited operating limits, typical curves, stress ratings and unresolved outputs have different meanings. Only bounded inputs such as divider tolerance and oscillator limits can supply corresponding ranges. Keep unbounded predictions out of automatic elimination and selection. Older M12 stock snapshots are historical leads.

The [TI family sheet](https://www.ti.com/lit/ds/symlink/tps62932.pdf) covers both DRLR variants. The 2 A card uses its own minimum high-side peak and low-side valley trips. The 3 A part's recommended LC table cannot qualify the 2 A loop. The [LM27402 table](https://www.ti.com/lit/ds/symlink/lm27402.pdf) has an inconsistent frequency-setting resistor label around the 500 kHz row. The legacy endpoint sweep remains a sensitivity study. The [Coilcraft table](https://www.coilcraft.com/en-us/products/power/shielded-inductors/molded-inductor/xgl/xgl4030/) supplies typical DC bias data. The [JLCPCB](https://jlcpcb.com/capabilities/Capabilities?type=1) and [PCBWay](https://www.pcbway.com/capabilities.html) entries describe selected published capabilities. Reconfirm for the ordered process.

**Independent checks.** See [recorded results](converter-m13b-audit.json). The original M12 path and the compiled cards produced identical routes, geometry and compared operating metrics over 30 conditions each, including six discrete compensation variants. The portfolio audit additionally checks the BOM, pad numbers, net membership, coverage and current-limit arithmetic for three boards. In the fixed board study the minimum modeled current margin changed from 1.757 A to 0.529 A when using the 2 A controller. This difference reflects the device limits. The two integrated cards share nominal channel characteristics and proxy loss assumptions.

[SPICE comparison](../../../tools/research/converter/spice13.py) uses TI's [unencrypted SLUM808 model](https://www.ti.com/lit/zip/slum808), revision 1.00, with ngspice 41 in PSpice mode. The model stays external. Each 25 °C run uses a resistive 5 W nominal load, 5.178 μH effective inductance, 31.5 mΩ DCR and a 33.88 μF output bank with 1.085 mΩ ESR and 325 pH ESL. The harmonic solver retains its frequency-dependent passives, source network and prescribed PWM. The transient has an ideal input source and closed-loop macro-model. The comparison excludes PCB extraction. Measure ten complete cycles at 220 and 400 μs with uniform resampling, fourth-order 20 MHz voltage filtering and a 2.5 ns maximum transient step. Output voltage and clock are targets in the harmonic calculation. Their differences measure regulation and frequency offsets, not independent controller predictions.

| Input | Harmonic ripple | TI 20 MHz ripple | Ripple error | Peak current error | Current ripple error |
|---|---|---|---|---|---|
| 11 V | 6.107 mV | 6.278 mV | −2.73% | −0.042% | −0.255% |
| 13 V | 6.459 mV | 6.607 mV | −2.24% | −0.082% | −0.288% |
| 15 V | 6.688 mV | 6.899 mV | −3.05% | −0.082% | −0.349% |

Errors use the TI transient as the denominator. Earlier 220 μs measurements showed up to 14.41% ripple discrepancy during settling. At 400 μs, the largest remaining change between adjacent ten-cycle means was 0.1225 mV. The 11 V transient encountered a timestep failure at 406.102 μs, after the common measurement window. Both other runs reached the requested 440 μs. Keep the error and the preceding window when interpreting these numbers. Do not turn three observed discrepancies into tolerance bounds.

Remaining work includes validating the closed-loop dynamics, startup sequencing, loss and thermal models, sourcing support MPNs and production land patterns, extending templates beyond these exact application circuits, and qualifying vendor-specific stackups and process combinations. Recheck all source revisions before relying on these records for a build.

## M14. Remove the fixed design point

- [x] Compile a [typed buck problem](../../../tools/research/converter/problem14.py) and correlated cases from positive common-return source and load ports. Accept a rated current or power. Generate full-load endpoints and midpoint, deduplicate equal lines and retain requested partial loads. Carry the actual divider setpoint, current, source impedance and ambient into the electrical and thermal path. Record the switched network, contacts, process cases, objectives and scenario identity. Preserve the old entry points for regression.
- [x] Bind reviewed integrated and discrete applications. Select enable and feedback values, clock, magnetics and copper build. Screen CCM, dropout, enable bias, pulse width, effective capacitance, switch limits and magnetic coverage. Report exclusions and unavailable solutions. Preserve the existing external compensation sweep. Run KiCad connectivity and geometry checks and recompute copper fields and heat.
- [x] Run the original and four new [rail specifications](../../../tools/research/converter/rails14.json) through the same executable, including the 18–30 V to 5 V, 3 A holdout and a separate infeasible 6 A control. See the [reproduction commands](../../../tools/research/converter/README.md#step-down-synthesis) and [audit](converter-m14-audit.json).

### Results

Each completed application has ten component cases across two process builds in total, with three line voltages each. The solver ran 330 routed conditions. The table uses the 3 A integrated card for comparable sampled thermal and ripple extrema. Wall time covers all eligible cards per request including KiCad. One local run took 83.25 seconds in total, excluding packet preparation. Other processes were active during parts of the run.

| Input | Output | Cards | Seconds | Hottest °C | Worst ripple mV pp |
|---|---|---:|---:|---:|---:|
| 11–15 V | 3.32 V, 5 W | 3 | 20.60 | 108.01 | 93.74 |
| 18–30 V | 5 V, 3 A | 1 | 12.76 | 148.35 | 39.85 |
| 9–12 V | 2.5 V, 1.2 A | 3 | 28.18 | 77.81 | 74.99 |
| 12–16 V | 1.8 V, 1.5 A | 2 | 8.05 | 103.95 | 94.75 |
| 18–24 V | 5 V, 1.6 A | 2 | 13.67 | 140.54 | 99.03 |
| 18–30 V | 5 V, 6 A | 0 | blocked | — | — |

The two original control boards reproduced the reference routes and geometry. The largest absolute numerical delta was 7.11 × 10⁻¹⁵ °C. The audit permits 10⁻¹¹ absolute roundoff in per-axis comparisons. The discrete 2.5 V example realizes 2.506 V nominal with the selected resistor, and the ledger retains both the command and realized value. No user accuracy or ripple preference was inferred.

The industrial holdout rejects the 500 kHz stage on current margin. It grounds RT and uses 1.2 MHz, 105 kΩ over 20 kΩ, and a 3.3 μH XGL4030-332MEC. [TI Tables 8.5 and 10-2](https://www.ti.com/lit/ds/symlink/tps62932.pdf), [Coilcraft DC bias and resistance](https://www.coilcraft.com/en-us/products/power/shielded-inductors/molded-inductor/xgl/xgl4030/) and the [TDK input MLCC bias plot](https://product.tdk.com/info/en/documents/chara_sheet/CGA5L1X7R1H106K160AC.pdf) support these screening inputs. The 25, 35 and 50 V bias samples are approximate read-offs. Thinner copper trials exceeded the junction-resistance model range. The selected research stack has 70 μm foils and a 0.66 mm core, local ground fills and vias placed inside the overlap of both filled faces. KiCad refills the board before field extraction. The hottest sampled junction is within 1.65 °C of the model ceiling. There is no input overshoot allowance at 30 V. The 2 A card on the auxiliary rail has only 46 mA of modeled trip headroom. Treat both as marginal.

### Independent electrical comparison

[ngspice 41 harness](../../../tools/research/converter/spice14.py) uses the realized nominal network at 25 °C. Switched resistances, inductor DCR, effective L and C, a lumped series ESR/ESL and a resistive load are simulated for 900 μs. Duty comes from volt-second balance independently of the harmonic waveform. Measurements cover ten whole cycles with fourth-order 20 MHz voltage filtering. The 33 application and line comparisons include shared power stages. Maximum absolute differences were 0.175% peak current, 1.019% current ripple and 11.26% voltage ripple. At 30 V the last comparison is 5.303 versus 4.767 mV. A separate ramped-drive sensitivity with winding capacitance yielded 4.705 mV. Investigate the frequency-dependent passives and edge model. The 78 MHz board model limits the available harmonics. Comparing the corresponding harmonic counts with 512 on the unrouted stages changed ripple voltage by at most 0.104%.

The [TI SLUM808 controller](https://www.ti.com/lit/zip/slum808) ran independently on the TPS62932 at the line midpoints of the 2.5 V, 1.8 V and 5 V / 1.6 A designs. At 320 μs the largest absolute discrepancies were 0.207% peak current, 0.626% current ripple and 3.21% voltage ripple. Earlier measurements are retained for settling checks. The 3 A holdout has only the switched-stage comparison. The original TI comparison remains in [M13b](converter-m13b-audit.json). Neither SPICE setup includes the extracted routing or verifies board temperatures. Median warmed electrical evaluation was 1.42 ms. Median standalone switched transient including process overhead and measurement was 1.31 seconds. These are different workloads.

### Remaining work

- [ ] Extend synthesis beyond the two reviewed templates and their pad mappings. Search capacitor populations, switch variants, protection, sensing, bootstrap, compensation and damping jointly. Current selection uses the first compatible catalog stage. It makes no global optimality claim.
- [ ] Extend operating modes to discontinuous conduction, startup, arbitrary load laws and transients. The present path converts power to a nominal current at the command voltage. It uses a 45 mΩ, 5 nH source, 25 °C ambient and the inherited thermal boundary. Add user-defined cooling, component range correlations and direct loop validation. Reference and divider tolerances are reported as static bounds.
- [ ] Independently validate the complete routed broadband network, high-line switching losses, stability, heat transfer and 70 μm fabrication rules. Optimize the hot and low-headroom examples before considering a physical build.

## M14b. Evolutionary placement and routing

M14 retained the fixed layout per controller as an electrical regression and left the M12e search behind the original buck interface. The [converter command](../../../tools/research/converter/README.md#evolutionary-layout-search) now evolves every supported request by default. Pass --single to isolate the M14 regression. Each new topology should inherit search and exhaustive comparison as part of its acceptance tests.

- [x] Compile the request, supported catalog stages, physical pad maps, nets, choice, DRC inputs and operating cases once. Retain a fixed control per eligible controller. Reuse M12 placement, escape, routing, KiCad refill, field extraction and coupled thermal solves. Use the controller actually populated on each board for rankings.
- [x] Evolve diverse survivors, interleave independent placements and retain the full evaluation archive. Move components, reroute, vary trace widths and change pour extent. Vary stack where the application permits. Keep via centers clear of component lands on new ground pours. Reuse unchanged parent field entries and factor prefixes. Count distinct copper separately from controller assignments. Store the seed, ancestry, rejected trials and board hash.
- [x] Evaluate the stressed build first. Every row in this partial evaluation remains in the complete envelope. Adding rows can only increase or retain each maximum and decrease or retain each minimum. Neither build must be worst on every axis. Complete controls and per-controller stressed fronts first. Skip another viable board only if a completed feasible witness strictly beats all four physical bounds with M12 numerical guards and beats the efficiency bound. Preserve ties. Finish every unresolved candidate. Report loss and ripple, then add maximum temperature, then add minimum current headroom. Return the highest minimum efficiency and allow retrieval of other verified layouts.
- [x] Reimport every archived board including pruned candidates, check saved copper and KiCad DRC, discard parent state and reverse both line and component continuation. Recompute every sampled condition. Compare strict pair order, parent edits, extrema, constraint decisions and exact memberships with a separate exhaustive dominance implementation. Cross-check representatives with dense QR, a separate thermal assembly and cold iteration.

### M14b evidence

The [audit](converter-m14b-audit.json) and [candidate ledger](converter-m14b-ledger.csv) cover two independent requests. The study used seed 2148800, 80 initial attempts per rail and six base trace widths from 0.55 to 1.05 mm. Generation zero includes the old controls. Both winners have parents. The first is a placement mutation and the second a trace edit.

| Sample | 18–30 V to 5 V at 3 A | 12–16 V to 1.8 V at 1.5 A |
|---|---:|---:|
| Attempts / failed / duplicate applications | 321 / 117 / 4 | 223 / 19 / 2 |
| Distinct placements / copper / applications | 153 / 200 / 200 | 168 / 201 / 202 |
| Mutation generations / successful parent edits | 6 / 157 | 4 / 112 |
| Full evaluations / nominal solves avoided | 38 / 162 | 177 / 25 |
| Exhaustive points / matched search points | 6,000 / 4,056 | 6,060 / 5,760 |
| Power / thermal / protection front sizes | 14 / 26 / 28 | 6 / 7 / 128 |
| Missing / spurious members after completion | 0 / 0 | 0 / 0 |
| Screen alone, missed / extra power members | 4 / 1 | 0 / 1 |
| Reversed ripple pairs / strict pairs on screen | 31 / 19,900 | 17 / 20,300 |
| Reversed parent edit directions on ripple | 1 / 157 | 4 / 112 |
| Minimum efficiency, fixed control | 86.459% | 76.871% |
| Minimum efficiency, best initial layout | 87.538% | 86.951% |
| Minimum efficiency, best on control foil | 87.607% | 83.759% |
| Minimum efficiency, evolved winner | 87.607% | 87.113% |
| Winner / controller | b00239 / TPS62933 | b00222 / TPS62932 |
| Worst loss / ripple peak to peak | 2.122 W / 15.10 mV | 0.3994 W / 7.55 mV |
| Hottest modeled point / minimum current headroom | 128.32 °C / 0.233 A | 47.88 °C / 0.739 A |

The industrial case used 70 µm throughout. The other case included 92 thin, 46 standard and 64 heavy applications. Both efficiency winners used 70 µm. The core winner trades away headroom relative to the TPS62933. Its larger four-axis front limits pruning. Two control applications share copper on this request. Strict comparisons exclude ties. The stress screen preserved every strict loss, temperature and headroom direction. Completed rankings preserved every strict direction on all four axes. Parent comparisons measure whether predicted improvement or regression agreed with the exhaustive control.

Replaying all 402 archived applications covered 30 conditions each. Across 9,816 shared samples the largest absolute differences were 5.46e-11 W loss, 2.33e-12 V ripple, 2.52e-9 °C peak temperature and 2.35e-12 A headroom. All matched constraint decisions agreed. Four dense QR controls covered both winners and one original layout per rail, 120 conditions in total. Maximum differences against the rebuilt field path were 3.56e-8 W, 1.25e-9 V, 3.17e-5 °C and 4.07e-9 A. This checks numerical consistency within the same physical models. The SPICE checks above concern M14 reference circuits. No new hardware or vendor accuracy bound follows.

The rejected designs include 57 outside resistance curves, 37 over the stressed workspace limit, 37 triangulation failures, four nonpositive diffusion modes and one invalid magnetic integral. These remain unknowns outside the audited population. Nominal completion can retry an unstable diffusion discretization with smaller elements, or recenter the whole board for a triangulation degeneracy without changing relative geometry. All archived applications completed exhaustive replay.

### Timing

| Summed solver worker seconds | 5 V | 1.8 V |
|---|---:|---:|
| Stressed screening | 2,499 | 2,072 |
| Selective completion | 716 | 1,123 |
| Exhaustive control | 5,533 | 2,997 |
| Direct / search | 1.72× | 0.94× |
| Placement and routing on retained candidates | 5,230 | 3,636 |
| Additional failed attempt time | 2,033 | 449 |

The elapsed worker sums compare identical archived applications and exclude KiCad from the solver ratios. They include cache I/O and varying contention. The 1.8 V search took about 7% more solver time despite reducing the point count. The runs overlapped, the industrial seed run resumed after interruption and worker counts differed. These ratios do not measure end-to-end wall speedup. Mean unchanged mesh face fractions on edits were 37.6% and 32.9%.

A separate serial comparison alternated which solver ran first on each saved board. For each rail it included a control and the first skipped and completed move and trace edit. Industrial took 35.23 s against 43.76 s exhaustive (1.24×). Core took 16.93 s against 20.64 s (1.22×). This deliberately balanced ten-board sample overrepresents skipped core boards. Parent setup, routing and compilation were excluded. Use the population measurements above to see the actual skip mix.

### Follow-up

- [ ] Expand joint BOM exploration beyond the first supported stage per controller. Add genuinely different netlists, placement envelopes and boards. Preserve the two holdouts as layout regressions. Diversity within these templates does not measure arbitrary topology coverage.
- [ ] Refine field integration for pathological slivers. A nonpositive nominal diffusion mode triggers a finer 1.25 mm maximum span in place of 1.5 mm. An oversized nominal mesh can retry with a 6 GiB workspace. Never clip eigenvalues. Log and investigate failures outside model coverage and account for selection bias from unsolved geometries.
- [ ] Bound parent cache storage, reduce external KiCad startup costs and compare independent runs at fixed wall budgets. Calibrate uncertainty before interpreting small gains, especially high-line heating. No sampled-front result certifies an optimum over unseen geometries or production readiness.

## M15. Prove topology independence

- [x] M15a. Add diode boost, synchronous boost and noninverting four-switch CCM power stages to the converter interface, placement, routing, copper extraction, heat analysis and evolutionary search. Preserve M14b buck applications and compare all three new families against independently netlisted circuits.
- [x] M15b. Implement controller land patterns, compensation, averaged startup, broadband copper loss and iterated thermal feedback. Replay raw and operating fronts.
- [x] M15c. Add incremental route reuse, power reinforcement and paired yield and resistance controls.
- [x] M15d. Drive four-switch placement and power distribution from broadband current density and audit operating extrema.
- [x] M15e. Recover routing failures, evolve connected ground spreaders and compare bounded adaptive meshes.
- [x] M15f. Check positive energy before whitening and correct strong coplanar mutual interactions.
- [x] M15g. Add AC refinement, local cache reuse and direct verification of uncertain comparisons.
- [ ] Qualify support components, dispersed banks, paste, thermal vias and package parasitics. Close the broadband voltage feedback loop and calibrate switching losses.
- [ ] Validate actual startup, DCM, light load, dropout, protection, controller transitions, hysteresis, stability and reverse current. Compare overlapping architectures at fixed budget.
- [ ] Add inverting buck-boost, SEPIC and Ćuk, then multiphase and bidirectional variants, constant-current outputs and cascaded rails. Preserve signed voltages, multiple energy storage elements, shared impedances, interleaving, input filters and cross-stage stability. Qualify each region separately.

### M15a implementation and evidence

The [reproduction commands](../../../tools/research/converter/README.md#boost-and-buck-boost-synthesis), [audit](converter-m15-audit.json) and [layout ledger](converter-m15-ledger.csv) cover two fresh requests. Results apply to **reference power stages only**. U1 is a six-terminal abstraction. The layout does not implement a supplier package. No fabrication or efficiency guarantee follows.

The catalog binds [TI TPS61088](https://www.ti.com/lit/ds/symlink/tps61088.pdf), [TI TPS55340](https://www.ti.com/lit/ds/symlink/tps55340.pdf) and [ADI LTC3119](https://www.analog.com/media/en/technical-documentation/data-sheets/3119fb.pdf) operating limits, reference voltages and typical switch resistances to cited conditions. Additional screening leads and uncertain identifiers are separated from runnable models. [TI TPS61023](https://www.ti.com/product/TPS61023) is a boost device with pass-through. A pass-through path does not establish regulated step-down capability. Chargers, LED drivers, bridges, gate drivers and audio amplifiers retain their actual functions.

The compiler varies 400/600 kHz, 10/15 µH and 22/47 µF effective output capacitance with a 22 µF input capacitor. Component and switching assumptions are explicit in input.json. The stage has common returns and regulated positive, rated-current loads. Scheduled high-side states a and b give the ideal inductor drive a Vin − b Vout. A boost stage keeps a high. A buck interval keeps b high. When the single-bridge solution violates pulse limits near unity, the four-switch solver tries a three-interval charge, through and discharge sequence. Piecewise affine propagation imposes periodic inductor current and both capacitor voltages. A duty root enforces mean terminal voltage. This is ideal regulation with an illustrative switching policy. Reject solutions outside the CCM, pulse and current domain.

The geometry adapter reuses the M12 placer, escape and maze routing, KiCad checks and real saved fills. Five balanced copper drives represent supply, load, switched input, switched output and fixed inductor paths. A shared DC mixed finite-element solve yields the multiport resistance and spatial heat. Project the magnetostatic kernel at those currents. Include fixed-path inductance in the winding and use current differences across events for a dissipated commutation-energy estimate. Shared resistance enters the switched equations. Capacitor ESR, winding resistance, switch conduction and a piecewise-linear external diode are included. The edge estimate and heat are postprocessed. Source resistance affects the operating point and its dissipation is excluded from board efficiency. The thermal FEM uses the actual two copper layers, contacts, plated vias, 25 °C ambient and 40 W/m²K convection. Stress increases winding, switch, diode slope, ESR and copper resistances 25% and reduces both capacitances 20%. These correlated examples do not bound process or temperature uncertainty. Nominal and stressed comparisons omit feedback load, switching-control consumption and core loss.

The search evolves parents selected by Pareto depth and crowding, adds independent placements, changes passive options within each controller and reroutes children. Width, stack and pour choices vary. The archive screens stressed conditions first and reuses M14b numerical guards for strict domination, including an explicit efficiency test. The existing buck search retains its broadband and incremental field paths. This adapter rebuilds each geometry. A reference run takes no saved scores or designs.

| Experiment | Boost, 5–9 V to 12 V at 1 A | Four-switch, 8–16 V to 12 V at 2 A |
|---|---:|---:|
| Attempts / distinct placements / parent edits | 201 / 200 / 92 | 203 / 200 / 92 |
| Controller populations | 138 synchronous, 62 diode | 200 four-switch |
| Stage combinations / foil stacks | 16 / 3 | 8 / 3 |
| Front pour GND / VIN / OUT / none | 50 / 45 / 40 / 65 | 50 / 47 / 40 / 63 |
| Search points / exhaustive points | 918 / 1,200 | 2,184 / 2,800 |
| Skipped nominal builds | 94 | 88 |
| Loss-ripple / thermal / protection front sizes | 5 / 10 / 19 | 4 / 9 / 17 |
| Missed / spurious across all views | 0 / 0 | 0 / 0 |
| Best seed / final minimum efficiency | 96.010% / 96.016% | 93.976% / 94.064% |
| Winner / template | b00097 / TPS61088 | b00190 / LTC3119 |
| Worst loss / peak-to-peak ripple | 0.498 W / 56.30 mV | 1.515 W / 65.10 mV |
| Peak modeled temperature | 47.63 °C | 90.06 °C |
| Search wall seconds, four workers | 162.6 | 341.1 |
| Aggregate search / direct solver worker seconds | 307 / 603 | 529 / 642 |
| Serial search / direct, 8 boards × 3 rounds | 18.78 / 19.46 s | 22.99 / 24.34 s |

Ten preferred widths from 0.35 through 2.4 mm and 0.2 mm escapes occurred on each rail. Both winners used 2 mm preferred width, 70 µm copper, 400 kHz and 10 µH. The boost winner used ground fill and the bridge used an output pour. One boost attempt failed the thermal topology check. One bridge exceeded workspace and two failed DRC/connectivity. All four were excluded from both archives. The study samples one template per family and one random seed. Neither front membership nor minimum efficiency is certified outside the evaluated set.

The direct control reimports board files, checks the copper and DRC, solves electrode pairs individually, reverses line and stress order and uses direct matrix exponentials at quadrature points. A separate exhaustive ranking checks witnesses, objective extrema and all fronts. All 19,900 strict pairs per rail on each axis and all 184 parent edits agreed in direction. The stressed screen already found the same sets in this experiment. Maximum matched errors were below 3e-13 W, 1.1e-14 V ripple and 6e-12 °C. This is numerical agreement within shared assumptions.

The independent ngspice deck realizes the five-port with current sensing and dependent voltage sources, separate switches, a forward drop for the CCM rectifier and a constant-current load. It uses the extracted network, duty and periodic starting point. Compare the fourth cycle. One sample per board cycles through line and stress, with the maximum step set to one period divided by 768. Across 400 decks the maximum discrepancies were 0.325 µV mean output, 0.206 µV ripple, 2.10 µA peak current and 27.1 µW conduction loss. All 3,234 boost and 1,330 bridge like-condition pairs agreed on conduction loss, ripple and peak direction. Additional 2,048-step checks covered all conditions on both winners and a diode example. SPICE does not verify the extraction itself, edge-loss estimate, controller, thermal model or entire front. The full four-switch replay included 1,533 boost, 677 crossing and 590 buck points.

Population timings were collected under variable concurrent load. The three-round serial benchmark alternated search and direct order on the first retained and skipped examples per pour category. It excludes routing and initial compilation. The solver gains were 1.04× and 1.06×. The switching calculations alone took 0.62 vs 0.81 s and 1.78 vs 2.23 s. Geometry, KiCad and heat dominate. Prioritize incremental field and thermal updates and repeat at matched wall budgets.

### M15b. Controller packages and electrothermal feedback

The default step-up and crossing search now uses [package-specific circuits](../../../tools/research/converter/package15b.py). The [commands](../../../tools/research/converter/README.md#boost-and-buck-boost-synthesis), [numerical audit](converter-m15b-audit.json) and [per-layout ledger](converter-m15b-ledger.csv) cover the same full-load specifications as M15a. Each application digest binds the package, pin functions and nets, power terminals, land geometry and control assumptions. Regenerate stale reference-stage packets. These are research designs with release disabled.

| Controller | Copper and support network | Averaged control inputs |
| --- | --- | --- |
| [TPS61088RHLR](https://www.ti.com/lit/ds/symlink/tps61088.pdf) | [RHL0020A](https://www.ti.com/lit/ml/qfnd077n/qfnd077n.pdf), 20 leads, composite PGND paddle, PWM strap, boot, bias, current limit and FSW to SW | 190 uS, effective 12.5 A/V, 22 nF charged at 5 uA. Flag effective inductance above 10 uH and estimated U1 above 125 deg C. |
| [TPS55340PWP](https://www.ti.com/lit/ds/symlink/tps55340.pdf) | PWP0014K, 14 leads and exposed ground, external rectifier, SYNC low, frequency resistor | 360 uS, simplified 15 mohm sense conversion, 22 nF charged at 6 uA to 1.8 V to release current clamp. U1 limit 150 deg C. |
| [LTC3119EFE](https://www.analog.com/media/en/technical-documentation/data-sheets/3119fb.pdf) | FE 28 leads and exposed ground, two bootstrap loops, SVCC, MPPC disabled, PWM high, RUN divider and PGOOD pull-up | 120 uS, effective 10.8 A/V, 6 ms reference ramp. E-grade operating limit 125 deg C. |

Controller lands follow the manufacturer drawings with rectangular approximations. Repeated contacts share a package node. The field solve determines their current distribution. The board check matches each rectangle including the paddle extensions, refills pours and rejects opens or DRC violations other than library lookup warnings. The shared passive footprints and values are provisional. A purchasable support BOM, package inductance, paste apertures, mask, thermal vias, assembly, divider loading and noise-sensitive routing still require review.

**Control model.** The compiler sizes a Type II series RC and parallel capacitor for each output filter. The initial crossover target is the lower of one twentieth of switching frequency and one sixth of the estimated worst boost right-half-plane zero. This tuning heuristic imposes no ripple or margin preference on the objective axes. The loop estimate includes the load, an inner pole at one fifth of switching frequency, the boost zero and a loss-equivalent drop. The crossing case approximates boost dynamics. Charge is integrated through the same compensation branches during startup. A boosted output starts at pass-through equilibrium, a four-switch output at zero. Report peak averaged current and voltage, 90% rise time and error after two soft-start periods into a resistor drawing rated current at target voltage. The switched steady state retains its constant current load. Startup uses the search current bound including the choke limit. It excludes initial plug-in inrush, detailed UVLO, cycle-by-cycle protection, subharmonic effects and proprietary control transitions. The averaged current clamp and inner gains need hardware or supplier-model correlation.

**Field model.** Integrate each affine switching interval against complex exponentials through 64 MHz. A sinc window models the assumed 8 ns edge. Replace harmonic DC heating with spatially resolved circulating-current losses, including a symmetric slab skin correction for each conductor thickness. Iterate loss-weighted copper, winding and switch resistance against the thermal mesh to a 0.002 deg C update residual. The AC increment enters the loss budget and thermal feedback. The instantaneous PWM equations use the static resistance matrix and series path inductance. The broadband model does not directly solve harmonic voltage drops or ringing in that waveform. The energy residual refers to conduction before edge and AC corrections. Absolute temperatures depend on the assumed 40 W/m^2K cooling, 25 deg C ambient, lumped component contacts and linear temperature coefficients. Frequency-dependent component losses, asymmetric through-thickness crowding, RF propagation and thermal calibration remain open.

**Verification protocol.** Evolution uses eight projection shifts and stress-first screening. Replay every distinct solved board from saved copper with every circulation mode, direct matrix exponentials, reversed scenario order and both resistance/capacitance conditions. The independent enumerator compares two, three and four axes in order of loss, ripple, peak temperature and current headroom. It repeats the comparison after screening application limits, missing startup and nonpositive or ambiguous loop margins. Any skip must have an in-domain completed dominator or the optimizer completes its missing cases. Raw results retain invalid trials for diagnostics. A preserved front applies only to this finite solved population. Failed routes, field errors and missing steady-state solutions are outside it.

The ngspice PWM decks independently wire the hot resistance matrix and duty with ideal switches. One stratified case per board checks the switched model. Denser runs cover all conditions on the recommendations and a diode example. Separate transconductance and RC decks check averaged startup and AC response at stressed line endpoints and unity where applicable. Gaussian Fourier integration, port power and a separate slab expression check selected heating calculations. These comparisons share input parameters. They establish numerical consistency without validating actual transistor timing, EMI, cooling or stability in hardware.

#### M15b results

| Full-load request | Solved / attempted | Direct points | Matched points | Within modeled limits | Certified skips | Raw front sizes | Operating front sizes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 5-9 V to 12 V, 1 A | 121 / 140 | 726 | 549 | 83 | 54 | 5/5/6 | 5/5/5 |
| 8-16 V to 12 V, 2 A | 122 / 249 | 1708 | 1036 | 25 | 96 | 1/1/5 | 1/1/4 |

The boost study includes 84 synchronous and 37 diode stages. We deliberately retain 37 synchronous trials above 10 uH to check rejection and witness recovery. The normal request path excludes these before routing. Five pruned trials required additional nominal solves when their original witnesses failed application checks. The bridge trials include 86 unrouted attempts and 33 without a regulated duty solution. The audit records all failure classes. Investigate the 11 nonpositive diffusion time failures before broadening the model.

| Maximum reduced versus direct difference | Loss (uW) | Ripple (uV) | Hotspot (K) | Headroom (uA) |
| --- | ---: | ---: | ---: | ---: |
| Boost | 0.427 | 0.0177 | 0.000102 | 0.0618 |
| Four-switch | 1.99 | 0.00758 | 0.000109 | 0.231 |

| Maximum stratified ngspice difference | Conduction (uW) | Ripple (uV) | Peak current (uA) |
| --- | ---: | ---: | ---: |
| Boost | 12.1 | 0.171 | 1.45 |
| Four-switch | 21.1 | 0.161 | 1.98 |

All 14,641 within-request pairs (7,260 boost and 7,381 bridge) and all 156 parent-child changes agreed in direction on each of the four axes. Each raw and operating frontier matched exhaustive dominance checks without omissions or extras. Stratified ngspice preserved all 1,632 comparable same-line, same-stress orderings for conduction loss, ripple and peak current. The three selected controllers also ran at 2,048 steps per period for all line and stress cases.

The separate averaged ngspice checks on seven stressed cases agreed within 0.056 Hz on crossover, 0.0011 degrees on phase margin, 1.5 mA on peak startup current and 0.31 us on 90% rise. Doubling the conductor bandwidth from 32 to 64 MHz changed those cases by at most 0.234 mW and 0.004 K. The independent power integration matched the 64 MHz AC correction within 5e-16 W. This checks internal consistency over the retained band. Extending to 128 MHz triggered the electrical-size guard on this board geometry. Use a distributed solver to extend the band. Halving the startup timestep across all direct cases shifted peak current by at most 17 uA and rise time by 0.253 us. Estimated U1 temperature exceeded the operating limit on one boost and 97 bridge layouts. These out-of-range estimates indicate a need for redesign or a better cooling model. Do not extrapolate absolute temperatures there.

The boost operating efficiency leader b00116 uses TPS61088RHLR, 400 kHz, 10 uH, 22 uF, heavy copper and a 2.4 mm preferred width. It estimates 95.22% minimum efficiency, 159.8 mV maximum ripple and 46.3 deg C peak. The bridge leader b00139 uses LTC3119EFE, 600 kHz, 10 uH, 47 uF, heavy copper and 0.8 mm preferred width. It estimates 90.28%, 50.7 mV and 98.8 deg C respectively. The controller, filter, copper and assigned cooling all affect these predictions.

Two serial rounds alternated solve order on the first completed and pruned example for each device. Reduced versus full extraction plus solution took 36.77 versus 62.48 s for boost and 16.10 versus 37.08 s for four-switch, or 1.70x and 2.30x faster. This includes scenario pruning and excludes warmup, placement, routing, DRC, control diagnostics and export. Evolution took 202 and 980 s wall time on four workers. Operating checks and export took another 29 and 7 s. Concurrent validation affected throughput. No end-to-end speedup against the old six-terminal abstraction is implied.

### M15c. Routing yield, copper and local edits

The question here is whether a new layout or a small edit can be routed reliably and scored without losing useful trade-offs. The [commands](../../../tools/research/converter/README.md#m15c-routing-controls), [audit](converter-m15c-audit.json) and [layout ledger](converter-m15c-ledger.csv) separate those tests.

**Prior work and design choices**

- HaslamPCB's [closing study](../routing/haslam-closing-open-connections.md) and [BGA window repair](../routing/bga-window-repair.md) document how promising results on a single route can reverse in paired trials. Measure the same placements including failures. Retain a working route and keep full rerouting available when incremental repair gets stuck.
- [SPROUT](https://www.hajim.rochester.edu/ece/sites/friedman/papers/DAC_22.pdf) separates connecting power terminals from growing conductor regions. The adaptation here uses two-layer orthogonal tracks. Reserve room for wide paths during search but defer assigning metal until all nets connect. Expand the long trunks first. Check clearance per 0.1 mm edge against other nets, both sides of vias, actual lands and all previously grown segments. Combine consecutive widths to limit polygon complexity. The router still supports routed zones and explicit width limits.
- [AIR](https://csuncle.com/uploads/aspdac2020/pdf/p338_5C-2.pdf) and [VPR](https://docs.verilogtorouting.org/en/latest/vpr/command_line_usage/) reuse legal route structures. Here a local edit invalidates the nets of every moved component. A change of package pads, escapes or pin mapping invalidates the entire cache. Check retained tracks and holes against current obstacles, regenerate fanout, reroute affected trees, recompute widths and refill pours. Every accepted board goes back through KiCad and the electrical and thermal meshes. The earlier [M12e](buck-engine.md#m12e-placement-routing-and-saved-geometry) priority queue remains in use.
- For a fresh start the public solver first tries M15b. A successful original tree supplies centerlines for later edits. A failed placement gets another chance using thin routes, signal and power via costs, power-terminal ordering and different escape reservations. This costs extra time on hard placements. On a local move, try retained trees first and abandon them if a new connection fails.
- After evolution, make a width-only child from every distinct finalist on the raw or operating protection fronts. Keep the same pads, centerlines, via locations, layers, zones and stack. Extend only where clearance permits, up to the maximum requested width, preserving all existing segment widths. Reject stale board hashes and off-grid or non-Manhattan tracks. Refill the zones and repeat the field, temperature and control calculations before ranking. Keep the original as an alternative. The lower-resistance variant need not win on every axis.

**Measurements and limits**

The fixed-placement experiment starts with 100 fresh placements per request, seed 915300 and stride 101, alternating execution order. The two individual routes use identical parts, coordinates, trace preference, stack and pour request. Count KiCad connectivity and DRC separately from mesh and regulation success. The two-router yield is the union of the paired outcomes. Its time estimate charges both trials whenever M15b failed. The test also compares a fresh maze search with incremental repair of the same local edit. These times include tree search and widening only. They exclude KiCad, field extraction and simulation. Different legal routes can result. The separate cold replay checks geometry, DRC and rankings for actual evolved boards.

A second experiment revisits the 243 M15b layouts. This stricter reinforcement control even keeps the original preferred width as a ceiling. Compare against the saved unreduced field matrices by solving the new geometry with an independent sparse mixed DC system. Report equivalent resistance as copper dissipation per squared output amp at minimum line, lossless CCM duty and zero inductor ripple. Include both switching intervals and coupled returns. This diagnostic isolates geometry. Actual losses, ripple, temperature and current headroom still determine the fronts.

For the population experiment force the new router on every seed to stress its incremental path. This is a controlled variant of the public portfolio. The boost search excludes the M15b out-of-domain inductors before placement. Rebuild each solved board from disk with all circulation modes and reversed operating points. Compare all pairs within each request and all parent-child changes. Independently enumerate the raw and operating fronts. These tests establish preservation among the finite solved layouts. No claim extends to rejected boards, unvisited topologies or absolute hardware accuracy.

#### M15c results against 9977f3f9

| Same-placement trials | Boost | Four-switch |
| --- | ---: | ---: |
| Earlier router, connected / 100 | 90 | 27 |
| New router alone, connected / 100 | 96 | 81 |
| Original followed by fallback, connected / 100 | 99 | 85 |
| Estimated time for all starts vs earlier router | 1.19x | 3.39x |
| Local edits attempted after new route | 96 | 81 |
| Solved by both maze searches | 96 | 76 |
| Matched fresh vs incremental maze time | 55.29 vs 31.52 s | 78.71 vs 30.17 s |
| Speedup on those edits | 1.75x | 2.61x |
| Median trees kept on a matched edit | 7 | 9 |

The [boost trials](converter-m15c-boost-trials.jsonl) and [bridge trials](converter-m15c-crossing-trials.jsonl) include failures. The new router alone produced a median **increase** in resistance of 10.6% and 7.8% on the 87 and 22 placements with two DC solutions after seam recovery. This is why the portfolio preserves legal starting routes. Initial routing costs more, especially where the earlier router abandoned the placement. Wall times include competing jobs and cold compilation. The timing gain is specific to local edits. Recheck on a dedicated machine before setting search budgets.

| Same-ceiling widening | Boost | Four-switch |
| --- | ---: | ---: |
| Prior layouts attempted | 121 | 122 |
| DRC rejected | 1 | 16 |
| Unresolved mesh after retry | 0 | 1 |
| Resistance decreased / compared | 119 / 120 | 105 / 105 |
| Median paired reduction | 3.81% | 7.32% |
| Reduction in summed resistance | 7.36% | 9.14% |

One boost estimate rose by 0.15%. The simplified conductor contours, remeshing and zone refill preclude assuming monotone improvement. On the prior boost leader b00116, resistance dropped from 81.98 to 59.56 milliohms, minimum efficiency rose from 95.22% to 95.57%, ripple fell from 159.8 to 126.0 mV and peak temperature fell from 46.3 to 43.9 deg C on full replay. The attempted change to the prior bridge leader b00139 failed DRC. Do not use the modified board.

| New-router population | Boost | Four-switch |
| --- | ---: | ---: |
| Solved layouts / attempts including finalists | 108 / 123 | 110 / 228 |
| Distinct placements | 105 | 106 |
| Boards with local pours | 59 | 50 |
| Direct cases / cases compared with reduced solver | 648 / 504 | 1540 / 1120 |
| Operating candidates on cold replay | 104 | 13 |
| Raw and operating front sizes, two / three / four axes | 3 / 3 / 3 | 1 / 3 / 4 |
| Same directions per axis | 5778 / 5778 | 5995 / 5995 |
| Parent-child directions per axis | 62 / 62 | 98 / 98 |
| Maximum absolute loss error | 1.72 uW | 1.45 uW |
| Maximum absolute ripple error | 0.101 uV | 0.024 uV |
| Maximum hotspot error | 0.000105 K | 0.000172 K |

No missed or extra frontier members in either comparison. The seven added width variants reduced the best modeled loss from 0.711 to 0.685 W and 2.765 to 2.654 W in this population. Neither new-router-only efficiency leader beats the best historical M15b layout. There are fewer new trials and a different candidate set. An additional ngspice transient per solved layout preserved 1,296 comparable same-condition pair directions on each of conduction loss, ripple and peak current. Maximum discrepancy across that sample was 24.9 uW, 0.164 uV and 2.04 uA respectively. These transients use the same extracted networks and duty. They do not independently verify electromagnetic extraction, controller behavior or physical temperatures.

**Limits and next work.** Only 13 of 110 bridge designs met the modeled operating checks. Most exceeded estimated controller temperature limits. The new-router population deliberately retains the original mesher's exclusions for reproducibility, including 59 triangulation failures. The default portfolio adds a retry for an invalid subdivided seam only after triangulation fails. Require a single polygon plus zero-area linework, agreement with the original area and an independent polygon cleanup, then check mesh coverage. This recovered 44 of 45 such DC failures in the paired study and 46 of 47 in the widening study. The full-population conclusions exclude those retries. Small default solve and replay jobs checked the combined path. Follow up with matched wall budgets, lower full-field memory, feedback from current density into spacing and placement, and a larger validation of the combined portfolio.

### M15d. Current density and buck-boost thermals

For the packaged four-switch stage the [placement and routing policy](../../../tools/research/converter/density15d.py) consumes circuit ports, land geometry and the parent's solved heating. The ordinary converter solve uses it automatically. The other boost families retain the M15c portfolio. The [study](../../../tools/research/converter/README.md#m15d-current-density-study) produces both extremes from saved boards without a person choosing parts, placing components or editing copper.

1. Estimate branch mean-square currents from ideal CCM state fractions at each line voltage. Sum incident branch burdens by net. This is a placement heuristic. The solve retains coupled, balanced drives and waveform harmonics.
2. Orient the external terminals toward the corresponding sides of the controller. Search legal sites for the filter capacitors and choke with current-weighted pad and escape distances. Let the normal placer complete the support circuit.
3. Align return stitches with the exposed pad exit and reserve a continuous back-layer route. Add extra exits where the pad and obstacles allow. Vary trace width and ground pour extent, check refill continuity, and reject connectivity or clearance faults. With pours disabled use a track. On local edits retain unaffected legal trees and rebuild the return.
4. At the hottest solved corner convert each copper element's broadband loss to a dissipation-equivalent RMS volume density, `sqrt(P / (rho * volume))`. This includes losses from current redistribution and the slab correction. It cannot resolve the peak microscopic surface current. Record the loss centroid and power-weighted median density per net. Redistribute a second equal budget of routing weights in proportion to net watts times squared median density. This avoids letting a single mesh singularity set routing priorities.
5. Use these weights for subsequent placements, routing priority, width exploration and growth priority. Preserve fresh seeds, local mutations and all non-dominated alternatives. Re-evaluate legal width-only variants of raw and operating finalists. Export the highest minimum efficiency and lowest maximum temperature among layouts passing modeled operating checks. They can coincide.

#### M15d validation

[Audit](converter-m15d-audit.json) · [layout ledger](converter-m15d-ledger.csv) · [paired rebuilds](converter-m15d-pairs.json)

The comparison uses the M15c four-switch request, 8–16 V in, 12 V at 2 A out. Seven input voltages and two resistance multipliers give fourteen cases per board. Ambient is 25 °C. The 125 °C controller operating limit applies to U1. The thermal objective takes the maximum over PCB and component nodes. Eligibility also checks package limits, averaged startup and modeled loop response. No preference threshold on ripple is imposed.

The direct process reopens KiCad files, checks hashes, parts and connectivity, retains every circulation mode, integrates the switched system independently and reverses case order. Recompute all domination witnesses, all pairs and parent-child directions, and brute-force all three fronts before and after operating exclusions. The ngspice checks use one rotating line and stress case per board and the same extracted circuit, duty and temperature factors. They test conduction, ripple and peak current. They cannot validate the electromagnetic model, broadband heating, closed-loop dynamics or physical temperatures.

The search took 1,233 s plus final publication while other studies ran. It made 291 attempts and kept 204 different copper layouts at 202 placements. There were 115 ground pours and 89 track-only returns. Widths ran from 0.2 to 2.4 mm including escapes. Of the solved layouts, 157 used heavy foil, 45 standard and 2 thin. The study spans one controller family. This is a finite search on a fixed outline with movable edge connectors.

| Direct replay | Result |
| --- | ---: |
| Line and stress evaluations | 2,856 |
| Cases also run in search | 2,037 |
| Certified nominal skips | 117 boards |
| Maximum matched loss discrepancy | 0.643 µW |
| Maximum matched ripple discrepancy | 0.00553 µV |
| Maximum matched peak temperature discrepancy | 0.000088 °C |
| Same direction on each objective | 20,706 / 20,706 |
| Same parent-child direction on each objective | 138 / 138 |
| Exact front sizes with 2, 3 and 4 axes | 2, 3 and 5 |

Eight screened boards oscillated between single-bridge and four-switch operation in the nominal 12 V replay. The diagnostic recomputes the case on the four-switch branch and excludes the board from operating recommendations. The audit also drops that case and checks that strict domination by both original and operating witnesses still holds on the remaining cases. A further case can only worsen a worst-case objective. This protects these fronts without claiming to have solved the controller's actual changeover behavior.

**Matched rebuilds.** The independent seed placer rebuilt all 110 previously solved M15c circuits with the same preferred width, material stack and pour enablement. Compare the old direct and new reduced results at stressed full load over all seven line points. Of 96 pairs solved on both sides, 72 had a lower peak, 92 a cooler controller, 91 less copper loss and 90 less total loss. Median within-pair changes were −17.91 °C, −23.00 °C, −0.384 W and −0.593 W respectively. There were 11 routing failures, two thermal topology failures and one field mode failure. This tests the combined placement and distribution policy, with no parent feedback on these fresh rebuilds. It does not isolate the contribution of each feature.

For the first 46 aligned seed attempts, M15c routed 46 and solved 6. M15d routed 41 and solved 23. Route worker totals were 815 and 91 s respectively under different concurrent loads. The studies also differ in mesh seam recovery. The routing yield regression and the missing paired solves matter. Do not extrapolate survivor results to failed layouts.

**Performance and verification.** The 204 layouts covered eight circuit configurations. On four layouts stratified by pour and pruning, two warm serial rounds with alternating execution order took 16.48 s for the search solves versus 51.01 s for direct replay (3.10×). These include extraction and heating, excluding routing. Summed solve worker times for the whole population were 1,757 and 3,760 s under unequal contention. The serial gain is specific to these sampled solver calls. Of 136 parent mutations before reinforcement, only 37 were cooler than the parent and 43 reduced loss. Correct ranking does not imply consistently improving mutations. Test an ablation with the same parents and density feedback disabled before tuning the weight rule.

All three raw and operating fronts matched exactly. The four axes are loss, ripple, maximum temperature and current headroom. Minimum efficiency and copper loss at the hot case also agreed in direction on every pair. The 204 ngspice transients preserved all 1,386 comparable pair directions per axis for conduction, ripple and peak current. Maximum differences were 41.4 µW, 0.205 µV and 2.08 µA respectively.

**One operating winner.** Of 115 eligible layouts, b00287 won both objectives. The model uses LTC3119EFE, 400 kHz, 10 µH, 70 µm foil and a ground pour. Minimum efficiency was 94.04% nominal and 92.23% including stress. Peak loss was 2.021 W and peak ripple 75.89 mV. At 8 V with the 1.25× stress multiplier, two independent thermal element assemblies agreed within 2e-11 °C on the same mesh. Re-solving that case on three successive meshes gave 93.26, 93.40 and 93.50 °C. Ranking uses a common base mesh. The refinement check does not bound physical error or establish mesh independence across all contenders. Supporting parts, thermal contacts, cooling, switching transitions and control remain provisional. These files are research outputs only.

### M15e. Routing recovery and heat spreading

**Mechanism.** Keep the M15d placement and return spine. If five placement and route attempts fail, release the extra reserved width around the spine and try up to seven fresh placements with the same circuit, stack, preferred width and pour setting. Keep the geometric return checks and KiCad clearance checks. For evolutionary children, let KiCad spread the back ground zone around obstacles after routing. The guaranteed corridor and the rest of the fill have different roles. Require uninterrupted copper around the spine and all its stitches, and verify the multiset of track segments, layers, widths and vias before and after refill. Reject a spread with no added filled area.

The normal converter search reserves mutation slots for multiple pour extents on selected parents. It keeps ordinary placement and routing mutations and fresh starts, skips previously tested extents and honors disabled pours. Unchanged wiring does not imply unchanged AC current distribution. Re-extract the full power path and thermal geometry, and keep loss and peak temperature as distinct objectives. The commands and artifacts are in the [study instructions](../../../tools/research/converter/README.md#m15e-routing-and-heat-spreading).

**Mesh policy.** A uniform 1.5 mm electrical pitch over a broad plane can exhaust the dense workspace before computing a single field. The [bounded adaptive path](../../../tools/research/converter/adaptive15e.py) uses the M10 sparse DC port predictor. Start with a coarse mesh conforming to contacts, slots and barrel seams. For every independent drive measure tangential current jumps across edges, dissipation near contacts and folds, narrow conducting triangles and local loss. Rank by the highest normalized indicator times edge length. Bisect longest edges with conforming neighbor splits and repeat the predictor. Check the workspace estimate from the actual flux unknown count after every pass. Reduce a proposed batch if it would exceed the budget. A failed positivity check can trigger a second initial lattice, then a retry that limits the extra splits to edges longer than 1.5 mm. Never discard a negative mode to obtain a result.

The optional adaptive spread mutation uses a 4 GiB electrical workspace grant. The default uses the area-based reference policy after the adaptive sweep changed close rankings. This is a conservative model of dense allocation per solve, not measured process memory. Thermal triangulation remains independent of the magnetic grid. Quiet copper still contributes to heat conduction. The estimator is DC-driven, so it can miss AC eddy-current structure. The electrical solve still evaluates frequency-dependent losses. The separate area-based uniform study and mesh checks below distinguish solver reduction error from electrical discretization error.

**Comparison design.** Continue the frozen M15d archive and retain all 204 incumbents with their full replays. Retry every routing failure. Try one of five extensions per original solved board, then revisit the original and evolved fronts at several extents. The paired control and candidate share the same controller model, stack, placement and wires. All choices, including the winner exports, come from the engine. These trials measure continuation from a known population. The results do not give the time or yield of an equal-budget search from scratch.

For the independent reference population, set a single pitch per board from filled area, with a minimum pitch of 1.5 mm and a 10 GiB allocation gate. Compare the reduced search and full basis on that same mesh. Independently repeat the spread population under the smaller fixed adaptive budget. Compare only common successful solves when measuring changes due to discretization. The 8–16 V to 12 V, 2 A request, material assumptions, controller limits and experimental scope are unchanged from M15d.

#### M15e results against a9e4e401

The [audit](converter-m15e-audit.json) and [ledger](converter-m15e-ledger.csv) include the full-replay measurements. M15d routed 257 of 284 original attempts. Recovery connected another 25, for 282 of 284. Fifteen rescues also solved electrically. The five additional M15d attempts with no width clearance were reinforcement trials and are outside the routing denominator.

The continuation added 217 distinct solved layouts, including 202 spreads. Of 421 layouts, 283 passed operating checks. The initial sweep completed 167 of 204 proposed pours. All 167 were cooler, with a median paired drop of 21.97 °C, and 166 reduced maximum copper loss. Including further trials on finalists, 202 of 202 spreads were cooler, 201 reduced copper loss and 150 improved ripple. For the 55 pairs with the same electrical pitch, all reduced temperature and copper loss. Their median drops were 10.08 °C and 62.6 mW. In M15d, 37 of 136 ordinary mutations improved temperature and 43 improved loss. The two operators explore different neighborhoods. The spread results describe successful variants on previously routed boards, with no guarantee that repeated growth will keep helping.

| Filled back ground area on M15d winner wiring | Minimum efficiency | Peak temperature | Maximum copper loss | Maximum ripple |
| ---: | ---: | ---: | ---: | ---: |
| 225 mm² | 92.23% | 93.26 °C | 403 mW | 75.89 mV |
| 488 mm² | 92.44% | 86.26 °C | 384 mW | 75.70 mV |
| 864 mm² | 92.56% | 80.05 °C | 377 mW | 75.82 mV |
| 1,341 mm² | 92.68% | 75.03 °C | 375 mW | 76.23 mV |
| 1,607 mm² | 92.72% | 73.25 °C | 374 mW | 76.43 mV |
| 2,344 mm² | 92.78% | 71.13 °C | 371 mW | 76.29 mV |

The largest spread on this wiring won efficiency (b00567). The coolest layout (b00565) reached 70.54 °C and 92.11% minimum efficiency. Two further thermal refinements at the hottest case gave 71.32 and 70.76 °C respectively. Uniform electrical pitches of 3.0 and 2.5 mm preserved the order. The difference between finalists is small relative to uncalibrated thermal boundary and component assumptions. No physical correlation is claimed. The sweep does not qualify switch-node capacitance, common-mode emissions or assembly behavior.

**Reduction accuracy.** The direct replay covered 5,894 line and stress combinations including the M15d controls. On 4,207 shared cases maximum discrepancies were 3.15 µW loss, 0.018 µV ripple and 0.000215 °C peak temperature. All 23,436 pairs among the new boards, all 202 growth directions and all 88,410 combined pairs agreed on each of the four axes. Both raw and operating front sizes were 9, 12 and 16 with no missing or extra members. Fourteen nominal mode transitions required the M15d diagnostic exclusion and independent domination checks. The 421 ngspice samples preserved all 6,120 like-condition pair directions on conduction loss, ripple and peak current. They test the switched circuit with shared inputs and extracted parameters.

**Adaptive mesh qualification.** Of 202 spreads, 151 solved on the first 4 GiB mesh, 12 more on a shifted pitch and 11 after restricting extra refinement to longer edges. Twenty-eight retained nonpositive modes. Seven more had uncertain transitions, leaving 167 comparable boards. Pairwise agreement varied from 97.7% to 98.9% across objectives. The adaptive meshes retained only 3 of 9, 6 of 14 and 9 of 18 reference front members on that common subset. At the efficiency winner, uniform 1.5 mm pitch called for a conservative 42.83 GB allocation estimate for 10,524 faces. Adaptive refinement used 3,589 faces under 4 GiB, giving 70.82 °C versus 71.13 °C at the reference pitch. The 6 and 8 GiB adaptive checks failed positivity on both finalists. Keep adaptive results exploratory. More cells alone do not guarantee convergence. Resolve the modal failures, incorporate AC indicators and repeat the independent comparison before using adaptive estimates for irreversible pruning.

**Timing.** Two warm serial rounds covered five matched parent and spread pairs, one per initial extent, with both stress sweeps. Ten M15d parent solves took 20.84 s, the spread reference search 29.19 s, adaptive spreads 44.87 s and full spread replays 119.94 s. Reference search was 4.11× faster than full replay and cost 40% more than solving the smaller parent layouts. Median recorded layout time for a first-pass spread was 1.05 s versus 5.18 s for the archived M15d population. These layout timings are observational. A long interruption, two KiCad timeouts and competing jobs invalidate end-to-end wall-time comparisons. Preserve all failures in the counts.

### M15f. Magnetic energy and failed diffusion modes

[Audit](converter-m15f-audit.json) · [Mesh results](converter-m15f-meshes.json) · [Shared-edge reference data](converter-m15f-pairs.json) · [Reproduction](../../../tools/research/converter/README.md#m15f-magnetic-energy-checks)

**Failure mechanism.** At a fixed mesh the magnetic energy is a quadratic form. The relaxation times are generalized eigenvalues of the inductance and resistance on independent circulating currents. Positive definite forms imply strictly positive times. A negative time would produce a growing exponential in a passive conductor. Checking only terminal impedance at selected frequencies can miss a weakly coupled internal direction.

The old self term integrated the triangular distribution of depth differences. Mutual terms used two Gaussian points per thickness and three receiver points. Equal coplanar foils then put half the depth weight at exactly zero separation. Thin, adjacent triangles created during plane refinement make that sampling error particularly large. For example, in b00321 the two ground triangles share a side about 1.87 mm long, have altitudes near 14 µm, and sit in 70 µm copper. The approximate mutual coefficient was 5,777 m⁻¹, exceeding the geometric mean of the self coefficients, about 5,729 m⁻¹. Reintegrating gives 5,387 m⁻¹ on identical copper. These are scalar interaction coefficients before projection onto physical current paths.

[Ekman et al.](https://www.diva-portal.org/smash/get/diva2%3A976911/FULLTEXT01.pdf) describe the connection between partial-element errors, mesh quality and stability. [Reid et al.](https://arxiv.org/abs/1312.1703) develop transformations for singular Galerkin integrals. Our implementation uses a square-to-triangle transform, an analytical source potential and a separate depth integral. It is a specialized treatment of neighboring coplanar prisms, not the complete generalized Taylor–Duffy method.

**Detection and correction.**

1. Before allocating a dense kernel, an optional shared-edge probe reports the worst original coupling ratio, the triangle locations and nets. The bound is `|Gij| < sqrt(Gii Gjj)` for distinct volume elements. A failing pair can be outside the admissible current space. A passing set of pairs can still contain an indefinite larger block. Never use this probe alone to reject a board or certify a solve.
2. During converter extraction, recompute strongly coupled, equal-thickness coplanar interactions in both directions. Use normalized absolute depth difference s with density 2(1−s), and change variables to s = z². Integrate both receiver coordinates and depth with order 10 Gauss rules. The 0.45 coupling cutoff selects integration work. It does not define acceptable physics. The solver still checks all pair bounds and the complete assembled energy. Curved, unequal-depth or folded elements have no automatic correction from this coplanar formula.
3. Before whitening or extracting modes, [check both assembled forms](../../../tools/research/buck/energy15f.py) on the full port and circulation basis. Apply shifted Cholesky to a copy, using [Rump, Corollary 2.4 and Section 3, bound I](https://www.tuhh.de/ti3/paper/rump/Ru06c.pdf). Use n times the largest diagonal to bound the trace and a conservative shift of 4 n(n+1) eps times the largest diagonal, with one additional downward rounding step. Reject unsupported scales, nonfinite entries, asymmetry and failed pivots. The shift is never added to the simulation. A failed shifted factorization means unverified and need not mean strictly negative.
4. Keep complete-spectrum finite and positivity checks before reduction, and keep the high-frequency and reduced-model checks. On failure, adaptive search can retry another mesh and otherwise withholds that solve. A successful numerical check concerns the assembled binary64 matrices under the arithmetic and factorization assumptions. It cannot certify geometry import, convergence, high-frequency modeling, semiconductor behavior or measured board performance. Do not clip modes or infer physical accuracy from passivity.

**Independent pair check.** For the strongest shared-edge warning on each previously failed adaptive board, integrate both along-edge coordinates analytically with the primitive x asinh(x/r) − hypot(x,r). The remaining two cross-section coordinates and absolute depth are integrated with 32 and 64 point rules. This calculation uses neither the production triangle potential nor its receiver rule. Repeating with the old discrete depths isolates depth aliasing. This is an independent numerical check for those pairs only.

#### M15f measurements

The experiment reconstructed the 202 initial adaptive meshes at 4 GiB, with no edits to copper. All 51 original failures recurred with the historical integration. The other 151 remained successful.

| Test | Original failures | Previously passing |
| --- | ---: | ---: |
| Shared-edge bound warned | 45 / 51 | 3 / 151 |
| Full energy check rejected before whitening | 51 / 51 | 0 / 151 |
| Corrected solver passed | 51 / 51 | 151 / 151 |

Recomputing only coplanar pairs above 0.75 at order 8 recovered 49 of 51. Extending the work to 0.45 at order 10 recovered all 51. These are engineering choices tested together, without a claim of optimal cutoff. The independent strip reference on 51 selected interactions measured median absolute relative error of 8.18% originally, 5.26% with exact longitudinal integration but the old discrete depths, and 0.00106% with the new rule. The corresponding maxima were 63.40%, 61.71% and 0.0672%. The 32 versus 64 point reference discrepancy reached 0.00269%. These selected extreme interactions do not represent average board error. Six rejected boards passed all two-element checks. Local bounds cannot replace the global energy condition.

The separate 29 uniform-mesh failures all passed the new field solve. One still required an uncertain controller transition. A synthetic suite with positive two-variable minors accepted 128 positive controls and rejected 128 indefinite and 128 nominally singular matrices. A regression also forces a negative kernel and verifies that the eigensolver is never reached.

The median preflight took 0.60 s and the assembled energy check took 0.047 s. Preflight is optional since it is only a warning. The median additional integration time was 1.60 s under concurrent load. These worker times do not constitute a serial speed comparison.

| M15e finalist at 8 V, 1.25× stress | Corrected uniform | Adaptive 4 GiB | Adaptive 6 GiB | Adaptive 8 GiB |
| --- | ---: | ---: | ---: | ---: |
| b00565, temperature | 70.54 °C | 69.85 °C | 69.69 °C | 69.64 °C |
| b00567, efficiency | 71.13 °C | 70.82 °C | 70.69 °C | 70.66 °C |

These are peak temperatures using full circulation modes at the original hot case. All four larger-budget failures now complete. The smaller increments are encouraging, but the two mesh policies still differ by up to 0.90 °C here. No new Pareto claim follows from this stability study. Repeat independent adaptive front verification before promoting it to the default search.

### M15g. AC-driven refinement

[Audit](converter-m15g-audit.json) · [Layout ledger](converter-m15g-ledger.csv) · [Independent verification](converter-m15g-verified.json) · [Isolated controls](converter-m15g-bench.json) · [Reproduction](../../../tools/research/converter/README.md#m15g-ac-mesh-study)

**Decision.** Use AC refinement to explore large heat spreaders. Require direct evidence to permanently eliminate a design. Keep the comparison solver available. On this experiment adaptive scores alone lose two of the ten four-objective leaders, despite better than 99% pairwise ordering agreement.

**Algorithm.** Start with the actual pads, vias, foil contours and a coarse 3.5 mm interior pitch. Coarsen if the estimated allocation leaves too little room to refine. M15f checks both energy forms at every level. Recover complex RT0 currents from the reduced modes for each unit port at the switching frequency, successive octaves and 64 MHz. Score both the total fields and the AC departure from DC. Separately normalize tangential jumps, heating, contact and barrel activity, and narrow-branch heating. Weight by squared longest edge to limit repeated subdivision of tiny features. This samples the transfer function across drives. The electrothermal evaluation separately integrates the actual switching harmonics.

Mark up to 10% of faces covering a target 65% of the indicator sum, split longest edges conformingly and back off the count to fit 4 GiB. The marking parameters only allocate computational effort. Two rounds give three measurements. A memory or step limit does not imply convergence. The cache holds one generation of corrected interactions keyed by exact ordered vertices and foil thickness. Evict the previous matrix if retaining it would exceed the grant. New and changed pairs receive the full M15f treatment. Reuse the thermal factorization only inside a fixed physical layout, rebuilding the conservative source transfer for each electrical mesh.

**Selection.** Normalize objective direction, including maximizing current headroom and efficiency. Move each objective in the favorable direction by its absolute change over the last step. An unresolved or changed switching mode disables this estimate. An operating design with completed direct checks must beat the entire optimistic vector strictly to defer a layout. Otherwise keep refining, then run the direct solver. Failed adaptive solves also go to direct verification. In certification mode an estimate can stop meshing but cannot discard a board. The direct stressed subset on the comparison mesh gives a lower bound on every minimized worst-case objective. Further cases can only make these objectives worse. A strictly better fully checked operating witness therefore permits skipping the nominal cases. This argument applies to the defined finite case set, assuming consistent deterministic solves.

**Holdout.** The engine generated 178 new placements and 178 matched pour extensions after two unsuccessful attempts. No copper fingerprints overlapped 1,150 distinct archived crossing layouts. The sample covers eight LTC3119 package circuit choices, three stacks, ten width settings from 0.35 to 2.4 mm and extensions of 2, 5, 11, 24 and 48 mm. The final 16 fresh starts and their variants were added as a contiguous block after observing solver attrition. No routing or scoring parameter was fitted to this sample.

The cold control rechecked saved copper, DRC, component and compensation identity, used M15f comparison pitch (1.5 mm or area adjusted for pours), all circulation modes, independent matrix exponential quadrature and reversed line and stress order. This is a numerical cross-check within the same physical model. Both paths share material, switching and thermal assumptions. The reference mesh is not a continuum solution. No hardware, RF, regulator qualification or topology generalization follows.

Of 356 unique geometries the cold solver completed 257, with 112 passing the modeled operating checks. Both completed 256, giving 3,584 matched cases at seven line points and two stresses. Adaptive feedback failed on b00065, which the direct solver could resolve. The other 99 were unresolved on both paths, sometimes for different reasons. One matched case changed mode (b00257 at 12.72 V and 1.25× stress). Retain failed and excluded rows in the ledger.

**Accuracy and convergence.** Absolute disagreement in the board-level worst metrics, using all 256 matches.

| Objective | Median initial | Median first split | Median second split | Final p95 | Final maximum on operating subset |
| --- | ---: | ---: | ---: | ---: | ---: |
| Loss, mW | 15.14 | 8.77 | 8.27 | 102.16 | 128.35 |
| Ripple, mV | 0.858 | 0.471 | 0.346 | 2.934 | 3.648 |
| Peak temperature, °C | 0.360 | 0.185 | 0.178 | 3.278 | 3.203 |
| Headroom, mA | 1.901 | 1.061 | 1.073 | 13.141 | 16.706 |

The second step was smaller than the first on 131–166 boards depending on objective. Final error improved over the initial mesh on 177–180. The last increment covered the actual comparison-mesh difference on only 125–127. The worst temperature discrepancy, 31.50 °C on b00186, occurred beyond the controller operating range. The second split worsened the 95th percentile on all four axes. Treat drift as a scheduling signal only.

**Direction and fronts.** Of 32,640 comparisons per objective, adaptive ranking reversed 255 loss, 286 ripple, 170 temperature and 283 headroom comparisons. Among 115 matched same-wiring pour changes, direction agreed in all 115 for loss, temperature and headroom, but only 95 for ripple. Recheck close ripple decisions. Unverified scores recovered 2/3, 5/6 and 8/10 reference designs on the loss–ripple, plus temperature and plus headroom fronts. Both policy replays recovered 3/3, 6/6 and 10/10 overall and 3/3, 6/6 and 9/9 on the operating subset, without extras. One exploratory witness for b00274 failed the strict comparison on replay. The certified policy had no failed witnesses.

**Independent recheck.** The forward scheduler loaded AC histories only and recomputed requested direct solves from the boards. It deferred 225, stopped 3 on direct stressed bounds, left 99 unresolved and completed 29. Every decision agreed with the audit replay and all 29 complete results matched the cold objective vectors and flags exactly. The live eight-board prefix also reproduced its decisions without AC logs. The separately replayed certification policy obtained 228 direct dominance witnesses using the stressed subset and had zero incorrect exclusions. Certification still needs a comparison-mesh field for every candidate.

**Cost.** The three-level adaptive runs over the 256 matches used 4,497 worker seconds versus 6,805 cold (1.51×). Medians were 17.25 and 25.67 s. Different concurrent loads affect these figures. For the selection run the adaptive prefixes accounted for 4,122 worker seconds and fresh direct rechecks took 544 s wall time on four workers. These timings exclude generation. Do not add worker and wall times or treat the replay as a live end-to-end speedup.

The median paired allocation ratio was 1.03 on parents, 0.86 on spreads and 0.80 on 60 large extensions (24 or 48 mm). These are conservative magnetic allocation estimates including the previous matrix when retained, not resident memory. The largest adaptive estimate was 4.17 GB against a 4 GiB grant. Approximately 80% of off-diagonal pairs were reused on refinement.

Ten sequential controls used separate processes, taking the first solved pair for each extension. The cached run was faster on all ten, with identical measured outputs to cache-off. Restoring every mode and direct quadrature on the same adaptive triangulation changed loss by at most 1.87 µW and temperature by 0.000085 °C across these cases. This points to spatial discretization as the larger uncertainty here.

| Method | Total solve time | Median peak working set | Largest peak |
| --- | ---: | ---: | ---: |
| Three levels without reuse | 87.04 s | 331 MiB | 456 MiB |
| Three levels with reuse | 65.45 s | 413 MiB | 572 MiB |
| Cold comparison mesh | 106.12 s | 385 MiB | 790 MiB |

**Follow-up.** Improve ripple direction on local edits. Test goal-oriented commutation indicators, mesh-independent error estimates, alternate triangulations and independent finer references. Compare mixed cache budgets at fixed resident memory. Validate other package families and actual cooling boundary conditions before changing defaults.

## M16. Search circuits and geometry together

- [x] M16a. Jointly evolve packaged boost and buck-boost circuits and routed geometry. Audit every tested assignment.
- [x] M16b. Jointly optimize integrated and discrete bucks with dedicated Kelvin trees, independent return checks and multiple steady loads.
- [ ] Generalize the remaining package anchors and qualify real assembly quotes across vendors.

- [ ] Interleave cheap feasibility checks, averaged models, switching models, placement, routing and direct field verification. Derive hot paths from differences between state currents, including distributed return paths. Use functional terminals and real package lands for fanout, corridors, planes, stitching, Kelvin routing, isolation and thermal contacts. Replace fixture-specific placement anchors in [pour10.py](../../../tools/research/buck/pour10.py). Recompute operating stresses after extracting actual copper.
- [ ] Seed diverse architecture, package, switching frequency, parts, stack and floorplan families. Prune proven incompatibilities early. Use uncertainty bounds for dominance, diversity-preserving evolution for exploration and random direct checks of discarded candidates. Keep a ledger of eliminations and budget stops. Distinguish infeasible, unresolved, routing failure and search exhausted.
- [ ] Optimize selectable loss or efficiency over specified loads, regulation, ripple, transient performance, heat, footprint, cost, robustness and EMI indicators. Label proxies and missing data. Compare only equivalent conditions. Verify finalists, corners and borderline constraints directly. Expose one recommendation, the main trade-offs and optional N, frontier or all alternatives. Preserve the full evidence manifest for inspection.

### M16a. Joint package search

[Mixed search](converter-m16-auto.json) · [Crossing search](converter-m16-crossing.json) · [Reproduction](../../../tools/research/converter/README.md#m16a-joint-package-search)

The optional joint search consumes the validated stage packet. The default converter path and the M14b buck path remain available. This slice supports the synchronous boost, diode boost and four-switch package models on one nonisolated rail at full load. The new search uses its own terminal placement path alongside the four-switch return spine. Legacy discrete buck fixtures still use their original placement anchors.

**Search and pruning**

1. Apply voltage, current, CCM and package model checks. Evaluate ideal-interconnect switching states and averaged loop margins before routing. Use uncertain pilots for exploration with approximate CCM drives. A pilot result alone cannot reject an entire family.
2. Combine mean-square port currents and squared current jumps across commutations. Each weighted connection includes its return branch. Use grouped functional terminals and actual package exits to attract components toward nearby usable lands. Allocate widths and route priority by net burden. On poured layouts derive a protected return corridor and stitch sites, or use the four-switch spine. Preserve arbitrary-angle stitch launches while widening grid-aligned branches. Multiple rectangles of the same pad launch a single stitch. Additional lands still participate in connectivity. KiCad checks the saved fills and DRC.
3. Alternate fresh package starts with mutations of diverse verified parents. Keep the winning circuit identity with the physical layout. Mutate placement, width and stack and explore adjacent frequency, inductance or capacitance choices with regenerated compensation. Use the parent’s solved currents for inherited circuits. Allocate further variants to less explored compatible circuits.
4. Reuse one full field and thermal operator **within** a single saved layout only when package identity, lands, pin functions, contacts and drives agree. Recompute switched states, harmonic heating, temperature feedback, compensation, stability and startup for each assignment. Evaluate the stressed subset first. Every selectable objective is a worst-case metric or constant across corners. Only an operating candidate already evaluated at every corner can dominate a partial bound. Sample additional full checks with a seeded generator. No mesh extrapolation, ripple cutoff or estimated cost eliminates a circuit.
5. Report one lexicographic choice using the requested axis order, the frontier ranges and selectable alternatives. The default order is loss, ripple, peak temperature and current headroom. Store the pilot evidence, search policy, parentage, failed routing attempts, unresolved cases, budget stops, direct bounds, control flags and operating fronts. Regenerate board values including compensation and verify package data, stack, copper fingerprint and DRC on every export. The attempt budget limits exploration. Exhaustion is not a proof of infeasibility.

**Verification**

| Experiment | Mixed families | Buck-boost |
| --- | ---: | ---: |
| Input to output | 5–9 V to 12 V, 1 A | 8–16 V to 12 V, 2 A |
| Routed / attempted | 17 / 18 | 8 / 8 |
| Circuit and layout combinations | 51 | 24 |
| Independent complete operating cases including flagged designs | 288 | 294 |
| Combinations passing cold operating checks | 48 | 5 |
| Early dominance stops | 20 | 5 |
| Independent front recovered | 8 / 8 | 4 / 4 |
| Search wall seconds | 96.45 | 179.81 |

Each control materialized its own board and recomputed a cold full-mode field, reversing stresses and line order. A separate brute-force ranking recovered the same two fronts with zero extras. Six scheduled additional dominance checks ran during search. No witness failed independent review. The 33 complete operating results shared with the control agreed on all four objectives at every corner. All 378 and 10 within-run pair directions agreed per objective. The mixed run included passing candidates for all three architectures. Its eight leaders used the synchronous boost package. One attempted route failed. Six combinations across both runs were numerically unresolved or outside the switching domain. A further 16 failed operating checks on the crossing request.

These checks cover the 75 tested assignments, including skipped nominal cases. They verify reuse and pruning against the same numerical model. They do not establish independent physical accuracy, global optimality, performance on unseen families or a threefold wall-time improvement. Component envelopes, commutation energy and averaged startup are proxies. Pricing requires caller-supplied quotes for the same quantity, currency and assembly scope. The evidence files record worker times under concurrent load. The crossing run used the same schedule before the repeated-pad correction, which concerns the synchronous package.

### M16b. Joint buck search

[3.32 V audit](converter-m16b-original.json) · [Layout ledger](converter-m16b-original.csv) · [5 V audit](converter-m16b-industrial.json) · [Layout ledger](converter-m16b-industrial.csv) · [Reproduction](../../../tools/research/converter/README.md#m16b-joint-buck-search)

The optional joint search now compiles every compatible reviewed buck controller, clock and inductor option. Search uses the buck placement and fanout tools with additional sense constraints. The discrete family retains its protected return corridor. The integrated family can add filled spreading zones. Seeds vary placement, stack and preferred width. The next generation alternates fresh starts with geometry edits from model leaders and diverse Pareto parents. A failed edit can fall back to fresh placement. The discrete search evaluates six R4 and C10 compensation pairs per board against each operating point. They share the power solve and differ in loop checks and assembly identity. Each exported board gets its own populated values, copper comparison and KiCad checks.

**Sense and load model**

- Reserve separate trees before power routing. Allow contact with the corresponding power net only inside the pickup land. Use both output terminal lands and, for the discrete stage, both inductor lands. Check saved pads, tracks, vias and filled zones. Independently rebuild each fabricated copper union, confirm continuity and then cut away each pickup land. Require every sense terminal to lose access to every other power terminal on that net.
- Compute DC transfer resistance for local controller ground, upper lead and lower lead against input, output and divider drives. Close the single-ended feedback equation inside the duty and temperature iteration. The lower sense lead cannot cancel a moving controller reference. Rank the worst absolute terminal voltage error to the requested setpoint alongside loss, ripple, temperature and current-limit margin. Optional axes include minimum efficiency, copper loss, sense length, component envelope and externally quoted assembly cost by exact parts and stack.
- Cover rated load at both line endpoints and midpoint plus the requested load scenarios. Partial-load requests also flow through the packaged boost and four-switch switching and control models. Keep compensation fixed across loads. Loads are steady currents, with power converted at nominal output voltage. These are CCM cases. Neither transients nor DCM, burst or skip operation are qualified.

**Control protocol**

The reduced search uses projected fields, a warm start and accelerated thermal iteration. Promote the first two nondominated layers for each ordered objective prefix, each model front, representatives of near-limit exclusions, unresolved solves and a seeded sample of the rest. The recommendation uses only directly checked survivors. The independent control rebuilds every saved board, keeps every field mode, reverses the corner sweep and solves from cold with the direct switching equations. Reciprocal current injections and a separate divider KCL reconstruction check the sense calculation. Brute-force dominance compares both physical layouts and populated assignments. A tie between compensation networks counts once in physical comparisons.

**Historical results on two frozen pools before the independent review fixes**

HaslamPCB attempted 268 layouts, routed 259 and checked 1,276 individual terminal cuts across two builds. Both pools exercised preferred widths from 0.45 to 1.8 mm. The 3.32 V pool used three stacks, three controllers and five stage combinations with 161 integrated and 30 discrete layouts. The high-line request supported one integrated stage with heavy copper and spreading zones. Each completed layout covers 50 points across the two builds and their component cards, rated load at three lines and 75% load at the endpoints.

| Requested rail | Rankable layouts / routed | Matched cases | Correct layout pairs per axis | Layout fronts for 2 / 3 / 4 / 5 axes | Populated five-axis front |
| --- | ---: | ---: | ---: | --- | ---: |
| 11–15 V to 3.32 V, 5 W | 190 / 191 | 9,500 | 17,955 / 17,955 | 9 / 20 / 35 / 41 | 66 / 66 |
| 18–30 V to 5 V, 3 A | 14 / 68 | 700 | 91 / 91 | 4 / 6 / 10 / 12 | 12 / 12 |

All prefixes of loss, ripple, maximum temperature, current headroom and regulation error from two to five axes matched exactly, for the reduced screen and the verified shortlist. All 18 comparable child edits and 4,080 matched load changes had the correct direction on each measured quantity. Maximum absolute differences were 0.338 µW loss, 0.090 µV ripple, 0.000019 °C peak temperature, 0.158 µA headroom and 0.042 µV output. Maximum sense transfer difference was 5.56 × 10⁻¹⁷ Ω. Divider reconstruction residual stayed below 2.56 pV.

The two methods agreed on 55 unresolved boards. One failed the magnetic energy bound at both 1.5 and 1.25 mm mesh spans. On the high-line rail 53 exceeded resistance curve coverage and one exceeded capacitor temperature coverage. No performance values were extrapolated for these boards. Median worst-case absolute regulation error was 93.3 mV and 193.0 mV respectively among rankable layouts. One 3.32 V layout missed target by 1.00 V. A Pareto point is not a compliance certificate.

| Rail | Reduced worker s | Full worker s | Direct recheck worker s | Rechecked | Screen speedup | Screen plus rechecks speedup |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 3.32 V | 2,337 | 11,826 | 8,071 | 123 / 191 | 5.06× | 1.14× |
| 5 V | 512 | 7,127 | 7,127 | 68 / 68 | 13.92× | 0.93× |

Summed elapsed worker time includes failed solves. Recheck cost uses the corresponding direct measurements. The two pools combined give 6.65× for screening alone and 1.05× with rechecks. Common routing cost was another 630 worker seconds. These are workload estimates under concurrent execution, excluding orchestration and final exports. The high-line pool spent 7.2% extra on screening because every unresolved case was promoted and the remaining front was broad. Add a direct-only fallback for such pools and investigate early bounds for component model coverage.

**Limits and follow-up**

- See the [independent model review](converter-synthesis-audit.md), especially D1 through D6. In the original experiment discrete headroom used peak current times hot winding resistance. The controller actually sees a filtered signal. Both numerical paths share this approximation and the legacy switching loss terms. Correct and requalify those models before treating these rankings as hardware predictions. The B1 plating issue applies to StageBoard. These buck runs use Fabricated, which already converts plating to metres.
- This compares numerical methods on the same mesh, package assumptions and component models. It gives no independent measure of absolute hardware accuracy. Ground uses a representative package pin. The amplifier and divider are nominal. Divider loading on the power field is neglected. The original experiment checked pickup connectivity and approximated trip voltage with peak current times DCR. Model dynamic pickup response, controller reference impedance, feedback pickup noise, tolerances and integrated loop stability before qualification.
- Reduce reference movement at its source with placement and return geometry. Replace package-specific corridor and tap mappings with terminal roles. Explore across remaining controllers, load regimes and builds. Characterize resistance and capacitor temperature limits before ranking excluded cases. Calibrate complete assembly quotes with real supply and assembly evidence.
- Check pruning on new requests and objective orders. Preserve raw failures and deferred boards. Empirical frontier recovery on a finite pool is not a bound on unseen designs.

### Post-M16b model corrections

[Review findings](converter-synthesis-audit.md) · [Corrected regression evidence](converter-review-checks.json) · [Reproduction](../../../tools/research/converter/README.md#post-m16b-review-checks)

Earlier M14–M16 tables describe the code at the time of those experiments. In particular, the M15 and M16a thermal rankings used excessive via conductance. The original M16b buck study used the correct plating units but predates the revised switching and current-trip models. Do not reuse those rankings for part selection. The smaller regression below checks the corrections on fresh boards. Requalification of the larger campaigns remains open.

| Findings | Implementation and scope |
| --- | --- |
| A1–A2 | Estimate output-bridge conduction fraction, winding, source and channel drops before routing. Check final peaks in the switched solve. Bind 10 and 15 µH options to [Coilcraft XGL6060](https://www.coilcraft.com/getmedia/329fe97c-7311-4726-9bf3-37718f42b168/xgl6060.pdf), including body, recommended lands, DCR, tolerance and piecewise-linear typical bias drop. Use estimated load-dependent mean winding current for bias. Typical saturation curves are not guaranteed limits. |
| A3–A6 | Apply on-time and duty bounds by mode. [TPS55340](https://www.ti.com/lit/ds/symlink/tps55340.pdf) uses 77 ns and 89%. Count output capacitance on the output net. Subtract the unwindowed in-band resistive term before adding filtered AC heat. Stressed solves use low clock and low L. Scale oscillator spreads from the TPS55340 80 kΩ and [LTC3119](https://www.analog.com/media/en/technical-documentation/data-sheets/3119fb.pdf) 1 MHz test points. [TPS61088](https://www.ti.com/lit/ds/symlink/tps61088.pdf) uses a provisional ±10% sensitivity. A high-clock sweep and measured bias curves over temperature remain open. |
| B1–B2 | Use 20 µm wall thickness in both magnetic and thermal models, copper referenced to 20 °C and winding and switch data referenced to 25 °C. Check the thermal matrix against saved drill perimeters independently of the production mesh generator. |
| C1–C5 | Report unresolved completion failures separately. Stop on broken joint dominance bounds. Recover suppressed M12 layouts for constrained requests before near-limit rechecks. Freeze adaptive witness batches independently of worker count. This can cost more than an unconstrained search. |
| D1 | Reconstruct the discrete sense voltage from the complex winding drop, filtered by 1/(1 + s R10 C15), plus the DC drop. Divide the peak voltage margin by hot DCR for equivalent ampere headroom. Check against a periodic time-domain RC integration. This assumes ideal pickup wires and ignores amplifier delay and tolerance on the sense network. |
| D2–D6 | Charge half the broadside capacitive energy factor for hard turn-on, omit duplicate bias resistor dissipation and cap scaled recovery charge at the test value. Match the prescribed ripple to the drive amplitude and solve source droop at average input current. |
| D7–D8 | Check the final Newton update. Allow 10⁻⁷ relative error for the Gaussian reference quadrature comparison. |
| E1–E2 | Use the largest land as the paddle anchor, clear its extensions, protect stitch launches from trace widening, handle missing controller rail pins and assign rectifier pin 1 to the cathode. |
| F1–F5, F9 | Check the original brief for each topology. Reject conflicting quotes and ambiguous prefixes. Accept explicit fixed input voltages. Log actual parser and planner accesses. Require every eligible catalog application to finish and check discrete trip arithmetic as well as integrated limits. |
| F6–F8 | Add independent RC, barrel, duty and SPICE controls, fail on invalid witnesses and nonfinite comparisons, and bind resumed replays to code, assumptions and inputs. Numerical acceptance budgets are supplied separately from design objectives. |

**Fresh regression.** The eight buck layouts covered 400 operating points. All 28 pairs agreed on each of five objective directions. The reduced and direct controls agreed on six physical frontier layouts and eleven populated frontier assignments. Maximum absolute differences were 8.02 nW loss, 12.95 nV ripple, 2.54 µK peak temperature and 36.4 nA current headroom. A separate triangular-ramp control agreed on the current-limit decision for all 90 catalog cases. Its maximum margin difference was 5.54 mA.

The two packaged searches covered 60 boost and 72 four-switch operating points. Published and direct fronts matched. Of six four-switch assignments, two passed the modeled checks, two failed application limits and two remained unresolved (thermal feedback and dropout or pulse limits). The current study does not establish production yield.

For 38 ngspice cases on three exported boards, maximum differences were 0.406 µV output, 0.187 µV ripple, 1.99 µA peak current and 24.4 µW conduction loss. These switched decks take duty, temperature-dependent factors and the extracted network as inputs. They test circuit propagation, not controller dynamics or absolute thermal accuracy. An independent frequency-domain integration checked six AC corrections within 8.7 × 10⁻¹⁷ W. Via-only conductance from the three thermal matrices matched direct calculations based on the saved drills within 4 × 10⁻¹⁵ W/K.

**TODO.** Repeat the larger optimization studies on the corrected physics before using their frontier or speed claims. Expand independent checks over oscillator spread and bias, convergence of unresolved cases, actual controller dynamics, thermal boundary conditions and measured boards. Use explicit numerical error budgets for each qualification run.

## M16c. Regulation, placement and cooling

The joint buck search now uses regulation in default parent selection and the single recommendation. Within each family for reproduction and across the checked front for publication, orient each objective toward lower cost, subtract its observed best and divide by its observed range. Ignore constants. Minimize the largest relative gap, then the sum of gaps and finally the assignment ID. This preference is relative to the sample. It does not impose a ripple or voltage limit. Explicit axes retain lexicographic priority even when they list all defaults. The response reports delivered watts at the highest tested current. Offspring try at least the parent width before resampling and favor ground spreading on integrated stages when permitted.

The packaged terminal placer first scores the internal filter, switch, diode, choke and return pairs without the strong connector feed weights. The router and field solver retain every drive. Later retries permit the original placement weights. Four-switch automatic routing targets two poured candidates per track-only candidate. On poured candidates the router protects a continuous return, then tries a 5, 7 or 9 mm radius square around the controller on the return layer. Only connected outlines are merged. KiCad refills with clearances and the original corridor and all stitch contacts must still pass. Late retries use the plain corridor. These are search choices, not electrical limits.

### Matched small campaigns

Compare against `2a0e1dfa` with seeds 201701–201703. Use 15 buck attempts and eight per packaged rail, two assignments per packaged layout, 75% and full-load checks, and the same 25 °C ambient. The search can change the components and wiring at a given index. Only the ground-zone controls below hold those fixed.

| Rail | Eligible assignments before → after | Worst loss (W) | Peak (°C) | Ripple (mV) |
| --- | --- | --- | --- | --- |
| Buck, 11–15 V to 3.32 V | 24 → 24 | 0.497 → 0.631 | 64.9 → 65.1 | 117.9 → 30.1 |
| Boost, 5–9 V to 12 V at 1 A | 14 → 16 | 0.496 → 0.465 | 40.7 → 41.4 | 58.2 → 108.4 |
| Buck-boost, 8–16 V to 12 V at 2 A | 2 → 6 | 2.458 → 2.073 | 112.1 → 93.7 | 80.4 → 77.8 |

The table compares default recommendations. The new buck default already existed on the earlier front. Its 1.63 A headroom helps its ranking. Worst DC error fell from 3.70% to 2.11%, but efficiency fell from 90.65% to 88.58%. At the rated current the default delivered 4.894–4.910 W. The tightest regulation option (0.95% error, 0.73 A headroom) still fell to 4.953 W. The new b00010 offspring reached 90.68% minimum efficiency at 53.1 °C with 18.8 mV ripple and 2.56% error. The packaged stages retain loss priority. On boost, median input capacitor center distance to the controller fell from 24.5 to 7.0 mm and to the choke from 11.8 to 8.0 mm. Distance is a placement diagnostic. The lowest-loss boost had more ripple, and a 0.544 W alternative offered 55.0 mV. The four-switch frontier includes two component assignments on one layout. Eight assignments exceeded the modeled controller temperature range and two could not resolve dropout or pulse limits.

For each of seven expanded boards, remove just the extra zone, refill, verify the tracks and vias are identical and re-extract the seed assembly. Over 102 paired operating points, the extra copper reduced every board's peak by 2.48–21.10 °C (median 4.08 °C) and worst loss by 25–67 mW. Two had slightly higher ripple, up to 0.12 mV. The leading four-switch board grew from 194 to 390 mm² of filled area and dropped from 101.95 to 93.74 °C. Some controls and expanded boards still exceed component limits.

Independent direct checks on 30 routed layouts and 56 assignments recovered all three reported fronts (14, 6 and 2 assignments) without extras. The buck screen agreed on 91 pairs per axis across 700 matched cases, with peak absolute errors below 9.4 nV DC, 10 nW loss and 2 µ°C temperature. Buck routing consumed 240 worker seconds versus 97 previously, screening 185 versus 209 and direct evaluation 733 versus 1234. Packaged cold checks covered 160 boost and 252 four-switch operating points. All four objective directions agreed on 78 and one comparable pairs respectively. The latter is weak evidence. The packaged searches took 91 and 230 s wall time versus 92 and 272 s previously. Timing includes competing workloads and different routed geometry. Do not interpret this as an isolated solver speedup.

The packaged leaders agreed with 28 ngspice replays within 0.278 µV output, 0.138 µV ripple, 2.06 µA peak and 25.2 µW conduction loss. Those decks share extracted parameters and duty. Packaged DC regulation is imposed by the operating solve. Only the buck models the remote sensing error. These are numerical checks, not hardware qualification.

See [reproduction instructions](../../../tools/research/converter/README.md#m16c-placement-and-spreading-checks). **TODO.** Explore low-drop placement and discrete divider retuning across the entire load envelope with BOM and tolerance checks. Increase seed coverage, compare against the union of earlier and new fronts, and validate the thermal boundaries on hardware.

### M16d proposal. Improve routes locally before increasing the search budget

**Observation.** The M16c boost search routed eight boards in two batches. Only two had a parent, both from the first batch. There was no grandchild. The terminal placer changes coordinates but lacks orientation variables. The search cannot discover a rotated passive by waiting longer.

The exported boost loss leader (`g00006-a9fe0b9391b3`) has five ground stitches, each with a 0.30 mm wide front connection, 1.45–3.13 mm centerline length. These lengths include pad and via overlap. Neither drawn width nor net current establishes local current density. The straight-join screen counted 49 ground, 17 input, 15 switch and 14 output width changes. It found no exposed free ends. A centerline end under same-net copper may still be redundant. A branch that looks like a stub may tie another layer or serve a sense terminal.

- In `buck/maze10.py` the plane stitches use 0.30 mm and controller fanout uses 0.20 mm. The packaged maze policy uses a preferred-width mask to pick paths, then emits 0.20 mm skeletons. The separate buck path does not use this same policy.
- `geometry16.Driven.finish` excludes the launch and fanout prefix from growth. `density15d.Distribution.finish` likewise excludes its prefix. This protects fractional coordinates and angled connections from a Manhattan-only routine. Removing the guard can damage the geometry.
- `route15c.expand` samples clearance every 0.1 mm against bounding boxes and allocates quantized widths greedily. It merges identical adjacent widths. Neither a width change nor a tiny wide island has a cost. Earlier traces spend clearance that a later high-current branch might use better. The terminal path orders widening by length. The spine path incorporates net load, still a coarse approximation to branch current.

**Paired experiment.** Run after the M16c direct controls, with fresh destination folders.

```
python study_launches.py OUT/boost TEST/boost
python study_launches.py OUT/crossing TEST/crossing
```

For every poured layout, use its seed assignment. Test straight front ground tracks ending at ground vias, including ordinary transitions. Compute the legal constant width from centerline distance to other nets' rectangular lands, capsules and drills, retaining the research clearance of 0.20 mm and each layout's width ceiling. Do not narrow. Refill, check KiCad DRC, connected return and identical track centerlines, layers and via positions, then rerun all direct cases. This prototype assumes the existing unrotated two-layer packages.

Of 128 such tracks, 108 widened. All nine boards passed the geometry checks across four boost and five four-switch layouts, with 130 paired operating cases. Worst loss fell by 5.1–52.9 mW (median 24.3 mW), peak temperature by 0.12–3.27 °C (median 0.34 °C). Eight boards improved ripple, one increased by 0.015 mV. Operating-limit flags were unchanged, including several invalid boards. On the boost leader the widths grew to 0.80–1.80 mm, reducing worst copper loss from 103.3 to 97.3 mW and total loss from 465.3 to 458.3 mW. This is a small numerical experiment using the same physics model, without physical correlation, mesh convergence or a new frontier audit.

**Implementation order**

1. Instrument pin, branch and via currents across operating corners. Integrate flux through physical cross sections and dissipation over finite neighborhoods. Check current conservation and convergence near the via land. Avoid ranking by a singular corner maximum. Track local loss, available clearance and potential savings for each proposed move. Start with RMS current squared times recoverable resistance. Re-solve shared paths after editing. [SPROUT](https://www.hajim.rochester.edu/ece/sites/friedman/papers/DAC_22.pdf) motivates reinforcement around current crowding.
2. Preserve exact centerlines for fractional and angled escapes. Optimize whole runs between true junctions with a small dynamic program over legal width states, keeping alternatives for loss and number of transitions. Compare constant widths, tapers, moving the via, distributing vias and a short local pour. Account for drill, solder and assembly restrictions. Recheck neighbors after each change. Avoid expanding fast switch nodes indiscriminately. [TI's TPS61088 study](https://www.ti.com/lit/an/slva790a/slva790a.pdf) puts the critical switching loop at the output capacitor.
3. Build a multilayer copper connectivity graph including pad and fill overlaps. Test removal of redundant segments, sliding corners, shortcuts and rerouting pad exits. Preserve return stitches, Kelvin pickup isolation and intentional parallel paths. Compare [KiCad's route optimizer](https://docs.kicad.org/doxygen/classPNS_1_1OPTIMIZER.html). Review HaslamPCB's [earlier necking experiments](../routing/power-net-necking-2611.md) before transferring any changes to the separate host router.
4. Add allowed rotations to footprint geometry, pin exits, keepouts, serialization, cache keys and reimport checks. Enumerate legal orientations locally with pin-aware distance, loop area and congestion estimates. Include small translations and rip up only affected branches and blockers. [Cypress](https://www.csl.cornell.edu/~zhiruz/pdfs/cypress-ispd2025.pdf) models orientation and crossings. HaslamPCB's [swap experiments](../placement/pair-swaps-margin-2611.md) caution against relying on wirelength alone.
5. Maintain diverse front members and fresh seeds. Spend successive rounds on bottlenecks of each parent and record the change in verified frontier coverage per second by move type. Keep both parent and child until checked. Compare deeper evolution alone, local copper repair, rotation with local reroute, and their combination at equal wall time and equal candidate counts. On hundreds of held-out designs, compare against direct evaluation of the pooled candidates. Report misses, direction reversals, failed routes, thermal and electrical changes, speed and peak memory. Count cosmetic changes separately. No added ripple cutoff.

### M16d. Local routing and adaptive evolution

The packaged joint search now provides `--improve`. It is opt-in so the M16c controls remain available. [Run instructions](../../../tools/research/converter/README.md#m16d-packaged-joint-evolution) and [recorded results](converter-m16d.json) cover the 5–9 V boost and 8–16 V four-switch examples above. The integrated and discrete buck routers remain separate.

- **Copper.** Use the largest converged Joule heating of each mesh element over operating conditions to prioritize nearby segments on the same net and layer. These local scores are proxies for recoverable loss, not individual branch amperes. Unrelated maxima are never summed to report physical loss. With no parent field, use the circuit current estimates. Measure continuous centerline clearance against segments, drills, lands and the protected corridor. Try widened fanout, relocated or parallel stitches and local ground spreading.
- **Width profiles.** Dynamic programming along runs trades sheet squares against the number of changes. A zero change penalty explicitly explores sharp steps. Other profiles can reduce a plateau if total sheet squares do not increase. `--protect-net` excludes specified nets from local edits, including checking their saved fills. RF matching and radiated emissions still require other models.
- **Placement.** Test all 16 orientations in multiples of 22.5° on eligible two-land components, small translations and same-package exchanges. Reconnect affected pad exits at fixed downstream vertices. Serialize footprint and pad orientation, reimport and verify it. Controllers and external connectors retain their original orientation. All 16 angles passed round-trip tests. Seven distinct nonzero angles appeared in the final searches. No actual two-component swap survived these campaigns. A separate regression exercised a successful exchange.
- **Cleanup.** Test shorter collision-free runs, protect junctions, remove fully contained segments and consider redundant one-sided drills on boards without zones. Refill and check actual geometry, return continuity and connectivity. Preserve the parent. A failed edit can fall back to a different width choice or a fresh route. Strategy labels describe bundles of attempted edits. Check their measured effects separately.
- **Search.** Alternate fresh proposals and diverse parents. Allocate local moves by observed frontier contributions per worker second plus an exploration bonus. Full evaluations determine dominance. This is time-dependent even with fixed random seeds. Six rounds reached up to four generations of ancestry on boost and five on four-switch. Two rounds reached one.

**Four-way experiment.** Each row uses 36 attempts, four workers, one assignment per physical proposal and seeds 161207 and 161209 by rail. Base and local have two batches of 18, deep and combined six of six. Depth also changes the fresh-start and parent schedule. This is an equal-attempt comparison with a separate elapsed-time check. The table gives the minimum worst loss and the temperature and ripple of that same design. Steps are median straight-run width changes across assigned boards. Pool counts are contributions to the nondominated union of the four arms for that rail.

| Rail | Arm | Valid / assigned | Seconds | Peak MiB | Loss W | °C | Ripple mV | Steps | Pool |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Boost | M16c | 31/31 | 77.6 | 1123 | 0.4692 | 41.65 | 108.6 | 52 | 1/6 |
| Boost | Deep | 34/35 | 63.9 | 1204 | 0.4692 | 41.65 | 58.2 | 77 | 0/6 |
| Boost | Local | 31/31 | 64.1 | 1100 | 0.4491 | 40.51 | 107.4 | 27 | 1/6 |
| Boost | Combined | 35/35 | 73.5 | 1201 | 0.4376 | 40.03 | 107.3 | 30 | 4/6 |
| Four-switch | M16c | 12/34 | 198.2 | 2046 | 2.1691 | 94.33 | 105.3 | 113.5 | 0/5 |
| Four-switch | Deep | 12/36 | 283.3 | 1893 | 2.0598 | 94.16 | 144.1 | 120.5 | 0/5 |
| Four-switch | Local | 17/35 | 214.7 | 1890 | 2.0387 | 90.05 | 59.1 | 63 | 1/5 |
| Four-switch | Combined | 19/35 | 254.6 | 1953 | 1.8591 | 87.75 | 140.0 | 44 | 4/5 |

Within the combined searches, boost g00028 traded 0.38 mW for 57.0 mV ripple and four-switch g00024 traded 3.24 mW for 75.5 mV. The comparison saves all 11 pooled choices with board hashes in `frontier.json`. Keep competing strategies available. The combined arm missed three pooled designs.

At 63.86 seconds, the best available losses in table order were 0.4692, 0.4692, 0.4491 and 0.4380 W. At 198.17 seconds they were 2.1691, 2.0598, 2.0387 and 1.8721 W. These are timestamp cutoffs for saved verified assignments. Timings are single-run observations. Peak memory samples the Python parent and workers, excluding KiCad. A contended four-switch baseline took 437 s. The isolated repeat reproduced the exact layout identities, metrics and statuses and supplies the table timing.

**Verification.** Across 288 attempts, 282 routes and 272 assigned boards, the study covered 245 distinct copper/stack/model designs and 142 placement identities. One duplicate and nine field failures were excluded before assignment. These failures comprised three thermal topology changes, two workspace limits, two DC energy discrepancies, one mutual bound failure and one terminal/mesh failure. Among assignments, 191 passed modeled limits. Keep exclusions visible. Independent extraction and reverse-order direct replay solved 3,218 operating points. Over 2,592 shared cases all seven compared metrics matched at stored precision. All 3,764 objective-direction checks agreed, including 180 parent-child comparisons. All eight fronts matched exhaustive controls over the assignments in each arm with no missing or extra entries. This does not certify global optimality.

Ngspice replays of both combined loss leaders at 28 operating points differed by at most 0.555 µV output, 0.345 µV ripple, 2.70 µA peak and 30.0 µW conduction loss. The decks use the extracted network and steady operating duty. They do not establish absolute electromagnetic, controller or thermal accuracy.

**Numerical retry.** Four rotated boost boards in the first run failed exact pad containment after SI conversion. On this specific failure, insert coincident sheet vertices on the pad using the existing 10⁻¹⁴ m seam tolerance. Reject shape, coverage, distance or area discrepancies. Rebuild and apply all original checks. Both affected arms were rerun in full. The initial combined run found a 0.4114 W fallback design. Changed solver coverage and time-dependent selection did not rediscover it. The table uses the corrected campaigns only.

**TODO.** Pool archives across seeds and methods. Repeat timings to estimate variance, resolve field failures and validate with independent meshes. Extend local repair beyond the first fixed vertex so swaps can displace blocking nets. Add multi-pin escape rotation, explicit cross-section current measurements, RF impedance and emissions verification, and validation in the separate Kelvin buck path.

### M16e. Shared placement and routing search

Use [the portfolio option](../../../tools/research/converter/README.md#m16e-shared-search) for packaged boost and buck-boost. See [recorded results](converter-m16e.json).

1. Fresh starts, local edits to fresh starts, ordinary descendants, locally improved descendants, controller rotation and component exchange share one frontier. Recompute it each batch using verified metrics. Merge compatible archives across studies after cold replay.
2. Allocate attempts by surviving layouts and their fraction of dominated alternatives per routing and solver worker second, with an exploration bonus. Keep a fresh start per multi-job batch. Charge failures too. Strategy labels include fallbacks.
3. Exchange two-land parts and move obstructing neighbors to nearby legal sites. Hold wire interfaces fixed. Reroute the board so traces cannot pin new placements to old escapes. Retry blocked nets first. Keep the parent intact. Local work still permits abrupt width transitions and protected nets.
4. Explore controllers on the same 16-angle grid as passives. Transform pin chains into board coordinates, spread rows beyond pads, snap maze endpoints and rebuild obstacles. With automatic pours the controller proposal uses routed returns to avoid reusing an aligned bus. Run the usual export, DRC, connectivity and field checks. Tests cover three package families at all 16 angles. Each controller proposal tries up to five alternatives.
5. Diagnose field failures before retrying. Node compound-pad intersections within existing seam bounds, collapse same-net roundoff edges under area and terminal checks, separate point-only thermal contacts away from drills, or reintegrate offending self and mutual terms together. Terminal and workspace failures can use a coarser mesh. Require full modes and reapply energy and solver checks.

**Comparison.** M16d pools four published 36-attempt runs per rail. M16e uses one 144-attempt run of 24 batches per rail. Both use four workers, the same seeds, electrical options, corners and objectives and one circuit assignment per layout. Selection depends on elapsed time. Search times exclude independent replay. Peak memory samples Python parent and worker RSS every 100 ms, can count shared pages twice and excludes KiCad. One boost compound-pad fix was applied to the failed board after search. Its additional time is included. Earlier selection was unchanged.

| Rail | Search | Valid / assigned | Seconds | Peak MiB | Best loss W | Peak °C | Ripple mV | Median steps | Pooled contribution |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Boost | M16d | 131/132 | 279.2 | 1204 | 0.4376 | 40.03 | 107.3 | 34.5 | 0/12 |
| Boost | M16e | 138/139 | 379.0 | 1351 | 0.4037 | 37.75 | 55.5 | 73 | 12/12 |
| Four-switch | M16d | 60/140 | 950.8 | 2046 | 1.8591 | 87.75 | 140.0 | 71.5 | 1/4 |
| Four-switch | M16e | 84/142 | 925.9 | 2098 | 1.7976 | 86.26 | 75.6 | 94.5 | 3/4 |

Temperature and ripple refer to the loss leader. At the shorter wall time per rail, the new loss leaders were already available, against 0.4376 and 1.8624 W for the earlier serial arm order. Single observations cannot establish repeatable speedups. Straight-run width changes increased. Keep that diagnostic visible even though some steps are intentional. The boost leader places C1 near the connector, about 24 mm from U1. Check actual switching paths, ringing and EMI before trusting this placement.

**Coverage.** The two M16e runs generated 111 and 112 distinct placements, 39 successful exchanges and 26 successful controller rotations including two at 247.5 degrees. None of those displaced an additional neighbor. The separate displacement regression rotated U1 by 45 degrees on the first boost seed, moved C1 and R1, fixed both connectors and rerouted successfully. Five routes failed and two layouts duplicated earlier ones. All 281 assigned fields extracted, three after retries. All nine historical failed M16d extractions solved on their saved boards without changing the baseline. Paired recovery settings differed by at most 0.111 mW, 0.087 mV, 0.0094 °C and 20 µA. Roundoff collapse uses the same tolerance in both runs. These controls measure sensitivity.

**Replay.** Re-export every assignment, check hashes, rebuild full fields without reuse and solve without pruning in reverse corner order. Of 281 assignments, 222 were valid. The rest included 37 over-temperature, 15 dropout or pulse-limit, one current-limit, four unresolved thermal feedback and two unresolved switching mode results. Across 3,594 completed operating cases, 2,517 had corresponding search rows. All seven compared metrics matched exactly. Among 90 fully verified search assignments there were 8,233 matching strict objective directions and 11 ties, including 233 matching parent-child directions and 11 ties. Brute-force dominance found all 12 boost and three four-switch entries with no extras or invalid pruning witnesses. The pooled archive retains one earlier four-switch design at 56.55 mV ripple versus 58.09 mV for the best new one. The cold replay shares physical assumptions with search. It checks the finite sampled sets only.

Independent ngspice decks for the two loss leaders across 28 operating points differed by at most 0.200 µV output, 0.117 µV ripple, 2.14 µA peak and 21.7 µW conduction loss. They share extracted networks and operating duties. Controller behavior, field accuracy and absolute temperatures still need independent physical validation.

**Mesh challenge.** Rebuild all 16 pooled survivors and both earlier loss leaders at 1.35 instead of 1.5 mm nominal span. Two four-switch controls exceeded the search workspace allowance. Serial validation used a 6 GiB allowance instead of 4 GiB. Maximum changes were 5.43 mW, 0.137 mV, 0.104 °C and 0.695 mA. Include the three new field retries separately using recovery controls. Among valid comparisons four of 420 boost directions changed (one loss, three headroom) and zero of 40 four-switch directions changed. The same 12 and four survivors remained within the tested subsets. The boost loss lead shrank from 52 to 38 µW. Treat those boards as tied for practical purposes. This check cannot exclude a rejected design entering on a finer mesh.

**TODO.** Repeat paired timings across seeds and compare at fixed worker cost. Reduce whole-board reroute expense, investigate extra width changes, improve diagonal controller yield and make automatic pours follow rotated returns. Recheck near-dominated designs with independent meshes, resolve thermal and mode failures and extend to Kelvin bucks. Retain RF-sensitive steps and validate impedance, decoupling and emissions before board release.

### M16f. Evolve routed neighborhoods

**Decision.** Put local search inside evolution. A clean DRC and low calculated converter loss can coexist with a long bootstrap connection or exposed feedback route. The electrical model does not resolve all auxiliary pin currents, pickup or stability effects. Preserve independent exploration, physical Pareto selection and the original parent. Allow a child to have its own children even when it takes a temporary step backwards on the electrical objectives.

**What the existing experiments suggest**

- The [joint loop](../joint/haslam-joint-loop.md) and [routed annealing study](../joint/anneal-and-repair.md) make route results part of the next placement decision. The [window analysis](../joint/window-outcomes-2611.md) found that skipping futile attempts alone failed to translate into useful work. Allocate saved trials explicitly.
- The [passive prior tests](../placement/passive-priors-2611.md) found worse results even with divider-only springs. The [forces study](../joint/forces-and-fields.md) also cautions against trusting a smooth cost as the final judge. Use pin affinity to propose a pose and measure its routed connections before selecting it.
- The elastic implementation in `haslam.elastic.loop` maintains gap memory and changes its step size with route churn. The host's `haslam.route.power_repair` looks for movable blockers. [Taut routing](../routing/haslam-taut-arcs.md) reduced corners, with mixed power-copper interactions. An edit needs enough clearance for its width after tightening. The packaged converter currently uses straight segments.
- [Adaptive large neighborhood search in freight scheduling](https://researchprofiles.ku.dk/en/publications/an-adaptive-large-neighbourhood-search-heuristic-for-the-pickup-a/) suggests competing removal and insertion strategies. [Molecular basin hopping](https://arxiv.org/abs/cond-mat/9803344) motivates evaluating a perturbation after local relaxation. [MAP-Elites](https://arxiv.org/abs/1504.04909) motivates retaining structurally different breeders. This pilot retains individual geometry leaders, without a full feature grid.
- [Any-angle robot path planning](https://js.aaai.org/Papers/JAIR/Vol39/JAIR-3912.pdf) motivates visibility checks between distant points. Here an existing two-layer grid finds a corridor, then the solver pulls visible chords between turns. This is a postpass on each new connection. It cannot find all paths available to a true any-angle planner. [OpenROAD's routability feedback](https://openroad.readthedocs.io/en/latest/main/openroad/gpl/README.html) suggests using observed congestion to revise placement. Start with the actual limiting land, via or conductor on the routed board.

**Current implementation.** Use `--joint --settle` on packaged boost and four-switch searches. After the first feasible batch, reserve a trial for these operators in each batch. They can also win extra trials from the M16e scheduler. Charge measured worker time, including unsuccessful edits. Rotate which parents get tried for each operator. Fully solve new local offspring to retain possible stepping stones. Only the requested axes decide which verified boards are published.

- Identify controller pins served by one or more two-land parts returning to modeled power nets. Open either long groups or groups limiting the width of supply tracks. Follow partner tails through unshared vias to taps and fixed terminals. Keep unrelated routing fixed. Test all 16 component angles, then route a bounded set of promising poses. Group insertion order and pose rank change across proposals.
- Reconnect with the two-layer maze. Reuse fixed copper masks across poses and check chords against swept clearance. Compare alternative bends and supply attachment points by available width and sheet squares. Reallocate widths using the existing transition-cost dynamic program. An abrupt transition stays legal. Check protected geometry, KiCad refill, DRC, connectivity, lands, return coverage and direct fields before accepting a board.
- Move two-terminal capacitors using internal links from the circuit model. Relocate a dedicated stitch within the existing plane core when possible. Keep the connector interfaces fixed.
- `signal_mm`, `internal_mm` and `steps` are optional minimization axes. The first sums drawn centerline length on nets outside the modeled power set. The second sums internal power-link endpoint distances excluding external wires. The last counts width changes at straight, degree-two endpoint joins. These quantities guide breeding. None is a measured EMI, stability or current-density margin. Sharp transitions remain available for intentional designs. The existing cold audit expects the four default objectives.

**Pilot evidence.** On the saved M16e boost loss leader the original BOOT via limited an adjacent VIN tap to 0.20 mm. The regulator EN connection and VIN divider tap have different roles. A supply net label alone does not establish the current through a resistor branch. The following is a fixed operator sequence on an existing parent. All part choices and geometry changes were generated by the operators. There are no per-reference coordinates or angles in the optimizer.

| Boost stage | Total mm | Outside power set mm | Width steps | Vias |
| --- | ---: | ---: | ---: | ---: |
| Original | 458.7 | 210.7 | 125 | 18 |
| Long groups | 268.7 | 82.5 | 87 | 14 |
| Blockers | 254.2 | 76.5 | 66 | 10 |
| Capacitor and return | 266.0 | 76.5 | 65 | 10 |
| Long groups again | 248.2 | 61.7 | 58 | 8 |

BOOT went from 78.2 to 3.67 mm, FB from 59.2 to 5.54 mm and EN from 15.8 to 4.08 mm. Non-axis-aligned copper increased from 12.0 to 51.9 mm. The final VIN tap used 1.4 and 2.4 mm sections. With bend changes alone the attachment had a 0.2 mm approach. Moving the attachment avoided this pinch. Worst loss went from 403.73 to 402.63 mW, ripple stayed near 55.46 mV and peak temperature rose from 37.75 to 38.15  degreesC. Treat the loss difference as unresolved at the earlier mesh sensitivity. On a four-switch pilot before adding tap sliding, moving a capacitor cut estimated loss from 1.798 to 1.769 W and peak temperature from 86.26 to 85.37  degreesC. A second four-switch lineage encountered a field triangulation error. Keep failures out of selection.

Two small fresh boost searches during development used 16 and 20 attempts, with overlapping seeds. The full replay recovered their four and three front entries respectively. The 20-attempt run covered 120 corner rows and 420 matched objective directions. These are integration checks. They do not measure speedup or establish broad frontier preservation for the final operators.

**Next experiment.** Compare M16e, a single final pass, in-generation moves and repeated perturbation with route-history memory. Use identical budgets, several seeds and independent cold reranking. Measure parent reuse, operator success excluding fallback, direct time, working set, step and detour distributions, and retention at matched time. Test a smaller placement radius after repeated failure, larger neighborhoods after repeated success, and explicit exploration of difficult alternate topologies. Extend to coupled multi-net compensation groups, non-rectangular obstacles on both faces, direct visibility during maze expansion and branch-specific current and impedance. Evaluate dynamic pickup, capacitor loop inductance and EMI before using route length as an electrical proxy. The current version still runs the full field solve for selected edits.

### M16f.2. Field-guided evolution

Use `--joint --relax 1` or `--joint --relax 2` in the packaged boost and four-switch solver. Both imply the M16f portfolio. M16e and M16f remain available for comparison. Only the specified axes govern publication. Loss, ripple, peak temperature and current headroom are the defaults. `copper_W` and `emi_J` can additionally select worst broadband copper dissipation and peak commutation energy. The latter is a loop proxy with no claim of radiated emissions accuracy.

1. **Continuous relaxation.** On selected offspring, move a two-terminal part along the attached route tension subject to body, land, clearance and via checks. Adjust unconstrained bends toward a straight run with backtracking. Retain junctions, protected nets and component angle options. Repeated edits occur across generations. This is bounded coordinate descent with discrete topology proposals.
2. **Congestion memory.** Charge each limiting foreign obstacle's net with the estimated sheet-square cost of the blocked branch weighted by squared current. Carry decayed pressure in the lineage and use it to rank support groups to reopen. Pressure is aggregated by net. A future version should localize it spatially on large boards.
3. **Adaptive neighborhoods.** Change the pose search radius and number of groups with stalls and parent reuse. Round two also expands following edits with no component motion. These are exploration budgets, never feasibility limits.
4. **Incremental routing.** Retain unrelated branches, reopen support groups, reuse fixed clearance masks across poses, modify local tap and bend geometry and recheck the whole materialized board. Count exact retained segments including width. Scalar estimates may prioritize moves. Each accepted copper change still gets full direct field extraction.
5. **Branch estimates.** Undo Joule-factor scaling to recover mean sheet current from the first two in-plane channels. Intersect each track's transverse cut with triangles of the corresponding net and layer, integrate signed flux for each port, then contract with the complete per-corner port second moment. Report the worst RMS estimate. Missing coverage stays unknown. The estimate uses the static port basis. Overlapping tracks and pours share copper, cuts may intersect a junction and this approximation omits local high-frequency redistribution. Actual scoring uses the coupled broadband model.
6. **Any-angle search.** Construct a local visibility graph around expanded track, pad and via corners. Test every graph edge against swept clearance, then choose a shortest visible path to one of several tree taps. A direct chord is the fast case. Use the two-layer maze for a blocked corridor. Vertex and target limits bound search cost and can exclude a better homotopy. The general maze remains rectilinear.

**Round-two decision.** Round one placed the boost output capacitor close to its controller and substantially lowered the loop energy estimate. Buck-boost had many descendants from the same narrow seed, fewer eligible starts and a worse loss leader than M16f. The second revision reuses a strong electrical option in independent placements, alternates broad exploration, cycles actual objective extremes when choosing parents and tries a local split on high-current traces where only part of the span is clearance-limited. Sharp steps remain legal. Judge the resulting change by direct simulation.

**Experimental design.** Four serial arms per rail, one assignment per proposal, batches of four, four workers, single-thread BLAS, seeds 162107 and 162109. The boost brief is 5–9 V to 12 V at 1 A. Four-switch is 8–16 V to 12 V at 2 A. Both include 75% endpoint loads and both stress factors. Count fully completed search batches by 144 s and 240 s respectively, including setup. Finish the batch crossing the deadline, then exclude it from comparisons. Export and independent audit are outside this selection window. Peak sampled RSS covers the full search process including overrun and export, with Python parent and workers, no external KiCad memory, possible shared-page double counting. These are equal wall budgets on one machine with scheduling noise, not repeated estimates of CPU speed. The earlier arms use their existing switches in the same checkout. The second revision is an informed iteration on the same briefs and seeds, so it needs fresh held-out tests.

| Rail | Arm | Attempts | Valid / assigned | Peak MiB | Worst loss W | Peak C | Ripple mV | Copper mW | Loop nJ | Pooled |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Boost | M16e | 44 | 39/40 | 1230 | 0.41300 | 40.08 | 107.15 | 58.5 | 13.69 | 0/13 |
| Boost | M16f | 48 | 48/48 | 1239 | 0.41239 | 40.07 | 107.14 | 57.9 | 13.69 | 3/13 |
| Boost | Round 1 | 40 | 40/40 | 1330 | 0.39794 | 39.95 | 53.54 | 49.5 | 3.25 | 5/13 |
| Boost | Round 2 | 48 | 44/44 | 1204 | 0.39535 | 39.82 | 103.88 | 47.1 | 3.32 | 5/13 |
| Four-switch | M16e | 28 | 14/28 | 1819 | 2.23927 | 101.71 | 143.30 | 685.1 | 78.14 | 2/5 |
| Four-switch | M16f | 24 | 14/24 | 1818 | 2.07366 | 92.90 | 143.85 | 433.8 | 26.74 | 2/5 |
| Four-switch | Round 1 | 20 | 12/20 | 1884 | 2.27458 | 101.90 | 145.71 | 550.6 | 45.41 | 0/5 |
| Four-switch | Round 2 | 24 | 16/24 | 1771 | 2.19507 | 92.58 | 142.08 | 538.7 | 136.91 | 1/5 |

Each row reports metrics of the lowest-loss board. The pooled column counts physical identities on the combined four-axis frontier. Comparing the previous long M16e run directly to this shorter run would conflate search budget and seed with algorithm changes. Both new versions need the earlier archives. The second round produced 44 eligible boost assignments versus 48 for M16f, with four unsuccessful routing attempts in its window. Same attempt throughput does not guarantee equal valid throughput. The best new four-switch board saved only 0.32 C against the M16f loss leader for 121 mW more dissipation and about five times the loop-energy proxy. Prefer M16f on this brief unless other requirements justify that trade.

**Verification.** Out of 276 attempts, 268 assignments covered 218 distinct model, stack and geometry identities. Cold direct evaluation admitted 227 assignments representing 193 unique valid designs. Export the actual board, check hashes and DRC, re-extract without reuse and reverse stress and line order without pruning. The 2,821 matching corner rows out of 3,222 completed cases had zero maximum difference in all seven compared metrics. The 167 fully scored valid search assignments yielded 8,056 agreeing objective directions including 464 parent-child directions. Direct enumeration recovered every per-arm frontier, with no missing or extra entries. The pooled sets have 13 and five members. Recomputing with copper dissipation and loop energy added gives 21 total members. Do not infer six-axis recall from four-axis pruning. Use the direct archive or select all six axes from the outset.

Among distinct valid pairs sharing circuit and stack, shorter drawn length predicted lower copper loss in 1,166 of 2,357 non-ties and lower total loss in 1,107. This is a descriptive correlation in a selected sample. The pair counts are dependent. Neither a length objective nor a blanket preference for more copper resolves these trade-offs. In the two revisions, 15,096 of 19,321 modeled-power track sections had complete cross-section coverage. Do not interpret missing samples or auxiliary conductors outside the field model as zero current. Exact unchanged segment counts over incremental round-two proposals were 3,158/4,044 and 1,345/1,781. Visibility routing was mainly useful on boost. Four-switch still often fell back to the maze.

Independent ngspice replay of all eight timed loss leaders covered 112 operating cases, with maximum absolute differences of 0.473 microvolts output, 0.193 microvolts ripple, 1.924 microamps peak and 21.39 microwatts conduction loss. The independent decks share extracted networks and operating duties. Serial 1.35 mm pitch checks against nominal 1.5 mm on these leaders changed loss by at most 6.68 mW, ripple by 0.313 mV, temperature by 0.128 C and headroom by 0.883 mA. Both rails retained their lowest-loss arm. Neither replay validates absolute EMI, thermal calibration, controller stability, manufacturability or global optimality.

**Separate electrical control.** After freezing the timed results, reuse each loss leader's copper and try every footprint-compatible assignment in the input library. Four of eight boost and eight of eight four-switch options passed the model checks and direct replay. At 400 kHz with 10 uH and 47 uF, the boost has 0.39535 W loss and 53.61 mV ripple. The 22 uF option saves under 5 microwatts at 103.88 mV. On the M16f four-switch copper, the same 10 uH and 47 uF combination gives 1.86018 W, 89.49 C and 76.21 mV, versus 2.07366 W, 92.90 C and 143.85 mV for 15 uH and 22 uF. Differences of a few microwatts are below mesh resolution. These are modeled options, subject to actual part qualification and compensation checks. For the two highlighted variants, ngspice replay across 28 cases differed by at most 31.74 microwatts in conduction loss and 0.167 microvolts in ripple. Finer mesh changed total loss by less than 1.3 mW. See [numerical results](converter-m16f2.json).

**TODO.** Reserve a measured part of the search budget for compatible electrical options on diverse finalists and transfer promising assignments among lineages. Compare against more placements under the same deadline on held-out seeds and specifications. Extend field coverage at junctions and auxiliary loops. Test whether branch estimates predict direct changes under controlled moves. Track commutation energy alongside thermal gains and validate high-frequency loop behavior independently. Check real capacitance under bias, winding and core losses, component cost, availability and control stability before recommending a build.

### M16g. Allocate search time between copper and components

Use `--joint --relax 3` for packaged boost and four-switch stages. This is an experimental alternative to M16f.2. It retains the required constraints, protected nets, 22.5 degree part rotations, sharp transitions and default four electrical axes. Neither length nor a minimum desirable trace width is a feasibility gate.

1. **Transfer compatible assignments.** On each new routed geometry, rank donor circuits from earlier frontier members in the same footprint, terminal and drive family. Also explore under-sampled models and the circuit-only pilot. Reuse only geometry extraction. Solve the compensation, operating corners and thermal feedback for each assignment. Voltage, switching frequency, loss and current predictions are never copied from the donor.
2. **Allocate by measured worker time.** Charge routing and field setup to the geometry operator. Charge added component trials to the electrical operator. Use recent campaign evidence accumulated across generations, a one-trial cost regularizer, an exploration bonus and periodic independent starts. The electrical trial count ranges from one to the variant cap, three by default. Incomplete or failed trials consume resources. The online policy is a heuristic. Repeating an identical seed can give different allocations because measured time enters the policy.
3. **Sample branch current in context.** Integrate five transverse cuts of each modeled power segment. Use the maximum RMS over complete cuts for ordering, keeping signed port correlation and a count of multi-cut evidence. Unknown stays unknown. This helps at holes and junctions but does not partition a continuous pour uniquely or resolve full AC current redistribution at a branch. On auxiliary dividers with two known resistors between a modeled source and ground, check connectivity with each midpoint interrupted. Attribute the DC divider estimate only to cuts that disconnect the two resistor terminals under a zero input current assumption. Other control and gate currents need device evidence. These estimates never add to reported loss.
4. **Learn from direct changes.** Reward frontier survival and the signed fraction of improved axes, including loss, temperature, copper loss and commutation energy, against the same circuit on a parent or a changed circuit on identical copper. Failed proposals and fallback moves are distinguished. A lower estimated sheet resistance can still worsen the complete converter. Only the requested objectives determine dominance.
5. **Retain method diversity.** Save `bank-*.json` after each batch with per-method nondominated sets from the verified records, global leaders, trials, costs and credits. Sample these method archives as well as global extremes. An archived stepping stone need not be globally competitive. State persists between generations in a run. It is not imported from another design or seed.

**Prevent and reopen clearance restrictions.** In reserved starts, project power links between actual lands, keep the active terminals fixed, and move nearby support parts on legal sites to reduce current-weighted width deficits. During routing, increase traversal costs beside routed power conductors and block foreign drill centers inside their requested clearance on the first pass. Reserve width in proportion to the square root of the relative load weight. Release drill restrictions first and then the soft costs if necessary. The converter binds a private mask callback to the reviewed two-layer router. No change is made to the trusted buck module or its evidence. A public per-net mask hook would simplify that integration.

On evolved boards, identify foreign pads and drills bounding the legal swept width. Probe normal and oblique translations, moving attached segments on both layers and maintaining stitch assignments where applicable. Rank the opening by potential reduction in current-squared sheet squares less the extra burden on displaced branches. Reallocate widths and recheck the materialized board, including connectivity, clearances and return fill. The local operator is limited to one blocker per proposal and two-land movable parts. It cannot fix every package escape or a whole row of mutually constraining blockers.

**Comparison protocol.** M16f.2 revision 2 gets the original single assignment per layout. M16g chooses up to three within the same deadline. Use the same fresh seed, library and line/load cases per pair, four search workers, batches of four and single-threaded BLAS. Search begins before setup. Include only whole batches finished by 300 s (boost) or 500 s (four-switch). Final overrun, export, verification and diagnostic crossovers are excluded from ranking. Peak sampled Python process-tree RSS includes export and overrun, may double count shared pages and omits external KiCad. The runs were serial with some overlapping diagnostics and variable host load. This is one paired campaign per brief. The new briefs, seeds and layouts are distinct from M16f.2's earlier study. M16g was developed while baseline diagnostics were available. These results are exploratory, not a blind generalization test.

The timed campaign initially used a direct mask hook. To keep the existing buck revision intact, the same mask was subsequently bound locally. Replay from seed reproduced the copper, generator style, accepted attempt and reservation pass for all nine successful reserved starts on each rail, including the last batch. The small adapter cost was not separately timed.

| Brief | Arm | Attempts | Different copper | Valid / assigned | Peak MiB | Loss W | Peak C | Ripple mV | Copper mW | Loop nJ | Pooled |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 5.5-9.5 V to 12 V 1.1 A | M16f.2 | 104 | 89 | 88/89 | 1445 | 0.43411 | 40.05 | 41.02 | 45.62 | 3.23 | 6/9 |
| Boost | M16g | 68 | 59 | 75/75 | 1507 | 0.39608 | 37.89 | 55.85 | 45.86 | 12.77 | 3/9 |
| 8.5-15.5 V to 12 V 1.85 A | M16f.2 | 76 | 75 | 60/75 | 2113 | 1.28378 | 70.22 | 80.60 | 225.71 | 30.42 | 1/9 |
| Four-switch | M16g | 56 | 54 | 63/71 | 1789 | 1.24986 | 65.86 | 112.15 | 250.92 | 33.31 | 8/9 |

The measurements describe each timed loss leader. Both briefs include 75% loads at both input endpoints and two stress levels. M16g attempted 31% fewer layouts overall, scored 146 assignments versus 164 and returned 138 valid assignments versus 148 on unpruned replay. The boost run had a particularly slow batch, with one 57 s solve group. These data do not establish a throughput gain. A single slow worker can hold up the other three at the batch boundary.

**Verification.** The 310 timed assignments represent 301 distinct model/stack/geometry combinations on 266 distinct copper hashes, none shared with the earlier M16f.2 study. 278 distinct combinations on 246 different copper geometries passed direct evaluation. Re-exporting fresh boards, checking copper and connectivity, disabling field reuse and pruning and reversing line and stress order produced 4,150 completed cases. The 3,402 matched rows had zero difference on seven electrical/thermal metrics. All 16,228 strict objective directions agreed, including 548 parent-child comparisons. The independently enumerated frontiers matched each saved time-window frontier. The four-axis pooled sets have 18 members across the two briefs, with 11 supplied by M16g. With copper loss and commutation energy added, the direct archive contains 28 pooled members. These are sampled frontiers. No claim is made for unexplored candidates or six-axis screening recall.

**Where the clearance edits helped.** Among scored M16g power sections, five cuts increased complete coverage from 16,838 to 18,305 of 21,377 sections. An additional 516 auxiliary sections had a divider DC estimate. Ten matched edits opened a limiting clearance (seven drills and three passives). All ten reduced worst-case copper and total loss, nine reduced peak temperature and nine reduced the loop-energy proxy. These are selected compound proposals including bend relaxation and width allocation. The individual contribution of a move is not isolated. All successful timed reserved starts needed a relaxed drill mask. In the boost loss leaders, length for which a via was the nearest constraint below the 2.4 mm width option fell from 4.26 mm to zero. On four-switch it increased from 34.14 to 54.09 mm. This geometric diagnostic does not imply all those tracks should be wide.

**Factorial control.** Both timed M16g leaders chose 400 kHz and both M16f.2 leaders chose 600 kHz. Holding copper fixed and exchanging the compatible electrical assignments after timing exposed the confounding effect. M16f.2 copper had lower loss at both frequencies on both briefs. At 400 kHz it gave 0.39192 W and 38.38 C on boost and 1.22662 W and 67.55 C on four-switch. M16g was cooler at that frequency. At 600 kHz on M16g copper, losses were 0.44042 W and 1.30645 W. The control includes the corresponding frequency-dependent support networks. No control result enters the timed archive.

Six leaders including the two crossover minima were replayed with ngspice at 84 operating points. Maximum differences were 32.47 microwatts conduction loss, 0.221 microvolts ripple and 2.46 microamps peak current. The decks share extracted networks and operating duties. At 1.35 mm versus 1.5 mm target pitch, worst absolute changes were 2.65 mW, 0.147 mV and 0.047 C or less. The loss ordering survived. This checks solver consistency and mesh sensitivity, not hardware, absolute EMI or device qualification. See [numerical results](converter-m16g.json).

**TODO.** Carry both geometry strategies forward. Reserve time for a small electrical cross-product on the best copper from each lineage, within the search deadline. Train placement and route choices on matched electrical assignments. Try graded via costs instead of first-pass exclusion, coordinated moves of multiple blockers and explicit return inductance for control loops. Retain an option to explore sharp impedance steps. Replace synchronous batch stalls with a bounded queue and compare repeated held-out seeds before changing defaults.

### M16h. Coordinated clearance and asynchronous evolution

Use `--joint --relax 4` for the packaged boost and four-switch search. The deterministic field and circuit checks remain the acceptance path. The scheduling order depends on observed completion times. Search policies are compared with a common seed per brief, not assumed to be reproducible from a seed alone.

1. **Coordinated displacement.** Rank constrained power segments by potential reduction in RMS current squared times sheet squares. Probe several width targets. Move limiting two-land parts and drills along their individual clearance normals, extending a group to nearby blockers when necessary. Bound each group to six objects and reroute attached ends together, including both faces of a drill. Check the new bodies, clearances, protected nets, annuli, return assignments and added burden of the displaced branches. If simultaneous displacement fails, try a sequence of up to three smaller openings on the same candidate. The materialized board still has to pass connectivity, fill, geometry and solver checks. This is a bounded neighborhood, with no claim that all routes through a congested escape have been found.
2. **Graded clearance.** Replace the first-pass drill exclusion on graded starts with finite costs on the existing 0.1 mm lattice. Reprice the loss of attainable width against the actual segments routed before each new net, using relative load weights and distances to finite segments. Through holes pay for interference with either face. The price is a bounded proxy for excess sheet squares with a distinct via scale, quantized to integer search costs. Hard design rules remain impassable. Retries progressively reduce prices. The adapted queue keeps the admissible distance heuristic and checks the new priority increment bound. An isolated per-call binding keeps the reviewed buck solver unchanged.
3. **Finalist crossover.** Cross the current extremes and method leaders with missing compatible assignments, prioritizing a frequency change at fixed L and C. Interleave electrical work during evolution and give it priority for the final fifth of the deadline or two median proposal durations, whichever is larger. Without a time limit, finish missing crossover trials after launching the requested layout count. Respect the variant cap per layout. Re-extract the fixed board on an available worker, retaining the compensation network for the new assignment. Log late results separately. A new winner arriving near the cutoff may have incomplete coverage.
4. **Matched learning.** Estimate geometry merit by relative objective directions within the same entire component model and stackup. Average with a directly matched parent comparison when possible. This prevents a frequency change being credited to a routing move. Use signed merit, exploration and measured worker time to allocate geometry moves. Keep global extremes and the method archives for breeding. Publication still uses the requested Pareto axes.
5. **Asynchronous search.** One in-flight proposal per worker. Each proposal routes and solves as a unit or evaluates a missing electrical entry. The coordinator ingests completed results and immediately replenishes available slots without a generation barrier. Only already verified records may serve as pruning witnesses. Deadline membership is by explicit accepted identity, including holes in the launch sequence. Audit the timeline, rejected overruns and independently rebuilt fronts. Queued time includes dispatch and process startup, so the reported fraction in flight is not CPU utilization.

**Method.** Run M16f.2 revision 2, M16g and M16h on two new briefs. Use 6–10 V to 12 V at 1.2 A (seed 168887) and 9–15 V to 12 V at 1.7 A (seed 168889), including both endpoints at 75% load, full rated sweeps and two stress factors. Four workers, single-thread BLAS, 200 s boost and 330 s four-switch including setup. The baselines retain their original synchronized batches of four, one assignment per geometry for M16f.2 and up to three for M16g. M16h also permits up to three, within the same elapsed budget. Count only complete batches for the synchronized searches and completed tasks for the streaming search. Drain in-flight jobs before closing the pool. Final export, audits and fixed-circuit diagnostics do not enter the time windows. Peak sampled parent plus worker RSS includes overrun and export, excludes external KiCad processes and may double-count shared pages. Campaigns ran serially on a shared machine with varying background load and some development diagnostics. One run per brief does not establish repeatable throughput differences.

| Brief | Arm | Layout attempts | Valid / assigned | Peak MiB | Loss W | Peak C | Ripple mV | Copper mW | Loop nJ | Pooled |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Boost | M16f.2 | 56 | 53/54 | 1319 | 0.45328 | 40.31 | 75.81 | 64.54 | 3.50 | 0/5 |
| Boost | M16g | 40 | 50/50 | 1454 | 0.40328 | 38.24 | 109.92 | 52.77 | 13.49 | 2/5 |
| Boost | M16h | 36 | 51/51 | 1336 | 0.39712 | 37.87 | 106.84 | 52.47 | 2.89 | 3/5 |
| Four-switch | M16f.2 | 44 | 40/42 | 2110 | 0.92444 | 57.17 | 88.87 | 199.34 | 18.87 | 4/12 |
| Four-switch | M16g | 40 | 45/49 | 1653 | 0.93846 | 57.36 | 89.08 | 211.69 | 19.00 | 4/12 |
| Four-switch | M16h | 34 | 41/45 | 1765 | 0.91859 | 56.84 | 88.95 | 194.22 | 19.39 | 4/12 |

Metrics describe each run's lowest-loss board. M16h allocated 18 crossover jobs on boost and 12 on four-switch, of which 21 varied frequency alone at fixed L and C with associated compensation. Eight late jobs were excluded. Timelines recorded 52 pairs in which a later task finished first. M16h tested 96 assignments versus 99 for M16g and 96 for M16f.2 across the two windows. It explored fewer layouts and did not demonstrate an aggregate speedup. Geometry and electrical jobs currently re-extract independently. Revisit worker affinity and bounded reuse before increasing crossover volume.

**Independent checks.** The 250 layout attempts produced 291 timed circuit assignments across 278 distinct model/stack/geometry combinations. The 221 distinct copper hashes had no overlap with the M16g and M16f.2 study archives. Cold evaluation re-exported each assignment, checked KiCad geometry and connectivity, solved without pruning or field sharing and reversed line and stress ordering. It admitted 267 unique combinations on 213 distinct copper geometries. Across 3,980 completed operating cases, 3,429 overlapping rows agreed exactly on seven compared metrics. All 13,920 strict objective directions (796 parent-child) and four ties agreed. Direct enumeration reproduced each of the six saved window fronts without omissions or extras. On the combined four-axis fronts M16h contributed seven of 17 physical designs. M16g contributed six and M16f.2 four. Including copper dissipation and commutation energy as additional objectives yields 26 members on the unpruned direct archive. No search is guaranteed to discover the full design space.

The six timed loss leaders and two M16h ripple leaders covered 112 ngspice points. Maximum errors were 30.50 microwatts conduction loss, 0.242 microvolts ripple and 2.84 microamps peak current. Among the three loss leaders on each brief, all 252 matched operating-point comparisons of ripple, peak current and conduction loss agreed with SPICE. At 1.35 versus 1.5 mm target mesh pitch all 24 pairwise objective directions were preserved. Maximum changes over the eight designs were 1.94 mW, 0.095 mV, 0.038 C and 0.271 mA or less. The SPICE comparison shares extracted networks and duties. These checks establish numerical consistency for this sample. They do not provide absolute EMI, control-loop, thermal or hardware calibration.

**Fixed circuit.** Compare each winning board with a common 10 uH, 22 uF assignment at each frequency. These separate diagnostic solves cannot promote a board in the timed archive.

| Brief | Frequency | M16f.2 W | M16g W | M16h W |
| --- | ---: | ---: | ---: | ---: |
| Boost | 400 kHz | 0.41115 | 0.40328 | 0.39712 |
| Boost | 600 kHz | 0.45328 | 0.44752 | 0.43887 |
| Four-switch | 400 kHz | 0.92444 | 0.93846 | 0.91859 |
| Four-switch | 600 kHz | 0.96906 | 0.98310 | 0.96338 |

**Interpretation.** All five matched simultaneous openings and one smaller sequential opening reduced modeled copper and total loss, temperature, loop energy and ripple. Edits include subsequent bend and width optimization, and two four-switch comparisons share a parent geometry at different frequencies. Boost via-limited length fell from 41.26 mm on M16g to zero on M16h. Four-switch increased from 60.37 to 63.27 mm despite lower loss. These diagnostics identify the closest clearance constraint below the 2.4 mm width option. They do not measure conductor dissipation. The four-switch board still uses 47 vias, seven on LX and seven on VCC. The 116.3 mm VCC route and 62.8 mm boost COMP route warrant explicit auxiliary impedance, injection and return-path modeling.

The boost winner also reached 54.90 mV at 47 uF versus 106.84 mV at 22 uF in the timed search. Four-switch needed a separate untimed check on the same winning copper. The 47 uF assignment reached 48.45 mV versus 88.95 mV and passed 18 additional SPICE cases. Estimated penalties of 8 and 13 microwatts respectively are far below mesh sensitivity. Capacitance under bias, availability and qualification still matter. See [numerical results](converter-m16h.json).

**TODO.** Preserve the different search strategies. Prioritize both capacitance and frequency coverage on winning copper before transferring additional donors. Improve auxiliary rail and compensation modeling. Test repeated seeds and wider controller families, measure crossover cache costs, and compare graded routing and displacement separately before changing defaults.

### M16i. External control paths and coupling in the frontier

Use `--joint --relax 5` for packaged boost and four-switch stages. The default ordered axes minimize worst loss, ripple and temperature, maximize current headroom, minimize near-clock pickup and maximize minimum averaged phase margin. The first suggestion follows the chosen axis order. Use `--axes noise_V loss_W ripple_V max_C headroom_A phase_deg` to put pickup first. No extra ripple, coupling or margin threshold. Existing eligibility and operating-domain checks still apply. M16h remains available as level 4.

1. **External network.** Recover saved copper, filled zones, pads, plated vias and stack from the exported board. Use aggregate trace squares, barrel resistance and an approximate external series inductance for FB, COMP, CZ, VCC and bootstrap connections. Solve the actual divider, type-II passives, transconductance, bootstrap and VCC bypass networks. Report external drive impedance per ampere at the switching frequency. Add the dissipation of the feedback and enable dividers and AC feedback and compensation resistors to loss and recompute efficiency. This is a one-way correction after the power solve. It does not heat the board again or predict internal gate-drive consumption.
2. **Coupling.** Short cells occupied by each net in a two-sheet electrostatic network at 0.125 mm pitch. Each sheet carries the lateral flux in half of the core and vertical links traverse the core with relative permittivity 4.2. Add five expanding air volumes on each face starting near 0.75 mm. Without these volumes the sheets spuriously screened widely separated conductors. A discarded boost pilot changed from 8.9 pV to 79.6 µV on one layout after adding the exterior. The limited lateral air extent and coarse outer cells remain approximations. Aggregate distant free cells in groups of four per side. Eliminate free potentials, check reciprocity, charge conservation and mutual signs, then use the resulting Maxwell matrix in a complex nodal solve. SW and LX get coherent RMS phasors from each simulated switching sequence, with the existing 8 ns edge assumption. Bootstrap capacitors follow their own switch nodes. Other unmodeled nets are AC grounds. Divide the resulting compensation voltage by the transfer from a differential amplifier input. Report the fundamental, RMS through harmonic nine and worst near-clock transfer norm. The default noise objective takes the maximum over operating cases and over three probes using the same fundamental excitation at the actual clock and the clock plus or minus the compensation target. The probes test susceptibility. They do not predict sideband energy.
3. **Loop.** Drive the divider from the output, include return loading from the coupled matrix, and close the existing current-mode averaged plant through the computed compensation response. Interpolate unity crossings below half the actual switching frequency and retain the least phase margin. The near-clock calculation is separate from this low-frequency model. Neither proves sampled-data stability. No package parasitics, magnetic pickup into auxiliary loops, shared ground bounce, nonlinear rectification, IC supply rejection, internal gate charge or jitter model. Values of distributed branch impedances and absolute pickup need physical correlation. Keep close choices until refined.
4. **Routing.** Let the optimizer regenerate the routing tree on a parent placement with new branch priorities, via penalties and layer choices. Price exposure of sensitive traces to SW, LX and bootstrap routing on both faces. No extra clearance rule. Existing geometric protection disables global rewiring. Track unsuccessful regeneration separately from the independent-placement fallback.
5. **Electrical sweeps.** Prefer resident finalists, rotate the first change among frequency, C and L, then cover untried dimensions within the variant budget. Recompute compensation and every corner for each compatible model. Each worker holds at most two full extractions keyed by board hash, physical signature and stack. Retain the original copper and compatibility checks. Disable the four-axis early dominance shortcut in level 5.

**Protocol.** The two previously unused briefs are 5.75–9.75 V to 12 V at 1.15 A and 8.75–15.25 V to 12 V at 1.65 A. Include the 75% endpoint loads, rated sweep and two stress levels. Use seeds 169223 and 169229, four workers and single-threaded BLAS. Each arm receives 320 and 500 seconds including setup. M16h permits three assignments per layout and M16i four to test all three electrical changes. Only completed tasks enter the ranking. Draining and export extend observed wall time. Sample parent plus Python worker RSS every 100 ms, excluding external KiCad processes and potentially double counting shared pages. One sequential run per brief on a shared host with background activity and development probes is indicative only.

Re-export each accepted assignment through KiCad, re-extract the direct field without reuse and reverse stress and line order. Compare strict pair directions and brute-force nondominance to each published frontier in its own axes. Then rescore both populations on the six common axes and refine the electrostatic mesh to 0.09 mm. These common comparisons include cold-feasible M16h assignments pruned during its search. Independent ngspice AC decks check each source and reference transfer at target crossover, clock and ninth harmonic for the largest predicted pickup case. They share the extracted capacitances. For the 0.09 mm winners, check 0.0625 mm, refine the power mesh and replay switching events in transient SPICE. Transient conduction excludes the separately estimated switching, AC increment and auxiliary terms. These tests measure numerical agreement and sensitivity, not measured EMI or global optimality.


**Results.** See [machine-readable results](converter-m16i.json). The 258 assignments contain 236 distinct copper and circuit pairs on 144 copper geometries. Seven assignments failed application checks. All 3,604 operating cases completed. The 16 late tasks are excluded.

| Search | Assignments | Distinct copper | Cold eligible | Electrical jobs / hits | Sampled peak MiB | Own front | Common front at 0.125 mm | Retained / 0.09 mm front |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Boost M16h | 58 | 38 | 58 | 19 / 0 | 1737 | 14 | 45 | 43 / 45 |
| Boost M16i | 72 | 43 | 72 | 29 / 26 | 2493 | 51 | 51 | 49 / 49 |
| Four-switch M16h | 56 | 40 | 53 | 16 / 0 | 2001 | 7 | 44 | 44 / 44 |
| Four-switch M16i | 72 | 45 | 68 | 27 / 26 | 2487 | 47 | 47 | 46 / 49 |

M16i finished 26% more assignments and used more memory. All 232 published eligible scores matched the reverse-order rebuild on their original axes, including the 52 cache hits. All four published sets matched exhaustive dominance, with no strict direction errors. The finer field kept the order of all power objectives. Pickup order changed in 110/2556 boost and 55/2278 four-switch comparisons on M16i. Phase order changed in 32 and 23. Median absolute relative pickup change was 7.4% and 3.4%, with 90th percentiles of 17.6% and 10.6%. Exact cold agreement does not imply mesh convergence. The independent AC checks covered 14,724 complex entries with maximum absolute transfer difference below 1.2e-9 V/V.

At 0.09 mm, M16i contributed 49/80 combined six-axis boost points and 26/70 four-switch points. On loss and pickup alone it contributed 6/8 and 1/3 respectively. M16h missed its own quietest boards on both original four-axis fronts. The combined four-switch low-loss winner (M16i) predicts 0.9205 W and 44.52 mV pickup. An M16h alternative at 0.9984 W predicts 0.115 mV. Both use the same 400 kHz, 10 µH and 22 µF configuration. The M16i boost efficiency winner predicts 0.3987 W and 0.250 mV. A 0.4336 W option lowers pickup to 0.019 mV. The absolute boost pickup minimum costs 1.263 W. Displayed per-arm trade-offs minimize the sum of normalized loss and pickup on the two-axis edge. This display choice has no effect on the optimizer.

Across 14 distinct finalists and 188 transient SPICE replays, maximum discrepancies were 0.73 µV output, 0.41 µV ripple, 3.25 µA peak and 35.6 µW conduction loss. The finer power mesh moved results by up to 12.0 mW, 0.42 mV ripple and 0.161 °C. All remained in model limits. The third field resolution moved boost trade-off pickup from 19.08 to 25.98 µV and the M16h quiet four-switch board from 115 to 131 µV. The quiet and efficient designs remain well separated but absolute voltages have not converged. No release recommendation.

**TODO.** Retain M16h as a source of diverse seeds. Of 13 matched rewire comparisons, only two lowered pickup and one lowered loss. Prefer selective branch replacement with intact return structures and use extracted coupling sensitivities to choose edits. Improve exterior resolution and add uncertainty-aware retention at close margins. Validate on additional seeds, introduce multiport return and inductive injection, and measure actual drive spectra and closed-loop response before relying on absolute pickup. Model component tolerances and nonlinear interference effects in the closed loop before making claims about noise-induced efficiency loss or instability.

## M17. Independent acceptance and host handoff

- [ ] Freeze held-out briefs, scenarios, model hashes, machine settings and the immediately preceding implementation before timing. Include paraphrases, missing units, contradictory constraints, unsuitable mandatory chips, uncommon packages and novel voltage ratios. Log time to first feasible board, total time, peak RAM, catalog coverage, initial submission completeness and additional questions. Count unknowns separately from confirmed errors.
- [ ] Run hundreds of design variations across distinct architectures, operating regions, layouts and component choices. Publish counts by family and unique physical board. Compare small spaces exhaustively and larger ones against withheld direct evaluations. Record sign errors, absolute and relative errors, feasible-design recall, frontier misses and extras, objective regret and runtime by stage. Match exact aliases separately. Establish numerical acceptance budgets from independent controls before tuning. Do not present a finite search as proof of global optimality.
- [ ] Verify conservation, polarity, operating mode, current stresses and loop response against analytic limits, independent SPICE decks and held-out manufacturer data. Check field, transient and thermal convergence. Document shared assumptions and discrepancies. Use hardware later for calibration and release qualification. Rerun host checks on generated finalists. Keep solver research evidence and manufacturing readiness separate.

## M18. Additional converter classes

- [ ] Introduce isolated flyback first, followed by forward, bridges and resonant stages. Add transformer construction, leakage and interwinding models, flux balance, reset and clamps, isolation feedback, common-mode coupling, barrier geometry and dielectric review. Treat switched-capacitor architectures as a separate provider family.
- [ ] Scope offline AC input, power factor correction, high-energy storage and mains isolation as separate qualification programs. Require application-specific safety evidence and independent review before any fabrication claim. Earlier low-voltage validation does not cover these classes.

## Next implementation slice

M13b starts with independently reviewed, revision-bound component facts and application compatibility. Qualify a third controller through the catalog and compare its compiled netlist and model domain before expanding operating points in M14.
