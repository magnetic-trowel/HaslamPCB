<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Converter intake and offline research replay

M13a is a sibling of the [buck design adapter](../buck/design12.py). It makes no LLM or vendor API calls. Start from this directory. Request generation and validation need only Python 3.10+ and the checkout. Simulation also needs the same Python environment as M12, including haslam on the module search path, numerical libraries and KiCad CLI on PATH or set in `HASLAM_KICAD_CLI`.

## One handoff

1. Save the exact human description in a UTF-8 text file. Run `python converter.py request brief.txt --out JOB`. Optionally add `--context context.json` with known project values keyed by the manifest's context names. Unknown values remain null. Use a new directory.
2. Provide **the whole JOB folder** to the agent. Read ASSIGNMENT.md, project.json, manifest.json, library.json and response.schema.json. Preserve these files. Use templates.json, example.json and the five editable JSON files. Do not submit executable models. The project ID binds the brief, context, schema, field declarations and catalog snapshot. It guards against accidental cross-project reuse, not malicious modifications by a writer with access to the entire checkout.
3. Fill request.json, parts.json, applications.json, sources.json and gaps.json once. Reuse a stable part ID in multiple applications. For an external card, union the common fields marked * with all device roles. Fill each field with evidence, an explanation of inapplicability or an explicit gap. For a frozen application, copy its part and application references as a pair. The library records the actual package, land, pin and support network inputs. The two fixture references have research scope only. Keep stock, physical facts and engineering review distinct.
4. Run `python converter.py check JOB` to see all repair paths, owners, affected analyses, explicit gaps and eligible fixtures. For a single combined reply add `--packet reply.json` to check, status or solve. `status` rechecks the input and summarizes the same report. JSON Schema describes the wire structure. The offline checker additionally enforces the field registry and semantic constraints.
5. For eligible controls run `python converter.py solve JOB --out RUN`. Each eligible architecture gets a newly routed KiCad board and condition ledger. report.json provides the input digests, decision, access list and sampled extrema. The solve is a verification replay, not the M12 evolutionary search. No unsupported circuit is substituted. Existing fixed solver assumptions and provisional support parts still apply.

Exit 0 indicates generation or a research-ready submission. Exit 2 means malformed or incomplete data. Exit 3 means well-formed but blocked. Exit 1 covers operational errors. Any malformed record blocks the packet. A well-formed gap on an unreviewed candidate does not prevent unrelated frozen controls from running. A required unknown controller blocks substitution. Noncommercial project overrides, unresolved questions and additional hard requirements exceed the replay scope. Put enforceable restrictions in requirements. Assumptions and preferences are retained as text and do not configure the physics. Numeric quote checks cover common explicit English forms only.

## Reproduce

```text
python converter.py demo DEMO
python converter.py status DEMO
python converter.py solve DEMO --out RUN
python -m unittest test_converter
python audit13.py AUDIT
```

The demo uses the existing 11–15 V to 3.32 V, 5 W brief. The audit prepares a mixed submission with a third, unmodeled fixture, closes stdin, monitors Python network and process calls, records project data filenames during validation and replay and runs both builds twice. It then invokes the original M12 worker and independent result aggregation. It checks coverage, geometry, routes, eligibility and per-condition metrics. Compare [the recorded audit](../../../docs/research/physics/converter-m13a-audit.json). The guard is a regression instrument, not an OS sandbox. KiCad can emit library warnings. No production claim follows from this test.

Run `python library13.py` only when intentionally refreshing the pinned research controls after a model change. Review the resulting diff and rerun the audit. The snapshot draws from the M12 circuit builders, operating scenarios and board template. The solver checks its source digest at execution. No submitted approval, table, price or model can overwrite trusted data. New evidence is staged for [M13b review](../../../docs/research/physics/converter-synthesis.md).
