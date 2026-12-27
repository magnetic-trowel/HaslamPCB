<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Converter intake and offline research replay

The converter intake is a sibling of the [buck design adapter](../buck/design12.py). It makes no LLM or vendor API calls. Start from this directory. Request generation and validation need only Python 3.10+ and the checkout. Simulation also needs the same Python environment as M12, including haslam on the module search path, numerical libraries and KiCad CLI on PATH or set in `HASLAM_KICAD_CLI`.

## One handoff

1. Save the exact human description in a UTF-8 text file. Run `python converter.py request brief.txt --out JOB`. Optionally add `--context context.json` with known project values keyed by the manifest's context names. Unknown values remain null. Use a new directory.
2. Provide **the whole JOB folder** to the agent. Read ASSIGNMENT.md, project.json, manifest.json, library.json, catalog.json and response.schema.json. Preserve these files. Use templates.json, example.json and the five editable JSON files. Do not submit executable models. The project ID binds the brief, context, schema, field declarations and catalog snapshot. It guards against accidental cross-project reuse, not malicious modifications by a writer with access to the entire checkout.
3. Fill request.json, parts.json, applications.json, sources.json and gaps.json once. Reuse a stable part ID in multiple applications. For an external card, union the common fields marked * with all device roles. Fill each field with evidence, an explanation of inapplicability or an explicit gap. For a frozen application, copy its part and application references as a pair. The library records the actual package, land, pin and support network inputs. The bundled controller references have research scope only. Keep stock, physical facts and engineering review distinct.
4. Run `python converter.py check JOB` to see all repair paths, owners, affected analyses, explicit gaps and eligible fixtures. For a single combined reply add `--packet reply.json` to check, status or solve. `status` rechecks the input and summarizes the same report. JSON Schema describes the wire structure. The offline checker additionally enforces the field registry and semantic constraints.
5. For eligible applications run `python converter.py solve JOB --out RUN`. The M14b search compiles the first supported stage per reviewed card and evolves the layouts. Read result.json and efficiency.json for the recommendation and coverage. A missing envelope remains unresolved.

Exit 0 indicates generation or a research-ready submission. Exit 2 means malformed or incomplete data. Exit 3 means well-formed but blocked. Exit 1 covers operational errors. Any malformed record blocks the packet. A well-formed gap on an unreviewed candidate does not prevent unrelated frozen controls from running. A required unknown controller blocks substitution. Noncommercial project overrides, unresolved questions and additional hard requirements exceed the replay scope. Put enforceable restrictions in requirements. Assumptions and preferences are retained as text and do not configure the physics. Numeric quote checks cover common explicit English forms only.

## Evolutionary layout search

`python converter.py solve JOB --out RUN --layouts 200 --workers 3 --seed 2148800` uses the reviewed request, with a default target of 40 distinct stressed-feasible copper geometries if --layouts is omitted. Use a fresh output directory. Give every eligible controller a control slot. The initial population uses roughly 40% of the requested count. Subsequent generations mix new placements with trace, component and pour edits of diverse survivors. A candidate can use up to eight routing trials. The search stops at the target or a generation boundary after a budget of five attempts per target with a minimum budget of 32. Inspect target_met before interpreting a short run. Workers each allocate their own dense field workspace. Budget for up to 6 GiB plus solver overhead per worker and temporary local disk for parent factors.

- Read result.json first. The recommendation maximizes minimum modeled efficiency over sampled conditions. The power, thermal and protection lists give the alternative Pareto sets. alternatives.csv contains completed feasible applications. Join by board ID.
- efficiency.kicad_pcb and efficiency.json contain the selected copper and the corresponding graph, condition ledger, parts and limitations. Every attempted application has a numbered record or a .failed file. The archive distinguishes repeated copper, different controller loadings, stressed results and full results.
- input.json pins the request and catalog. search.json records the search history and selection.json records dominance witnesses. A survivor limit only governs reproduction. Any sampled design without a sufficient exclusion must still be completed.
- Use `python converter.py solve JOB --out CONTROL --single` for the original one-board-per-application experiment and its report.json. The M14 regression tools below also retain that behavior.

### Check a search

```text
python study14b.py STUDY --layouts 200 --workers 3
python audit14b.py RUN --workers 3
python qr14b.py RUN b00000
python bench14b.py RUN
```

The study runs both holdouts and the exhaustive audit. For a separate solve directory, audit14b rechecks every archived layout with KiCad, rebuilds the fields without parent data, reverses continuation order and checks all conditions, pair directions, exclusion witnesses and independent brute-force fronts. The resulting audit.json and ledger.csv preserve aggregate errors and per-application scores. It requires the requested count of distinct fully feasible geometries. Run qr14b after the audit for a separate dense field and heat assembly with cold nonlinear starts on one or more board IDs. bench14b alternates serial direct and search solves on the first control and examples of each available edit and disposition. It excludes routing, compilation and preparing parent state. Keep BLAS single threaded for worker comparisons. Retain the same KiCad version and numerical environment when comparing runs. See [M14b](../../../docs/research/physics/converter-synthesis.md#m14b-evolutionary-placement-and-routing).

## Boost and buck-boost synthesis

Use the same request, check and solve commands as for buck. Set the request topology to `boost`, `buck_boost` or `auto` (unconstrained M15 family only). Select the parts and applications snippets from catalog.json for TPS61088, TPS55340 or LTC3119. Provide the full-load line range and setpoint, common return and current or power. Other load levels and unmodeled hard requirements must remain blocked. The catalog distinguishes three levels of evidence.

- Controller and component entries with packet references are eligible only in their recorded research domain. M15 uses sourced operating ranges, nominal switch resistances, reference voltages and current-limit facts. M15b uses controller lands and research support circuits. The application digest has changed. Regenerate old packets with current catalog references. Fabrication remains blocked.
- The 49 entries under leads are searchable as screening data. Use `python converter.py lookup AP63203WU-7 --detail` to see the manufacturer source, conditions and library names. `python converter.py lookup SY7208` shows the suffix issue. Ten ambiguous names have explicit gaps. A family name, file prefix or board frequency is insufficient for approving a pinout. Source updates invalidate old research kits.
- Only the model bindings in the reviewed catalog authorize a solver. The M14 controllers retain their original buck networks. A boost rectifier, charger, LED driver, gate driver or motor bridge must never be inferred from a family-level voltage rating alone.

For M15 the default preferred widths range from 0.35 through 2.4 mm. Traces can neck down to 0.2 mm around obstacles and at escapes. `--widths 0.6 1.2 2.4` supplies preferred widths. `--pours auto` explores bare tracks and local ground, input or output copper. Use `--pours on` or `--pours off` to force or exclude pours. The same options apply to evolved integrated buck layouts, whose pours are ground only. Buck regression controls remain unchanged. The discrete buck requires its return corridor.

M15b is the default for boost and buck_boost. Use a fresh STUDY directory. NGSPICE may point to the ngspice console binary. Each output has raw objective fronts, operating_fronts, a recommendation when available, alternatives.csv, completed control diagnostics and candidate KiCad boards. The raw winner can fail the operating screen. Inspect recommendation before using efficiency.json or efficiency.kicad_pcb. An empty recommendation means no fully checked candidate passed the modeled limits.

```text
python pipeline15b.py STUDY 120 4
python audit15b.py 3 STUDY/boost STUDY/crossing
python sweep15.py STUDY/boost 2 768
python sweep15.py STUDY/crossing 2 768
python bench15.py --devices STUDY/boost STUDY/crossing
python spice15.py STUDY/boost 2048 b00116 b00057
python spice15.py STUDY/crossing 2048 b00139
python check15b.py STUDY/boost b00116 b00057
python check15b.py STUDY/crossing b00139
python spectral15b.py STUDY/boost b00116 b00057
python spectral15b.py STUDY/crossing b00139
```

The study uses seed 151507 and deliberately includes TPS61088 trials above the recommended inductance as negative controls. Normal solve jobs exclude those before routing. Verify IDs in the new result before spot checks. The audit writes .cold files and checks both raw and operating fronts. Read the [scope and evidence](../../../docs/research/physics/converter-synthesis.md#m15b-controller-packages-and-electrothermal-feedback) before interpreting results.

Reproduce the historical M15a six-terminal control separately in a fresh directory.

```text
python search15.py STUDY 200 4
python audit15.py 3 STUDY/boost STUDY/crossing
python sweep15.py STUDY/boost 2 768
python sweep15.py STUDY/crossing 2 768
python bench15.py STUDY/boost STUDY/crossing
python spice15.py STUDY/boost 2048 b00000 b00097
python spice15.py STUDY/crossing 2048 b00190
```

The final two commands name the sampled diode control and recorded winners. Check result.json for the IDs in a new run. The default M15 command seed for the standalone experiment is 150015. Use `--seed 150015` for a matching solve. Read [what was measured and what is missing](../../../docs/research/physics/converter-synthesis.md#m15-prove-topology-independence) before using the reported efficiency, loss, ripple or temperature.

## Step-down synthesis

Run the [sample specifications](rails14.json) together or provide a file containing a JSON object keyed by rail name. Each entry has vin_V as a two-element array, vout_nominal_V and either current_out_A or power_out_W. Names accept letters, digits, hyphens and underscores. Each rail is a separate nonisolated synchronous buck. The batch adapter creates the same request, selected catalog references and validated handoff that an LLM would submit. Use a fresh output directory.

```text
python audit14.py STUDY rails14.json
python spice14.py STUDY
python spice14.py STUDY --model path/to/TPS62932_TRANS.LIB
```

The first command writes the input packets, routed KiCad files, component graph, operating rows and timing summary. The second runs ideal complementary switches with separate on-resistances in ngspice, with 20 MHz output measurement. Add --finite to exercise the separate ramped-drive and winding-capacitance sensitivity model. The third command is optional and runs TI's model at the central line of compatible 500 kHz applications. Set NGSPICE to the console executable if necessary.

For a free-form brief, the ordinary request/check/solve commands above also accept named positive ports with a common return and correlated steady loads up to the rated current. Additional cases are preserved alongside the generated full-load endpoints and midpoint. Inspect graph.conditions for actual feedback-set voltages and graph.problem for commands. The enable and divider networks are synthesized from the template and E96 values. Each application uses the first supported stage in catalog order. This is a deterministic feasibility demonstration. Read the [coverage and limitations](../../../docs/research/physics/converter-synthesis.md#m14-remove-the-fixed-design-point) before comparing results.

## Optional reviewed library

Use the short index first. Include detail only for relevant records.

```text
python converter.py lookup
python converter.py lookup TPS62932 --detail
python converter.py lookup Coilcraft --detail
python converter.py lookup vendors --detail
```

Every kit includes the same offline records in catalog.json. Merge only the desired controller's packet.parts and packet.applications entries into the respective response objects. A fresh candidate can coexist with the reviewed subset. Preserve its independent evidence and uncertainty through the normal M13a handoff. The agent may also research everything independently. Selection and digest verification never contact a supplier or a model provider.

[Catalog](catalog13.json) contains the source revision, locator, uncertainty, units in field names, staging land pattern in mm and functional application network. The companion curves are inherited research approximations. Vendor snapshots have narrow scopes and omit process combinations, special pricing, finishes and order-specific capabilities. Confirm the exact build with the manufacturer. Neither vendor sets design constraints. The frozen M12 thin foil has no automatic match to a 1 oz profile.

[Review decisions](reviews13.json) live in the repository. The digest binds an exact controller card to the family network, dependencies, frozen operating cases, board inputs and buck solver revision. Offers and stock are outside that technical decision. Legacy job snapshots still lock the whole request including its historical library. Approval requires a trusted checkout. Anyone able to rewrite the repository can change the decision. The initial review is an assistant source check for research use only.

To onboard a variant, use a unique lowercase ID and exact ordering suffix. Supply a card with a compatible pinout, geometry, reference, clock, current limits, channel resistances, startup and pulse data, application support, evidence and gaps. Omit unsupported screens. Check the compiled network and recheck primary sources before recording the relevant digest from catalog13.identities in a separately reviewed change. A new switch sequence or unsupported family needs code and verification. Never accept approval or SPICE programs from an intake packet.

## Reproduce

```text
python converter.py demo DEMO
python converter.py status DEMO
python converter.py solve DEMO --out RUN --single
python -m unittest discover
python audit13.py AUDIT
python audit13b.py PORTFOLIO
```

The demo uses the existing 11â€“15 V to 3.32 V, 5 W brief. The audit prepares a mixed submission with a third, unmodeled fixture, closes stdin, monitors Python network and process calls, records project data filenames during validation and replay and runs both builds twice. It then invokes the original M12 worker and independent result aggregation. It checks coverage, geometry, routes, eligibility and per-condition metrics. Compare [the recorded audit](../../../docs/research/physics/converter-m13a-audit.json). The guard is a regression instrument, not an OS sandbox. KiCad can emit library warnings. No production claim follows from this test.

Run `python library13.py` only when intentionally refreshing the pinned research controls after a model change. Review the resulting diff and rerun the audit. The snapshot draws from the M12 circuit builders, operating scenarios and board template. The solver checks its source digest at execution. No submitted approval, table, price or model can overwrite trusted data. New evidence is staged for [M13b review](../../../docs/research/physics/converter-synthesis.md).


The second audit reconstructs all reviewed applications, checks their BOM, pad maps and nets and independently recomputes peak and valley current margins. For the separate controller macro-model comparison, obtain the original unencrypted [TI SLUM808 model](https://www.ti.com/lit/zip/slum808) and extract the library without editing it. Run the following with ngspice 41 on PATH or set NGSPICE to the console executable. The script checks the raw SHA-256 before running the trusted model in a temporary directory. TI model bytes are excluded from the repository.

```text
python spice13.py compact path/to/TPS62932_TRANS.LIB SPICE_RESULTS
```

See the [M13b report](../../../docs/research/physics/converter-synthesis.md#m13b-reviewed-catalog-and-compatibility) for the scope and measured discrepancies.

## M15c routing controls

Boost and four-switch solve jobs use the portfolio by default. The original maze gets the first attempt on a fresh placement. Parents keep net trees for incremental edits. The solver automatically considers wider variants of the finalists. Filter alternatives.csv using operating_power, operating_thermal or operating_protection. The path_mohm column is a low-line ideal CCM copper diagnostic. Use loss_W for coupled performance. The reinforcement field in result.json gives the original recommendation, attempted parents, added candidates and width limit.

Use separate fresh folders for the studies. The first two lines recreate the M15b control with the current toolchain. A saved M15b run with its full .cold files also works. Run from this directory with the same KiCad CLI, Python package and BLAS settings used above.

```text
python pipeline15b.py BASE 120 4
python audit15b.py 3 BASE/boost BASE/crossing
python study15c.py RUN 104 5
python compare15c.py PAIRS 100 2
python reinforce15c.py BASE WIDE 1
python audit15b.py 3 RUN/boost RUN/crossing
python sweep15.py RUN/boost 1 768
python sweep15.py RUN/crossing 2 768
python audit15c.py BASE RUN PAIRS WIDE REPORT 100
```

Create REPORT before running the audit. The study forces the new algorithm on initial placements as well as edits. The paired test also runs the prior algorithm and measures which failures the other router can recover. To overlap direct checks with the search, optionally run watch15c.py RUN 3 in a separate process and wait for it before the final audit. The audit fills missing direct checks. With the overlapping replay, skip the explicit RUN audit15b.py step if all .cold files are present. Run the ngspice sweeps only after completing the full replay. Never mix folders from different experiments. The paired and width-only drivers skip completed jobs when resumed in place.

The paired and retrospective experiments keep initial mesh failure classifications, then report the separate seam retry on both sets. The production path permits recovery of zero-area spurs on a subdivided interface after checking the original copper, region coverage and area. The width-only driver writes study boards and measurements. Fabrication and automatic use of these standalone variants remain disabled. See the [routing study](../../../docs/research/physics/converter-synthesis.md#m15c-routing-yield-copper-and-local-edits).

## M15d current density study

Run in this directory with the M15c environment and Pillow for reporting. BASE is a completed M15c study including the direct .cold files for crossing. RUN must be fresh. Choose separate directories for RUN and REPORT.

```
python study15d.py RUN 200 4
python paired15d.py BASE/crossing RUN/paired 2
python audit15d.py BASE/crossing RUN REPORT 3
```

The rebuilds can run in parallel with the study. To overlap the blind replay, run the following in a separate process once RUN/crossing exists. Wait for all workers before invoking the audit. Missing full solutions, including late reinforcement children, are replayed automatically.

```
python -c "from pathlib import Path; from watch15c import stream; stream(Path('RUN/crossing'),3)"
```

The solver exports efficiency and thermal KiCad and JSON files from completed operating candidates. The audit independently checks both rankings, convergence at the hottest case, ngspice samples, direct fronts and warm interleaved timings. It writes winners.png and winners.json in RUN/crossing using the directly replayed metrics. To rerun only the final export after the audit use `python winners15d.py RUN/crossing`. Saved layouts and thermal arrays stay with the run. Do not mix results across runs.

Pass `portfolio` after the worker count to study15d.py for an independent search with the previous default policy. The matched control in paired15d.py instead rebuilds each previously solved circuit with the new seed placer, preserving the original preferred width, foil, model and pour enablement. It records failures and uses the stressed line sweep for comparisons. See [M15d](../../../docs/research/physics/converter-synthesis.md#m15d-current-density-and-buck-boost-thermals) for scope.

## M15e routing and heat spreading

Use the M15d environment and a completed M15d control. BASE below is the directory containing the crossing folder. OUT is a new crossing study directory such as RUN/crossing, and REPORT is the directory for the audit and ledger.

```
python study15e.py BASE/crossing OUT 4
python meshes15e.py OUT 2
python refine15e.py OUT
python bench15e.py OUT
python audit15e.py BASE/crossing OUT REPORT 3
```

The study copies the verified incumbent boards and their cold controls and writes new layouts separately. The adaptive study and optional rolling replay can start after OUT is initialized. Let both complete before the final audit and time the serial study on an otherwise idle machine. For rolling replay use the following command.

```
python -c "from pathlib import Path; from watch15c import stream; stream(Path('OUT'),2)"
```

The audit fills missing replays, runs the independent controller and ngspice checks and compares all raw and operating fronts. It also records mesh exclusions and retries. The study targets the same four-switch stress experiment as M15d. The production search can separately explore multiple extents and adaptive fields through pipeline15b.search. Set incremental='density' for the previous solver policy. Use incremental='adaptive' for an exploratory search with a 4 GiB field workspace. The ordinary spread search ranks the area-based reference solves. Recheck the entire adaptive population on a common reference policy before relying on close rankings. An off setting for pours prevents growth. See [M15e](../../../docs/research/physics/converter-synthesis.md#m15e-routing-recovery-and-heat-spreading) for qualifications.

## M15f magnetic energy checks

Use the frozen M15e crossing directory as SOURCE. Include the original .adaptive, .route, .failed and .kicad_pcb files. Use a fresh WORK directory and run all scripts from tools/research/converter. The diagnostic command is optional and reports the strongest original shared-edge coupling on the initial adaptive mesh before dense assembly.

```
python diagnose15f.py SOURCE b00321 --adaptive
python study15f.py SOURCE WORK 4
python audit_pairs15f.py SOURCE WORK
python controls15f.py SOURCE WORK
python audit15f.py SOURCE WORK REPORT
```

The study explicitly replays the original kernel and records the energy check without stopping the historical eigensolve. Normal solver calls enforce the check. The holdout reruns uniform failures and the two M15e finalists. Keep numerical evidence from different solver revisions separate. See [M15f](../../../docs/research/physics/converter-synthesis.md#m15f-magnetic-energy-and-failed-diffusion-modes) for methods and limits.

### M15g AC mesh study

Run here with the M15e KiCad environment and single-threaded BLAS. Use a new working directory per code, input or model revision. The study resumes individual immutable PCB files and checks their hashes. The optional supplement adds 16 fresh starts and their spread variants. The published study included it.

```
python study15g.py WORK generate 4
python bench15g.py budgets WORK
python study15g.py WORK supplement 1
python study15g.py WORK ac 2
python study15g.py WORK cold 4
python audit15g.py WORK
python bench15g.py bench WORK
```

The AC and cold jobs can run independently. The reference needs more RAM for large pours. Reduce concurrency on small machines. The audit writes `audit.json` and `ledger.csv` and replays both policies one batch at a time. The last command launches fresh processes sequentially for the cache, memory and modal controls in `bench.json`. The modal timing includes reconstruction of the adaptive mesh.

To run live selection on a generated batch without any reference logs, use `python refine15g.py WORK 4`. This exploratory mode allows deferrals. Add `--certify` to require direct evidence for pruning on the comparison discretization. Add `--replay` only to reuse previously computed AC levels in the same workspace. For the forward-order audit, run `python refine15g.py WORK 4 --replay` and then `python audit15g.py WORK --selection`. Inspect `selection.json` and `fronts.json` for deferrals, unresolved boards, direct witnesses and operating flags. These commands overwrite the previous selection files. The Python entry point `refine15g.search(out,names,workers,certify=True)` accepts an ordered list of M15e package route records by stem. See [M15g](../../../docs/research/physics/converter-synthesis.md#m15g-ac-driven-refinement) for limitations.

### M16a joint package search

Use the same validated stage job and KiCad environment as M15. Joint search is opt-in for boost, buck_boost and auto. Here layouts sets a route attempt budget. The first objective has priority in the default recommendation. The complete frontier uses all selected objectives.

```
python converter.py solve JOB --joint --out OUT --layouts 18 --workers 3 --axes efficiency ripple_V max_C headroom_A
python converter.py alternatives OUT 3
python converter.py alternatives OUT front
python converter.py alternatives OUT all
```

Request a count, front or all with `--alternatives` during solve as well. All means all fully checked operating candidates retained by this run. Deferred, dominated and failed cases remain in the evidence. Read `joint.json` for circuit values and board identities, `ledger.json` for layout decisions and `pilots.json` for model hashes. Additional axes include loss_W, startup_V (peak overshoot), regulation_V (startup end error), area_mm2 (component envelope), emi_J (loop energy) and cost. With cost, supply `--quotes FILE` containing a JSON object mapping each model hash to an object of complete assembly prices by stack (standard, thin, heavy). Generate the hashes for the same specification and scenario lines with a run without cost first. Missing quotes fail closed.

Run the small controls below in a new directory. The audit exports and reruns each tested assignment without field reuse. These are regression experiments on full-load reference stages.

```
python joint16.py WORK/auto auto 18 6 3
python joint16.py WORK/crossing crossing 8 4 2
python audit16.py WORK 3 auto crossing
```

See [M16a](../../../docs/research/physics/converter-synthesis.md#m16a-joint-package-search) for assumptions and limits.


### M16b joint buck search

Run in this directory with the same dependencies and reviewed job format as M14b. Include each additional steady load in request scenarios with input, output, vin_V, vout_V and either current_A or power_W. Set the requirement to the rated value. Power requests become constant currents at nominal voltage. A partial load must be positive, within rating and in the supported continuous-conduction domain. Boost and four-switch jobs also evaluate requested partial loads. The converter does not infer time weights or simulate load steps.

```
python converter.py solve JOB --joint --layouts 40 --out OUT --workers 3
python converter.py alternatives OUT 3
python converter.py alternatives OUT front
python converter.py alternatives OUT all
```

The buck defaults are loss_W, ripple_V, max_C, headroom_A and regulation_V (absolute DC error at load terminals). Without explicit axes, the per-family parent and final recommendation minimize the worst fractional gap to the observed Pareto ideal, ignoring constant axes. Ties use the sum of gaps then the assignment ID. This ordering depends on the candidates found. It imposes no ripple or regulation cutoff. The response includes the ranking policy, DC range and power range at the highest tested load. Use `--axes efficiency regulation_V max_C` to prioritize minimum efficiency instead. Additional keys are copper_W, sense_mm (total routed sense track length excluding vertical barrels), area_mm2 (component envelope) and cost. An assembly quote covers the entire populated board. Use a fresh output folder for a rerun with cost and `--quotes FILE`. Fill every null in quotes-template.json in one currency. Each key hashes the assembled parts including compensation values. Match keys to the recorded bom on checked circuits or call assembly(model,d) and digest on each options(model['choice']) from restore(OUT). No estimated prices are substituted. With `--pours off` the search omits applications requiring a corridor or spread copper.

Inspect input.json for the evidence packet, screen.json for promotions and exclusions, joint.json for checked assignments and corner witnesses, .route for sense geometry, .fast and .cold for per-condition fields and switching results. The first requested axis sets recommendation priority. All alternatives are drawn from directly checked candidates. Unresolved applications and deferred screens remain visible in the files. Separate compensation networks on identical copper can tie.

Reproduce the full audit in a new directory. Use the same code and data throughout. The control step checks every routed layout and can resume interrupted direct solves with matching saved inputs. Do not rerun routing in an existing campaign.

```
python study16b.py WORK route 3
python study16b.py WORK fast 3
python study16b.py WORK evolve 3
python study16b.py WORK control 3
```

Read audit.json and ledger.csv in each rail's run directory. Headroom is positive in the CSV and negated internally for dominance. Blank objectives denote exclusions or unresolved solves. Timing uses accumulated worker seconds. Keep the KiCad environment, thread limits and hardware constant for comparisons. See [M16b](../../../docs/research/physics/converter-synthesis.md#m16b-joint-buck-search) for limitations.


### Post-M16b review checks

The review changed the thermal and electrical models, catalog bindings, accepted inputs and diode pinout. Use new campaign directories. Retain older studies as historical controls. Regenerate the job and manifest when the input contract changes.

```
python -m unittest discover
python audit13.py WORK/offline
python audit13b.py WORK/catalog
python study_review.py WORK/corrected 3
```

The last command runs the eight-layout buck experiment, two small package searches and exhaustive checks of the new pools. It also uses ngspice for the switched power-stage comparisons. Set NGSPICE to the executable path when it is outside PATH. Read review.json for errors, coverage, unresolved cases and direct fronts. To repeat the SPICE and physical checks on saved package controls, run `python review_checks.py WORK/corrected/boost WORK/corrected/crossing`.

For acceptance tests, use `python audit_limits.py REPORT.json BUDGETS.json` with a JSON object of absolute error limits by dotted report path. For example, a project requiring 1 microvolt numerical agreement in output voltage would use `{"buck.corner_errors.output_V.max": 0.000001}` for review.json. Choose limits for the intended experiment. The command fails on a missing measurement, nonfinite value, empty budget or exceeded limit. This tests solver agreement and does not constrain the PCB design objectives.

See the [review disposition](../../../docs/research/physics/converter-synthesis.md#post-m16b-model-corrections).


### M16c placement and spreading checks

Run in a fresh directory using the same environment as M16b. The first command includes an exhaustive direct control. Pass buck, boost or crossing after OUT to run a single campaign. The comparison and ngspice checks require both packaged campaigns.

```
python study16c.py OUT
python study16c.py OUT compare
python study16c.py OUT spice
```

Read audit.json in each rail directory. For each expanded ground zone, ablation.json compares the seed BOM with the mandatory ground corridor alone on identical tracks and vias. The test includes solved boards outside operating limits. The leader-checks.json files record ngspice, AC loss and via checks on the packaged recommendations. See [M16c](../../../docs/research/physics/converter-synthesis.md#m16c-regulation-placement-and-cooling) for the measured trade-offs.

### M16d packaged joint evolution

Use `converter.py solve JOB --joint --improve --out OUT --layouts 36` on packaged boost or buck-boost jobs. This flag enables edits of fresh routes and mutations of verified parents. Omit it to reproduce M16c. Specify one or more `--protect-net NAME` arguments to preserve selected copper during local edits. Net names must match the synthesized circuit. They do not freeze placement across independent fresh starts. Sharp transitions remain legal by default. The switch models do not qualify RF structures.

The placement operator checks multiples of 22.5 degrees on two-land devices other than connectors. The controller escape pattern and edge ports are fixed. The area metric uses rotated body envelopes. Read `.route` for actual angles, edited parts, heat sample count, changed segment and via counts, requested strategy and failed edits. A strategy can produce only a subset of its proposed edits. Only the refilled, checked board enters evaluation.

To reproduce the comparison, use a fresh directory. Each arm requests 36 attempts, one electrical assignment per layout and four workers. Run serially for timing. Search and audit are separate commands.

```
python study16d.py OUT base-boost deep-boost local-boost combo-boost
python study16d.py OUT base-crossing deep-crossing local-crossing combo-crossing
python study16d.py OUT audit-base-boost audit-deep-boost audit-local-boost audit-combo-boost
python study16d.py OUT audit-base-crossing audit-deep-crossing audit-local-crossing audit-combo-crossing
python compare16d.py OUT
python -c "from review_checks import replay,Path; replay(Path('OUT/combo-boost'),leader=True); replay(Path('OUT/combo-crossing'),leader=True)"
```

Use `comparison.csv` for per-design metrics. The JSON distinguishes the published front within each arm from coverage of the pooled front. The time-limited comparison uses the timestamp of each saved assignment and the fastest arm's wall time on that rail, so preserve file timestamps. The harness can use a timing-only repeat from `OUT/isolated/ARM-RAIL` after checking identical search evidence. A complete repeat under `OUT/registered/ARM-RAIL` supersedes the original search and audit. Use these directories only when deliberately repeating a study. Elapsed time affects adaptation, so repeat runs can differ even with a fixed seed.

Memory is the largest sampled sum of resident memory in the parent and Python worker processes every 100 ms on Windows or Linux. Shared pages can count more than once and separate KiCad processes are excluded. Timing includes placement, routing, DRC, field extraction, simulation and publication. Cold control times are separate. See [M16d](../../../docs/research/physics/converter-synthesis.md#m16d-local-routing-and-adaptive-evolution).

## M16e shared search

For a reviewed packaged boost or four-switch job use `python converter.py solve JOB --joint --portfolio --out OUT --layouts 144 --workers 4`. The portfolio includes local improvement. Keep `--improve` alone to run M16d. Each round records the shared frontier and cumulative attempt counts. Use `--protect-net NET` to exclude local edits on a net and disable whole-board displacement proposals. Independent new routes can still differ. Width changes remain allowed.

Reproduce the comparison using the complete M16d study directory (including original timestamps) and a fresh OUT directory. The study assigns one circuit per layout instead of the CLI default of up to three.

```
python study16e.py OUT boost crossing audit-boost audit-crossing
python study16e.py OUT displacement
python retry16e.py M16D OUT/repairs
python compare16e.py M16D OUT
python mesh16e.py M16D OUT boost
python mesh16e.py M16D OUT crossing
python -c "from review_checks import replay,Path; replay(Path('OUT/portfolio-boost'),leader=True); replay(Path('OUT/portfolio-crossing'),leader=True)"
python render16e.py M16D OUT
```

The comparison validates matching specifications, options, objectives, attempt counts, exported hashes and cold controls. Keep the archive within one model and solver revision family. `comparison.csv` includes assigned designs, `frontier.json` and `layouts.zip` pool both milestones, and `winners.zip` holds M16e objective leaders with their routes, assignment data and independent controls. Rendering needs Pillow. The alternate mesh report includes every M16e finalist, field retries and the best prior loss board plus any prior survivors. The serial finer controls use a 6 GiB workspace allowance. Treat failed or changed controls as unresolved evidence for that comparison.

For an existing search with a newly supported field failure, `python revisit16e.py OUT/portfolio-boost` can recheck affected geometry before the cold audit. It accounts for added runtime separately. It does not replay earlier parent choices. Use a fresh run to test selection effects.

## M16f evolving neighborhoods

Use `python converter.py solve JOB --joint --settle --out RUN --layouts 144 --workers 4` for the experimental packaged search. This enables the shared portfolio. Leave axes unspecified for the M16e comparison, or add e.g. `--axes loss_W ripple_V max_C headroom_A signal_mm internal_mm steps` to request geometry trade-offs explicitly. These are optional proxies.

Run the local operator challenge against a completed M16e study with the saved route and cold files. Use a fresh destination. The integer argument selects how many leading parents per rail to challenge.

```
python study16f.py M16E OUT 2
python -c "from study16f import *; run(Path('M16E/portfolio-boost'),Path('OUT/repeat'),0,('settle','relieve','bypass','settle'))"
python render16f.py M16E/portfolio-boost OUT/repeat
```

The comparison view shows the last valid descendant. The search itself still publishes the nondominated set across all verified candidates. See [the implementation study](../../../docs/research/physics/converter-synthesis.md#m16f-evolve-routed-neighborhoods).


## M16f.2 field-guided evolution

`python converter.py solve JOB --joint --relax 2 --out RUN --layouts 144 --workers 4` runs the second revision. Choose `--relax 1` for the first. The four electrical objectives are unchanged. Use `--axes loss_W ripple_V max_C headroom_A copper_W emi_J` for the expanded objectives. Cold benchmark scoring below expects the default four.

Use one fresh study directory, keep BLAS single-threaded and run timed searches serially. Each rail gets a common search deadline for all arms. The final batch can cross the deadline. Only completed batches within it count. To inspect the first round before changing the algorithm run the pilot comparison. Cold replay also tests the excluded last batch.

```
python study16f2.py OUT e-boost f-boost e-crossing f-crossing r1-boost r1-crossing
python compare16f2.py OUT pilot e f r1
python study16f2.py OUT r2-boost r2-crossing
python study16f2.py OUT audit-e-boost audit-f-boost audit-r1-boost audit-r2-boost
python study16f2.py OUT audit-e-crossing audit-f-crossing audit-r1-crossing audit-r2-crossing
python compare16f2.py OUT cold e f r1 r2
python check16f2.py OUT
python variants16f2.py OUT boost crossing
python present16f2.py OUT
```

`boards.zip` contains the pooled default and expanded frontiers with cold exports. `all.csv` lists the timed assignments. `variants.zip` is the separate, untimed electrical sweep on the loss-winning copper. It compares compatible model values and compensation networks and cannot qualify real hardware. Presentation highlights maximum modeled output capacitance at minimum frequency with loss as tiebreaker. The serial challenge uses ngspice and a 6 GiB workspace limit for the finer mesh. See [the study](../../../docs/research/physics/converter-synthesis.md#m16f2-field-guided-evolution).

## M16g joint adaptation

Use `python converter.py solve JOB --joint --relax 3 --out RUN --layouts 144 --workers 4` for a packaged boost or buck-boost job. See [M16g](../../../docs/research/physics/converter-synthesis.md#m16g-allocate-search-time-between-copper-and-components) for objective semantics, limits and the equal-time protocol.

For the paired comparison use a fresh output directory, one BLAS thread per process, and run these steps sequentially.

```
python study16g.py OUT r2-boost r2-crossing
python study16g.py OUT g-boost g-crossing
python study16g.py OUT replay-boost replay-crossing
python audit16.py OUT 7 r2-boost g-boost r2-crossing g-crossing
python compare16g.py OUT
```

The separate cold audit can use fewer workers on small machines. `comparison.json` adds controls and diagnostics to the time-window results. `boards.zip` contains the pooled four- and six-axis frontiers from direct evaluation. `g.png` and `r2.png` compare per-arm loss leaders. The other panels compare pooled electrical extremes. Use `--no-spice` on the comparison command for a preliminary report without the mesh, circuit and frequency controls.

## M16h coordinated and asynchronous search

Use `python converter.py solve JOB --joint --relax 4 --out RUN --layouts 144 --workers 4` for packaged converters. Results include the completed layout ledger, strategy evidence, accepted IDs, crossover jobs and deadline overruns. See [M16h](../../../docs/research/physics/converter-synthesis.md#m16h-coordinated-clearance-and-asynchronous-evolution).

Run the paired comparison in a new folder with one BLAS thread per process. Keep timed searches serial and run direct controls after timing.

```
python study16h.py OUT r2-boost g-boost g-crossing r2-crossing
python study16h.py OUT h-boost h-crossing
python audit16.py OUT 7 h-boost h-crossing g-boost r2-boost g-crossing r2-crossing
python compare16h.py OUT
python compare16h.py OUT --check-capacitance
```

The audit accepts a different worker count on smaller machines. The comparison exports the pooled fronts in `boards.zip`, M16h loss and ripple leaders in `winners.zip`, the comparison and independent controls in `comparison.json`, and a timed assignment table in `all.csv`. The fixed-circuit controls use the M16h loss leader's L and C across the three winning boards and vary only the frequency and associated support network within the eligible family.
The optional final command checks maximum compatible capacitance at fixed frequency on the same two boards and writes a separate archive. It does not modify timed results.

### M16i external control and switching pickup

For a packaged boost or buck-boost request use `--joint --relax 5`. Add `--axes noise_V loss_W ripple_V max_C headroom_A phase_deg` to prefer low near-clock pickup. Other available keys include `clock_V`, `harmonics_V`, `susceptibility_V_V` and `aux_W`. Per-case external calculations are in the assignment JSON in row order. See the M16i section in the converter roadmap for assumptions and limits.

Run from this directory with the research Python environment, KiCad and ngspice configured. Use a new output directory.

```
python study16i.py OUTPUT h-boost h-crossing i-boost i-crossing
python audit16i.py OUTPUT 7 h-boost i-boost h-crossing i-crossing
python compare16i.py OUTPUT 3
```

### M16j switching interference and local trace expansion

Use `--joint --relax 6` on a packaged boost or buck-boost request. The default near-clock objective includes the feedback return and induction. Use `--axes noise_V loss_W ripple_V max_C headroom_A phase_deg edge_shift_s` to put pickup first and retain comparator sensitivity as another objective. The timing calculation estimates sensitivity under an assumed current comparator. See the converter roadmap for model limits.

With a new output directory and the M16i prerequisites, run the campaigns serially. The separate offset check selects six M16i source layouts per rail at spaced loss ranks and varies only centerline expansion after symmetric width allocation.

```
python study16j.py OUTPUT i-boost i-crossing j-boost j-crossing
python audit16j.py OUTPUT 7 i-boost j-boost i-crossing j-crossing
python compare16j.py OUTPUT 3
python offset16j.py OUTPUT 2
python openview16j.py OUTPUT
python sweep16j.py OUTPUT
```

### M16k

Use `--joint --relax 7` for cut-face fields, heat-source projection, early widening, whole-path search and selective promotion. Use a fresh output directory. Keep the previous M16j study as a sibling named `.m16j` for the optional matched profiles and sensitivity replay.

```
python study16k.py OUTPUT j-boost j-crossing k-boost k-crossing
python audit16k.py OUTPUT 6 j-boost k-boost j-crossing k-crossing
python compare16k.py OUTPUT 3
python tapers16k.py OUTPUT
python profile16k.py OUTPUT j
python profile16k.py OUTPUT k
python convergence16k.py PREVIOUS_M16J OUTPUT/sweep.json
```

### M16l

Use `--joint --relax 8` for signed placement guidance, support branches and adaptive dielectric fields. Run in a fresh output directory. Replays and profiling stay outside search windows. PREVIOUS_M16K is the prior study directory.

```
python study16l.py OUTPUT k-boost k-crossing l-boost l-crossing
python audit16l.py OUTPUT 6 k-boost l-boost k-crossing l-crossing
python compare16l.py OUTPUT 3
python replay16l.py OUTPUT
python support16l.py OUTPUT
python profile16l.py OUTPUT PREVIOUS_M16K
```

### M16m

Use `--joint --relax 9` for incremental electrostatic updates and coupled support moves. Keep the generated `.local.npz` files with their original parents. Use a fresh output directory. The optional matched profile reads the previous M16l study.

```
python study16m.py OUTPUT l-boost l-crossing m-boost m-crossing
python audit16l.py OUTPUT 5 l-boost m-boost l-crossing m-crossing
python compare16m.py OUTPUT 3
python edits16m.py OUTPUT
python compare16m.py OUTPUT profile PREVIOUS_M16L
```

For longer runs, continue the six-axis level 9 archives. The first number is seconds per strategy. The second is inner iterations per physical solve. Each input starts three processes. Keep BLAS single-threaded. Use fresh output directories for each extension. The audit takes a worker count and a timeout in seconds for waiting on producers. Start it once all output directories exist or after optimization finishes. Run the original audit too, since seed controls are read from the parent directories. The comparison report expects the two stage names below.

```
python extend16m.py OUTPUT 640 72 m-boost m-crossing
python audit_long16m.py OUTPUT 5 780
python report_long16m.py OUTPUT
```

### M16n

Select `--joint --relax 10` for adaptive populations with network gradients, topology edits and matched uncertainty estimates. Keep all route, ledger, control and NPZ files together. For the matched study use a fresh OUTPUT directory and single-threaded BLAS. Run the following in order.

```
python study16n.py OUTPUT m-boost m-crossing n-boost n-crossing
python audit16l.py OUTPUT 5 m-boost n-boost m-crossing n-crossing
python replay16n.py OUTPUT
python compare16n.py OUTPUT 3
```

The replay checks the reduced graph against independent nodal equations. The comparison includes cold board extraction, higher resolution fields and transient SPICE checks on finalists. The paired reserve affects breeding. The conservative interval frontier remains available for publication.

### M16o.1 and M16o.2

For packaged modules, select `--joint --relax 9 --evaluation adaptive` to schedule fresh starts, local edits and electrical assignments together. The independent control uses `--evaluation starts`. The default `legacy` keeps the scheduling of the selected relaxation level. This is a research submodule. Host-board boundary checks and hardware qualification remain separate.

Use a new OUTPUT directory and single-threaded BLAS for the five-arm comparison. Keep raw runs together for replay. Search consumes the wall-time windows. The next three commands run outside those windows and can be expensive.

```
python study16o.py OUTPUT
python audit16o.py OUTPUT 5
python benchmark16o.py OUTPUT
python matrix16o.py OUTPUT 4
```

`manifest.json` fixes jobs, resources and order. For a subset, append job names such as `boost-314159-l` to the first command. Completed jobs can be resumed under the same code and manifest. Use a new directory for changed code or incomplete job directories. `scores.json` contains direct-control metrics in minimization order, including negated headroom and phase, plus per-run histories, publication checks and aggregate coverage. `matrix.json` holds the bounded exhaustive experiment with all 24 starting matchings per bank. See [the project focus and decision log](../../../docs/research/physics/converter-synthesis.md#project-focus-and-decision-log).

### M16o.3. Coverage and host boundaries

Use `--joint --relax 8 --evaluation hybrid` for the tested scheduler. Level 9 also supports hybrid selection. The independent and adaptive M16o.2 controls still require level 9. From this directory with the same environment as M16o.2, run

```
python study16p.py PILOT_DIRECTORY pilot
python study16p.py OUTPUT
python audit16o.py OUTPUT 5
python benchmark16o.py OUTPUT --hybrid
python compare16p.py OUTPUT
python hoststudy16p.py OUTPUT 3
python ports16p.py OUTPUT
```

The first command reproduces the exploratory policy on separate briefs. The six-arm benchmark uses the revised policy. Use a fresh OUTPUT. Audit and scoring take place after every search window closes. The host comparison samples the lowest online loss among directly eligible published designs in each run, keeping each module fixed across contexts.

Use `python host16p.py RUN_DIRECTORY ASSIGNMENT_KEY HOSTS.json RESULT.json` on an audited assignment. HOSTS.json maps scenario names to boundary dictionaries. Examples are in `hoststudy16p.py`. All lengths are in mm in board coordinates. `offset_mm` translates the module. Alternatively pass `fit_angles_deg` as a nonempty list of allowed mathematical rotations about the origin and supply `fixed_mm`. The engine tries a minimum worst-pin-error translation for each angle and returns the first feasible pose in error order. It does not exhaustively search other translations. `free_mm` is the polygon available to component bodies and copper, `fixed_mm` maps terminal IDs to pad centres with `tolerance_mm`, and `sensitive_mm` is a reserved polyline. `clearance_mm` applies to the allocation and line. `shared_ohm` is the lumped external resistance common to input and output returns. `h_W_m2K` is uniform convection on both faces. Set `domain_changed` true for any change to field geometry, including plane cuts, stackup changes or a different substrate outline. Such requests return a re-extraction requirement. This interface cannot certify host EMI, reroute a host, or model heat spreading beyond the original board.

### M16o.4. Conditioned search and distributed host replays

For joint packaged boost or four-switch synthesis add `--relax 8 --evaluation modules --sites SITES.json` to the joint solve command. Use the default six objectives for subsequent attachment. The site file is a nonempty array. An example follows in local staging coordinates, in mm.

```json
[
  {
    "anchors": {"J1": [15,35], "J2": [65,35]},
    "free_mm": [[11,15],[69,15],[69,55],[11,55]],
    "clearance_mm": 0.2
  }
]
```

Each anchor is the footprint origin. J1 and J2 are unrotated two-pad wire interfaces. For the four-switch return spine put J1 on the right and J2 on the left at equal y. Other arrangements use the terminal generator. Optional `keepouts_mm` is a list of excluded polygons. The final check covers copper and component bodies. Global point leaders and per-site leaders can differ. The run's `joint.json` contains `site_fronts` and all records, including the viable alternatives needed after host constraints change.

To apply a set of hosts use `python attach16q.py RUN REQUEST.json RESULT.json`. REQUEST contains `sites` as above and `hosts` as below. A host selects a site's anchors and supplies its complete free polygon and clearance for placement. Encode any keepouts in that polygon. The example uses the 80 × 70 mm reference host.

```json
{
  "sites": [{"anchors":{"J1":[15,35],"J2":[65,35]},"free_mm":[[11,15],[69,15],[69,55],[11,55]]}],
  "hosts": [{
    "site":0, "free_mm":[[11,15],[69,15],[69,55],[11,55]],
    "sensitive_mm":[[19,18],[60,18]], "clearance_mm":0.2, "tolerance_mm":0.05,
    "feed":3, "sink":4, "slot":2, "foil_um":35, "cooling":25
  }]
}
```

`feed` and `sink` select left and right edge contacts on grid rows 3 through 10. `slot` selects the interrupted horizontal connection after column 5 through 12 from the top to midboard. Indices start at zero. The 5 mm grid represents the distributed host sheet. `cooling` is convection on both host faces in W/m²K. The line endpoints sample differential ground potential and the line reserves routing space. The four pins have 3.4 mm pitch within each pair. Cases without a verified fit are explicit. The returned vector uses minimized loss, ripple, temperature, negated headroom, pickup, negated phase and victim voltage. The first invocation computes missing controls and writes reusable thermal systems into the run directory. Keep the run files together. Use fresh directories for changed physics.

Reproduce the comparison from this directory with single-threaded BLAS. Allow space for exported KiCad boards and thermal snapshots.

```
python study16q.py OUTPUT
python audit16o.py OUTPUT 4
python remap16q.py OUTPUT
python report16q.py OUTPUT
```

Search receives four connector arrangements and envelopes per block. The extra obstructions, signal routes, connection points and external thermal conditions remain hidden until replay. The first 40 cases share random patterns across topologies with different anchor polarities. Cases 40 through 79 are independently drawn per block. Inspect `host-manifest.json`, `matched.json` and `summary.json`. These are numerical comparisons with frozen dissipation and current spectra. Attached modules require a new solve if the host changes switching, return current distribution inside the stage, or the module stack. Host RF coupling and qualification remain open.

### M16o.5 host-conditioned converter search

Use `python converter.py solve JOB --out RUN --host HOST.json` with the usual electrical request and a fresh run directory. Supply physical constraints in millimeters. The following example reserves a sensitive segment. Omit that field when there is no probe.

```json
{"hosts":[{"anchors":{"J1":[15,35],"J2":[65,35]},
 "free_mm":[[11,14],[69,14],[69,56],[11,56]],
 "tolerance_mm":2,"clearance_mm":0.2,"sensitive_mm":[[22,20],[54,20]]}]}
```

The research model uses the same four-pin interface and sheet as above. Optional feed, sink and slot selectors are zero-based offsets from the first allowed row or column. Defaults are 4, 4 and 3, with 35 µm foil and cooling of 40 W/m²K. Clearance and tolerance default to zero. The result records these assumptions. The caller supplies no layout strategy. The solver targets unserved sites, checks rigid poses, tries one-sided widening on the balanced and minimum-loss candidates and confirms its final recommendation with all conductor modes. It minimizes worst normalized regret over the available frontier. Use `--alternatives front`, `all` or a count to inspect more choices. Inspect `host-0.json` and `shoulders.json` for the candidates and widening outcomes. To attach an existing campaign without new search use `python attach16r.py RUN HOST.json RESULT.json`. A failed search cannot establish physical infeasibility.

Reproduce the frozen comparison with single-threaded BLAS and a fresh OUTPUT directory after any code or model change. The last command measures extra, unbudgeted alternatives separately.

```
python study16r.py OUTPUT
python audit16o.py OUTPUT 4
python benchmark16r.py OUTPUT 4
python report16r.py OUTPUT
python capabilities16r.py OUTPUT
python winners16r.py OUTPUT
python width16r.py OUTPUT
```

Use `python study16r.py PILOT 0` with a different directory per revision (0, 1, 2) and `python view16r.py PILOT` for development. Timed searches vary with machine load. See the [benchmark and operator audit](../../../docs/research/physics/converter-synthesis.md#m16o5-host-conditioned-regeneration-and-feedback).

### M16o.6 continuous optimization

Use `--host HOST.json --evaluation unified` to benchmark the new scheduler for packaged boost and buck-boost stages. Plain `--host` keeps the M16o.5 default for its higher measured host coverage. Operator choices are internal. It uses the local field and current-graph backend for every candidate. The host geometry, duty requirements, protected nets, allowed widths and pour policy still come from the caller. A protected net excludes reconstruction and must pass the copper identity check on edited boards. The independent starts generate new layouts.

For the paired study use single-threaded BLAS and a fresh directory. The jobs save intermediate results, so keep model and solver versions fixed for the entire run. The old arm uses the modules scheduler and the same final widening check as the new arm. Use a different output directory for the optional `study16s.py PILOT pilot` smoke test.

```
python study16s.py OUTPUT
python audit16o.py OUTPUT 5
python benchmark16s.py OUTPUT 6
python audit16s.py OUTPUT
python -m unittest test_unified16s
```

`benchmark16s.py OUTPUT 0` reads the completed parent and sibling replays to recompute scores and reverify the winners. `loaded.json` contains the timed outcomes, `summary.json` covers the paired budgets, `capabilities.json` includes operator counts and residual geometry, and `leaders.json` identifies the selected host poses. The PNGs show the new arm's matched efficiency, temperature and pickup extremes. Recreating an archive with the same seed and a different machine load can change its search history.

The comparison charges fitting, extraction, geometry changes, the reduced solve and the independent order-sixteen direct solve before crediting a placement. The isolated cold audit, instrument checks and a further all-mode verification of the displayed leaders are separate. Each arm first checks parents in completion order, then extra widening challengers of the balanced and lowest-loss parents for each host. A valid parent remains eligible if a challenger fails. Host cases share interfaces within each block. For methods and interpretation see the [roadmap](../../../docs/research/physics/converter-synthesis.md#m16o6-continuous-host-optimization).

### M16o.7 coverage-aware host optimization

Use `python converter.py solve JOB --out RUN --host HOST.json --evaluation adaptive_host` to run M16o.7 with the existing physical request. Plain `--host` retains M16o.5, and `--evaluation unified` selects M16o.6. These research switches need no extra LLM layout instructions. Optional CVXOPT 1.3.3 provides CHOLMOD. SuperLU handles installations without it. The reported profiles used CVXOPT.

Run in a fresh workspace with single-threaded BLAS and KiCad CLI. The optional pilot uses `python study16t.py PILOT pilot`. Use a separate directory for each study. The complete three-policy comparison can take hours.

```
python study16t.py OUTPUT
python profile16t.py OUTPUT OUTPUT
python benchmark16t.py OUTPUT 6
python diagnose16t.py OUTPUT
python -m unittest test_adaptive16t
```

After completed controls, `python benchmark16t.py OUTPUT 0` reuses stored replay files and regenerates the report and all-mode winner checks. Keep the code and inputs fixed during a resume. The timing files for a resumed phase contain only its latest invocation. The paired scores use per-layout measurements. See `summary.json`, `capabilities.json`, `regressions.json`, `diagnosis.json`, `profile.json`, `leaders.json` and the three PNGs. Loss attribution is at the worst total loss operating case. Edge loss is included in U1 and AC increment in copper. The same-host comparison uses minimum worst normalized regret over negative efficiency and log pickup only. The regular recommendation still uses seven objectives. See [benchmark details](../../../docs/research/physics/converter-synthesis.md#m16o7-coverage-and-physical-opportunity).

### M16o.8 shared search

Run `python converter.py solve JOB --out RUN --host HOST.json --evaluation fusion` with the existing request. It shares starts, targeted edits, part alternatives and verified physical geometry across the host set. The ordinary host policy remains M16o.5. Attachment still examines every eligible alternative. The current queue prioritizes new host coverage.

```
python study16u.py PILOT pilot
python study16u.py OUTPUT
python benchmark16u.py OUTPUT 6 PRIOR_M16O7_OUTPUT
python -m unittest test_fusion16u
```

The prior output is optional. Provide the M16o.7 manifest and loaded archive to generate paired comparisons and the reordered replay. Use separate clean directories. Finished stages are cached under the output directory, so keep inputs, code and files fixed on resume. The primary outputs are `attainment.json`, `ordered/attainment.json`, `summary.json`, `blind.json`, `capabilities.json`, `diagnosis.json`, `leaders.json` and three winner PNGs. Compare alternatives using the shared denominator in attainment. See the [study and limitations](../../../docs/research/physics/converter-synthesis.md#m16o8-shared-search-and-host-verification).

### M16o.9 reusable module libraries

`python converter.py solve JOB --out RUN --host HOST.json --evaluation portfolio --library-size 8` selects up to eight native implementations before host-specific widening. Omit the size to keep exhaustive attachment. This policy uses the existing physical request. The size is a compute option. The older `--portfolio` flag alone selects a different search mode.

```
python study16v.py PILOT pilot
python study16v.py OUTPUT
python benchmark16v.py OUTPUT 6
python profile16v.py OUTPUT
python -m unittest test_portfolio16v
```

Use clean, separate directories and keep code and inputs fixed during a resume. Completed stages are reused. The benchmark freezes every library in `frozen.json`, uses `holdout.json` for scoring and renders three matched winner panels. Review `summary.json`, `diagnosis.json`, `leaders.json`, `profile.json` and `shared.json`. The production path ranks with reduced results and rechecks recommendations. The benchmark additionally evaluates direct controls for every fitting library entry and widening trial. See the [matched study](../../../docs/research/physics/converter-synthesis.md#m16o9-compact-libraries-on-unseen-hosts).

### M16o.10 loaded copper refinement

For a packaged portfolio solve with a host, add `--library-size auto --power-refine 8` for adaptive sizing and eight local attempts per host. Inspect `power-trials.json`, `host-0-copper.csv` (parent), and `host-0.json` for verification levels and alternatives. These research exports have no release approval.

Replay a frozen M16o.9 campaign containing leaders, holdout and native board files in an empty output folder.

```sh
python study16w.py BENCH OUT boost-efficiency 4
python report16w.py BENCH OUT boost-efficiency
```

The first command resumes by operator name. Use a fresh OUT after code or policy changes. To replace specific trials append `--redo wide pair` and regenerate the report in a fresh directory if the winning boards changed. The report packages comparison views, sorted feature attribution, trials and four research boards in `copper.zip`. The targeted example selects the least copper loss among via-knee trials with pickup no greater than the original. This filter is for reporting only.

### M16o.11 iterative refinement and host comparison

On a portfolio solve with a host file, request the iterative path with e.g.

```
--library-size auto --power-refine 8 --loaded-axes harmonics_V magnetic_V electric_V copper_mm2 drills
```

The existing seven loaded axes always participate. Choosing additional axes also enables iterative proposals during power refinement. Omit the additional axes to reproduce the frozen-parent policy. The host archive stores objective names, resources, predictions, eligibility and direct checks for the recommendations. Seven existing axes plus many new axes can make nearly all points nondominated. Choose only the additional quantities relevant to the task.

* `harmonics_V` measures equivalent feedback pickup over nine switching harmonics. `magnetic_V` and `electric_V` keep individual coupling mechanisms visible when they cancel in the combined signal.
* `input_harmonics_A` and `victim_harmonics_V` measure the largest RMS norm over those harmonics at the converter input and on the resistive host sheet. Neither estimates an emissions compliance margin.
* `copper_mm2` measures the union of fabricated metal per layer with holes removed. `copper_mm3` includes a thin-wall barrel approximation. `drills` counts vias and `drill_tools` counts distinct via drill diameters.
* `fabrication_cost` needs a top-level `fabrication` object in the host file keyed by stack name. Each quote is a nonempty dictionary of nonnegative incremental prices for any of `base`, `copper_mm2`, `copper_mm3`, `drills` and `drill_tools`. Use a common currency and only processes actually priced by the fabricator. This optional model excludes any unsupplied assembly or tooling costs.

Reproduce the matched experiment using the M16o.9 bench directory and an empty OUT. Keep BLAS and OMP single threaded. Each seed and topology shares one frozen efficiency parent and one training condition between both arms. The 105-second cutoff includes parent attribution and rejects late completions. Worker peaks include resident Python and numerical libraries and exclude external KiCad processes. Machine load affects wall-clock cutoffs.

```sh
python study16x.py BENCH OUT 4
python audit16x.py OUT 5
python compare16x.py OUT
python winners16x.py OUT
python compatible16x.py OUT 3
python compare16x.py OUT/conditional
```

The holdout uses new obstacles, sensitive segments, tolerances and sheet conditions with the same four connector templates per campaign. Retain non-fits in yield. Compare only the paired feasible subset for differences in physics. The order-16 reference uses a monolithic thermal solve and independently assembled host sheet. One fit per geometry and the rendered winners also use all diffusion modes. All solvers share device models and discretization.

The second cohort draws 24 fresh native-compatible sites per seed and rail. It selects on the frozen native geometry before screening children. Report its physics and edited-layout coverage separately. It has 100% parent fit by construction. The two runs of compare16x write independent ledgers. Rows with '10' and '11' compare each axis separately, while '10loss' and '11loss' report all quantities on each arm's minimum-loss candidate.

### M16o.12 hybrid host search

For a packaged portfolio host solve add e.g. `--hybrid --library-size 2 --power-refine 100 --refine-seconds 240`. Select optional final objectives with `--loaded-axes`. The hybrid searches specialist projections even if only the original seven axes participate in final ranking. The library count is per host, using distinct compatible geometries. In hybrid mode an omitted or auto count requests up to three. A time-limited run isolates native work in a spawned worker and keeps completed proposals on timeout. Use a main guard when embedding the API. The per-host time limit in the application begins after initial screens. Confirmation and export are separate.

Replay from an existing M16o.9 portfolio bench using a new output folder. Set BLAS and OpenMP to one thread. Search budgets in this matched test include common initial screens. Each case launches one worker per policy. Leave the machine free of competing work. Restarting skips completed blocks and repeats an incomplete three-way block.

```sh
python study16y.py BENCH OUT 480 1292123 1292171
python compare16y.py OUT 3
python profile16y.py OUT
python report16y.py OUT
```

The report produces progress.png, finalists.csv and winners.zip. The compromise is the pooled loss–pickup frontier point minimizing the worse of the two range-normalized regrets per case. Each displayed extreme gets an independent cold solve. The benchmark samples candidates and does not certify untested layouts.

## M16o.13 adaptive loaded search

Use `--adaptive-hybrid` in place of `--hybrid` on the portfolio host path.
Use `--power-refine` to cap trials per host. With `--refine-seconds`, the isolated
worker can pass unused wall time to subsequent hosts. Request drills and
copper_mm2 via `--loaded-axes` to expose those trade-offs in the final choice.
No build cost, ripple or EMI cutoff is assumed by the new search.

Repeat the comparison from the same portfolio archive, with single-threaded
BLAS/OpenMP and an empty OUT directory. The arguments specify seconds per
policy per host, then hosts per topology and seed. Use the same Python runtime
and KiCad CLI as in the preceding study.

```sh
python study16z.py BENCH OUT 480 2
python profile16z.py OUT
python compare16z.py OUT 3
python -m unittest test_material16z test_hybrid16y
```

The comparison uses separate budgets without carry. The two host pairs in
each block run concurrently. The common initial screens count toward the
deadline. Geometry selection, profiling and cold confirmation run separately.
Use a fresh output folder if changing the native archive or software. The
benchmark resumes at block boundaries. The replay cache assumes immutable
search results. See sample.json for selected exports and winners.zip for
KiCad layouts and plots. Host outlines and sensitive paths are overlays,
not manufactured features of the exported modules.

## M16o.14 shared search

Use `--shared-hybrid` with the portfolio host path and `--power-refine`.
Default library size is four when available. Use `--library-size` for a different bound.
Replay using a fresh OUT directory, the same M16o.9 BENCH archive and the
previous M16o.13 PREVIOUS study directory. Use single-threaded numerical kernels.

```sh
python study16aa.py BENCH OUT 180 3
python profile16aa.py OUT PREVIOUS
python compare16aa.py OUT 3
```

The final command runs a sample with all diffusion modes. It writes duty.json
and cycle.png and packages the winners with layouts. Use a new output
directory when changing models, load assumptions or code. The replay
cache assumes immutable inputs. For programmatic evaluation pass
`duty=dict(low_W=.1,idle=.95)` to attach16r.group. Each returned mode
includes its paired energy estimates or an explicit unknown. The original
optimization metrics remain unchanged. See the roadmap for limitations.

## M17 frozen acceptance

The M17 harness expects the original, immutable `.m16aa/acceptance/manifest.json`
beside the output directory's parent project, as generated by freeze17.py.
Use a clean checkout matching its indexed blob IDs. Select the ngspice console
binary with NGSPICE and the KiCad CLI with HASLAM_KICAD_CLI. Set BLAS, OMP
and MKL thread counts to one. The frozen run used ngspice 41. Use new output
directories for any change to inputs, solver, check decks or policy. Resume
only with identical inputs. VENDOR is the locally licensed TPS62932_TRANS.LIB
matching the catalog hash. No manufacturer model bytes are redistributed.

```sh
python study17.py OUT
python brief17.py OUT
python audit17.py OUT 4
python hosts17.py OUT 150
python buck17.py OUT VENDOR
python diode17.py OUT
python bundle17.py OUT
python -m unittest discover -p "test*.py"
```

Read report.json for scope and results and measurements.csv for paired
observations. The archived evidence includes raw per-board checks. Treat
brief submission, structured downstream solver controls and host ranking
as separate experiments. The packet fixture supplies known structured
quantities and preserves the original brief. It does not measure LLM
extraction accuracy. Do not use these cases as unseen acceptance after
changing the implementation. Run independent timing jobs sequentially
to avoid contention.

## M17b profile acceptance

Use the tools and thread limits above. Start with a new OUT directory.
The first command writes the held-out prompts, rail answers, seeds and
budgets once. The study checks its hash. The limited offline research
fixture reads the prompts and checks the resulting packets against
the answers. It measures the interface on these examples only.

```sh
python freeze17b.py OUT
python study17b.py OUT
python step17b.py OUT
python check17b.py OUT 3
python diode17.py OUT
python confirm17b.py OUT
python buck17.py OUT VENDOR
python pulses17b.py OUT VENDOR
python hosts17.py OUT 150
python -c "from compare16aa import draw_cycle; from pathlib import Path; draw_cycle(Path('OUT/hosts'))"
python winners17b.py OUT
python confirm17b.py OUT --rated
python summary17b.py OUT
python -m unittest discover -p "test*.py"
```

The direct controls reuse M17 SPICE decks and all-mode field reconstruction.
Run the checking scripts after the study. check17b and confirm17b wait for
its completion markers. Host verification uses a separate sheet network.
Use evidence.json for comparisons and winners.zip for standalone research
exports. Compare clocks only under the same machine load. The recorded
campaigns overlapped verification jobs and include export overhead.
Do not resume after changing code or reuse these seeds for new holdouts.

## M18a low-voltage DC flyback research

Select the flyback provider explicitly at intake. The standard converter
packet and trusted part catalog are unchanged. For example, use a UTF-8
brief such as "Isolated flyback, 18 to 30 V DC input, 5 V output at 5 W.
95% at 0.1 W and 5% rated. Research only, 4 mm planar gap, 25 C ambient."

```sh
python converter.py request brief.txt --provider flyback --out JOB
# Complete JOB/flyback.json using JOB/ASSIGNMENT.md before checking.
python converter.py check JOB
python converter.py solve JOB --out OUT --layouts 40 --workers 3 --seed 1803109
python converter.py alternatives OUT front
```

For a populated synthetic fixture, replace the request and intake step
with `python converter.py demo JOB --provider flyback`. Keep the original
packet, ledger, KiCad files, joint.json and regulation.json together.
The default recommendation minimizes worst-line time-weighted loss. Read
its load-step diagnostics separately. No result grants release approval.
The two-layer corridor only checks planar copper separation.

To reproduce the three research cases use the existing KiCad, ngspice and
Python environment, one BLAS thread per worker and a new empty ROOT.
Cached runs are for interruption recovery only. Change ROOT for new inputs,
new budgets or code changes. The current solve includes the feedback
diagnostic that was timed separately in the original study.

```sh
python study18.py ROOT 40
python audit18.py ROOT 3
python final18.py ROOT
python report18.py ROOT
python -m unittest discover -p "test*.py"
```

See [acceptance and limitations](../../../docs/research/physics/converter-synthesis.md)
and ROOT/evidence.json for scope and failures. ROOT/flyback.zip contains
research layouts and their supporting records.

## M18b component families and current profiles

Run from this directory with the same dependencies as M18a. Supply one
JSON current profile like cell18b.json to the common-return buck. The
reference provider assumes 25 °C. The lowest loss and lowest voltage
error choices are both exposed. The complete search is in ledger.json.

```sh
python converter.py cell-buck cell18b.json --out ROOT/balanced --layouts 96 --workers 3 --seed 1853311
python cellcheck18b.py ROOT/balanced 3
```

Flyback intake follows M18a. Replace --provider flyback with --provider
LT8302 or --provider LT1615 for the two reference envelopes. Keep the
model unchanged. Supply host reservations in the request. For the
synthetic fixed-frequency fixture set model.fixed_pwm to true to allow
nonzero turn-on current. This flag is incompatible with the named families.

Reproduce the flyback runs in the same new ROOT as the buck above.
Use a new folder after any code, seed, budget or input change. Run the
following in order, with no external simulator threads per worker beyond one.

```sh
python study18b.py ROOT 80 4
python audit18.py ROOT 2 --bank
python verify18b.py ROOT
python packet18b.py ROOT
python servo18b.py ROOT
python report18b.py ROOT
python -m unittest discover -q -p "test*.py"
```

The report exports ROOT/M18b.zip and ROOT/evidence.json. Check
[scope, limitations and inputs](../../../docs/research/physics/converter-m18b.md)
before interpreting the estimates. None of the research exports has
a fabrication release or isolation rating.

## M18c stock-aware research

Use a fresh output directory with the KiCad, ngspice and Python environment above.
The profile specifies loads in mA or W and time fractions summing to one.
The default result shows one design. Request a count, front or all for alternatives.
For assumptions and verification scope see the [report](../../../docs/research/physics/converter-m18c.md).

```text
python converter.py lookup LTC3549 --detail
python converter.py synthesize cell18b.json --out CELL --seed 1911173 --layouts 256 --workers 4
python converter.py alternatives CELL 3
python converter.py synthesize flyback18c.json --out FLY --seed 1889563 --layouts 104 --workers 4
```

For the full benchmark, run from this directory with an unused ROOT.
Retry also runs the direct audit. Keep the original outputs immutable.
Use a new ROOT after solver changes because the resume cache only checks inputs.

```text
python study18c.py ROOT cell 256 4
python study18c.py ROOT fly 104 4
python retry18c.py ROOT 4 cell
python retry18c.py ROOT 3 logic stepup low
python switch18c.py ROOT cell logic stepup low
python report18c.py ROOT
python guards18c.py ROOT/cell ROOT/logic ROOT/stepup ROOT/low
python -m unittest discover
```

The report writes ROOT/winners.zip. The last guard command signals regressions
against frozen matched inputs for yield, width, pours, necking, temperature
(where modeled), loss and frontier recall. It never prunes a design.

## M18d controller competition

Run with fresh output directories. The isolated synthesis command uses the
corrected transformer provider automatically. Add --compete for the 1.8 V
buck family or to make the competition explicit.

```text
python converter.py synthesize cell18b.json --compete --out CELL --layouts 136 --workers 4 --seed 2274401
python converter.py alternatives CELL 3
python converter.py synthesize flyback18c.json --compete --out FLY --layouts 48 --workers 5 --seed 2389580
```

Layouts are counted per package family. The command checks conduction in
ngspice. Startup and comparator sensitivity are separate studies. Reproduce
the [M18d report](../../../docs/research/physics/converter-m18d.md) with

```text
python cell18d.py ROOT/cell 136 4 2274401
python starts18d.py ROOT 5
python audit18d.py ROOT 4 cell logic stepup low
python transient18d.py ROOT cell logic stepup low
python dropout18d.py ROOT 5
python report18d.py ROOT
python -m unittest discover
```

The labels in ROOT/M18d.zip denote 1 for loss, 2 for area, 3 for temperature
on flybacks. The cell exports are the predicted loss leader, vendor reference
inductance alternative and M18c controller. Do not build M18c flyback layouts.
The adjacent pad mapping in the old numerical control is invalid.

## M18e screening and replay

Use the M18d CLI above for the current provider. Historical M18d results require revision e58ec2ad.
The default choice minimizes stressed profile loss across the Pareto set. Raw results include first-pulse holds. Only reviewed designs are exported. See the [report](../../../docs/research/physics/converter-m18e.md).

```text
python cell18d.py ROOT/cell 120 5 3125003
python study18e.py ROOT 5 48
python audit18d.py ROOT 4 cell logic stepup low
python probe18e.py ROOT 2 cell logic stepup low
python bench18e.py ROOT
python report18e.py ROOT
python -m unittest discover
```

The archive contains research boards. Export 1 is the stressed-loss recommendation. Flyback export 2 is the nominal alternative when different. The other cell boards represent the competing controllers.

## M18f preset bucks

Use the [M18f report](../../../docs/research/physics/converter-m18f.md) for assumptions and limitations. The preset provider is selected by --compete for 1.80 V nonisolated requests. Use --adjustable for the M18e control.

```text
python converter.py synthesize cell18f.json --compete --out OUT --layouts 240 --workers 5 --seed 4721309
python converter.py alternatives OUT 3
```

An optional battery object accepts states as [open-circuit volts, time fraction] pairs, resistance_ohm, effective_fraction for output capacitance, step_s for load transition sensitivity and discharge_mAh_V as [cumulative discharged mAh, open-circuit volts] pairs starting at zero capacity used. Give positive time fractions summing to one and increasing consumed capacity with nonincreasing voltage. The model assumes these states are independent of the output load schedule. No chemistry or capacity is inferred.

For the study create ROOT and obtain unmodified TI SLVMDZ5 and SLUM691C locally as ROOT/slvmdz5.zip and ROOT/slum691.zip. No model redistribution is required. Use ngspice 41 with PSpice support. Run the following from this directory. Keep vendor runs separate from speed measurements. The committed preset law includes the 3.6 V calibration, so new searches may follow different parents than the original pre-calibration run.

```text
python baseline18f.py ROOT 120 5 4721309
python search18f.py ROOT/modern 240 5 4721309
python refine18f.py ROOT/modern
python audit18f.py ROOT/modern 4
python bench18f.py ROOT
python vendor18f.py ROOT
python vendor18f.py ROOT retry
python vendor18f.py ROOT startup
python vendor18f.py ROOT alternate
python report18f.py ROOT
python -m unittest discover
```

Use the component-specific tie and package evidence before considering hardware. TI checks are separate vendor reference circuits. CLI bulk export does not imply that every layout has been individually simulated in SPICE.

## M18g battery buck

Start with [cell18g.json](cell18g.json). This route accepts a 25 °C common-ground 1.80 V output, 2–4.3 V input range or subrange, 1–100 mA loads and a discharge curve within the input range. The example uses [published OCV points](https://www.mdpi.com/2313-0105/9/4/214) scaled to a hypothetical 1000 mAh and an assumed 0.12 Ω. Replace both for an actual cell. The OCV curve replaces a fixed time histogram. Supply the measured effective capacitance only by adding a reviewed part model.

Use the research Python environment with NumPy, SciPy, Shapely 2, Numba, Triangle, Pillow, psutil and the haslam package. Add the sibling buck directory to PYTHONPATH. Point HASLAM_KICAD_CLI at KiCad 10 and NGSPICE at ngspice. Setting HASLAM_KICAD_PYTHON to a Python executable with matching pcbnew and wx enables persistent refill and connectivity screening. Otherwise each placement goes through the CLI. The screen alone is insufficient for export.

From this directory use an existing scratch directory ROOT. Keep the last argument at 0.20 unless finer track and clearance limits are supported. The comparison used 0.075. Run the control and search separately to measure their clocks.

```bash
python search18f.py ROOT/control 240 5 5924107
python campaign18g.py cell18g.json ROOT/modern 240 5 5924107 0.075
python choices18g.py ROOT/modern 1
python choices18g.py ROOT/modern 3 ripple_V
python audit18g.py ROOT 4
```

Use the returned available count to request the whole set. Sort by inverse_hours, loss_W, ripple_V, peak_A, area_mm2, loop_H or neck_mm. Treat max efficiency differences smaller than model error as ties. Pass the exported board and its matching project together. The audit checks the remaining layouts, replays a leader per represented family, runs switched RL checks and draws the winners.

For the published TI test only, obtain unmodified SLVMDZ5 and SLUM691 archives from TI and save them as lowercase zip filenames in ROOT. Keep them local. The winner bench expects TPS628437 and 1 µH. Retry and mid are diagnostic solver settings for the low and intermediate voltage points.

```bash
python vendor18g.py ROOT cold
python vendor18g.py ROOT startup40
python vendor18g.py ROOT winner
python vendor18g.py ROOT retry
python vendor18g.py ROOT mid
python evidence18g.py ROOT
```

Read [the validation report](../../../docs/research/physics/converter-m18g.md) before interpreting these results.

## M18h accelerated field extraction

Use `campaign18h.py` with the same profile and arguments as M18g. The saved results still work with `choices18g.py`. The standard campaign keeps the full mesh and all mutual terms. The verification script expects a matched M18g control and checks that geometry and BOMs agree before accepting the comparison.

For the [benchmark](../../../docs/research/physics/converter-m18h.md), use a fresh scratch directory ROOT, the same KiCad worker environment for both methods, and one numerical library thread per worker. Run each stage in a separate process. Stage 0 is M18g, 1 streams magnetic interactions, 2 also accelerates refinement and DC assembly, and 3 solves each terminal pair independently.

```bash
python campaign18g.py cell18g.json ROOT/control 272 5 7983157 0.075
python campaign18h.py cell18g.json ROOT/modern 272 5 7983157 0.075
for stage in 2 0 1 3
do
    python bench18h.py ROOT 5 "$stage"
done
python audit18h.py ROOT 4
python choices18g.py ROOT/modern 1
```

The audit writes ROOT/boards/comparison.json and ROOT/M18h.zip. Look at changed directions as well as reversals, since a tie becoming an apparent gain can affect strict Pareto membership. Treat these comparisons as numerical regression checks within the calibrated domain.

## M18i incremental extraction

`campaign18i.py` takes the M18h arguments. Each worker keeps its own bounded set of triangulations, edge integrals and nearby magnetic interactions. Each candidate still gets a new DC solve and projection for its actual currents. Use `choices18g.py` for selection and export. The supported electrical domain is unchanged.

For the [long-run comparison](../../../docs/research/physics/converter-m18i.md) use a fresh ROOT with the M18h environment and KiCad worker enabled. Run the commands sequentially. The one-time Numba compilation cost depends on the machine and existing disk cache.

```bash
python campaign18h.py cell18g.json ROOT/control 816 5 9275103 0.075
python bench18h.py ROOT 5 3
python campaign18i.py cell18g.json ROOT/modern 816 5 9275103 0.075
python bench18i.py ROOT 5
python audit18i.py ROOT 5
python bench18i.py ROOT 5 reverse
python audit18i.py ROOT paired
```

The timing replay alternates method order on the same control files and includes intermediate versions on the first batch. The second pass reverses the order for each board. The separate terminal solves cover the whole search. The final audit rechecks geometry, eligible choices, directions and dominance and saves ROOT/M18i.zip with the controller leaders and three objective-specific alternatives. Checkpoints use completed batches and final DRC eligibility. Projected coverage shows only runtime, loop and placement envelope. Decisions still use the full frontier.
