<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Converter intake and offline research replay

The converter intake is a sibling of the [buck design adapter](../buck/design12.py). It makes no LLM or vendor API calls. Start from this directory. Request generation and validation need only Python 3.10+ and the checkout. Simulation also needs the same Python environment as M12, including haslam on the module search path, numerical libraries and KiCad CLI on PATH or set in `HASLAM_KICAD_CLI`.

## One handoff

1. Save the exact human description in a UTF-8 text file. Run `python converter.py request brief.txt --out JOB`. Optionally add `--context context.json` with known project values keyed by the manifest's context names. Unknown values remain null. Use a new directory.
2. Provide **the whole JOB folder** to the agent. Read ASSIGNMENT.md, project.json, manifest.json, library.json, catalog.json and response.schema.json. Preserve these files. Use templates.json, example.json and the five editable JSON files. Do not submit executable models. The project ID binds the brief, context, schema, field declarations and catalog snapshot. It guards against accidental cross-project reuse, not malicious modifications by a writer with access to the entire checkout.
3. Fill request.json, parts.json, applications.json, sources.json and gaps.json once. Reuse a stable part ID in multiple applications. For an external card, union the common fields marked * with all device roles. Fill each field with evidence, an explanation of inapplicability or an explicit gap. For a frozen application, copy its part and application references as a pair. The library records the actual package, land, pin and support network inputs. The bundled controller references have research scope only. Keep stock, physical facts and engineering review distinct.
4. Run `python converter.py check JOB` to see all repair paths, owners, affected analyses, explicit gaps and eligible fixtures. For a single combined reply add `--packet reply.json` to check, status or solve. `status` rechecks the input and summarizes the same report. JSON Schema describes the wire structure. The offline checker additionally enforces the field registry and semantic constraints.
5. For eligible controls run `python converter.py solve JOB --out RUN`. Each eligible architecture gets a newly routed KiCad board and condition ledger. report.json provides the input digests, decision, access list and sampled extrema. M14 synthesizes a screened application per eligible card, then routes it and solves the correlated cases. It retains the reviewed footprints and provisional support parts. A missing envelope is unresolved. This path does not run an evolutionary search.

Exit 0 indicates generation or a research-ready submission. Exit 2 means malformed or incomplete data. Exit 3 means well-formed but blocked. Exit 1 covers operational errors. Any malformed record blocks the packet. A well-formed gap on an unreviewed candidate does not prevent unrelated frozen controls from running. A required unknown controller blocks substitution. Noncommercial project overrides, unresolved questions and additional hard requirements exceed the replay scope. Put enforceable restrictions in requirements. Assumptions and preferences are retained as text and do not configure the physics. Numeric quote checks cover common explicit English forms only.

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
python converter.py solve DEMO --out RUN
python -m unittest discover
python audit13.py AUDIT
python audit13b.py PORTFOLIO
```

The demo uses the existing 11–15 V to 3.32 V, 5 W brief. The audit prepares a mixed submission with a third, unmodeled fixture, closes stdin, monitors Python network and process calls, records project data filenames during validation and replay and runs both builds twice. It then invokes the original M12 worker and independent result aggregation. It checks coverage, geometry, routes, eligibility and per-condition metrics. Compare [the recorded audit](../../../docs/research/physics/converter-m13a-audit.json). The guard is a regression instrument, not an OS sandbox. KiCad can emit library warnings. No production claim follows from this test.

Run `python library13.py` only when intentionally refreshing the pinned research controls after a model change. Review the resulting diff and rerun the audit. The snapshot draws from the M12 circuit builders, operating scenarios and board template. The solver checks its source digest at execution. No submitted approval, table, price or model can overwrite trusted data. New evidence is staged for [M13b review](../../../docs/research/physics/converter-synthesis.md).


The second audit reconstructs all reviewed applications, checks their BOM, pad maps and nets and independently recomputes peak and valley current margins. For the separate controller macro-model comparison, obtain the original unencrypted [TI SLUM808 model](https://www.ti.com/lit/zip/slum808) and extract the library without editing it. Run the following with ngspice 41 on PATH or set NGSPICE to the console executable. The script checks the raw SHA-256 before running the trusted model in a temporary directory. TI model bytes are excluded from the repository.

```text
python spice13.py compact path/to/TPS62932_TRANS.LIB SPICE_RESULTS
```

See the [M13b report](../../../docs/research/physics/converter-synthesis.md#m13b-reviewed-catalog-and-compatibility) for the scope and measured discrepancies.
