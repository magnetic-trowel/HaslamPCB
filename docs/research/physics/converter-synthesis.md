<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# M13–M18. General-purpose switching converter synthesis

**Research roadmap.** Development stays in the physics submodule. The M12e buck remains a reproducible control. See [M17b](#m17b-profile-first-acceptance) for hosted profile acceptance, [M17c](#m17c-component-specific-light-load-models) for part-specific idle behavior and [M18](#m18-additional-converter-classes) for the isolated flyback provider. [M18b](converter-m18b.md) adds host barriers, component envelopes, conduction modes, feedback checks and a nonisolated cell buck.

**Model status.** Read the [post-M16b corrections](#post-m16b-model-corrections) before interpreting historical performance or thermal rankings.

## Project focus and decision log

**Deliverable.** A reusable switching converter submodule. Given an electrical request and board context, generate a small set of efficient, placeable physical implementations plus their evidence. Keep the engine capable of returning the remaining Pareto alternatives. Measure how useful those implementations are when placed in the host board. The larger HaslamPCB system owns global placement, interconnects and allocation of board area.

**Boundary to develop.** This is the proposed contract for future integration. The timed studies below cover isolated converter stages only.

| Host supplies | Module returns | Recheck after placement |
|---|---|---|
| Rail ranges, load cases, source and load impedances, allowable port regions and orientation | Port geometry, polarity, current waveforms and validity range | Host path drop, source interaction, return continuity and regulation at the load |
| Stackup, copper rules, available outline, keepouts and escape corridors | Component and copper geometry, occupied layers, allowed transformations and reserved access | Clearances, access, joins, unintended loops and nearby copper |
| Shared return and nearby sensitive nets, thermal spreading and ambient conditions | Return and stitching requirements, coupling sensitivities, dissipation map and assumptions | Boundary-dependent pickup, cross-module interference and thermal interaction |

Resolve local physics once where valid, then reuse it across host placements. Keep a dependency key for the module and its boundary conditions. Re-evaluate changed interfaces and rerun local extraction where the assumptions fail. Validate that approximation against small fully coupled boards before relying on it for production. Do not assume a stand-alone winner is the best embedded module.

**Working practice.** Keep the benchmark manifest, protocol, source revision, raw results and short decision together. Before changing the optimizer, identify the module-level outcome expected to improve and the control that could disprove it. Keep a single integration owner. Independent reviews can check benchmark leakage, numerical assumptions or host interfaces against a specific revision. Record unresolved disagreements here. Chat history is optional for reproducibility.

| Decision | Basis | Reopen when |
|---|---|---|
| Keep M16n opt-in | Improved the four-switch trade-off set but lost throughput and both efficiency races in the first comparison | Matched multi-seed comparisons show reproducible benefit |
| Keep publication separate from breeding | Correlated error estimates have limited evidence | Cold checks support tighter publication across independent cases |
| Run M16o.1 and M16o.2 on packaged converter stages | A new scheduler needs a common live comparison and a complete bounded control | Evidence below and subsequent host-context tests |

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

### M16j. Shared returns, feedback pickup and movable trace centerlines

Enable with `--joint --relax 6` on the packaged stages. Keep the six M16i default objectives and extend `noise_V` to include coherent lower-divider induction and shared ground. Optional axes include `electric_V`, `ground_V`, `magnetic_V`, `edge_shift_s`, `duty_span` and `clip_fraction`. They are minimized. The comparator experiment also contributes to parent selection. No fixed noise, ripple or timing limit. The software generates and evaluates every layout.

1. **Shared ground and induction.** Recover RMS phasors of all five power ports by integrating the affine periodic states at harmonics 1–9. Use the actual stress, thermal factors, switching frequency, effective inductance and diffusion modes. For each frequency, project the reconstructed surface currents onto a reciprocal unit-current solution from the low feedback resistor ground to the controller ground contacts. Use linear triangular surface conduction on foils and barrels. Check residual and dissipation against the terminal voltage. Integrate a regularized vector potential against this return and the oppositely directed sense path. Use a shortest path through actual touching FB pads, traces and vias with straight closures through the resistor and package. Combine the two voltage contributions with the electric disturbance with sign and phase, including the existing near-clock probes. Report the individual mechanisms before lower divider weighting. Their maxima can occur at different operating points and must not be added as magnitudes.
2. **Local 3D refinement.** In addition to lateral free-space aggregation and the five exterior air levels on each face, split the core near the projections of FB, COMP and CZ. Subdivide the vertical flux link into two series half-depth links, retaining a midplane of lateral flux locally and repartitioning lateral thickness between its surfaces. Test charge conservation, reciprocity and mutual signs after elimination. This is a local finite-volume approximation. Pitch and air coarsening still influence the answer.
3. **Nonlinear current-command sensitivity.** Apply the nine-harmonic input to the actual external network and averaged current-command gain with its existing pole. Sweep relative phase, clip to the modeled current range, and find the first crossing of a local linear rising current ramp within the permitted pulse range. Report worst absolute displacement, duty span and upper clipping fraction. This is an ideal comparator experiment with an assumed ramp, not measured jitter. The unknown internal blanking, slope compensation, delay, gate waveform, supply rejection, sampled-data feedback and mode transitions prevent a claim about absolute stability or noise-induced efficiency. Do not feed an assumed duty perturbation back as measured switching loss.
4. **Selective rerouting and lateral expansion.** Regenerate a degree-two chain between fixed top-side anchors, preserving the rest of the routing. Allow layer changes and compare complete candidate paths. After ordinary width allocation, prioritize narrow branches using measured current where available. Search both signed offsets normal to the original segment at several distances, retaining fixed endpoints. Include both connecting segments in sheet-square cost. Check clearance against pads, vias, board, plane and other nets. Keep the lower-square replacement as ordinary editable tracks. Final connectivity, design rules and electrical objectives still decide the outcome. Protect named nets and leave the existing width-transition operators available.
5. **Uncertainty.** Compute 0.18 and 0.135 mm field solutions and 64 and 128 relative phases, reusing only matching physical layouts. Use absolute changes per objective as empirical radii for breeding and publication. Only remove a point if an entire uncertainty box is dominated by another. These are sensitivity estimates, not rigorous bounds. A different power mesh or device model can change the ranking.

**Protocol.** Compare M16i and M16j on two new briefs, 5.6–9.4 V to 12 V at 1.18 A and 8.6–15.6 V to 12 V at 1.68 A. Use seeds 170231 and 170239, endpoint loads of 75%, rated sweep and two stress levels. Both receive four workers, single-thread BLAS, up to four assignments per layout, 320 s boost and 500 s four-switch including setup. Exclude deadline overruns. Sample parent plus worker RSS every 100 ms including drain and export, excluding KiCad subprocesses. One run per brief on a shared host with other activity cannot establish repeatability.

Independently re-export each assignment and rebuild its direct power and thermal field with reversed continuation. Recompute the electrostatic matrices once per physical layout in separate workers and compare identical axes and brute-force nondominance, including M16j intervals. Rescore both populations with M16j and then 0.10 mm and 256 phases. This common comparison tests all cold-eligible assignments. Check port phasors against 40-point time-domain quadrature on each worst interference case. Use independent ngspice decks for the external electric network. Challenge the 0.10 mm leaders at 0.08 mm, 512 phases, 0.20 mm integration steps, a second power mesh and switching SPICE. SPICE shares the extracted parameters and does not validate the electromagnetic field itself. The loss and pickup compromise is a display choice on each two-axis frontier using normalized distance to the chord between extremes.

**One-sided opening control.** On six boost and six four-switch M16i layouts spaced across the loss ranking, rerun the same symmetric allocator in both arms and change only the centerline opening option. Keep the circuit, stack, placement, vias, pours and ordinary routing fixed. Refill, recheck, re-extract and solve both boards. All 12 pairs were eligible. Across 64 edits, all 12 pairs reduced modeled worst loss, copper dissipation, peak temperature and ripple. Median changes were −17.31 mW total loss, −15.20 mW copper, −0.514 °C and −0.218 mV ripple. Eight had lower pickup and four higher. One return moved 0.95 mm laterally and widened from 0.50 to 2.40 mm over 12.7 mm. Its board's worst copper dissipation dropped from 557.65 to 405.23 mW across the full set of offsets. Small changes can be below mesh sensitivity. Do not assume the sign generalizes to every board.

**Results.** See [campaign evidence](converter-m16j.json) and [offset pairs](converter-m16j-offsets.json). The 259 assignments cover 240 unique combinations of circuit and copper and 143 distinct copper geometries, including shared starts. All 3,580 cases completed. Seven assignments failed application checks. Sixteen late tasks are excluded.

| Campaign | Assignments | Distinct copper | Eligible | Peak MiB | Published | Published points also on finer front / finer front |
|---|---:|---:|---:|---:|---:|---:|
| Boost M16i | 91 | 54 | 91 | 2186 | 32 | 29 / 51 |
| Boost M16j | 69 | 39 | 69 | 2265 | 48 | 46 / 46 |
| Four-switch M16i | 52 | 31 | 50 | 2675 | 36 | 34 / 37 |
| Four-switch M16j | 47 | 31 | 42 | 2441 | 38 | 33 / 33 |

Cold replay reproduced every published set and all 252 eligible points on their original six objectives exactly. M16i used electric-only pickup in its online ranking so its comparison with the finer coupled front includes a change of model. In M16j, point ranking alone would retain 76 of the 79 finer-front points. Intervals retained all 79 at the cost of seven additional candidates. Between 0.135 mm and 0.10 mm, M16j ordering changed on 48/2346 boost and 57/861 four-switch pickup pairs, 7 and 4 phase comparisons and zero power comparisons. Edge shift order changed on 60 and 88 comparisons. Four-switch median relative pickup change was 6.35%, reaching 25.51% at the 90th percentile. Avoid treating close noise or edge-shift differences as resolved. Port spectra matched quadrature within 7.7e-14 A. External AC decks checked 13,104 complex transfer entries within 2.8e-9 V/V.

M16j completed 19% fewer assignments, reused cached fields on 43 jobs, shifted 86 segments and rerouted seven branches. Across 29 matched electrical parent and child comparisons with offsets or branch replacements, 28 reduced loss and 12 reduced pickup. These pairs include other edits and repeated geometry with different component values. Use the separate one-sided control above for attribution.

The M16i search found the efficiency extremes and lowest modeled pickup on both briefs under the common model. M16j contributed 44/77 combined six-axis boost points and 24/59 four-switch points. On the loss and pickup projection alone these were 11/15 and 3/6. The M16j boost efficiency leader traded 22.3 mW more loss for a reduction from 1.453 to 0.344 mV. The M16j four-switch efficiency leader used 47 µF instead of 22 µF and reached 52.5 mV ripple versus 98.8 mV, at 38.8 mW more loss and higher pickup. Retain both search policies.

All 13 finalists passed the alternate power mesh. Across 190 switching SPICE cases, maximum discrepancies were 0.655 µV output, 0.303 µV ripple, 3.05 µA peak and 31.72 µW conduction loss. Power mesh changes reached 4.23 mW, 0.358 mV ripple and 0.080 °C. The boost efficiency leaders remained separated at finer resolution, about 1.45 mV for M16i and 0.35 mV for M16j.

**Unresolved sensitivity.** On the four-switch efficiency leaders, changing only electric pitch reversed the pickup ranking. Holding integration step at 0.20 mm and phase count at 512, M16i varied from 2.89 to 3.45 mV and M16j from 1.64 to 4.01 mV. M16j gave 2.754 and 2.751 mV at 0.065 and 0.055 mm but the preceding sequence was nonmonotonic. The first mesh pair underestimated this variation. Do not declare a winner on pickup between these two. See the [fixed-power mesh sweep](converter-m16j-sweep.json). Prioritize geometry-conforming boundary fluxes, air-grid alignment checks and multilevel envelopes before using a two-grid radius as a production criterion.

**TODO.** Use targeted field updates and shared multiresolution factorizations to recover throughput. Include the upper divider and compensation return paths, real package and power-component closure currents, tighter source integration near vias and distributed grounding contacts. Test neighboring loads and repeat seeds. Validate predicted comparator waveforms and feedback susceptibility against characterized controllers and hardware. Defer absolute EMI, jitter, stability and production claims.

### M16k. Variable-width paths and multiresolution field screening

Select `--joint --relax 7` for the packaged stages. Keep M16j's six objectives, optional response axes and phase-sensitive coupling. The engine generates every placement, track and component assignment.

1. **Boundary integration.** Clip the oriented flux integral of every exterior and hole ring into rectangular surface cells. Check total electrode area against the imported polygon. Accumulate all electrodes sharing a cell separately. Couple the covered fractions to both the dielectric and the air, and put uncovered fractions in series across the interface. Aggregate exact contributions to a nested second level. Eliminate interior unknowns and check reciprocal signs, symmetry and charge conservation. A narrow electrode cannot disappear between cell centers. Subcell potentials still share interior nodes. Two dielectric slabs, coarsened air and finite insulating boundaries limit near-edge accuracy.
2. **Reuse and speed.** Cache sparse electrode contributions, layer connectivity, two resident layout extractions and bounded per-worker sparse factors for the two screen pitches. Use a Woodbury correction for at most 18 changed rows with an explicit residual check. Refactor for larger changes. Reuse unchanged raw magnetic triangle interactions before energy correction. Profile local heating separately. Project only the heat-source factors into the passive model's order-10 basis. Keep the full periodic dynamics, return currents and magnetic pickup. Cold controls bypass both projection and incremental reuse.
3. **Early asymmetric widening.** During placement, compare the widths available to a straight corridor and two laterally displaced alternatives around fixed lands. On new routes, shift bottlenecks into available space before board generation, fill and verification. Respect protected routing. Keep legal sharp transitions available.
4. **Whole paths.** For degree-two chains, retain original bends as stations and add stations along long sections. Search lateral offsets jointly with allowable widths by dynamic programming. Try both orders for nearby power paths. Use current-weighted squares to propose edits. Preserve flank contacts, pads, vias and tees and rerun physical checks. The graded variant limits width changes using adjacent lengths. It emits stepped round-ended tracks, not smooth polygon tapers. Only the subsequent field solution determines fitness.
5. **Search and promotion.** Mix global rewiring, fresh and graded placements, branch and shoulder edits, whole paths and value crossover. Screen electric coupling at 0.96 and 0.48 mm. When revisiting a layout for electrical crossover, promote the verified siblings and new assignment to 0.60 and 0.30 mm. Rescore stored operating points without a duplicate switching solve. Accept revisions only inside the search deadline. Use mesh and phase differences for interval dominance. These estimates are fallible, especially for cancellation near the clock.

**Protocol.** [Results](converter-m16k.json) cover two new 12 V briefs with 75% endpoint loads plus rated-load sweeps and both stress levels. Boost uses 5.85–9.65 V at 1.12 A and seed 171301. Four-switch uses 8.9–15.1 V at 1.62 A and seed 171307. Give each revision four workers, single-threaded BLAS, 320 and 500 seconds respectively, up to 256 proposals and four assignments per layout. Count completed jobs only. Report process drain and export in total elapsed time. Peak RSS samples include the Python coordinator and workers, can count shared pages multiple times and exclude KiCad. This is one wall-clock run per arm and brief. Scheduling and machine load affect both throughput and search order.

Re-export and DRC each assignment, reverse continuation and rebuild the full power fields. Compare production decisions against exhaustive interval and point dominance. Independently reorder electric factorization and compare both arms at common 0.30 and 0.24 mm with 128 and 256 phase samples. Use nine-harmonic time quadrature and ngspice AC decks for external transfer checks. Recheck objective leaders and the normalized loss/pickup trade-off at 0.18 mm, half-cell translation, 512 phases, 0.20 mm path integration, alternate power mesh and transient SPICE. SPICE shares extracted parameters. These are numerical checks, not hardware validation or evidence of a global optimum.

**Measured comparison.** Counts refer to assignments completed in the search window. All 360 copper and model combinations were distinct, spanning 212 copper layouts. Nine failed model limits. The audit completed all 4,984 operating points, agreeing on eligibility. Four late jobs per arm and brief were excluded. One M16j boost extraction also failed the magnetic energy check before scoring.

| Brief | Revision | Layouts | Scored / eligible | Total s | Peak MiB | Published | Retained on common fine front | Point ranking alone |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Boost | j | 47 | 75 / 75 | 378 | 2255 | 47 | 44 / 47 | 41 / 47 |
| Boost | k | 63 | 112 / 112 | 392 | 2834 | 94 | 81 / 81 | 79 / 81 |
| Four-switch | j | 28 | 46 / 43 | 553 | 3010 | 33 | 33 / 33 | 33 / 33 |
| Four-switch | k | 74 | 127 / 121 | 597 | 3949 | 102 | 89 / 89 | 83 / 89 |

M16k evaluated 1.98 times as many assignments and 1.83 times as many layouts. Export and drain increased end-to-end time by 58 seconds. A single instrumented replay ([j](converter-m16k-profile-j.json), [k](converter-m16k-profile-k.json)) of the same two prior boards under concurrent load showed 15.35 to 9.90 s and 33.02 to 13.72 s. Local heating fell from 2.79 to 0.38 s and 20.86 to 1.60 s. Electric extraction fell from 7.86 to 3.84 s and 4.50 to 1.64 s. These profiles identify hot spots, not isolated speed guarantees. M16k reused 88 complete extractions, retained 76,334 of 364,222 magnetic face entries across builds and made just one small electric update versus 413 factorizations. The small-update cache needs better locality or eviction. Routing now consumed 643 worker seconds versus 393 on M16j across different workloads.

**Integrity.** Cold full fields at search resolution reproduced all four interval archives with zero strict pair reversals. On eligible M16k assignments, maximum per-case differences were 11.7 nW loss, 0.30 nV ripple, 3.09 µK temperature and 1.31 nA headroom. Time quadrature agreed within 7.45e-14 A. The 20,187 AC transfer comparisons agreed within 2.04e-9 V/V. M16k retained 170 of 170 fine points plus 26 additional candidates. These fractions measure screening recall among explored designs only. On pooling both revisions, M16k supplied 75/117 boost and 88/105 four-switch points. On loss versus pickup only, those fractions were 3/14 and 4/4.

**Convergence limits.** Against 0.24 mm the live M16k screen changed zero power-axis orderings, 52/6216 and 439/7259 pickup decisions, and 43 and 38 phase decisions. From 0.30 to 0.24 mm those counts fell to 22 and 102 for pickup, 13 and 16 for phase. Median relative pickup change was 0.33% and 11.66% respectively, with 90th percentiles 1.89% and 13.69%. Only 96/112 and 73/121 fine pickup values fell within the online radii. The earlier [M16j sensitivity cases](converter-m16k-sweep.json) now stayed ordered at both grid origins for pitches 0.30 through 0.15 mm. Even at 0.15 mm half-cell translation moved the second board by 0.191 mV. Area conservation did not establish absolute convergence. Prioritize adaptive vertical resolution, multiple grid origins and independent electrostatic reference checks before using small pickup differences for decisions.

**Width styles.** Early edits shifted 205 segments. The path operator made 41 single and 25 paired chain edits. Across 34 matched component and stack comparisons, children reduced loss 30 times, temperature 28 times and pickup only five times. Repeated component variants share layouts. These edits can change other geometry too. The timed six-slot schedule aliased seed parity and used sharp whole-path transitions throughout. The final scheduler alternates by visit, covered by a regression test. The [matched replay](converter-m16k-tapers.json) reproduced each original path's copper before testing the graded alternative on 22 parents outside the budget. Four layouts were identical. Among the remaining 18, graded widths reduced pickup 13 times, loss three times and peak temperature three times. The eight four-switch pickup differences were all below 1 µV. Do not attribute the timed speed or frontier results to the corrected alternation.

**Finalists.** All 13 passed the alternate power mesh. Across 178 transient SPICE cases, maximum differences were 0.724 µV output, 0.410 µV ripple, 3.25 µA peak current and 35.7 µW conduction loss. Alternate power discretization moved worst loss up to 15.90 mW, ripple 0.274 mV and peak temperature 0.262 °C. The M16j boost leader reached 97.352% versus 97.238% for M16k. The M16k boost trade-off used 47 µF and reached 97.146%, 53.15 mV ripple and 0.106 mV pickup. The lowest-pickup boost reached 114.9 °C. Four-switch efficiency improved from 94.818% to 95.917% with ripple rising from 48.4 to 86.5 mV. The latter leader's 6.69 mV pickup became 7.24 and 7.05 mV under the two fine grid origins. The quieter 95.472% alternative stayed near 0.068 mV. Check the long peripheral sensing routes and shared impedances before interpreting the modeled pickup as a stability margin.

**Next.** Repeat equal-window campaigns after the scheduling fix across more seeds. Retain the M16j boost exploration strategy, guide joint moves with local coupling sensitivity, and profile incremental routing and cache admission under a memory budget.

### M16l. Predicting the effects of local edits

Use `--joint --relax 8` for packaged boost and four-switch stages. M16k remains available at level 7. Each placement, route and component choice comes from the submodule. No objective thresholds were added.

1. **Signed guidance.** At the worst sampled near-clock corner perturb each victim to switching-node mutual capacitance by 1% including both self terms. Measure the change in the coherent sum of pickup, return and induction. Save the signed sensitivity in the parent's intent and refresh it after promotion. Estimate relative coupling changes from exposed track and land area using along-track quadrature, a regularized inverse squared distance and a layer offset. Estimate the change in sheet loss from section current squared times length over width. New segments inherit estimates from the nearest old segment on that layer and net. These are local perturbation hints. Field solutions alone determine actual objectives and dominance.
2. **Adaptive electrostatics.** Subdivide the dielectric into four matched-depth layers. Retain lateral pitch near the projections of susceptible and switching nets plus a 1.5 dielectric-thickness halo. Aggregate remote 2 by 2 cells, conserve electrode areas and sum common face fluxes using normal center distances. Matching vertical centers prevents spurious lateral flow under a uniform normal field. Retain the exterior air hierarchy. Screen at 0.96/0.48 mm. Promote on electrical crossover at 0.60/0.30 mm with a translated origin. Finite outer boundaries, hanging-face interpolation, shared subcell potentials and modeled device behavior remain sources of uncertainty.
3. **Memory and reuse.** Keep the raw magnetic pair cache. Skip M16k's rarely productive electric LU retention and skip the unused initial electric solve on cold crossover. Project local heating to order six and release full local factors after contracting the exact magnetic and ground probes. Keep full port dynamics and the first five DC factor columns. Evict resident extractions using estimated distinct array bytes (48 MiB before a new build and 96 MiB after admission). These estimates exclude sparse solver workspaces and native allocations. They are not a process RAM cap.
4. **Routing.** Try batched straight visibility to multiple legal targets before graph and maze search. Evaluate support groups and singleton branches including chained compensation parts. Keep shared trees anchored. Alternate preference for coupling, terminal span and weighted squares. Score routed escapes for the sensitive placement variant. Compare graded and sharp whole-path alternatives before committing an edit. Retain the signed predictions in the ledger. KiCad, connectivity and field checks still apply.
5. **Search diversity.** Reserve fresh starts without early widening and periodically reuse their descendants for local moves available to M16j. Carry this lineage alongside the early-widening portfolio, whole-path and support moves. Compare all lineages on the same objectives. This preserves an exploration policy without importing previous winners.

**Reproduction.** [Study data](converter-m16l.json) use new briefs, 80% endpoint loads, rated sweeps, nominal and stressed cases, four workers and one BLAS thread per worker. Boost uses 6.15–9.35 V to 12 V at 1.15 A with seed 182903 and a 265 s search. Four-switch uses 8.65–15.35 V to 12 V at 1.58 A with seed 182909 and 405 s. Both revisions receive the same wall windows and worker limits, up to 256 proposals and four assignments per layout. Exclude late jobs, count setup in the search and report worker drain and board export in total elapsed time. Peak memory samples cover the Python coordinator and workers including drain. Shared pages may be counted repeatedly and KiCad is excluded. One run per arm and brief cannot separate scheduling variance from algorithm effects.

Re-export and verify each assignment, reverse operating-point continuation and rebuild the direct power and thermal solution without heating compression. Reverse interior indices for fresh electric factorizations. Reuse electrostatics only across assignments of a common layout. Check port phasors by time quadrature and external transfer with independent ngspice AC decks. Compare both revisions on common 0.30 and 0.24 mm fields with 128 and 256 phase samples. Rank by exhaustive point and interval comparisons. Check finalists at 0.18 mm with two origins, 512 phases and 0.20 mm path quadrature. Compare four versus six dielectric layers and adaptive versus uniform lateral resolution at 0.30 mm, and run alternate power meshes and switching SPICE checks. These controls share model assumptions and do not establish hardware accuracy.

**Measured results.** There were 397 completed assignments, 385 distinct copper and model combinations and 225 distinct copper layouts across both arms. Every arm excluded four late jobs. All completed assignments passed the cold rebuild, including the 21 that remained outside component limits. All four interval archives reproduced exactly at their own resolution.

| Stage | Revision | Distinct copper | Completed / eligible | Total s | Peak MiB | Published | Common fine front retained | Point ranking alone |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Boost | k | 68 | 105 / 105 | 350 | 2339 | 90 | 76 / 76 | 72 / 76 |
| Boost | l | 58 | 109 / 109 | 349 | 2565 | 86 | 72 / 72 | 69 / 72 |
| Four-switch | k | 53 | 92 / 80 | 473 | 3657 | 70 | 58 / 58 | 49 / 58 |
| Four-switch | l | 56 | 91 / 82 | 509 | 2916 | 69 | 57 / 57 | 50 / 57 |

M16l completed 1.5% more assignments with fewer distinct layouts. It spent 581 route seconds versus 578 across workers. Electrical trials consumed 455 versus 554 worker seconds. The adaptive solve used about 40% of the uniform four-layer core unknowns. This did not guarantee a smaller total working set. Among all verified points pooled across revisions M16l supplied 68/138 boost and 53/103 four-switch six-axis points. The two-axis loss and pickup projection included 4/9 and 10/11 respectively. Online interval ranking retained all 129 M16l fine-front points with 26 extras. M16k retained all 134 with 26 extras too. These are separate explored sets.

**Directions.** [Ledger and comparisons](converter-m16l.json) distinguish geometry forecasts made before extraction from the screen used for admission, parent selection and promotion. On 68 matched online edits, the geometry predictor got 53 loss signs right with two abstentions and 15 pickup signs right with 17 abstentions. Field screening got 68 and 52 right. On 1,995 strict same-model and stack comparisons, using the earlier lexical ID as the forecast source, geometry got 1,559 loss and 1,063 pickup directions right, counting abstentions against it. Screened scores agreed with fine scores on 1,995 and 1,819. With both candidates still on the initial 0.48 mm grid the figures were 401/401 and 358/401. Pairwise observations share boards. Local geometric hints alone are unreliable as a noise filter. Keep exploring alternatives and use the field to decide.

Across M16l's entire eligible cohort the screen changed 365/5885 boost and 307/3321 four-switch pickup orderings, 47 and 49 phase decisions and zero power-axis orderings against 0.24 mm. Changing 0.30 to 0.24 mm altered median pickup by 1.83% and 5.26%, with 90th percentiles 18.59% and 25.60%. Only 64/109 and 66/82 fine pickup values fell inside the live radii. Mesh translation and promotion can alter close rankings. The radius measures sampled disagreement and is not a bound.

**Support components.** [Before and after controls](converter-m16l-resistors.json) show the distinction between terminal distance and routing. Moving boost R3 reduced the terminal span by 12.91 mm but increased total signal routing by 9.69 mm. Four-switch R7 moved 14.25 mm closer, saved 18.19 mm of signal routing and required two more vias. Pickup increased 7.0 µV on the common fine mesh and 8.4 µV after translation. The parent and child include changes in ground and power routing. No causal attribution to the resistor alone is possible.

After timing, [replay](converter-m16l-support.json) tested the ten rejected support moves. Keep a displaced return via as a routing target when it loses its last top connection. Split isolated multipoint thermal contacts using the existing area and topology checks. One boost and six four-switch edits now solved. Two boost moves still violated thermal topology and one four-switch move left a dangling compensation track. All five recovered R1/R2 four-switch moves brought the pair closer and increased modeled pickup. The software excludes the three failures and none of the replayed edits was added to the timed results. Rerunning with the fixes can change the search trajectory.

**Matched speed and accuracy.** An independent [cold-worker profile](converter-m16l-profile.json) repeated each prior M16k efficiency layout in K/L/L/K order outside the campaigns. Mean solve time changed from 3.11 to 2.95 s for boost and 5.39 to 6.10 s for four-switch. Mean sampled peak RSS changed from 448 to 413 MiB and 596 to 574 MiB. Two samples per revision on one board per stage are descriptive only. All 5,434 operating points contributed to the cold controls. Maximum eligible M16l case differences from direct were 1.55 µW loss, 42.2 nV ripple, 0.000115 °C temperature and 0.150 µA headroom. Port currents matched quadrature within 9.1e-14 A and 22,446 ngspice AC transfer entries agreed within 4.07e-9 V/V.

All 14 finalists passed alternate power meshes, with differences up to 2.98 mW, 0.332 mV and 0.072 °C. Across 188 transient SPICE cases the maximum differences were 0.475 µV output, 0.270 µV ripple, 3.05 µA peak and 32.5 µW conduction loss. On the seven M16l finalists the largest pickup change against a uniform four-layer core at 0.30 mm was below 1.5 µV, increasing to about 3 µV when changing from four to six layers on the adaptive grid. Some M16k finalists were much more sensitive, especially a four-switch trade-off design moving from 0.603 to 1.024 mV with depth alone. Do not infer full convergence from the leaders. R7's rerouted child saved 6.10 and 6.12 mW on the two power meshes, with 1.62 °C lower peak on both.

**Leaders and open work.** M16k kept the boost efficiency extreme (97.461% versus 97.428%). M16l's 47 µF trade-off on the same copper as its 22 µF efficiency winner reduced ripple from 102.5 to 54.0 mV at nearly unchanged worst loss. M16l led four-switch efficiency (95.723% versus 95.129%), loss (0.847 versus 0.971 W) and temperature (54.7 versus 58.9 °C). M16l supplied both lowest pickup candidates at the common pitch. Prioritize cheap field screening of several support alternatives before committing to a route, uncertainty estimates across origins and vertical depths, handling tapped support trees, and reducing four-switch factor cost. Repeat the post-fix comparison across more seeds. No boards were hand-edited.

### M16m. Local field prediction and coupled neighborhood search

Select `--joint --relax 9` on the packaged boost and four-switch stages. This version adds a step between distance-based placement heuristics and full layout extraction. All changes are generated by the submodule.

1. **Intermediate field solver.** Retain the first 0.48 mm dielectric solution beside each parent as a local NPZ cache. It contains the sparse interior matrix, terminal potentials, surface indices, physical scales, electrode order and Maxwell matrix. Compare up to 24 candidate poses per support part, keeping the geometric leader and ordering the others by estimated pickup. The shortlisted poses get actual escape routes before a second comparison. The full materialized child must still pass KiCad and the normal physics and feasibility checks.
2. **Reciprocal sensitivity.** The matrix V contains a unit excitation solution per terminal. For each changed edge use its voltage differences across all excitations. Their outer product times the change in edge weight gives the stationary energy derivative of the terminal matrix. This uses the same fields as a symmetric adjoint. Contract the corrected mutual changes with the parent circuit's signed near-clock sensitivities. Those sensitivities come from perturbing actual mutual capacitances with their self terms, including the phase of ground and inductive interference. Estimate conduction changes with the measured section currents and width changes from M16l.
3. **Coupled moves.** Alternate coordinated component and via displacement, relaxation of connected bends and widths, support placement with rerouting and a final relaxation. Retain earlier states for comparison. Select a state by predicted pickup or weighted resistance. Alternate with independent placements, ordinary tightening and path optimization. Protect fixed nets and check the emitted board. The estimate cannot certify connectivity or a lower loss.
4. **Incremental updates.** Clip the added and removed track and land polygons into the parent mesh. Update dielectric, air and uncovered contact terms. For a patch containing the changed nodes and one graph ring, form the residual B from the edge changes on V. Subtract the local relaxation term Bᵀ (A + ΔA)⁻¹ B from the stationary energy estimate. Clamp potential changes outside the patch. For the same discretization, enlarging the patch can only lower the variational energy. Individual mutual terms need not converge monotonically. Fall back to the original geometric estimate for unsupported or large changes. Projection onto a fixed grid holds the previous fills, via geometry and power current solution. Re-extract the actual copper before scoring.
5. **Uncertainty.** Supplement the existing mesh-pair radii with a 0.72 mm half-cell-shifted six-layer core and sampled inductor tolerance at the worst pickup corner, independent of clock stress. Recompute coupled electrothermal states and timing sensitivity. Keep unresolved endpoints explicit. Apply sampled spreads to the interference axes without imposing ripple or pickup thresholds. A common finalist check varies grid registration, lateral pitch, dielectric depth and power mesh separately. It also runs the 16 endpoint combinations of initial inductance, modeled effective output capacitance (80% and 100%), catalog clock bounds and winding resistance at the selected load, input and stress. Keep the selected compensation fixed. These are stress experiments, not calibrated distributions or bounds on all possible builds.

**Protocol.** [Campaign records](converter-m16m.json) compare the post-fix M16l with M16m. Both arms use four workers, single-threaded BLAS, identical seeds, 72% endpoint loads, rated line sweeps and two stress levels. Boost uses 5.7–9.2 V to 12 V at 1.18 A, seed 196201, 190 s. Four-switch uses 8.45–15.55 V to 12 V at 1.64 A, seed 196207, 280 s. Include setup, exclude late tasks, allow up to 256 proposals and four assignments per layout. Report drain and export in total elapsed time. Peak Python RSS includes the coordinator and workers and may double-count shared pages. It excludes KiCad and disk cache storage. One run per arm and brief is sensitive to scheduling.

Re-export and DRC every assignment. Reverse operating point continuation and rebuild full electrothermal states without heating projection. Independently reorder sparse interior solves and repeat uncertainty trials with full heat factors. Use time quadrature and ngspice for current and transfer checks. Use exhaustive interval and point dominance at search and common 0.24 mm resolution. Compare 0.30 and 0.24 mm scores at 128 and 256 phases. For finalists compare 0.18 mm at two origins and 512 phases with 0.20 mm path quadrature, uniform versus adaptive core and four versus six layers at 0.30 mm. Use an alternate power mesh and transient SPICE. SPICE shares extracted parameters.

**Local convergence.** [256 randomized edits](converter-m16m-edits.json) change width and bend position on angled traces with a contact over another conductor and return copper. Half have a slanted slot. Use an independent GEOS intersection per cell and a fresh, reordered factorization on the same uniform four-layer grid. With 0, 1, 3 and 6 rings the median absolute mutual error was 1.101, 0.525, 0.098 and 0.001 fF. The largest error fell from 27.02 to 0.019 fF. Sign agreement was 254/256, then 256/256 at each larger radius. Energy residual decreased in every sweep within roundoff. One ring took 0.57 s for all incremental edits versus 14.64 s for the GEOS controls. This excludes initial parent solution and cache load. It compares numerical kernels only. Changes in actual interference also depend on return currents, switching phases and control response.

**Equal-window results.** Across both arms there were 499 assignments, 471 distinct copper and model combinations and 263 unique copper layouts. The cold audit solved all 6,814 operating points and agreed on eligibility (21 assignments outside modeled limits). All four production interval fronts reproduced exactly. Late jobs were excluded. Timings include one run per stage and arm.

| Stage | Revision | Distinct copper | Completed / eligible | Total s | Peak MiB | Published | Fine front retained | Point ranking only |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Boost | l | 94 | 153 / 153 | 245 | 2381 | 66 | 52 / 52 | 47 / 52 |
| Boost | m | 67 | 118 / 118 | 240 | 2472 | 61 | 49 / 49 | 48 / 49 |
| Four-switch | l | 66 | 117 / 104 | 357 | 3098 | 92 | 59 / 59 | 58 / 59 |
| Four-switch | m | 64 | 111 / 103 | 365 | 2958 | 96 | 53 / 53 | 50 / 53 |

M16m scored 15.2% fewer assignments. Both archives retained every finer point among their respective explored designs. M16m carried 55 additional candidates and M16l 47. On pooling both arms M16m supplied 24/73 boost and 40/89 four-switch six-axis Pareto points. Its loss and pickup projection supplied 5/8 and 7/10. Neither experiment certifies global optimality.

M16m recorded 1,104 pad forecasts in 3.06 worker seconds. It completed 228 routed local predictions and fell back twice. The correction regions used 330,534 of 4,859,002 parent nodes across those evaluations. The 12 joint moves compared 28 states, selecting a later state five times. Local NPZ caches occupied about 610 MiB including late work. Factorization, full board solves, DRC, routing and endpoint sampling all count against the same deadlines.

**Direction and uncertainty.** On the same 74 actual edits with local results and matched verified parents, the geometric estimate correctly predicted 29 pickup signs and the local solve 57. Across 76 edits including two fallbacks, the proposal got 59 pickup and 68 loss signs right. Field screening got 65 and 76. Across all eligible pairs the M16m screen flipped no strict power-axis comparisons against 0.24 mm. Pickup decisions changed on 103/6902 boost and 534/5253 four-switch pairs. Phase changed on 27 and 70 pairs. At 0.30 versus 0.24 mm the median pickup changes were 2.91% and 6.94%, with 90th percentiles of 27.72% and 9.53%. Among 221 eligible M16m assignments the original two-grid radius covered 123 fine pickup values, the shifted depth sample raised coverage to 180 and the inductor probe raised it to 184. These are empirical spreads. The remaining 37 misses preclude treating them as certified bounds.

Maximum M16m per-case differences from the unprojected control were 2.17 µW loss, 11.1 nV ripple, 0.000189 °C temperature and 6.07e-8 A headroom. All 458 additional inductor samples matched their cold controls, with errors up to 2.31 µW loss and 0.503 nV pickup. Across both arms quadrature agreed within 8.8e-14 A and 26,901 AC transfer comparisons agreed within 1.72e-9 V/V.

**Example.** On boost, the g00003 to g00005 joint move adjusted C6, R3 and their surroundings, adding 20.61 mm of total signal routing. The forecast predicted a 4.82 mV pickup improvement. Cold fields found a 6.55 mV decrease, 38.33 mW lower worst loss and 1.39 °C lower peak temperature. On the four-switch g00025 to g00029 move the local predictor got the pickup direction right and the cheaper global screen reversed it. Preserve multiple candidates near ambiguous changes.


**Finalist sensitivity.** Across 15 distinct finalists and 214 transient SPICE checks, the largest disagreements were 0.66 µV output, 3.03 µA peak current, 2.85 µA valley current, 0.341 µV ripple and 31.8 µW conduction. No alternate power mesh changed eligibility. That mesh moved loss by up to 3.32 mW, ripple by 0.206 mV and temperature by 0.076 °C. The two 0.18 mm registrations gave 14.75 and 14.26 µV for the quiet boost and 342 and 336 µV for the quiet four-switch. The four-switch M16l compromise point moved between 1.53 and 1.00 mV. Check the individual records before trading small pickup differences. All 15 also carry 16 simultaneous endpoint evaluations. Nothing here verifies emissions or physical builds.

### M16m extended. Iterative component and via motion

Use [the continuation and audit commands](../../../tools/research/converter/README.md) with an M16m archive. Start from the online leaders across six objectives, retain their measured currents, preserve protected nets and periodically restart from other nondominated parents. Pick parents by loss, pickup and peak temperature. Temperature selects a parent for conduction descent. The inner optimizer has no thermal gradient. Each outer step materializes one board, verifies geometry and resolves fields and operating points. The full history remains available for reconsideration.

* Gradient mode differentiates the sum of section current squared times length divided by width. If the segment vectors are D + B X for endpoint incidence B and translations X, its derivative is Bᵀ times the weighted unit segment vectors. Common-end translations cancel. The currents and routing graph are fixed inside one solve. Draw blocks of up to six parts or vias with a bias toward high gradient magnitude. Follow the normalized negative gradient with geometric backtracking, rejecting moves that violate constraints. For pickup, compare opposite perturbations with the local electrostatic solver.
* Annealing takes random signed block steps with a cooling acceptance rule scaled to recently observed changes. Hybrid alternates three descent steps with a stochastic step and periodically restores the step radius. Each method accumulates displacement relative to the initial board, so the final edit may involve many more than six objects. Return the best feasible trial for full evaluation, even when the predictor prefers the parent. The parent stays in the archive.
* A 256-graph central difference test exercises simultaneous motion and shared endpoints. Tests also cover descent, stochastic motion, pickup, ties, maximized objectives and failed candidates. The inner solver cannot switch topology or rotate parts. Run it alongside broad evolutionary routing. Very small power improvements should be compared with mesh sensitivity.

**Extended protocol.** Three concurrent single-worker continuations per stage with 640 s each, 72 inner iterations per proposal, seed 491035. Both stages ran concurrently, with independent audit work sharing the host. Original M16m archives supplied the seeds. Setup and late results are excluded from the continuation window. Compare methods within this experiment. The continuation adds compute to the original search and has no equal-budget M16l counterpart. The audit re-exports each completed child separately. It uses the same reversed solve, 0.24 mm mesh, SPICE transfer and quadrature controls as above. It never guides parent choice.

**Long-run results.** [Full time histories and winner checks](converter-m16m-extended.json) track the best value found by each checkpoint, including initial seeds. Times are measured by the online run. Values below use the independent audit. Paired savings compare the loss leaders against their own loss seeds using the finer power model before the auxiliary correction.

| Stage | Search | Boards | Initial mW | 160 s | 320 s | 480 s | 640 s | Last gain s | Paired saving mW | Point recall |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Boost | Anneal | 15 | 439.748 | 439.177 | 438.789 | 438.554 | 438.263 | 551 | 1.381 | 13/15 |
| Boost | Gradient | 15 | 439.748 | 437.137 | 436.999 | 436.999 | 436.890 | 494 | 2.837 | 20/20 |
| Boost | Hybrid | 19 | 439.748 | 436.433 | 436.423 | 436.423 | 436.420 | 620 | 3.006 | 23/24 |
| Four-switch | Anneal | 17 | 951.443 | 951.443 | 951.442 | 951.440 | 951.440 | 344 | −0.030 | 18/22 |
| Four-switch | Gradient | 15 | 951.443 | 951.277 | 951.257 | 951.251 | 951.220 | 537 | 0.256 | 14/16 |
| Four-switch | Hybrid | 16 | 951.443 | 951.435 | 951.433 | 951.365 | 951.183 | 523 | 0.288 | 11/13 |

The 97 completed updates took 6,984 inner iterations, probing 21,559 states with 2,694 passing local checks. Of those, 1,505 were accepted including 272 uphill. Six late jobs and one invalid proposal are excluded. 86 boards moved multiple parts. The largest edit involved 15 parts. The deepest lineage reached eight board generations. Hybrid kept improving late on both stages, by only 0.004 mW after halfway on boost. For the four-switch most hybrid gain came after halfway. Gradient and hybrid both preserved the direction of their loss savings on the alternate mesh. Switch topology or restart from a different routing island when predicted gains shrink below the observed mesh variation.

Over 1,354 additional operating points, maximum deviations were 1.79 µW loss, 2.01 nV ripple, 0.000050 °C, 2.67e-8 A headroom, 0.893 mV pickup and 0.020° phase. The worst SPICE transfer disagreement was 9.58e-10 V/V. On all 97 edits the final proposal predictor got only 51 loss signs and 72 pickup signs right. The complete online solve got 95 and 73. The scalar conduction proxy is unreliable as a pruning rule. Point selection retained 99 of 110 within-run fine Pareto memberships including recurring seeds. Replaying interval publication on the same archives kept all 110 by retaining all 133 memberships. This gives no pruning benefit. The narrower point set only guides breeding. The fine audit includes rejected children.

**Matched replay.** [Two cold-process replays per version per stage](converter-m16m-profile.json) on earlier boards produced identical loss and pickup. Mean solve times for l and m were 13.76 and 17.47 s on boost, 21.81 and 24.80 s on four-switch. Maximum observed Python RSS was 530 and 533 MiB, 796 and 812 MiB respectively. Concurrent continuation and audit work affected these timings. Use the original matched search windows for throughput. Memory measurements cover the original searches and cold replays. The extension did not separately sample RSS.

Annealing found the lowest pickup on both continuations at 0.24 mm. Boost scored 9.39 µV, 88.46% and 112.19 °C, with 9.43 and 9.10 µV on the two 0.18 mm meshes and 17.43 µV with the alternate power mesh. Four-switch scored 332 µV, 94.18% and 64.23 °C, with 332 and 330 µV on the two finer meshes and 327 µV with the alternate power mesh. The refined checks only cover selected finalists. The nominal order can change.

**TODO.** Refresh section currents with a local resistance solve before pruning. Reallocate search time by the measured gain per second and uncertainty per objective. Interleave topology changes, poses and continuation from a common diverse archive. Retain independent exploration on slow-improving objectives. Tighten interval publication using paired mesh deltas and retry ambiguous comparisons. Repeat timing across seeds with per-worker memory sampling for the longer runs. Validate near-clock coupling and thermal contacts on hardware.

### M16n. Adaptive placement, network descent and migrating populations

Select `--joint --relax 10` for the experimental policy. Keep level 9 for the M16m comparison. Only the online engine supplies proposals. The field and SPICE audits run after the search windows close.

1. **Network gradient.** Retain signed five-port current coefficients at the first complete section of each routed segment and the second moments from the electrical operating points. Connect endpoints by net and layer, plated holes, common top pad and marked return-plane sites. Unknown sections cannot close a cycle. Let Z span the fundamental cycles, Q be the measured parent port response, and R₀ and R the diagonal matrices of parent and trial length divided by width. The updated response is Q − Z (Zᵀ R Z)⁻¹ Zᵀ (R − R₀) Q. This keeps terminal injections and the original loop voltage residual fixed. It conserves current and recovers the measured solution at zero movement. Differentiate the minimized quadratic with respect to each section resistance using the updated mean square current. This is an inner-loop estimate. Fixed injection, ideal pad and stitch connections, averaging across loads, endpoint-only junctions and missing distributed fields limit its physical accuracy. The acceptance solve re-extracts the board.
2. **Topology changes.** Use hybrid descent on blocks of up to five movable parts and vias, then alternate shortcut and redundant branch removal, layer-changing detours, and parallel return stitches with thermal spreading. Reallocate widths, refill and test the resulting board. Feed new currents into subsequent generations. Discrete changes occur between gradient blocks. The network gradient never differentiates a change in connectivity. Independent reroutes remain available.
3. **Variable effort.** Accumulate normalized fractional improvements separately per population and objective, divide by measured route and solve cost and add an exploration term. Periodically force sampling of all populations. After stalled activity inject fresh placements. This decision uses observed results and can credit an earlier geometry with a later electrical crossover. No fixed ripple or noise limit is introduced.
4. **Population exchange.** Maintain separate breeding pools with different mixes of descent, path, widening, tightening and joint operators. Retain the global publication archive. When compatible, move a neighborhood of up to three passives from a different population relative to the controller, including angles. Keep wire interfaces stationary, legalize overlaps and reroute with different root and layer costs. Disable migration for protected nets. Record the actual mutation separately from the scheduled one.
5. **Paired uncertainty.** Compare like models, pitch, worst corner, inductor factors and available grid variants. Require componentwise dominance and a gap at least as large as the observed change in the paired difference. Withhold a losing candidate from breeding when the witness is available in its population. Incomplete samples stay eligible. Keep the original conservative interval frontier for publication and expose the additional `paired_reserve` witnesses. This empirical test can miss errors shared by the sampled discretizations.

**Network verification.** [Randomized graphs](converter-m16n-network.json) compare 256 cycle solutions and finite differences with a separately assembled grounded nodal system. [Routed-network replay](converter-m16n-nodal.json) applies 357 resistance perturbations across 119 eligible M16n assignments. Change one eighth of the sections with relative changes up to 2%, 10% and 35%. Ground one node per connected component and solve independently. The largest absolute port coefficient, conservation and energy errors were 4.55e-15, 2.23e-16 and 1.44e-13. Maximum scaled directional derivative error stayed below 8.3e-9 at three difference steps, with roundoff visible at the smallest step. At the sampled perturbations 106 responses changed above 1e-10. Frozen and updated estimates never disagreed on sign in this test. This shows numerical agreement for the reduced model. It does not establish better predictions for real reroutes. Cycle updates took 0.213 s total versus 0.417 s for nodal reference updates, excluding graph construction and finite differences. These kernel timings shared the host with other work.

**Equal-window protocol.** [Search and audit results](converter-m16n.json) compare M16m and M16n on identical inputs, 74% endpoint loads, rated line sweeps, two stress levels, four workers, single-threaded BLAS and up to four compatible assignments per layout. Use 5.65–9.35 V to 12 V at 1.16 A for boost with seed 236501 and 190 s. Use 8.35–15.65 V to 12 V at 1.61 A for four-switch with seed 236507 and 280 s. Each arm uses a single asynchronous run per specification. Equal elapsed windows and workers do not guarantee identical CPU time. Count setup, exclude late work, then measure total time including drain and export. RSS samples cover Python processes, can count shared pages twice and exclude KiCad and disk cache. Use the M16m cold audit and finalist controls above. Count different model assignments separately from physical copper layouts.

**Results.** 284 distinct copper and model combinations, 177 distinct copper layouts, 3,902 operating points and 14,607 AC transfer checks. All four eligibility and conservative interval results reproduced with the independent controls. Four late jobs per stage and arm were excluded. Eight assignments exceeded modeled limits. The stage-specific fine frontier is relative to the designs that stage and arm explored.

| Stage | Version | Copper | Completed / eligible | Total s | Peak MiB | Published | Fine points kept | Point ranking |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Boost | m | 61 | 89 / 89 | 242 | 2202 | 49 | 40/40 | 38/40 |
| Boost | n | 39 | 60 / 60 | 214 | 2318 | 20 | 15/15 | 15/15 |
| Four-switch | m | 39 | 72 / 68 | 327 | 2909 | 47 | 29/29 | 28/29 |
| Four-switch | n | 38 | 63 / 59 | 322 | 2658 | 40 | 31/31 | 31/31 |

Search throughput fell 23.6% overall. The smaller published set also requires fewer exports. Pooling both arms, M16n contributed 13/35 boost and 28/48 four-switch six-axis points. On the loss and pickup projection it contributed 3/9 and 5/9. The paired reserve identified one additional boost witness and no four-switch witnesses. The fine control confirmed that comparison. Evidence for tighter pruning is weak. Retain interval publication.

| Stage | Version | Best loss at 25%, 50%, 75%, 100% (W) | Efficiency (%) | Ripple (mV) | Pickup (mV) | Peak °C |
|---|---|---|---:|---:|---:|---:|
| Boost | m | 0.4452, 0.4338, 0.4337, 0.4337 | 96.9784 | 59.44 | 0.360 | 39.11 |
| Boost | n | 0.5972, 0.5972, 0.5192, 0.5118 | 96.4538 | 110.56 | 0.704 | 44.19 |
| Four-switch | m | 1.0602, 1.0283, 1.0229, 0.9680 | 95.2289 | 98.79 | 19.879 | 61.62 |
| Four-switch | n | 1.1373, 1.0082, 1.0045, 0.9834 | 95.1566 | 53.03 | 0.496 | 60.81 |

The last four columns refer to each arm's efficiency leader on the common cold control. M16n found its best losses at 183/190 and 249/280 seconds. Only 5/15 and 19/31 eventual fine points had arrived by three quarters of the respective windows. Do not claim convergence. M16m evaluated 39 TPS61088 assignments and M16n evaluated 13. The best M16m boost used a return pour, the M16n boost used discrete returns. The campaigns differ in controller coverage, stack, electrical settings and routing, so causal attribution requires repeated matched ablations.

**Operator evidence.** Nine of eleven migrations produced the intended reroute. Nine of thirteen scheduled descent jobs emitted a descent child, five moved multiple parts. Six used shortcut removal and three tried stitch and spreading changes. No successful descent child exercised the layer-changing variant in this sample. Those nine completed 144 inner steps, 339 probes and 198 network evaluations. All nine reduced loss against matched cold parents. Four lowered pickup. This small sample includes changes of topology and width. It cannot isolate the gradient contribution.

Across all matched predicted edits the proposal got 29/32 loss signs and 19/32 pickup signs correct for M16n compared with 54/63 and 44/63 for M16m. The full online screen got 32/32 and 31/32 for M16n compared with 63/63 and 53/63 for M16m. For M16n the largest differences from the cold control were 1.17 µW loss, 21.5 nV ripple, 0.000206 °C temperature and 9.73e-8 A headroom. Maximum AC transfer error across the study was 1.15e-9 V/V. Median pickup change from 0.30 to 0.24 mm was 1.35% on M16n boost and 2.09% on four-switch. Phase moved by up to 0.13° from online to fine prediction.

**Additional challenges.** The largest pickup discrepancy belonged to a dominated M16n [four-switch outlier](converter-m16n-outlier.json). At 0.48, 0.30 and 0.24 mm it gave 136.10, 107.84 and 108.13 mV. Two 0.18 mm registrations gave 107.88 and 107.21 mV. A six-layer core changed it to 121.69 mV. The original radius covered this discrepancy. The four-switch efficiency comparison persisted across the two 0.18 mm registrations, with M16m at 20.15 and 19.02 mV and M16n at 0.491 and 0.486 mV.

Across 16 finalists and this outlier, 242 transient SPICE replays differed by at most 0.476 µV output, 2.76 µA peak, 2.41 µA valley, 0.294 µV ripple and 28.2 µW conduction. The alternate power mesh moved loss by up to 8.00 mW, ripple by 0.870 mV and peak temperature by 0.151 °C. No alternate mesh changed eligibility. SPICE checks share extracted parameters. Hardware, EMI and loop stability qualification remain outstanding.

**Decision and TODO.** Keep level 10 opt-in. Protect controller, stack and return topology diversity when allocating time. Compare migration and descent separately at matched seeds. Retry infeasible group moves on smaller subsets before fallback. Improve detour yield. A separate [detour replay](converter-m16n-detours.json) on the nine successful descent parents passed seven boards through DRC, replacing 45 segments. Two proposals failed and none added a layer transition. These replay boards are excluded from the campaign and performance claims. Benchmark paired retirement on denser, similarly performing populations before removing any interval candidates. Confirm the high pickup sensitivity to depth and return geometry against an independent field model.

### M16o.1 and M16o.2. Matched benchmark and evaluation scheduling

**Question.** Given the same elapsed budget and worker count for an isolated converter module, when should the engine generate fresh copper, edit a previous design, or evaluate a different compatible component configuration? One search unit is a complete routed layout and component assignment. The original coupled solver and verification requirements remain in place. Different component values can change the best layout. Reuse the fields only for matching physical signatures and stacks.

**Live policy.** [scheduler16o.py](../../../tools/research/converter/scheduler16o.py) runs through the streaming coordinator. Both new policies use level 9. The independent control chooses starts without using outcomes or existing copper. It cycles footprint families, shuffles component choices within each family and varies stack, width, spreading and routing policy. The adaptive policy begins with two starts per footprint family where time allows, then selects actions by observed interval-front membership per attempt and typical worker cost with an exploration bonus. Charge failures and pending jobs to the requesting action. The edit arm uses M16m's operator selection. Candidate electrical assignments are prioritized by potential improvements to current objective extremes, worker-local reuse, coverage and predicted dominance. The estimate applies pilot differences in loss, ripple and headroom to a compatible parent. Other objectives remain at the parent's value for ordering only. Every reported design must be solved. Preserve the existing late completion window. Record decisions separately from actual fallback operators.

**Benchmark design.** [study16o.py](../../../tools/research/converter/study16o.py) fixes two previously unused requests, three seeds (314159, 271828, 161803), five policies, single-threaded BLAS, three workers, four assignments per layout at most and 256 geometry proposals at most. Rotate the starting policy and reverse alternate blocks. The boost takes 5.85–9.45 V to 12 V at 1.13 A in 65 s. The four-switch converter takes 8.55–15.35 V to 12 V at 1.57 A in 90 s. Both use 76% endpoint loads plus the full rated sweep and the existing two stress levels. Each run uses an empty directory and new worker processes. Setup counts. Unfinished jobs, export and later checks cannot enter the timed ranking. Elapsed windows and workers match within each comparison. CPU consumption, process drain, export cost, parallel task order and machine load can vary. The same seed does not imply an identical trajectory. Three seeds measure dispersion on two briefs, not generality to all module contexts.

**Scoring.** [audit16o.py](../../../tools/research/converter/audit16o.py) materializes each assignment, checks DRC and copper identity and recomputes full electrothermal operation in reverse continuation order. A separate 0.24 mm electrostatic solve with reversed elimination order and 256 phases supplies the common coupling reference per physical layout. These are numerical checks with shared physical assumptions. [benchmark16o.py](../../../tools/research/converter/benchmark16o.py) credits these values to the original completion times after the searches finish. It computes an independent exhaustive nondominated set for each run and compares the actual published frontier. Retrospective coverage uses all eligible completed assignments, including unpublished ones. Publication coverage is reported separately.

Minimize loss, ripple, peak temperature and pickup. Maximize current headroom and averaged phase margin. Pool all eligible assignments per brief across all arms and seeds. Normalize each axis by its observed range and compare the fraction of the pooled final dominated volume attained by each arm. The primary diagnostic uses log pickup and reference 1.1 in each normalized coordinate, with linear pickup and a more distant reference as sensitivity checks. Use 131,072 fixed scrambled Sobol samples and integrate time to first attainment per sample. Report average coverage throughout the window, fraction at each quarter, and time to fractions of the union. These benchmarks use no user's trade-off weights or ripple cutoffs. The observed union is a relative yardstick. No claim of global optimality follows.

**Finite control.** [matrix16o.py](../../../tools/research/converter/matrix16o.py) selects independent-start copper by seed and launch order, then covers all combinations of four layouts and four compatible component configurations per footprint signature. The configurations spread over available L, C and frequency values. Begin with one known cell per layout and one per configuration. Replay all 24 possible matchings with either the assignment priority or a seeded shuffled order. Both see the same initialization. Reveal only completed cell values to the policy and score against the direct control afterward. Use shuffled fallback when no eligible frontier row remains expandable. Count evaluations in this experiment. The full live runs measure time. The matrix isolates assignment ordering and cannot predict an evolving geometry trajectory.

**Results and decision.** [Manifest](converter-m16o-manifest.json), [individual runs and scores](converter-m16o-scores.json) and [exhaustive matrices](converter-m16o-matrix.json). The 30 timed searches completed 719 assignments across 631 distinct copper and model pairs and 336 distinct copper layouts. Repeated starts are expected in paired runs. Exclude 90 late jobs. The cold audit covered 10,760 resolved operating points. 682 assignments were eligible, 30 exceeded model limits and seven could not resolve dropout or minimum pulse conditions. The latter remain unranked. No resolved eligibility decisions changed and no invalid assignments were published. All 512 within-run fine-front memberships were retained. That last number measures preservation within sampled sets, not search completeness or global optimality.

| Stage | Policy | Completed / eligible | Mean coverage over time | Mean final coverage | Peak Python MiB | Median best loss W |
|---|---|---:|---:|---:|---:|---:|
| Boost | M16l | 82 / 82 | 46.1% | 70.3% | 2161 | 0.3883 |
| Boost | M16m | 76 / 76 | 43.5% | 57.1% | 1806 | 0.3811 |
| Boost | M16n | 70 / 70 | 32.8% | 45.1% | 1990 | 0.4308 |
| Boost | Independent | 63 / 59 | 36.5% | 58.3% | 1420 | 0.4633 |
| Boost | Adaptive | 58 / 58 | 20.5% | 41.3% | 1974 | 0.4985 |
| Four-switch | M16l | 90 / 85 | 20.2% | 52.2% | 2485 | 0.9209 |
| Four-switch | M16m | 68 / 66 | 20.5% | 45.9% | 2628 | 0.9402 |
| Four-switch | M16n | 62 / 55 | 28.5% | 49.5% | 2165 | 1.0002 |
| Four-switch | Independent | 71 / 56 | 42.5% | 56.0% | 1845 | 1.0444 |
| Four-switch | Adaptive | 79 / 75 | 47.3% | 69.3% | 2030 | 0.9983 |

Coverage averages weight each seed equally. Peak memory is the largest sampled Python coordinator and worker RSS sum across three seeds. This can double-count shared pages and excludes KiCad and disk caches. Mean final coverage uses eligible completed trials. Published coverage matched at the observed resolution. Time to first feasible outcome and individual objective values are in the run records. In seed order 314159, 271828, 161803 the adaptive time averages were 25.1%, 9.6%, 26.7% for boost and 43.4%, 54.8%, 43.7% for four-switch. Independent starts achieved 39.7%, 33.1%, 36.7% and 31.7%, 49.1%, 46.7%. The adaptive policy led four-switch on average under both alternative scalings too, but still lost one seed to independent starts. On boost its loss of coverage persisted. M16m led boost time coverage with linear pickup, whereas M16l led with the primary log scaling. Do not use a single scalar to pick the host's physical module.

The new policy requested 33 starts, 27 edits and 79 assignments across six campaigns. It never completed a boost assignment combining TPS61088, heavy stack and pour. M16l completed 36. Cycling each factor separately did not guarantee useful combined coverage before the policy concentrated on alternatives. This is an observed coverage gap, not proof of causality. The bounded experiment separates this problem from the choice of electrical columns.

| Complete bank | Eligible / total | Fine frontier | Scheduled vs shuffled hits at 8 | Scheduled vs shuffled hits at 12 |
|---|---:|---:|---:|---:|
| TPS55340 | 16 / 16 | 12 | 7.00 vs 6.08 | 11.00 vs 9.13 |
| TPS61088 | 16 / 16 | 12 | 6.67 vs 6.00 | 9.79 vs 8.88 |
| LTC3119 | 12 / 16 | 9 | 5.83 vs 4.42 | 8.79 vs 6.75 |

Across the 72 paired replays, weighting by frontier memberships, scheduled assignment recovered 59.1% versus 50.0% at eight evaluations and 89.6% versus 75.0% at twelve. Both reach the full bounded frontier after sixteen. These replays share the same 48 cells. They measure ordering, not independent timing or statistical replication.

**Next decision.** Keep adaptive scheduling opt-in and preserve all four controls. Test whether M16l or M16m geometry exploration with only the new assignment priority retains the matrix benefit. Independently test a sparse coverage schedule over compatible package, stack and return combinations. Give the host's boundary constraints precedence over exploration. Before adding more local operators, measure the effect of moving one generated module among constrained port locations on a small host board and compare predicted boundary corrections against a coupled solve.

### M16o.3. Hybrid search and boundary reuse

**Decision.** Use the hybrid as the first experimental policy for similar packaged modules when the brief has no objective preference. Preserve the previous policies and CLI default. This hybrid won on the mean across the two briefs and three seeds, including both alternative scoring conventions. It won only two of the six paired races. M16l or M16m remains competitive on four-switch and M16l achieved lower minimum loss on both briefs. Three seeds cannot establish a universal winner.

The five changes are implemented within the converter research submodule.

1. Sample compatible footprint families jointly with copper stack and pour choice. Start at heavy copper with pours and standard copper without pours where available. Rotate component choices, width, placement seed and grading. The pour bit is an input to routing, not a classification of every possible return topology.
2. Keep independent starts available throughout exploration. Make a fresh start due after more than the integer square root of elapsed trial count since the previous one. Preserve the deadline reserve for electrical completion.
3. Select geometry operators and compatible component assignments separately. Reuse M16o.2 assignment priority and cache affinity with M16l geometry in the study. M16m geometry is also selectable. The scheduler retains joint local edits from the scheduled operator mix.
4. Prefer current point-front parents, avoid occupied parents and stop spending edits on a parent when its unsuccessful children outnumber successful ones. Recalculate success against the live front. Keep the broader uncertainty archive for publication.
5. Test physical fit and changed electrical and thermal boundary conditions on automatically selected modules after search. This experiment does not feed host outcomes back into the isolated policy comparison.

**Pilot and revision.** On separate original briefs at seed 470011 with 52 s per rail, the first boost pilot spent 24 of 38 completed jobs editing and made four independent starts. 35 of 37 scored assignments survived the broad archive. The failed TPS61088 heavy-pour start received no retry. The four-switch pilot produced 16 scored assignments from six starts, seven edits and three assignments. The revision checks for verified coverage, allows one extra protected launch per missing initial combination, schedules recurring starts and credits point-front hits per elapsed worker time with exploration. The pilot exposed a missing rated-only current in the operating rows, now covered by a regression. Freeze the revised policy before comparing it. The pilot and held-out results use different conditions and do not measure a paired uplift over the prototype.

**Protocol.** Six policies × three new seeds (481019, 481037, 481049) × two new briefs. Each policy occupied each order position once across the six blocks. Three workers, one BLAS thread per worker, four variants per layout, same 256 layout cap, 60 s for boost (5.95–9.15 V to 12 V at 1.12 A), 80 s for four-switch (8.65–15.45 V to 12 V at 1.58 A). Include 77% load at both input endpoints. These are new operating points and layouts on known controller families. The arms share seeds and may rediscover the same design. Compare equal **search windows**. Preparation, process teardown, late work, reference audits and host tests are outside the windows. Eighteen late jobs per policy earned no credit. Elapsed campaign totals below include setup and drain.

Coverage measures the fraction of the pooled feasible six-axis dominated volume attained using the M16o.1 protocol. Use 131,072 common Sobol targets per brief with log pickup and a 1.1 normalized reference. Time average rewards reaching good designs early. Final coverage scores the publication after independent verification. Pooling and normalization are retrospective. Each brief and seed receives equal weight. The study measures performance under the model, without a user-specific objective weighting.

| Policy | Eligible / scored | Distinct copper | Boost time avg | Four-switch time avg | Overall time avg | Final | Peak MiB | Elapsed s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| M16l | 180 / 183 | 106 | 15.3% | 40.4% | 27.8% | 47.5% | 2621 | 562 |
| M16m | 167 / 172 | 93 | 13.1% | 40.0% | 26.5% | 47.2% | 2421 | 549 |
| M16n | 174 / 182 | 99 | 32.7% | 32.2% | 32.4% | 52.2% | 2521 | 563 |
| Independent | 136 / 152 | 152 | 36.1% | 31.5% | 33.8% | 51.7% | 1819 | 526 |
| M16o.2 | 177 / 182 | 76 | 42.7% | 18.9% | 30.8% | 45.2% | 2495 | 580 |
| Hybrid | 187 / 192 | 101 | 48.7% | 36.2% | 42.5% | 65.8% | 2209 | 567 |

Hybrid boost time averages in seed order were 38.2%, 68.1%, 39.8%. Four-switch gave 48.4%, 29.3%, 31.0%. Final coverage averaged 73.6% and 57.9% respectively. With linear pickup the overall time average was 61.8%, with a 1.5 log reference it was 53.6%. Selecting a policy per rail using the other two seeds gave only 33.3% with shared retrospective scales. A hindsight oracle choosing the winning arm in each block gave 54.7%. Avoid hardwiring a policy by topology. Peak RSS sums sampled Python processes and may double count shared memory. Independent starts used the least memory and explored the most geometries.

**What changed in practice.** The hybrid finished 54 starts, 55 edits and 90 assignments including failed jobs. It completed 18 TPS61088 heavy-pour assignments against seven for M16o.2. Both protected launches failed routing on the first seed. It supplied 80 of 257 pooled frontier memberships, counting repeated designs across policies. Median first feasible time was 7.5 s. It found minima of 0.3772 W and 0.8325 W versus 0.3755 W and 0.8163 W from M16l. These are separate best observed losses, not a comparison of one jointly optimal module.

**Controls.** Direct all-mode electrothermal replay with reversed lines, exported boards, finer reverse pickup extraction and exhaustive point dominance covered 1,063 assignments (956 distinct model and copper pairs, 537 distinct copper geometries). 1,021 were eligible. Seven dropout/pulse failures and one unresolved thermal result had no control vector. The remaining 34 ineligible cases had resolved violations. Across 15,640 resolved cases, no eligibility changes, no invalid publications and all 754 within-run reference frontier memberships retained. No claim of recovering designs never sampled. The direct route and search share component assumptions and underlying physics.

On the hybrid's 2,894 within-run eligible pairs, loss, ripple, temperature and current headroom directions all agreed. Maximum absolute differences were 1.61 µW, 0.022 µV, 0.000194 °C and 0.153 µA. Pickup direction agreed on 98.34% and phase on 99.62%. Median absolute pickup change was 10.8 µV and the maximum was 5.19 mV. Keep fine pickup checks for close trade-offs. These are numerical agreement figures, not measured hardware tolerances.

**Host experiment.** Choose the lowest online loss among published, independently eligible modules in every run. Test the same 36 modules in eight contexts. The physical screen uses occupied copper and body area, pad centres, clearance to a reserved path and an unchanged substrate. A common external return carries source minus load current. Apply its resistance in the switching equations and charge its RMS loss separately to the host. Re-solve the thermal feedback with the requested uniform convection. Cache field extraction per module, thermal operators per convection coefficient and solves per identical electrical and thermal state.

| Host condition | Fits / 36 | Eligible after solve |
|---|---:|---:|
| Open | 36 | 36 |
| Restricted rectangle | 9 | 9 |
| Notched region | 13 | 13 |
| Two fixed pins at original pose | 0 | 0 |
| Same relative pin requirement after prescribed shift | 0 | 0 |
| Common 12 mΩ return | 36 | 36 |
| Reserved sensitive line | 12 | 12 |
| Common return and reduced convection | 36 | 34 |

142 fresh extractions vs 36 cached extractions and 108 distinct operating sweeps. The five reported host axes agreed exactly at stored precision. Summed per-module elapsed time fell from 1,562.5 s to 1,024.1 s (1.53× aggregate, 1.72× median paired speedup, three concurrent processes with alternating order). Median added worst system loss was 13.2 mW for the shared return. Reducing convection from 40 to 18 W/m²K at that same return raised peak temperature by a median 12.4 °C. Two four-switch modules had unresolved switching modes and were excluded. The host frontier uses stage plus shared loss, ripple, temperature, shared return RMS voltage and headroom. Stage losses in this test omit auxiliary network power. The sensitive trace test is geometric. This is a cold re-extraction control under the same lumped boundary assumptions. Distributed host EM coupling, external heat spreading, revised plane geometry and hardware correlation remain open.

**Follow-up after the failed pin screen.** Allow the module to rotate about the origin in 22.5° steps and minimize the maximum pin displacement by enclosing the required translations in a minimum-radius circle. For J1.1 and J2.1 within 0.05 mm of (13.3,31) and (63.3,31) mm, translation alone rescued zero of the 36 selected modules. Rigid fitting rescued 18. Searching all 459 published run-layout entries gave seven translation fits across four runs and 192 rigid fits across 20 runs. All successful orientations were 0° or 180°. This screen isolates the two pad centres. It leaves other pins, the board outline, escape paths and electrical verification at the final host pose to the host. For multiple simultaneous restrictions, the minimum-error pose can miss another legal translation. Do not infer global infeasibility.

**Next work.** Pass fixed terminal constraints into initial placement and evolution. Spend another routing attempt when a missing family has repeatedly failed for the same escape geometry only if the new launch changes that geometry. Investigate whether reserving more physical exploration for four-switch retains low pickup across seeds. Test using new briefs before changing defaults. Compare the boundary model with distributed host-plane and nearby-net extraction before treating module reuse as qualified.

Reproduce via [the submodule guide](../../../tools/research/converter/README.md). See the [manifest](converter-m16o3-manifest.json), [scored assignments](converter-m16o3-scores.json), [paired comparison](converter-m16o3-comparison.json), [host sweeps](converter-m16o3-hosts.json) and [pose checks](converter-m16o3-ports.json).

### M16o.4. Placement for reusable host interfaces

**Decision.** Use the new modules policy when the host supplies interface constraints. Keep M16o.3 for unconstrained exploration. In five of six paired blocks the new policy achieved higher host coverage at equal measured budgets. It required more memory and evaluated fewer component assignments. Even the new policy still failed to find a compatible candidate on most previously unseen hosts. Continue work on placement around obstructions and the cost of screening the archive.

**Implementation.**

1. Anchor both wire connectors before generating terminal placement. Select legal component sites from the supplied region and exclusions. Align compatible four-switch return spines with the ports. Screen actual filled copper and bodies and reject connector movement before electrical extraction. The M12e buck code stays frozen to retain the reviewed solver identity.
2. Preserve a frontier per interface plus the verified archive across interfaces. Refit using all 16 rotations and a minimum worst-pin-error translation. Require correct polarity and all four pad centres. Check occupied area, clearance and reserved signal path again. Keep the full archive available because dominance can reverse on attachment.
3. Give unserved interfaces launch opportunities, then charge worker time and pending work against frontier count. Choose starts, local edits and compatible electrical assignments by useful yield and time. Keep bounded coverage retries, independent restarts, busy-parent exclusions and deadline completion.
4. Promote electrical reassignments from 0.48 mm to 0.30 mm, or shifted 0.24 mm where pickup or phase intervals overlap. Verify the exported board at 0.24 mm with reversed assembly and 256 comparator phases before host publication. Mesh intervals remain empirical.
5. Capture the all-mode operating cases, spatial heating, signed current second moments and nine current harmonics. Couple the native two-face thermal FEM to a slotted 80 × 70 mm host sheet at four pad contacts. Eliminate the module interior to a four-port thermal response. Evaluate a two-port resistive return including mutual terms, distributed Joule heating and the switching-frequency differential ground voltage at a victim trace. Use the same attachment code for the reusable archive and the benchmark.

**Protocol.** After a separate pilot, six paired blocks used seeds 717007, 717011 and 717047. Boost used 6.35–9.45 V to 12 V, 1.07 A. Four-switch used 8.95–15.2 V to 12 V, 1.44 A. Include rated cases and 73% load at both endpoints. Each arm received 64 s per boost and 88 s per four-switch search with three workers, single-threaded BLAS, level 8, four variants, identical component library and alternating order. The new arm knew four interface arrangements per block. Both arms received the same rigid fitting and archive evaluation. Neither saw detailed holdout obstructions at search time.

Each block contained 40 original environments and 40 additional independently sampled hosts. The original cases reuse random patterns across converter types with different connector assignments. The primary results below use only the **240 independently sampled hosts**. They reuse 24 base interface arrangements. These are six paired searches, not 240 independent optimizer trials. The full 480 cases include combinations of notched regions, keepouts around a sensitive line, pin tolerances, host foil, external return geometry and convection.

Charge identical search windows plus the shorter measured serial attachment budget in each pair. Replay in completion order and credit only whole assignments completed by that cutoff. The sum of those common attachment windows was 55.91 s per arm over both host sets. This is retrospective timing, excluding cold extraction for the controls, setup and worker drain of the timed searches, independent geometry checks and monolithic validation. The full archive results separately include every attachment from those searches.

| Measure | M16o.3 hybrid | M16o.4 modules |
|---|---:|---:|
| Search time allowed | 456 s | 456 s |
| Elapsed search including setup and drain | 608.1 s | 611.2 s |
| Peak sampled Python RSS | 2507 MiB | 3109 MiB |
| Assignments eligible / evaluated | 195 / 199 | 156 / 164 |
| Distinct copper geometries | 78 | 131 |
| Starts / edits / electrical assignments including failures | 54 / 29 / 121 | 62 / 76 / 32 |
| Hosts with a fit at equal replay budget | 36 / 240 | 88 / 240 |
| Mean coverage at equal replay budget | 7.56% | 19.08% |
| Hosts with a fit after complete attachment | 36 / 240 | 103 / 240 |
| Mean coverage after complete attachment | 7.74% | 39.62% |
| Compatible assignment and host pairs after complete attachment | 182 | 713 |

For each host, normalize to the pooled feasible outcomes across both arms. Estimate the fraction of the pooled dominated volume reached using 32,768 scrambled Sobol targets, 1.1 normalized reference and log internal pickup. The seven axes are worst stage loss plus worst host sheet loss, ripple, peak temperature, headroom, internal pickup, phase and victim ground voltage. Count zero when the host has no fit. No arbitrary ripple or noise limit was imposed. On the 27 hosts where both had at least one fit after full replay, the respective mean fractions were 35.5% and 70.7%. Both failed on 128 hosts. The mean includes coverage and feasibility, not an efficiency percentage.

| Host block | M16o.3 fits / 40 | M16o.4 fits / 40 | M16o.3 matched coverage | M16o.4 matched coverage |
|---|---:|---:|---:|---:|
| Boost 717007 | 8 | 22 | 3.46% | 25.09% |
| Boost 717011 | 4 | 19 | 3.81% | 22.51% |
| Boost 717047 | 7 | 14 | 5.78% | 17.99% |
| Four-switch 717007 | 3 | 16 | 5.48% | 18.52% |
| Four-switch 717011 | 6 | 7 | 14.86% | 9.96% |
| Four-switch 717047 | 8 | 10 | 11.99% | 20.43% |

**Verification.** Cold all-mode replay on exported boards resolved 5,470 cases across 362 assignments. One additional assignment hit a dropout or pulse limit. Both policies preserved eligibility and all 247 isolated within-run frontier memberships. No late work entered the result. Both archives together contained 209 distinct copper geometries. A separate exhaustive rotation check with symmetric pin offsets agreed on all 16,160 layout and host fit tests.

Across all 480 hosts and 1,757 compatible assignment and host pairs, independent sparse monolithic assembly and a mean-gauge electrical control agreed with the cached response within 1.12e-9 °C and 4.31e-16 W. The reduced solve preserved all 1,625 host frontier memberships and the directions of all seven axes across 9,271 within-host comparison pairs. The M16o.4 reduced host solves took 24.33 s versus 287.40 s for monolithic solves. Including 67.37 s shared geometry and data setup gives 3.87× overall attachment speedup. This excludes cold audit and source preparation. The two arms did different amounts of attachment work.

Using the search electrical estimates with the same replayed boundary corrections, M16o.4 agreed on 99.06% of internal pickup and 99.85% of phase comparisons and 100% on loss, ripple and headroom. Maximum internal pickup discrepancy reached 21.5 mV on a coarse candidate. Peak temperature and victim voltage use the audited source fields in both paths. The attachment API always verifies the electrical estimates. Keeping only the isolated published set would have recovered just 442 of 662 M16o.4 host frontier memberships on the independently drawn set. Full archive re-ranking recovered all 662.

**Scope and TODO.** The module operates at frozen switching states and dissipations. The coupled control checks thermal spreading and host sheet transfer under the same sources. It cannot establish switching or stability changes from host loading. The host grid has 5 mm pitch, four assumed 20 K/W joints, and a conductive plane with an edge slit. The signal metric measures conducted ground disturbance. Add host inductive and capacitive coupling, two-way electrothermal feedback, host grid convergence and hardware validation. The existing pose test can miss translations that trade larger pin error for a legal fit. Try joint translation and clearance search, then route only the missed interfaces with actual obstruction geometry. Reduce the RAM peak by sharing fine field work across workers. Validate on more controller families before changing defaults.

See [commands and formats](../../../tools/research/converter/README.md), [host manifest](converter-m16o4-host-manifest.json), [per-assignment evidence](converter-m16o4-matched.json) and [summary](converter-m16o4-summary.json).

### M16o.5. Host-conditioned regeneration and feedback

The parent supplies its converter request, connector origins, usable polygon and any clearance, tolerance and sensitive segment. The [research CLI](../../../tools/research/converter/README.md#m16o5-host-conditioned-converter-search) handles the rest. This version covers the boost and four-switch stage interface on a reference 80 × 70 mm host. The five changes are

1. Search translations inside four pin-tolerance disks for each of 16 rigid orientations. Check transformed occupied geometry, keepouts and clearance. Finite sampling can miss feasible poses.
2. Feed polygon exclusions, drill constraints and the reserved segment into placement and routing. Oblique exclusions use conservative tiles.
3. Schedule regeneration for missing hosts and reuse a candidate on other compatible hosts when its intended placement fails.
4. Reuse broadband fields and factor the module thermal system once per geometry. Couple four thermal contacts and a two-port return sheet back into periodic switching, Joule loss and component temperatures.
5. Return one compromise by minimum worst normalized regret, with alternatives, assumed boundary data, verification status and explicit failures. Recheck the recommended layout with all conductor modes.

**Development.** On the separate 823451 pilot, the first inspection prompted clearance, slot and connector changes. The second prompted earlier targeting of unserved patterns and placement changes. Geometric coverage on boost and four-switch went from 26 and 16 to 29 and 15 to 36 and 13 out of 40 each. Pilot timing varied. Four-switch coverage declined, motivating reuse on alternate hosts before the held-out comparison.

**Matched experiment.** Seeds 832763, 832787 and 832807 each supplied 40 new host cases per topology. Each block shares four anchor arrangements. The new search sees requested obstructions, the prior search sees the interface envelopes. This measures adaptation to supplied hosts. Performance on unknown later hosts remains open. Both archives use the same loaded physics. Each arm had 465 s of search deadlines across six runs (65 s boost, 90 s four-switch, three workers, single-threaded BLAS) plus 2,068.77 summed worker seconds of attachment. Each paired prefix ends at the shorter measured fitting, extraction and solve time. Startup, drain, audit and subsequent widening experiments are outside the budget.

| Measure | M16o.4 | M16o.5 |
|---|---:|---:|
| Verified hosts at matched budget | 121/240 | 176/240 |
| Mean share of pooled dominated volume | 20.84% | 52.78% |
| Same measure on the 115 jointly served hosts | 40.01% | 65.73% |
| Full archive host coverage without time matching | 124 | 189 |
| Peak sampled search process tree MiB, excluding KiCad | 3,343 | 2,811 |
| Search wall seconds summed including overhead | 642.8 | 608.6 |
| Geometry tests / fitting seconds | 3,920 / 58.8 | 3,960 / 22.1 |
| Full archive placements / worker seconds | 830 / 2,425.9 | 1,528 / 3,001.8 |

All six paired blocks improved in yield and volume. Each host uses 32,768 Sobol points, a 1.1 reference and seven objectives covering loss, ripple, temperature, current margin, pickup, phase and victim voltage. Unserved hosts score zero. On identical old copper the new pose search raised geometric coverage from 124 to 156. On new copper it raised coverage from 153 to 189. Full archive processing takes longer because more placements fit.

**Numerical controls.** Cold isolated replays covered 240 assignments. One was unresolved. The isolated approximation missed two previous-arm front members and zero of 92 new-arm members. Across 2,358 placements and 32,620 loaded cases, 16 old and 11 new placements had flags. The order-eight reduction and independent order-sixteen direct assembly agreed on eligibility, all seven objective directions over 3,505 and 9,763 within-host pairs, and all 804 and 1,323 frontier memberships. New-arm maximum deviations were 0.115 µW loss, 1.50 nV ripple, 0.0000162 °C, 12.3 nA margin, 0.098 nV pickup, 0.000000060° phase and 1.76 pV victim voltage. Loaded solver time was 1,691 versus 3,023 worker seconds excluding shared extraction. All six extremes received a further all-mode solve, within 4.0e-11 W and 3.6e-8 °C of the control. These share geometry and physical assumptions including a fixed-resistivity 5 mm sheet, four 20 K/W joints and the same pickup discretization. This verifies numerical consistency only. Hardware, RF, mesh error and production qualification remain open.

**Operator regression audit.** Verified geometries rose from 98 to 99. New starts rose from 49 to 66, including 40 without early width planning. Edited layouts fell from 49 to 33. Layouts with rotated parts fell from 27 to 6, single-path edits from 14 to 5 and joint path edits from 17 to 2. Pours held at 42. Width-aware moves rose from 14 to 15. Recorded offset operations rose from 179 to 187 across 36 and 39 layouts, excluding inherited opening counts. Local power segments narrower than both degree-two neighbors fell from 779 to 734. This diagnostic does not establish that a width transition is harmful.

The level-eight modules policy omits level-nine local field guidance and cannot run level-ten descent and migration. One-sided widening checks only the first twelve prioritized eligible segments, skips short runs, interior contacts and protected nets, and requires fewer copper squares. A second pass proposed 522 offsets on 98 new layouts before verification. The CLI now also challenges the compromise and lowest-loss candidates with separate widened layouts, reruns DRC, fit and physics and retains the parents. Outside the matched benchmark, five of six winner placements had lower all-mode loss after widening. The sixth failed switching-mode convergence. Boost efficiency leader loss fell from 368.8 to 357.4 mW with slightly higher pickup. Do not count this extra step as a benchmark gain.

**TODO.** Share the operator portfolio across host and standalone searches. Track attempted, rejected, verified and retained moves per compute second. Add a fixed-copper regression suite for blocked vias, one-sided shoulders, tees, angled launches, protected nets and coupled component moves. Compare continuous current-weighted widening during evolution with the post-search check at equal total compute. Test level-nine guidance and level-ten migration with host constraints. Keep intentional RF transitions available.

[Evidence and operator counts](converter-m16o5-evidence.json) · [Placement vectors and timings](converter-m16o5-replay.json). Generate the three local views with `winners16r.py` as described in the research CLI guide.

### M16o.6. Continuous host optimization

**Decision.** Keep M16o.5 as the default for packaged host requests. Use `--host HOST.json --evaluation unified` to run the new scheduler. It improved refinement on shared hosts while reducing overall coverage. All layout changes, selection, verification and rendering run in the submodule. The parent supplies requirements and physical host data.

1. The unified host scheduler chooses named placement, path, network and topology operators. Its common backend supplies level-ten field and graph data. Historical policies remain reproducible. Protected nets disable reconstruction and migration. Slide and stitch require a pour.
2. Reserve width on every independent start. Recompute clearance and asymmetric widening after placement, path and graph edits. Size the work list by effective burden using twice the rounded-up ratio of the sum of weights to their Euclidean norm. Prefer measured squared current times sheet squares where available. Preserve tees, endpoints and protected geometry and avoid collapsed offset segments. Sharp transitions remain eligible.
3. Restore local field prediction, joint movement, iterative multicomponent descent with graph changes and transfer of relative component groups across compatible host islands. Recheck host fit after edits.
4. Reward newly served hosts, host-specific frontier retention and physical gains over parents per measured worker second. Charge failures and pending work and include an exploration bonus. The original assignment scheduler still controls electrical completion. Search uses estimated standalone physics and geometric service until loaded replay.
5. The [regression suite](../../../tools/research/converter/test_unified16s.py) covers operator availability, donor compatibility, open-side growth, contacts, short segments, signed direction errors, missing currents and disjoint samples. The independent audit reports operator offers, attempts, actual edits, verification, retention, current-weighted necks, residual widening and regressions. See the [run instructions](../../../tools/research/converter/README.md#m16o6-continuous-optimization).

**Matched benchmark.** Three fresh seeds (961043, 961087 and 961109), two topologies and 40 generated cases per block give 240 distinct hosts. Each block has four common connector arrangements. Both arms see the requested host constraints. Each gets 54 s boost and 70 s four-switch search per seed, three workers with single-threaded BLAS, 372 s total search deadlines per arm. Separately charge both arms 12,613.08 summed worker seconds each for the shorter replay prefix of every pair, including geometry, extraction, reduced and direct verification and final widening. The balanced and minimum-loss parents on each host can generate additional challengers. Each arm had 614 eligible challenger placements inside the cutoff. Cold isolated controls, checking instrumentation, process drain and additional full-mode winner checks are outside the matched budget. Parent replays and challenger replays used six workers. Baseline searches ran first with some pilot overlap. Wall times depend on machine load and provide a single sample per block.

| Measure | M16o.5 | M16o.6 |
|---|---:|---:|
| Matched verified hosts | 178/240 | 147/240 |
| Average pooled seven-axis dominated volume share | 49.17% | 41.55% |
| Volume share on 143 jointly served hosts | 63.71% | 67.63% |
| Search starts / edits / electrical assignments | 78 / 29 / 15 | 52 / 29 / 29 |
| Distinct verified physical layouts | 87 | 70 |
| Search seconds including setup and drain | 518.3 | 493.5 |
| Peak sampled search tree MiB excluding KiCad | 3,273 | 2,636 |
| Layouts with recorded offsets | 36 | 68 |
| Layouts with rotated components | 7 | 4 |
| Realized joint path operations | 8 | 11 |
| Remaining candidate sheet squares per layout, common twelve-segment probe | 24.31 | 6.81 |
| Measured neck length per layout | 12.80 mm | 10.22 mm |
| Measured neck burden per layout | 69.75 A² squares | 47.76 A² squares |
| Missing section current estimates | 13.72% | 16.51% |

The new arm served fewer hosts in all six blocks. It won 75, lost 67 and tied once on shared-host volume. Geometry diagnostics use one lowest-loss assignment per verified parent layout, exclude final challengers and do not impose width limits beyond the caller's policy. Neck burden sums squared estimated current times length over width for power segments narrower than both degree-two neighbors. Missing estimates are excluded from measured lengths and burdens. These proxy improvements cannot establish a corresponding reduction in Joule loss. Six realized descent edits made 84 iterations and 109 graph solves. Two migrations ran and one survived verification. Rotation still needs better allocation.

**Independent controls.** Cold replays covered 207 assignments and preserved all 83 and 85 isolated reference memberships. Replaying the complete archives gave 1,986 and 1,790 placements, 52,880 operating cases total and 20 flagged placements per arm with zero eligibility disagreements. The order-eight reduction and independent order-sixteen direct assembly retained all 1,809 and 1,720 host frontier memberships. At matched cutoffs the independent comparison found zero missing or extra members among 1,633 and 1,674 memberships, and no direction flips across 13,325 and 13,220 within-host pairs. M16o.6 worst errors were 0.219 µW loss, 5.42 nV ripple, 0.0000216 °C, 26.7 nA headroom, 0.115 nV pickup, 0.000000094° phase and 1.31 pV victim voltage. Its reduced solve took 3,731 worker seconds versus 6,303 direct, excluding shared extraction. All six matched winners received separate all-mode checks within 1.47e-10 W and 4.40e-8 °C of the control. Numerical agreement shares physical assumptions and mesh. Hardware and RF qualification remain open.

[Evidence](converter-m16o6-evidence.json) and [replay vectors](converter-m16o6-replay.json) include the measured cutoffs. Each replay row contains run, host index, key, accumulated worker seconds, reduced and direct flags, then reduced and direct minimization vectors in summary axis order.

**TODO.** Preserve coverage-first starts while adding measured widening and refinement incrementally. Charge electrical assignments for opportunities displaced on unserved hosts. Benchmark a separate rotation and via-movement trial pool. Improve section-current recovery at contacts and taps. Recheck these changes with a new paired sample before changing defaults.

### M16o.7. Coverage and physical opportunity

**Decision.** Keep M16o.5 as the existing default. M16o.7 leads in feasible host coverage, efficiency extremes and lowest temperature on these workloads. M16o.5 has the largest overall dominated volume and M16o.6 has the largest share on jointly feasible hosts. The small overall differences have only three seed blocks per topology. A universal winner is unproven.

The [submodule CLI](../../../tools/research/converter/README.md#m16o7-coverage-aware-host-optimization) accepts the same electrical request and host geometry. The adaptive policy does five things.

1. Track verified host coverage by connector arrangement, pending trials, obstruction geometry and attempt history. Revisit missing sites while continuing independent starts.
2. Refine promising parents using section currents and copper loss share. Keep both early widening and plain starts. Recheck balanced and low-loss candidates with separate wider siblings.
3. Explore simultaneous translations of blocking vias, passives and attached trace endpoints at several clearance scales. Reject broken attachments, protected changes and collisions. Verify the entire resulting board.
4. Give rotation, coordinated movement, rerouting, path replacement, descent and joint movement early trials before rate-based selection. Short budgets can still leave some methods untried.
5. Estimate the opportunity cost of another electrical variant from host deficits, previous frontier gains per worker second and non-copper loss fraction. Reserve time for physical exploration when electrical variants would repeatedly use a warm layout at the expense of a missing interface.

**Pilots.** Separate seed 1072001 and shifted input ranges, 48 s boost and 60 s four-switch. Geometric fits out of 40 for the two stages were 34/23 initially, 26/14 after reserving rotation and topology trials, 27/14 after spacing edits and pricing component changes, and 29/21 after changing tail allocation and accelerating shared kernels. The later short pilots did not beat the first. These development runs varied in throughput. Only the frozen longer comparison informs the release decision.

**Performance.** Profiles showed sparse factorization dominating cold extraction. Use optional CVXOPT CHOLMOD for grounded reciprocal operators, checking the original residual and falling back to SuperLU. Precompute symmetric quadratic forms for reduced Joule heat with bounded storage and retain ordinary heat evaluation for the independent loaded control. A replay per block and policy (18 total) compared old and accelerated numerics on identical saved layouts, alternating execution order. Summed extraction plus loaded reduced and direct replay times fell from 66.77 to 32.00 s, 72.36 to 33.45 s and 74.78 to 33.08 s respectively. The biggest change in a reduced objective was 1.43e-14 in native units. These speedups apply to fixed-input replay.

**Matched campaign.** Seeds 1072091, 1072117 and 1072139. Two 12 V stages with input ranges 6.1–9.25 V and 8.85–15.6 V, currents 1.14 and 1.47 A. Four anchor arrangements per block, 40 distinct new cases per block and 240 total cases. All arms see host constraints. Three single-threaded search workers per run with rotating version order, 120 s boost and 150 s four-switch per seed. Each policy had 810 s of search deadlines and 14,824.21 summed worker seconds of replay across the shortest measured prefix per block. Replay charges fit, field extraction, widening, reduced and direct verification. Every arm replays parents first, followed by widening challengers. Search drain, cold isolation audit, profiling and extra all-mode checks are separate. One session interruption during the isolated audit used saved board-hash-checked references to resume. Its elapsed time is excluded.

| Measure | M16o.5 | M16o.6 | M16o.7 |
|---|---:|---:|---:|
| Starts / edits / electrical variants | 155 / 34 / 289 | 106 / 46 / 208 | 218 / 43 / 59 |
| Verified distinct parent geometries | 152 | 126 | 202 |
| Successful hosts, matched | 212 | 181 | 228 |
| Successful hosts, full archive | 221 | 181 | 228 |
| Matched pooled seven-axis volume | 48.02% | 47.12% | 47.07% |
| Volume on 175 jointly served hosts | 58.63% | 63.24% | 50.12% |
| Search wall seconds including setup and drain | 1,036 | 1,019 | 1,024 |
| Peak sampled search tree MiB excluding KiCad | 1,743 | 1,822 | 1,827 |
| Full archive verification worker seconds | 25,318 | 17,354 | 15,644 |
| Layouts with rotation | 5 | 5 | 19 |
| Layouts with recorded offsets | 43.4% | 98.4% | 57.9% |
| Measured neck burden per layout, A² squares | 80.35 | 55.97 | 64.28 |
| Missing current estimates | 13.4% | 15.9% | 14.3% |
| Remaining geometric sheet squares per layout | 24.56 | 7.87 | 19.08 |

Volume uses the M16o.5 Sobol procedure with the union of all three reference archives. Different pools across studies change the denominator. M16o.7 traded variant breadth for host coverage. Its matched volume beat M16o.5 on 84 of 209 shared hosts and M16o.6 on 68 of 179. On the 175 common hosts the median best-efficiency design had 128 mW copper loss versus 166 and 146 mW, but internal pickup was 5.67 mV versus 2.81 and 2.21 mV. The neck metric excludes missing sections and cannot substitute for the loaded losses.

**Independent verification.** 503 distinct layouts with 1,059 isolated assignments. The cold all-mode isolated check found two missing M16o.5 reference members out of 251 and none of 187 or 168 for the other policies. All eligible parents went to loaded checks irrespective of isolated rank. The complete host replay covered 15,841 placements, 218,610 operating cases and 135 excluded placements. No reduced versus direct eligibility disagreements occurred. Matched frontiers preserved all 3,194, 3,288 and 3,303 memberships without extras. Independently enumerated direction changes were zero across 75,868, 78,778 and 73,825 matched pairs on all seven axes. These comparisons describe solver fidelity within the evaluated archives. They cannot prove global search optimality.

The M16o.7 order-eight loaded solve used 4,483 worker seconds versus 9,395 for the order-sixteen direct solve excluding shared extraction. Maximum differences were 0.243 µW loss, 18.6 nV ripple, 0.0000486 °C, 48 nA headroom, 0.091 nV pickup, 0.000000093° phase and 1.50 pV host disturbance. A separate all-mode check on six extremes was within 2.40e-11 W and 2.42e-8 °C of the control. Shared physical assumptions, mesh, component data and host sheet remain limitations. Hardware correlation remains pending.

**Diagnostics and next work.** The efficiency winners dissipated 170 and 437 mW in U1, 130 and 107 mW in L1, and 43 and 102 mW in routed copper. Switching edges are already in U1. M16o.7's four-switch efficiency leader had 17.56 mV modeled internal pickup dominated by electric coupling. A verified same-host efficiency versus log pickup compromise reduced it to 5.60 mV for 0.32 percentage points efficiency and 4.13 °C additional peak temperature. The boost pickup extreme reached 125 °C with 475 mW diode and 389 mW copper loss. These trade-off extremes require further review before release.

- Reallocate effort to fast warm electrical variants after broad service. Track expected loaded volume improvement on each host and penalize redundant assignments in the scheduler.
- Target coupling between switching copper and sensitive nodes using electric-field sensitivities as well as magnetic loop area. Measure rejected alternatives and preserve intentional impedance transitions.
- Bring continuous widening to plain starts selectively. Improve junction-current recovery and compare coordinated edits on identical copper.
- Use the measured controller, switching and magnetics loss splits to trigger new part searches when copper has little leverage. Avoid adding a fixed ripple or noise threshold.

[Campaign evidence and profiles](converter-m16o7-evidence.json) · [Replay vectors](converter-m16o7-replay.json). Each replay row stores run, host index, key, accumulated worker seconds, reduced and direct flags and the two minimization vectors in summary axis order.

## M16o.8. Shared search and host verification

**Decision.** Keep fusion available through one policy switch. Keep the default unchanged. One search approached the host yield of the pooled M16o.5–7 library. It still missed many of the old trade-offs and produced some new ones. All edits, ranking, attachment and renders came from the submodule. These are numerical experiments on boost and four-switch converters.

**Implementation.** One worker pool shares physical candidates, part assignments and host-specific frontiers. Each layout is tried against every compatible host with a rigid fit. The scheduler targets gaps and rotates objectives on served hosts. It estimates sheet loss from the signed two-port second moment and pickup from the switching harmonic. A deterministic 128-point estimate of exclusive volume supplements per-host extremes. Native estimates only schedule work. They omit loaded current redistribution and thermal feedback. The complete loaded calculation replaces them for ranking.

- Track actual resident field hashes, preserve the finer promotion and bound the array cache to 96 MiB per worker on insertion. A component reassignment must match the physical signature. Fresh starts can try a different footprint. Split the controller loss into edge and residual terms, then target an available alternative clock, controller or magnetic part from the qualified synthesis pool. No invented substitutes. A single-controller family cannot test controller choice.
- Mix reserved and unshifted starts. Compare switch-width proposals using signed electric sensitivities to vulnerable nets and current-weighted squares. Let asymmetric growth, rotations, group moves and multicomponent descent compete. Retain the parent and test broader shoulders again on balanced and loss leaders. Sharp transitions remain legal. Search additional transverse cuts on incomplete branches, still requiring a complete section.
- Recheck geometry, loaded physics and direct controls separately. A follow-up verification queue uses uncovered hosts per estimated work and native frontier contribution, keeping compatible assignments together. It changes the order of exhaustive attachment. It does not automatically terminate or remove alternatives.

**Iterations.** Six pilot builds used different voltages and a separate seed from the final study. The first boost run hit only 4 of 9 nominally warm swaps. Tracking actual cache contents brought that to 11 of 11 on the next run. Cross-interface fit recovered five more buck-boost hosts in the third pilot. The fourth overused electrical variants and reached only 17 buck-boost hosts. Accounting for repeated variants and estimated host opportunity brought that to 24. Extra section sampling on the final pilot recovered 60 measurements across assignments. Pilot coverage slipped to 22 on buck-boost and 36 on boost. Timing and completion order vary. These pilots guided engineering and are not independent effect estimates.

**Matched workloads.** Three seeds, two electrical briefs, four connector arrangements and ten hosts per arrangement. Each policy had three workers with 120 s for boost and 150 s for buck-boost per seed. Reuse the frozen M16o.7 comparison controls on the same inputs. This is a historical comparison with varying machine load. Pool normalization uses all four archives per host, 32,768 common Sobol targets and logarithmic internal pickup. Empty hosts contribute zero. Volumes here are not directly comparable with previous tables normalized to different pools.

| Policy | Full verified hosts / 240 | Mean volume | Hosts at common verification cutoff | Volume at cutoff |
|---|---:|---:|---:|---:|
| M16o.5 | 221 | 58.10% | 212 | 46.03% |
| M16o.6 | 181 | 44.21% | 181 | 43.75% |
| M16o.7 | 228 | 40.91% | 228 | 40.82% |
| M16o.8 completion order | 228 | 54.43% | 191 | 32.37% |
| M16o.8 reordered replay | 228 | 54.43% | 225 | 33.42% |
| Pooled M16o.5–7, three budgets | 233 | 83.18% | 231 | 73.87% |

The cutoff sums to 14,824 worker seconds per policy across blocks. Count fitting, extraction, screening, direct replay and widening. Reordering replays the same measured events after observing the initial shortfall. It excludes queue overhead and needs a fresh timed trial. The triple receives a separate budget for each constituent. The full archives serve 222 common hosts, 11 unique to the triple and 6 unique to fusion. Fusion wins volume on 45 common hosts. Its aggregate volume is 65.44% as large as the triple. By inclusion-exclusion with the common union (239/240), overlap covers only 45.72% of the triple's volume. Do not equate this with exact frontier recovery by a solver.

**Cost and accuracy.** Search wall time including drain and exports was 1,095 s versus 3,079 s summed across the archived policies. Peak sampled search RSS was 1,917 MiB versus 1,827 MiB for the heaviest prior arm. All 206 completed swaps hit resident fields and averaged 2.48 worker seconds versus 7.11 for a start. Independent cold replay agreed on all 395 status decisions and all 224 isolated front entries. Of 390 qualified assignments, 185 distinct layouts entered loaded testing. 142 of 148 widening challenges produced candidates. Loaded verification consumed 48,563 worker seconds against 58,316 for the historical triple. The six-worker parent and sibling stages took 8,183 s wall combined with a peak of 3,919 MiB. The 64% search saving does not apply to verification. A six-case profile took 44.1 versus 93.1 s with the existing accelerated extraction path enabled versus disabled.

Order eight and the order-sixteen direct control took 13,907 and 30,431 worker seconds excluding shared work. Across 6,944 placements, 6,876 passed both checks. No flag changes, all 5,346 host-specific frontier entries recovered without extras, and zero sign disagreements across 191,451 eligible pairs on each of six axes and 191,424 on host pickup. Maximum deviations were 0.286 µW, 5.33 nV ripple, 0.000080 °C, 30.3 nA headroom, 0.504 nV internal pickup, 0.000000078° phase and 2.77 pV external pickup. Six extremes replayed with all diffusion modes within 1.33e-10 W and 1.15e-8 °C of direct. Rigid pose checks, cold extraction and direct assembly test numerical consistency. The mesh, device assumptions, simplified host and operating model remain shared. No hardware, production or RF qualification.

**Blind transfer.** After search, freeze up to two native choices per origin (minimum loss and normalized compromise), then resample obstructions, feed, sink, slit, cooling, foil and tolerances at the same connectors. 48 choices served 152 of 240 unseen hosts. There were 515 placements, 1,037 pairs and 476 frontier entries with zero flag, sign or frontier discrepancies. This tests a small library without adaptation. It does not measure the yield of full synthesis on fresh briefs.

**What changed physically.** Of 65 verified edits, 64 improved native copper and total loss, 62 improved peak temperature and 41 improved internal pickup. The verified geometry audit found offsets on 135 layouts, 5,723 unknown power sections out of 44,396 and residual offset opportunities on 175 layouts. Efficiency leaders dissipated 170/443 mW in U1, 130/107 mW in L1 and 44/118 mW in copper for boost/buck-boost. Edges are included in U1. The buck-boost efficiency winner showed 41.73 mV pickup. A same-host compromise independently reduced this to 7.41 mV at 95.99% efficiency and 51.32 °C. No hard noise or ripple cutoff was added.

**TODO.** Compare coverage-first queues prospectively with interleaved timings. Trigger diverse starts on hosts missing coverage or objective extremes. Select a reusable library by marginal host coverage and volume instead of two isolated choices. Test loaded sensitivity estimates against signed child changes, improve current recovery at contacts and explore coupling-aware offsets after final growth. Validate controller substitution with more qualified devices. Expand to unseen briefs, connectors and measured hardware.

[Evidence and comparisons](converter-m16o8-evidence.json) · [Loaded vectors](converter-m16o8-replay.json). Rows follow the M16o.7 format. Blind rows use a blind prefix and null time. The single-arm summary volume uses its own denominator. Use the attainment and ordered tables for cross-policy comparisons.

## M16o.9. Compact libraries on unseen hosts

**Decision.** Use the portfolio policy for reusable modules where a limited library must serve many possible hosts. Keep the default unchanged. M16o.5 led on trade-off breadth at equal compute. The experiment measures transfer to new board conditions within the original connector families. M16o.8's earlier exhaustive coverage numbers use a different workload.

**Implementation.** The submodule still owns all physical decisions. One coverage-aware scheduler shares the field archive. It counts distinct copper on each projected host frontier and selectively regenerates independent placements for underserved hosts. It keeps loss-driven part search and refinement in the mix. When an edit fails and routing starts over, the replacement receives separate credit. The library selector greedily covers new hosts, then objective leaders, then additional normalized target volume using a common deterministic 256-point sequence. It penalizes repeated geometry on ties. Only native data and training-host estimates enter selection.

The placement and routing proposal model considers signed capacitance sensitivities and the cost of enlarging the feedback loop. It compares softer keepouts against direct escapes and scores side growth using exposure to switch copper and sheet resistance. Intentional width changes remain available. A pickup-focused edit can leave a support group stationary. The full solver retains responsibility for signed magnetic and return coupling. At incomplete sections around contacts, integrate five-port flux on tilted cuts across the entire projected trace width using the rotated normal. Exclude uncovered cuts. These estimates steer proposals and do not replace the energy calculation.

Compatible assignments can share one reduced host factor. Direct controls rebuild it. Multiple hosts recommending the same key share one all-mode extraction. Repeat if a full check disqualifies a candidate or changes the preferred key. The explicit library size limits native designs before host attachment. Host-specific widening alternatives can add entries afterward.

**Development.** Six completed pilot iterations used a separate seed and voltages. Initial coverage-only selection lost 7.5 °C on the best buck-boost temperature. Giving native extremes priority after coverage restored that leader in the next pilot. One apparent tenfold pickup increase came from a failed cluster proposal and independent reseed. A different boost edit genuinely increased pickup despite a smaller projected loop. Allowing a stationary pose reduced that trial's increase from 771% to 6.2%. Pilot timings and completion order vary. The final schedule also counts nondominated layouts for restart allocation and limits optional keepout inflation near the launch.

**Matched test.** Rerun all three policies in rotated order on three new seeds, two converters, four anchor arrangements per brief and ten training hosts per arrangement. Three workers, four compatible assignments per layout, 120 s search per boost and 150 s per buck-boost. Freeze eight keys per block before generating 240 unseen hosts with new obstructions, contact tolerances, sensitive paths, cooling, foil, feed, sink and slots. The controls use the earlier library rule of native loss and compromise per origin, backfilled from native ranks for duplicates. No loaded results enter library selection. All arms may widen balanced and low-loss finalists after attachment.

Use the shortest measured verification time among the three arms separately in each block, totaling 7,079.31 worker seconds per arm. Charge selection, fitting, extraction, widening, the complete batch screen and each corresponding direct solve. Independent cold export checks, final all-mode checks and profiling are separate. Wall includes search drain and exports. Peak sampled RSS sums the search parent and workers. Matched volume uses common normalized seven-axis targets per host, with empty hosts contributing zero.

| Measure | M16o.5 | M16o.8 | M16o.9 |
|---|---:|---:|---:|
| Assignments / layouts | 387 / 179 | 394 / 198 | 378 / 204 |
| Search wall seconds | 1,047 | 1,061 | 1,043 |
| Peak search MiB | 1,716 | 1,840 | 1,945 |
| Matched boost hosts / 120 | 63 | 64 | 92 |
| Matched buck-boost hosts / 120 | 61 | 74 | 76 |
| Matched yield / 240 | 124 | 138 | 168 |
| Matched mean volume | 34.23% | 30.67% | 29.97% |
| Volume on 104 common hosts | 63.26% | 55.88% | 42.67% |
| Uncapped yield / 240 | 124 | 138 | 171 |
| Uncapped mean volume | 34.89% | 32.39% | 39.15% |
| Uncapped verification worker seconds | 7,908 | 8,400 | 9,976 |

All three uncapped yields were already attained before widening. Estimates are correlated within blocks. On the 53 common boost hosts, median best-efficiency M16o.9 designs achieved 96.83% and 55.2 mV ripple versus 97.28% and 102.2 mV for M16o.8. On 51 common buck-boost hosts, M16o.9 obtained 95.79%, 42.3 mV ripple and 17.70 mV internal pickup versus 95.99%, 62.0 mV and 11.68 mV. Breadth and signal integrity remain concerns.

**Independent checks.** All 1,159 isolated eligibility decisions agreed with cold replay. M16o.9 retained 219 of 219 isolated direct frontier entries. M16o.8 missed none, M16o.5 missed one. Across 3,021 loaded placements there were zero feasibility switches and every order-sixteen direct frontier entry was recovered by order eight with no extras. M16o.9 alone covered 1,171 placements, 16,920 operating cases, 5,128 same-host pairs with zero sign changes over seven axes and 1,033 frontier entries including 697 at cutoff. Maximum errors on that arm were 0.102 µW loss, 1.61 nV ripple, 0.0000143 °C, 10.2 nA headroom, 0.068 nV internal pickup, 0.000000022° phase and 1.11 pV host disturbance. The six matched extremes agreed with all diffusion modes within 2.57e-11 W and 7.96e-9 °C. These checks share device models, mesh and host assumptions. No hardware correlation or production qualification.

The portfolio screen took 2,759 worker seconds versus 5,945 for direct solves excluding shared work. Grouped final confirmation took 109.5 versus 167.8 s over 18 identical rechecks. All 48 selected portfolio keys had distinct geometry within their blocks, so the compatible-variant cache contributed no savings here. A separate two-assignment check on two hosts per topology agreed exactly with separate calls. The six-worker validation pool peaked at 3,353 MiB across arms.

**Physical diagnostics.** Of 71 verified M16o.9 edits, 70 reduced copper loss, 69 total loss, 66 peak temperature and 52 internal pickup relative to the native parent. Seven kept the original pose. The audit counted 347 coupling-aware offset trials and 261 offsets in verified parent layouts. Only one distinct optional corridor competed and none won. Oblique integration recovered 2,001 of 45,308 power sections. 3,906 remained unknown. A uniform sheet regression checks normal projection, signed current covariance and refusal of incomplete cuts.

**TODO.** Reduce repeated verification on well-served hosts to recover volume at fixed cost. Separate library selection benefit from generation with a crossed experiment. Improve magnetic and return-path prediction for divider moves and compare more than one optional corridor. Investigate the 121 mW copper loss in the boost efficiency winner and the 112 °C minimum-pickup buck-boost extreme. Verify transfer on new connector families and component pools.

[Campaign evidence](converter-m16o9-evidence.json) · [Independent vectors](converter-m16o9-replay.json). Rows contain run, host index, key, cumulative charged seconds, reduced and direct flags, then reduced and direct minimization vectors. Host scores in evidence contain matched count, matched volume and unrestricted volume.

## M16o.10. Loaded copper refinement

The portfolio path supports two independent options. `--library-size auto` selects the knee of cumulative projected host coverage vs. work after covering attainable sites and the axis champions. Work counts one unit per geometry and one per assignment. This is a heuristic on training projections. `--power-refine N` budgets N local trials per attached host. Zero keeps the historical control. A reusable module remains unchanged. HaslamPCB solves an efficiency parent on the actual host and explores combinations of widening, displaced lanes, moving obstructing bends or drills with their incident strokes, terminal relocation/rotation, shortcuts, drill pairs, front fills and larger returns. After the initial recipes, mutations follow the screened nondominated set. These recombine changes against the frozen parent to keep attribution valid. They do not repeatedly remesh a child as the next parent. No ripple cutoff. The default recommendation gets direct confirmation. Other exported options report their verification level.

Placement can rank displacements with a reciprocal integral of the fundamental terminal phasors over the changed connections. It freezes the return distribution during proposal generation. Re-extraction checks the actual feedback network. Fast checks reuse identical magnetic triangle integrals and cache host sheet responses for matching sheet parameters and transformed terminals. Each different contact gets its own thermal coupling. The direct reference bypasses both caches.

[TI's TPS61088 layout section](https://www.ti.com/lit/ds/symlink/tps61088.pdf#page=23) motivates short commutation loops and an extensive stitched return. [TI's power distribution study](https://www.ti.com/lit/an/sprabj7/sprabj7.pdf#page=4) motivates testing the launches and via positions together with conductor width. Test local material allocation against full pours and via-only changes. [Conductive path topology optimization](https://www.sciencedirect.com/science/article/pii/S0273117724010561) suggests a future continuous alternative to the current geometry edits.

### Frozen M16o.9 host replay

The TPS61088 winner on boost host 27 used 6.1–9.25 V in and 12 V at 1.14 A out. Losses below are modeled at the maximum total dissipation case (6.1 V, 1.14 A, stress 1.25). Component, host and auxiliary losses remain separate. All 40 generated changes passed KiCad checks, fit the same pose and passed order 8, order 16 and all diffusion modes. See [trial evidence](converter-m16o10-evidence.json).

| Change | Vias | Copper mW | Total mW | Peak °C | Internal pickup mV |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original | 12 | 121.21 | 440.32 | 41.40 | 0.719 |
| Drill pairs alone | 22 | 115.23 | 433.47 | 41.22 | 0.876 |
| Widen alone | 12 | 60.66 | 374.51 | 37.29 | 0.907 |
| Move blocker and widen | 12 | 59.28 | 372.95 | 37.07 | 0.905 |
| Compact return, direct paths, front fills, four pairs and widening | 16 | 37.58 | 347.38 | 34.82 | 0.511 |
| Broad return and ten pairs with direct paths, fills and widening | 22 | 34.45 | 343.10 | 34.02 | 1.266 |
| Lowest pickup | 12 | 43.59 | 354.15 | 34.99 | 0.415 |

All modes agreed on the same 39 of 40 nondominated edits and all 780 pair directions for each of seven axes. Maximum order-8 differences were 0.116 µW total and 0.000012 °C. Many small distinctions are below modeling uncertainty. These are internal numerical checks on a shared mesh and device assumptions. The compact four-pair option increased host pickup from 7.41 to 8.07 µV. Nine added drills on that compact arrangement only saved another 0.006 mW. Rotating the inductor reduced the three-pair broad-return result from 36.55 to 35.09 mW but worsened the compact four-pair case. Magnetic steering alone did not establish a consistent improvement.

Each solved triangle gives up its area share once in pad, ring, stroke, fill order. Overlapping geometry has no unique feature ownership. Assign barrel triangles to their drill and retain mesh remainders (0.266 mW originally). The original accounts for 232 of 290 strokes and 10 of 12 drills in the four driven nets. The other 58 strokes get isolated cold resistance coefficients only. Do not infer auxiliary RMS currents or add the separate auxiliary loss to the copper tally. T279, a 5 mm × 0.2 mm VIN section, accounted for 30.69 mW. The four-pair variant covers the whole run with a pour. VIN fell from 48.33 to 2.79 mW, ground from 31.93 to 17.41 mW, SW from 25.28 to 11.35 mW and OUT from 15.66 to 6.02 mW.

A separate automatic library pilot selected 17 of 56 assignments. Two of three initial edits screened successfully, one large plane exhausted the mesh budget. Four fresh boost replays reused three host responses, with 3.7–8.4 s for incremental screens and 14.7–26.7 s for cold direct solves including attribution. Times cover different work. A trace-only buck-boost host verified seven of eight edits, improving 133.76 to 93.99 mW with front copper and paired drills. There was no pre-existing return plane to expand. One rotated geometry failed triangulation. Eight trials with three workers took 84.5 s at 1456 MiB sampled peak RSS. These two hosts cannot establish population yield or field accuracy.

**TODO.** Add explicit auxiliary current models, independent mesh convergence on overlap and neck regions, multi-step re-attribution, continuous material optimization with manufacturing constraints, via and copper resource objectives, calibrated magnetic proposal error, triangulation recovery, bounded-memory plane refinement and a matched multi-seed holdout campaign before changing defaults. Recheck switching-node EMI and control margins in hardware.

## M16o.11. Iterative copper and coupling optimization

**Decision.** Keep the M16o.10 default. Enable iterative trials with additional loaded objectives. Preserve the unedited parent. See the [benchmark evidence](converter-m16o11-evidence.json) and [reproduction commands](../../../tools/research/converter/README.md).

1. For each loaded stroke use the local constant-current estimate P(w) = P₀w₀/w and an area price λ. The stationary width is sqrt(P₀w₀/(λ length)). Sample the clearance envelope on up to five subsegments, retain contact widths when shrinking, and trim zone boundaries using connected loss-weighted corridors. This is a local continuous sizing heuristic with discrete opening, bridging and via decisions. There is no claim of unrestricted topology optimization.
2. Capture the converged distribution from each successful screen. Repartition it on that exact board for the next generation and preserve zones across edits. Directly confirm the recommendation. An order-8 screen can steer the next trial without implying verification of that trial.
3. Search two movable power components by coordinate descent with joint acceptance. Reconnect launches and try moving nearby unanchored drills with incident strokes. The training pilots exposed dangling ends during material removal. Keep the launches intact and require KiCad checks.
4. Price resources from per-layer metal union, drill voids, thickness, via tools and barrels. The optional linear supplier tariff needs explicit rates. No prices assumed in this experiment.
5. Reuse reciprocal signed voltage estimates over nine switching harmonics when proposing displacements. Protect switch copper near feedback in selected operators. Re-extract electric and magnetic coupling, switching-band pickup, feedback harmonics, host disturbance and input-current harmonics. These are susceptibility and conducted interference proxies in the existing host model. Radiated fields and regulatory emissions are unverified.

Three development rounds on earlier boards exercised continuous sizing and re-attribution, switched-node avoidance and adaptive fills, then return retention and selective widening. The comparison used three seeds (1292111, 1292123, 1292171), two converter types and one common M16o.9 efficiency parent per seed and type. This isolates refinement and transfer. It does not measure end-to-end synthesis or transfer of the whole library. Both arms received 105 seconds per search on one worker, including parent attribution. Four searches ran concurrently. The last in-flight jobs finished outside the cutoff and contributed no candidates. Total elapsed worker seconds including tails were 699 and 683. Sampled peak worker RSS was 1115 and 1109 MiB respectively, excluding external KiCad. M16o.10 screened 19 children on time in 40 attempts and M16o.11 screened 18 in 33. Each had six late finishes. These small samples do not establish a speed or memory win.

| Independent transfer | M16o.10 | M16o.11 |
| --- | ---: | ---: |
| Unrestricted fits including parent | 74/240 | 73/240 |
| Unrestricted fits with an edit | 74/240 | 59/240 |
| Parent-compatible hosts with an edit | 143/144 | 110/144 |
| Mean best loss on 73 common unrestricted fits | 488.26 mW | 507.91 mW |
| Mean best loss on 144 additional compatible hosts | 497.89 mW | 520.12 mW |
| Feedback harmonics on those 144 minimum-loss choices | 25.43 mV | 21.79 mV |
| Copper area on those same choices | 890.69 mm² | 737.96 mm² |
| Drills on those same choices | 24.81 | 22.96 |
| Best pickup considered separately on those hosts | 6.734 mV | 6.741 mV |

The additional cohort was sampled conditional on original fit and must stay separate from unconditional yield. Host layouts share six original modules, so observations are correlated. The large loss regression on buck-boost seed 1292123 reflects the absence of an on-time M16o.11 child. Lower mean pickup on the loss winners does not imply better minimum achievable pickup.

**Numerical checks.** 1,469 feasible unique board–host evaluations compared order 8 against the order-16 monolithic control. Each cohort also checked one fit per geometry with all diffusion modes (86 samples across 43 geometries). The maximum all-mode differences were 0.213 µW loss, 5.53 µ°C peak temperature and 23.1 pV internal pickup. The second cohort median solver times on the full sample were 0.91 s screened vs 7.68 s all modes, excluding extraction. Agreement on signs including ties was 5,274/5,274 pairs for each of 12 axes. Brute-force control vs screened pruning agreed on all 593 loss/pickup points and 1,468 seven-axis points. The latter discarded only one candidate. Of 592 joint loss/pickup frontier entries across matched hosts, the respective searches found 287 and 306 including shared entries. Neither recovers the other search's full frontier. The eight displayed extremes use all modes. Some select the original parent. All solvers share meshes and component models.

**TODO.** Reserve a low-cost M16o.10 anchor before repeated edits, reuse the parent solve, forecast remaining time, score edits by incremental coverage per second, and use port-compatible libraries before spending the budget on refinement. Address the failed meshes and fit losses. Test continuous conductor boundaries with independent mesh refinement and verify EMI against full-wave and physical measurements. Compare against both frozen policies again before changing the default.

## M16o.12. Host-compatible specialist scheduling

The opt-in hybrid chooses physically fitting starts before extraction, keeps an efficient M16o.10 edit first, retains the initial solved distribution for proposals, shares accepted children between five objective-specific populations and uses observed improvement, duration, success rate and remaining time to choose subsequent edits. Power, coupling, regulation, material and balanced projections steer proposals. All verified trade-offs remain available for final ranking. No individual operator can guarantee improvement.

**Development.** The initial profile spent 15.0 of 29.6 s repeating parent attribution in a two-edit run. A separate matched parent profile took 3.77 s to screen plus 13.59 s for repeated direct attribution, or 5.09 s capturing during the screen. Parent copper differed by 0.0151 µW. This 3.41× improvement concerns proposal preparation only. Iteration one cached immutable centerlines and updated only changed obstacle entries after a profile exposed 792k line constructions. Median single-layout widening times under profiling were 125 and 93 ms without and with centerline caching. Iteration two fixed refill ordering with stable copper UUIDs, penalized failed proposals and switched to widening plus vias after an incompatible shortcut. Both controls receive the shared geometry changes.

**Matched test.** Two seeds (1292123 and 1292171), boost and buck-boost. All three policies received the same two compatible starts per case from the previous native archive. Joint selection and synthesis are outside the clock. Each policy has one worker, single-threaded numerical kernels and 480 s per case including initial field screens. Three concurrent workers per block. The 105 s checkpoint is a prefix of this experiment. It has different starts from M16o.11's previous transfer experiment. These are four refinement cases, not population yield estimates.

| Mean across four cases | M16o.10 | M16o.11 | M16o.12 |
| --- | ---: | ---: | ---: |
| Best loss at 105 s, mW | 487.85 | 491.42 | 487.19 |
| Best loss at 480 s, mW | 487.63 | 488.99 | 485.18 |
| Minimum pickup at 480 s, mV | 0.343 | 0.328 | 0.196 |
| Loss–pickup area at 105 s | 69.63% | 71.12% | 87.52% |
| Loss–pickup area at 480 s | 71.43% | 72.13% | 98.46% |
| Contribution to 37 pooled front points | 6 | 10 | 21 |
| On-time screened edits / attempts | 199/246 | 164/226 | 147/247 |
| Distinct copper layouts including starts, summed per case | 201 | 172 | 155 |
| Peak sampled worker RSS, MiB | 1218 | 1097 | 1019 |
| Mean drills on minimum-loss choices | 26.5 | 27.75 | 38 |

For each case take the exact union area of rectangles from each (loss, feedback pickup) point to the pooled worst corner and divide by the area obtained by all three policies together. Average the four fractions. This measures observed coverage relative to the tested union. It is sensitive to the reference corner, particularly the second buck-boost case, and is not a fraction of the theoretical optimum. Lowest loss and lowest pickup are separate choices.

**Saturation.** The last loss improvements occurred at 76–213 s for M16o.10, 333–451 s for M16o.11 and 386–464 s for M16o.12. The hybrid's 240 s mean was 485.63 mW and 92.50% area. The next 240 s bought 0.45 mW and 5.96 percentage points. Late improvements remain visible. Avoid a universal time cutoff.

**Verification and recovery.** Thirty-two cold exports including per-case per-policy extremes, intermediate hybrid candidates and pooled compromises passed all diffusion modes. Maximum absolute loss error was 0.207 µW, feedback pickup error 19.1 pV and temperature error 0.0000221 °C. All 360 sampled within-policy signs across 12 axes and all 30 sampled loss–pickup frontier entries agreed. These are numerical checks with shared meshes and device models. Harmonic and coupling predictions do not establish regulatory EMI performance. The first second-seed boost block was discarded after a long-running hybrid worker was stopped. The complete block was repeated with journals and a watchdog, also used on the final buck-boost block. Two M16o.10 workers were recovered after the grace interval. Both had a late final attempt, excluded from the score. External KiCad memory is outside sampled Python RSS.

**Decision and TODO.** Keep hybrid available for broader trade-off search. Avoid replacing the existing default on four cases. Investigate pathological growth on long lineages (over 2,200 primitives observed), remove geometrically redundant lanes and drills, and price marginal improvements in time and fabrication resources. The broadest loss–pickup fronts still show large gaps. Improve the balance between high-loss quiet components and efficient noisy ones. Test broader native archives, unseen hosts and stability under scheduling jitter. See [evidence](converter-m16o12-evidence.json) and [commands](../../../tools/research/converter/README.md).

## M16o.13. Adaptive material and frontier search

The opt-in `--adaptive-hybrid` path keeps the complete feasible archive and adds five changes.

1. Reduce overlapping collinear strokes on the KiCad integer grid and simplify identical zone outlines. Protect designated nets, width transitions and junctions. Retry original segmentation if the reduced geometry fails DRC. Touching runs alone do not authorize a merge.
2. Alternate growth and redistribution with single-track and nonconflicting via removals. Exclude anchored return sites. Use only explicit connected alternate paths. Each surviving candidate still needs KiCad checks, host fit and a loaded solve.
3. Rank removals by redirected I²R, lost thermal conductance and current-loop moment relative to recovered material. These sensitivities are proxies. They do not account for every pad, fill shortcut, interaction or nonlinear redistribution.
4. Target the largest adjacent rectangles on the loss versus internal pickup frontier from both sides. Continue specialist selection on the broader objective set. Actual fabrication prices require a quote.
5. Back off unproductive removals and stop after two specialist rounds plus the number of starts without a gain. Timed multi-host attachment carries spare time forward. The comparison disables transfers between cases.

**Development.** In the eight-attempt profile, loaded evaluation took 26.7 s and board construction 10.9 s, including 8.5 s in emission. A spatial index bounded by the widest allowed trace handles new offset lanes and changing widths. The first iteration alternated barrel and track removal. The next changed failed multi-track removals to single strokes and protected the opening specialist round. An initial host block exposed dangling junctions after merging. Discarded that block, added endpoint protection and a segmentation fallback, and regenerated the holdouts. The repeated clearance profile reproduced every proposed stroke. Median speed ratios on boost and buck-boost were 1.10× and 0.87× for widening, 1.45× and 1.63× for redistribution. These short timings vary under load.

**Matched search.** Two native portfolio seeds, two converter types and two fresh compatible host boundaries per combination. Each case starts from the same two layouts in both arms. Four concurrent processes with one numerical thread each, 480 s per arm per host including initial solves. Selection, synthesis and replay are outside the budget. Initial fit is conditional by design. The final boost pair exceeded the watchdog grace period and one earlier buck-boost M16o.13 process exited at the deadline. All three were recovered from journals, excluding pending edits. The earlier exit lacks a peak RSS observation. Wall durations include cleanup or recovery, using the allocated duration for that exit.

| Across eight hosts | M16o.12 | M16o.13 |
|---|---:|---:|
| Hosts with accepted edits | 8 | 8 |
| Accepted screens / attempts | 302 / 532 | 307 / 524 |
| Screens per allocated minute | 4.72 | 4.80 |
| Highest recorded Python RSS, MiB | 927 | 970 |
| Mean best loss, mW | 630.84 | 627.71 |
| Mean lowest internal pickup, µV | 513.64 | 513.68 |
| Mean pooled area at 105 / 240 s, % | 79.95 / 85.13 | 85.47 / 96.45 |
| Mean pooled area at 360 / 480 s, % | 91.42 / 93.10 | 97.65 / 99.34 |
| Pooled loss–pickup points contributed | 30 / 75 | 45 / 75 |

Area uses the worst observed loss and pickup as a common corner per host and divides by the pooled dominated area. The reference depends on the observed population. The two minima are separate designs. M16o.13 won loss on four hosts, pickup on three and area on five. One buck-boost case accounts for 29.3 percentage points of the summed area gain across eight hosts. Do not infer a universal speed or quality improvement. RSS excludes external KiCad processes.

Across accepted M16o.13 trials the simplifier saved 9,686 stroke records cumulatively, including repeated ancestry. Each of 39 via-removal trials increased loss and temperature versus its parent, with median changes of +1.74 mW and +0.050 °C for three fewer drills. Thirteen of 39 track removals had identical resource metrics. These are accepted screens, not necessarily preferred layouts.

**Cold checks.** Exported and reimported 30 endpoints, interior layouts, compromises and removal examples. Full diffusion modes with acceleration off gave maximum discrepancies of 0.109 µW loss, 12.8 pV pickup and 0.0000028 °C. For the five hosts with multiple sampled candidates all 1,056 signs across 88 pairs and 12 objectives matched, including ties. Independent brute-force dominance agreed on all 17 sampled loss–pickup front members. All 30 were nondominated in 12 dimensions, a weaker test. This checks numerical consistency on shared meshes and device models. Hardware accuracy, EMI compliance and unsampled frontier preservation remain open.

**Decision and TODO.** Retain both policies. Try sharing verified candidates between specialist and gap searches. Detect identical filled copper before repeating extraction, measure the actual marginal value of alternate paths, and compare shorter adaptive budgets on more host sites. Investigate the narrow launches and long passive connections still visible on the extremes. See [evidence](converter-m16o13-evidence.json) and [commands](../../../tools/research/converter/README.md).

## M16o.14. Shared search and two-state energy

Freeze the shared search for M17 acceptance, retaining M16o.12 as the specialist control. The CLI remains opt-in. This decision prioritizes mean loss–pickup coverage across new hosts. M16o.12 still deserves comparison for extreme objectives.

- Alternate specialist selection and gap selection on one archive with common timings, reward and attempted moves. Use measured track losses and launch squares to relocate two-terminal parts, including passives outside the drive list. Check orientation, body, vias and reterminated copper, then rescore the host.
- Add up to two compatible starts using displacement, rotation and stack differences after the original loss and occupied-shape choices. Debit initial evaluations to the same clock.
- Before field extraction compare model, stack, placement, holes and nominal per-net copper on both layers. Check the simplified solver domain and the unsimplified filled artwork. Only successful screens suppress subsequent solves within a host.
- In the initial seven-attempt profile, field evaluation consumed 31.7 s and board building 15.5 s. First defer polygon creation until launch candidates pass the distance screen. The profiled launch fell from 8.9 to 7.6 s in one repeat. Next give diverse roots a widening trial and limit repeated ablation without endpoint improvement. Reserve the sixth turn for placement even with four roots.

**Comparison.** Twelve new compatible hosts over three connector sites, two native archive seeds and two topologies. Each policy got one process and 180 s per host including initial screens. Three processes ran concurrently with single-threaded numerical libraries. No budget carry between cases. Synthesis, archive selection and verification were separate. One host rejected one common start for all three policies. M16o.14 admitted 22 extra starts. Two interrupted trials were excluded via checkpoint recovery. Python RSS excludes external KiCad.

| Across 12 hosts | M16o.12 | M16o.13 | M16o.14 |
|---|---:|---:|---:|
| Hosts with new accepted edits | 12 | 12 | 12 |
| Successful edits / attempts | 136/219 | 136/205 | 133/181 |
| Accepted including initial screens | 159 | 159 | 178 |
| Peak sampled MiB | 849 | 885 | 868 |
| Mean best loss, mW | 635.47 | 631.36 | 632.58 |
| Median best internal pickup, mV | 0.388 | 0.464 | 0.308 |
| Mean loss–pickup area vs pooled search | 91.95% | 87.46% | 95.41% |
| Host area wins | 4 | 2 | 6 |
| Pooled frontier membership including ties | 33/79 | 25/79 | 26/79 |

All 25 screened launch moves came from software. No M16o.14 duplicate was suppressed in the timed race. Replaying 39 previous track removals found just three matching geometries. Avoid attributing a speedup to the ledger. After timing, moved the raw check out of the reviewed buck solver into a lazy converter-only comparison. Replayed all 178 accepted M16o.14 resource and admission checks without change. The earlier 480 s study used different hosts, so avoid extrapolating these rankings to long searches.

**Verification.** Re-exported 31 sampled designs, including endpoints, intermediate candidates, placement and removal examples. Maximum discrepancies were 0.134 µW loss, 9.42 pV pickup and 0.0000066 °C. All 1,416 signs matched over 118 within-host pairs in five hosts with multiple samples. Brute force and screening agreed on 13/13 loss–pickup members. This measures sampled consistency against the full solver with shared physical assumptions.

**95% at 0.1 W, 5% rated.** This separate replay compares energy ratios at each common input and stress corner. The timed policies did not optimize this new objective. The [TPS61088](https://www.ti.com/lit/ds/symlink/tps61088.pdf) MODE ground and [LTC3119](https://www.analog.com/media/en/technical-documentation/data-sheets/3119fb.pdf) PWM high configurations use a forced PWM approximation with signed conduction and unsigned switching energy. The [TPS55340](https://www.ti.com/lit/ds/symlink/tps55340.pdf) uses a periodic triangular-current seed and solved diode turnoff, charge balance and idle interval. Reject pulse skipping below minimum on-time. Independent steady states omit transitions, controller bias and detailed gate-drive, reverse-current limiting and core losses. Validate these before trusting absolute light-load efficiency. Never substitute a non-switching quiescent current for operational PWM draw.

All 31 samples produced paired states. Maximum cycle-efficiency discrepancy was 2.20e-8 absolute and 118/118 directions agreed. The two M16o.12 lowest loss winners also maximized worst-case cycle efficiency among sampled boards per topology, with 95.13% boost and 94.93% buck-boost. Two host conditions still showed best internal pickup above 20 mV. Include near-transition behavior and those outliers in the M17 investigation without using them as holdouts. See [evidence](converter-m16o14-evidence.json).

## M17. Independent acceptance and host handoff

Initial freeze only. Run `python freeze17.py OUT` from the converter tools to record the M16o.14 implementation at `332d8cc9`, 833 tracked solver and data blob identifiers, numerical library versions, KiCad version, thread settings and ten previously unused briefs. The file is write-once. The first manifest SHA-256 was `1e40c8bb0b693d985cb4ad9fc3c96222aaacb108044f21d8e164962b4d6cbca1`. Results below use the frozen inputs. Use fresh host layouts and scenarios for acceptance. Keep the M16o.14 selection cohort separate.

- [ ] Freeze held-out briefs, scenarios, model hashes, machine settings and the immediately preceding implementation before timing. Include paraphrases, missing units, contradictory constraints, unsuitable mandatory chips, uncommon packages and novel voltage ratios. Log time to first feasible board, total time, peak RAM, catalog coverage, initial submission completeness and additional questions. Count unknowns separately from confirmed errors.
- [ ] Run hundreds of design variations across distinct architectures, operating regions, layouts and component choices. Publish counts by family and unique physical board. Compare small spaces exhaustively and larger ones against withheld direct evaluations. Record sign errors, absolute and relative errors, feasible-design recall, frontier misses and extras, objective regret and runtime by stage. Match exact aliases separately. Establish numerical acceptance budgets from independent controls before tuning. Do not present a finite search as proof of global optimality.
- [ ] Verify conservation, polarity, operating mode, current stresses and loop response against analytic limits, independent SPICE decks and held-out manufacturer data. Check field, transient and thermal convergence. Document shared assumptions and discrepancies. Use hardware later for calibration and release qualification. Rerun host checks on generated finalists. Keep solver research evidence and manufacturing readiness separate.

### M17 acceptance result — hold

[Evidence](converter-m17-evidence.json) and [harness](../../../tools/research/converter/README.md).
The underlying implementation remained at 332d8cc9. Verified 833 blob IDs,
thread settings, Python and numerical library versions, and KiCad 10.0.9.
Selection hosts from M16o.14 were excluded. No solver tuning or changes to
the reviewed catalog. No post hoc pass band applied.

**Briefs.** All six positive packet submissions failed. The validator treats
“0.1 W output” as a contradictory rated power. All three paraphrases also
failed descending input-range evidence. Four negative briefs halted, but
only the missing output units received a specific appropriate prompt.
Conflicting output voltages produced missing-field errors. The mandatory
chip was excluded by the reference range. Package support was unresolved.
The harness supplies known structured fields without an LLM. This exercise
does not measure extraction quality, token use or follow-up count.

**Structured engineering controls.** Run the known boost and buck-boost
specifications independently of the failed submissions. Two seeds each,
three workers per search. Of 342 logged placement attempts, 281 reached
extraction, 60 failed routing and one conflicted with the host. Among 693
circuit assignments, eight buck-boost switching modes remained unresolved
at thermal equilibrium. 685 assignments ranked. First ranked record writes
were roughly 5.8–12.4 s after input-file writes. Campaign wall time including
exports was 297–335 s, exceeding 210/255 s search windows. Highest sampled
Python working set was 1,951 MiB in generation, 2,551 MiB during host replay.
Sampling covers the parent and worker pool, excluding external executables.

**Blind numerical checks.** One deterministic assignment per distinct copper
digest across the ranked archives. 151 boost and 124 buck-boost designs,
three stacks, three controllers, 586 load/line cases. The 95% at 0.1 W and
5% at full current split uses summed energy, separately at each voltage.
Rank at minimum input and nominal build, adding line endpoints and the
transition on 12 prespecified boards. Native comparisons omit host and
auxiliary networks. Fast and all-mode solutions use a common fresh extraction.
Combined fast solves took 40.44 s versus 171.31 s all-mode. Adding 684.20 s
of common extraction gives 1.18× versus 4.24× for solving alone. Four-worker
audit elapsed 298.68 s, 1,755 MiB sampled peak. On cycle loss, worst ripple
and temperature all 56,853 signs and all 21 sampled frontier points agreed.

**SPICE.** ngspice 41 solves the switched nodal circuits independently using
the same duty, initial state, material factors and extracted five-port.
The diode deck finds its own turn-off. Integrate conduction power in the
fourth cycle. Across all points maximum differences were 89.6 µV output,
68.4 µV ripple, 2.27 mA peak current and 109 µW conduction. On 60 checks
doubling 256 to 512 steps per period changed loss by at most 0.77 µW.
On cycle-weighted conduction, worst ripple and peak current, 56,844/56,853
signs and 8/8 front members agreed with zero extras. Nine TPS55340 reversals
were separated by 7.4–67.8 µW in the solver. They reproduced at the 2 pF
SPICE node assumption and disappeared at 0.5 pF in a post hoc rerun.
The original count stands. Single-cycle input/output closure reached
3.22 mW. Accounting for reactive storage on the discordant idle cases left
at most 7.82 µW at 2 pF. Avoid inferring total efficiency from this control.

**Host test.** At least one compatible geometry for 130/160 fresh hosts.
One four-start-capable host selected per campaign. Concurrent 150 s budgets
including screen costs, common two starts plus up to two for the shared
arm. The first block overlapped a separate SPICE sensitivity check for part
of its run. One interrupted worker recovered from the last complete journal.
M16o.14 covered 96.75% versus 84.13% of the pooled loss–pickup area, winning
three hosts. Mean best loss was 358.91 versus 358.44 mW. Initial screening
and placement are included in refinement counts only where indicated by
the harness. Sixteen cold exports passed, 288/288 signs, 8/8 sampled
frontier points and 24/24 paired cycle directions. Best worst-corner
cycle estimates among those finalists were 94.95% boost, 94.91% buck-boost,
both from M16o.12. These are endpoint replays, not a cycle-optimized search.

**Buck exception.** Separate rated-only synchronous request. Both integrated
models passed at rated load but rejected the 37 mA idle state. The discrete
model ends at 15 V. Ideal switched checks differed by at most 3.26% in
ripple and 0.13% in peak current. The hash-checked TPS62932 vendor model
at 9, 13 and 17 V gave rated peak errors up to 1.41%. Unfiltered ripple
varied with observation window and drift. Vendor idle simulations required
20 pF at the switch node for convergence. The model omits operating
quiescent current. Buck cycle efficiency remains unknown.

**Next acceptance work.** Distinguish state-specific power from the rated
request, normalize descending ranges, preserve underspecified topology,
and report explicit conflict/part/package issues. Qualify buck pulse skipping,
bias power and switch-node capacitance. Establish independent acceptance
limits and fresh holdouts before modifying the solver. Expand beyond the
single assignment per geometry, test native aliases, loop dynamics and
mesh convergence. Require hardware correlation before release.

## M17b. Profile-first acceptance

The input now carries a weighted operating profile alongside a rated
requirement. See [packet conventions](converter-research-request.md) and
[run instructions](../../../tools/research/converter/README.md).
For a shared line and stress corner, sum delivered power times time share,
sum lost power times time share, then divide the first sum by their total.
A state can fix its own input voltage. Sweep unpinned states together.
Compare the worst complete cycle across corners. Never take independent
worst states or average state efficiencies. Standby requires an explicit
disabled-state current. Transition time and startup energy are excluded.

The boost and crossing pilots, component crossover, joint Pareto selection,
hosted ranking and direct replay score both central and high loss from
the first circuit evaluation. Buck promotion and parent selection use
the same objectives. Keep rated loss, headroom, temperature, ripple and
where modeled coupling and phase. Full-load layout heuristics and host
loading proxies still guide proposals. Endpoints use solved host currents.
The cycle priors affect scoring, not the thermal source iteration or
control stability. No new ripple threshold.

**Light load.** For the diode boost, solve periodic charge and zero-current
conditions. If the on pulse hits its floor, fix its duration and solve
the reduced repetition rate and freewheel duration. Split long quiet
intervals at the input RC scale before integrating power. Synchronous
stages allow negative inductor current only for checked PWM pin straps.
A user-supplied reverse limit can tighten the provisional symmetric current
screen. The forward current rating alone cannot establish safe reverse
operation. Integrated bucks use triangular packets with exact charge and
RMS integrals, a 0.55 A assumed minimum peak, optional pulse groups and
wake cost, fixed nominal L and hot-path resistance inferred from rated
copper. The burst envelope, mode transitions and idle control loop have
no independent qualification. Discrete buck profiles remain unsupported.

Review the [TPS55340](https://www.ti.com/lit/ds/symlink/tps55340.pdf),
[TPS61088](https://www.ti.com/lit/ds/symlink/tps61088.pdf),
[LTC3119](https://www.analog.com/media/en/technical-documentation/data-sheets/3119fb.pdf)
and [TPS62932](https://www.ti.com/lit/ds/symlink/tps62932.pdf) operating
modes before changing the controller or pin assumptions.

**Model risk.** profile17b.py scores bias current, effective drive energy,
switched capacitance times voltage squared per period, edge sensitivity
and a core-loss power law in frequency and ripple. The three scenarios
vary the priors together. Rated buck loss already includes device terms
so only sensitivity offsets are applied there. The default triples are
explicit uncalibrated scenarios, neither tolerances nor confidence limits.
Auxiliary dissipation is reused at matched line and stress. The response
exposes assumptions, the limiting corner and research overrides. No
fabrication release or claim of absolute efficiency accuracy.

**Protocol.** Freeze ten prompts, endpoint expectations, two seeds and
routing budgets before implementation. The offline adapter recognizes a
bounded grammar. Each of the three complete applications has two wordings,
including descending input and milli-units. Both must yield the same
validated spec. The tool stops for missing voltage units, conflicting
outputs, a mandatory boost unable to step down, and an unsupported package.
This is a deterministic interface test, not an LLM benchmark. Reuse of
these prompts for regression must not be described as new acceptance.
Use 95% at 0.1 W and 5% at rated power throughout. Run two independent
24-layout buck campaigns plus two 265 s boost and two 315 s crossing
campaigns. Exports follow search. The electrical audits overlap search
on the same machine. Timings include contention. This is not a matched
speed comparison with M17.

**Recorded evidence.** [Portable measurements and assumptions](converter-m17b-evidence.json).
Ten dispositions as expected. The paired prompts share each application
search. 539/548 boost and crossing assignments ranked. 450 remained on
the four campaign fronts. 213 unique verified copper patterns, with one
assignment per pattern independently reconstructed. The two buck runs
screened 48, promoted 44 and deferred four. The fast and direct buck
solvers agreed on all 3,234 signed comparisons and 17/17 frontier members
among promoted candidates. The four deferred layouts remain unverified.

Across 231 line cases and 462 switched traces the reduced stage solver
was 3.91 times faster than direct after extraction and 1.17 times faster
including common setup. Median times were 227 ms reduced, 819 ms full
and 3.98 s extraction. Native campaign wall times including export were
383–450 s for boost and crossing and 490–576 s for buck. Peak sampled
process tree RSS reached 1,953 MiB. Paired low-line rankings used cycle
loss, maximum ripple and peak temperature. All 34,176 signs and 16/16
frontier members matched without extras. The three best per stage campaign
were independently re-extracted across all line and process points with
the same auxiliary network. Worst cycle efficiency moved at most 0.000015
percentage points. All four campaign leaders stayed first among those
checked. No proof of global optimality, mesh independence or preservation
across every objective.

The ngspice deck controls share extracted matrices, timing and device
assumptions. Maximum differences were 85.94 µV output, 29.59 µV ripple,
2.23 mA peak and 110 µW conduction. Doubling the time resolution changed
conduction by at most 0.62 µW on 60 checks. The conduction, ripple and
peak-current test retained 7/7 front members and 34,171/34,176 signs.
Five diode conduction reversals were separated by 7.57–29.49 µW. A post
hoc rerun reproduced all five at 2 pF and none at 0.5 pF. Keep the
original count. One-period power closure reached 3.26 mW including changes
in stored energy. The deck cannot establish absolute efficiency.

The separate TPS62932 vendor test needed 20 pF to converge at idle.
Inductor midpoint crossings counted 11–12 pulses in 140 µs. Switch-node
ringing produced as many as 114 rising crossings. The packet model predicts
87.4–102.1 kHz versus 78.6–85.7 kHz and 0.55 A versus 0.567–0.606 A.
Treat packet frequency and current estimates as provisional. The winning
TPS62933 is a different device. Neither winner bias nor switching energy
is independently qualified by those transients.

| Native cycle leader | Worst cycle | Mean loss | Idle | Rated at same corner |
|---|---:|---:|---:|---:|
| TPS62933DRLR, 10–16 V to 3.1 V at 1.35 A | 89.96% | 33.95 mW | 85.90% | 91.93% |
| TPS61088, 5.7–8.5 V to 11.8 V at 1.05 A | 92.57% | 57.35 mW | 70.68% | 97.19% |
| LTC3119, 7.9–14.6 V to 10.8 V at 1.25 A | 92.68% | 60.80 mW | 68.23% | 97.61% |

The buck winner also led at rated load. The boost gained just 4.59 µW
mean versus the rated leader. Its high-loss scenario selected a different
winner. The crossing winner saved 11.33 mW mean versus the rated leader
at a cost of 80.58 mW more worst rated loss on the original model.
Confirmations of both alternative stage leaders support the cycle delta.
These comparisons are within the explored archive. They do not estimate
the causal gain versus an independent rated-only optimization campaign.

**Host acceptance.** The verified libraries fit 156/160 fresh hosts.
One host per campaign selected by available starts and tolerance received
two concurrent 150 s searches. Shared M16o.14 covered 99.47% of pooled
cycle-loss versus pickup area on average versus 88.21% for M16o.12.
Cold replay of 15 distinct endpoints retained all 13 projected-front
members without extras and matched 294/294 directions. The best hosted
estimates were 92.71% boost and 92.59% crossing. These trials assess
attachment and screen accuracy on the sampled hosts.

**TODO.** Measure burst thresholds, operating bias, commutation energy,
magnet loss and reverse limits for each part. Characterize the TPS62933
at idle, add discrete light-load control and model wake transients.
Include profile heat in the feedback solve and check light-load loop
stability and pickup. Probe the four deferred buck layouts and sample
near-ties with component-specific data. Separate extraction and KiCad
export costs from search in future controlled benchmarks. Freeze
independent quantitative gates and unseen holdouts before the next
qualification round.

## M17c. Component-specific light-load models

See the [vendor evidence and independent holdouts](converter-m17c.md).
Use the controller-specific pulse model in fresh work and retain the
M17b baseline for reproducing earlier controls.

## M18. Additional converter classes

### M18a. Isolated DC flyback research

Implemented a dedicated positive-output DCM flyback provider in the
converter submodule. The shared-return models remain separate. Use the
[CLI instructions](../../../tools/research/converter/README.md) and
[recorded measurements](converter-m18-evidence.json).

**Input and output.** The one-shot request includes transformer material
and construction, switch and rectifier parameters, voltage and current
limits, clamp options, capacitance, isolated feedback, thermal contacts
and dielectric review fields. The research envelope is 9–36 V DC input,
up to 24 V and 10 W output. This envelope describes software coverage.
There is no isolation rating. The packaged example contains synthetic
lands and model hypotheses. Every result retains release=false, including
packets with supplied dielectric evidence. The first recommendation
minimizes worst time-average loss. The response includes objective
extremes and exposes the front or all explored feasible assignments.

**Magnetics and switching.** Enumerate primary and secondary turns,
air gap, construction, clamp voltage and clock. Check window fill.
Use the reluctance of the gapped magnetic path, winding length and wire
area, a construction-specific leakage fraction and effective primary
to secondary capacitance. Flux swing follows Lm times peak current
divided by primary turns and effective core area. Limit the pulse
by current, flux, available reset time, minimum on-time, duty and device
ratings. Integrate RL excitation and freewheel analytically. During
commutation, integrate magnetizing current and charge against falling
leakage current with a blocking clamp. Regulate by secondary charge
balance. At minimum peak, reduce pulse rate. Reject incomplete reset
and power-balance errors. Account separately for switch edges, drive,
bias, isolated sensor, ESR, core, clamp, winding and board losses.
Approximate displacement current with switched charge and edge time.
See TI's [DCM design note](https://www.ti.com/lit/ta/ssztcw6/ssztcw6.pdf),
[common-mode discussion](https://www.ti.com/lit/eb/slyy208/slyy208.pdf#page=47),
[secondary feedback guide](https://www.ti.com/lit/an/slvaf37/slvaf37.pdf)
and ADI's [flyback design manual](https://www.analog.com/media/en/technical-documentation/application-notes/an19fc.pdf).
These references provide background. They do not validate the fixture.

**Layout and fields.** Evolve two placement domains coupled by the
transformer and feedback isolator. Weight terminal attraction by RMS
and DC drive currents. Alternate independent seeds with frontier parents,
rotate passives and route variable-width two-layer trees. Reserve a
continuous no-copper strip in both routing layers and the drill mask.
Reimport the KiCad board and check every assigned pad, segment, via and
fill against the projected corridor. Resolve five balanced drives for
primary excitation, clamp conduction, secondary delivery, DC source
and output. Iterate shared DC drops with the periodic circuit. Preserve
pulse overlap and shared return terms in the heat-source covariance.
Project the local Joule matrix and seven package sources onto the thermal
FEM once per layout. The loop inductance and transfer inductance enter
stress and energy proxies. No broadband winding or full-wave claim.

**Acceptance.** Three fresh DC applications, 40 routing attempts each,
three workers, 95% at 0.1 W, 5% at rated output. Each layout reuses its
geometry across the admissible circuit options. All 120 distinct exports
passed KiCad connectivity and DRC apart from expected research library
warnings. Of 3,600 assignments, 3,565 passed the routed checks.
The geometry is specific to the current two-layer fixture. Rated load
is included in the envelope even if absent from the profile.

| Input | Output | Assignments | Frontier | Refined cycle efficiency | Peak temperature |
|---|---|---:|---:|---:|---:|
| 18–30 V | 5 V, 5 W | 1,635 | 280 | 81.44% | 61.2 °C |
| 9–15 V | 12 V, 4.2 W | 1,690 | 63 | 84.83% | 40.9 °C |
| 15–24 V | 3.3 V, 4.95 W | 240 | 28 | 77.44% | 82.3 °C |

Search and export took 66–103 s per case with up to 775 MiB sampled
process-tree RSS. These clocks exclude the separately added controller
diagnostic and overlap other verification work. Recomputing every
admitted assignment from individual terminal solves, 40 versus 10
overlap steps and direct thermal solves retained 371/371 front members
with no extras. All 18,720 objective signs matched on one hash-selected
assignment per layout. Projected evaluation took 48.59 aggregate worker
seconds versus 309.25 s direct, 6.36 times faster after setup. Both used
the same extraction. The direct audit spent 401.26 worker seconds in
field reconstruction. Do not apply the evaluation ratio to the entire
pipeline. Finer meshes on nine samples changed cycle loss by up to
0.478 mW. Refining three distinct finalists per case at 1.6, 0.95 and
0.65 mm kept all three leaders. Two runners-up exchanged places.

**Independent circuit check.** The ngspice control uses mutually coupled
inductors, a switched conductance with 20 ps gate edges, and autonomous
rectifier and clamp currents. It shares nominal parameters, pulse timing
and DC port offsets. Compare low-line rated and high-line idle on 120
boards, with 18 additional fourfold timestep refinements. One case needed
a documented looser-tolerance retry. Maximum relative errors were 0.0066%
primary peak, 0.098% secondary peak, 0.014% delivered charge, 0.014%
primary input power and 0.125% clamp power. The deck verifies periodic
transfer and commutation. It does not independently validate controller
behavior, total efficiency, core loss, isolation or EMI.

**Control diagnostic.** On the efficiency leader compare isolated
PI receiver models with a sensor pole, one-clock decision delay,
peak limiting, skip control and reset-aware actuation. Cross peak and
energy commands with five gains and three PI zeros, at both line and CTR
endpoints. Apply 3 ms each at idle, rated and idle constant current.
Rank admissible settings by worst sag, overshoot and final-window error.
The best estimated excursions remain approximately 0.41 V, 0.28 V and
0.63 V respectively. These are meaningful weaknesses even with the ideal
receiver. No automatic regulation tolerance is assumed. A DC leader
is not evidence that the application meets a transient specification.

### Remaining work

- [ ] Co-optimize output capacitance, compensation, reset margin and routing.
      Test startup, pulse grouping, nonlinear feedback, fault behavior and
      transient stability against independent switch-level models.
- [ ] Replace synthetic parts with reviewed winding stacks, insulation
      systems, AC winding losses, clamp curves, winding capacitance networks,
      characterized controller limits and verified production footprints.
      Keep the physical isolation review independent of the planar gap.
- [ ] Extend to four-quadrant placement, arbitrary barrier polygons, host
      constraints, broadband extraction and temperature-dependent winding
      and semiconductor feedback. Add CCM and boundary conduction.
- [ ] Follow flyback with forward, bridges and resonant stages. Treat
      switched-capacitor architectures as a separate provider family.
- [ ] Scope offline AC input, power factor correction, high-energy storage and mains isolation as separate qualification programs. Require application-specific safety evidence and independent review before any fabrication claim. Earlier low-voltage validation does not cover these classes.

### M18b. Component envelopes and cell-powered converters

[Research report, sources and outstanding issues](converter-m18b.md) ·
[Acceptance data](converter-m18b-evidence.json)

The fixed-clock solver adds continuous conduction. The reference families
explore variable pulse rate and boundary operation, winding selection,
capacitance and averaged compensation. Finalists receive a separate
packet-level challenge. Local slots accept shaped barriers, fixed connectors
and keepouts. The current-profile buck is a separate common-return provider.
The 95/5 audit covers 240 new boards and 4,320 circuit assignments.
Evidence for the 1.81 V application uses its own three load states.

- [ ] Characterize switch energy and on-time in PFM and near dropout.
      Include IC input margin, load regulation, soft start, divider and
      reference tolerances, temperature and effective capacitance.
- [ ] Model the actual primary-side sensor, valley delay, low-load timing,
      slope compensation and protection. Check the complete feedback path
      against switch-level vendor models and lab transients. Resolve the
      3.3 V excursion and investigate pulse-phase sensitivity.
- [ ] Price and place individual capacitor banks. Substitute real land
      patterns, measured magnetics, frequency-dependent winding losses
      and qualified isolation construction before considering hardware.
- [ ] Integrate topology selection, including alternative low-voltage
      controllers and matched host boundaries, without requiring a user
      to specify a converter family. Extend host constraints to general
      outlines, populated host copper, disjoint domains and rotated slots.

### M18c. Sourced controllers and profile-driven research

[Results and limits](converter-m18c.md) · [Frozen checks](converter-m18c-evidence.json)

Implemented distributor-independent controller selection, curve-based burst
losses, terminal-level banks and feedback, behavioral switched challenges and
matched routing regressions. All outputs remain research-only.

- [ ] Expand the eligible set and require matched host comparisons. Measure
      dropout behavior and vendor-curve uncertainty at the actual line ends.
- [ ] Qualify support parts and primary feedback, cold start, minimum load,
      protection, thermal response and actual isolation construction.
- [ ] Reduce field extraction cost, address remaining input escapes and
      audit refined frontier sensitivity across the whole cohort.

### M18d. Controller and magnetic competition

[Report and component sources](converter-m18d.md) · [Measured checks](converter-m18d-evidence.json)

M18d supersedes M18c isolated layouts. The old MSD1260 pin map is invalid.
The new provider verifies the winding pads, supports multiple controllers and
matched copper substitutions, and returns losses with model caveats.

- [ ] Resolve low-line burst termination and measure residual energy as
      inductance varies. Model switching-cycle and packet energy separately.
- [ ] Qualify single-package alternatives to the series strings. Check
      parasitic resonance, unequal terminal currents and per-package heating.
- [ ] Extend the rated component comparison to full tolerance corners,
      controller-specific compensation, dropout, saturation, fault transients
      and temperature-dependent switching and magnetic losses.

### M18e. Model uncertainty and application review

[Report](converter-m18e.md) · [Evidence](converter-m18e-evidence.json)

- [x] Add first-pulse reset reachability, comparator probes and effective capacitance boundaries.
- [x] Separate switching and wake energy hypotheses and preserve the uncertainty in ranking.
- [x] Add EP7 single-package candidates with winding-specific field projection.
- [x] Keep nominal alternatives beside the stressed-loss recommendations.
- [x] Recheck the routed application against independently encoded nets, pad geometry and winding polarity before recommendation.
- [ ] Measure packet grouping and effective capacitance, add bias-aware capacitor substitutions and rerun startup at corners.
- [ ] Resolve YA903x current documentation, replace the core and sleep priors, and close the M18d qualification items above.
- [ ] Add host harness impedance, input filter stability and independent primary-side controller models.

### M18f. Preset 1.80 V bucks

[Results](converter-m18f.md) · [Campaign evidence](converter-m18f-evidence.json)

- [x] Screen six catalog entries, rank five electrically, generate boards for three packages and report holds.
- [x] Add optional local TI transient-model import, timed layout competition, battery profile and adaptive runtime integration.
- [x] Compare 240 new designs per provider and recheck leaders against direct extraction and independent SPICE.
- [ ] Close cold-start, low-line and switching-rate gaps with longer stable transients and measured data. Validate the 22 µF finalists.
- [ ] Add fine-pitch ball escapes for ST and SGM with fabrication-aware clearance, qualify the MAX38656 curve, and verify package-specific geometry.
- [ ] Calibrate real effective capacitance and source impedance, rerun with a supplied discharge curve, and profile KiCad worker reuse.
