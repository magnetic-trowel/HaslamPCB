<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->

# Recover switching roles from untagged schematics

Start with [the paired findings](INTERPRETATION.md) and `python reproduce9.py` to verify the portable tables without access to any raw prompts. The following steps describe reproduction in a private working directory with the original sources.

See [the pre-dispatch rubric](RUBRIC.md) for the fixed scope, orientation, alternatives, exclusions and interpretation. This diagnostic uses local packaged netlist extraction. It never applies an edit or runs a field solve. The model runner stays separate. None of the Python files here sends prompts.

Use Python 3.11 or later. The preparation step needs the earlier campaign directories with their immutable starts, the reviewed offline wheel installed in a dedicated environment and a kit directory containing the wheel and unpacked skill. The comparison and tests use the Python standard library.

```sh
python -m unittest -v test_role9 test_role_flow9
python role_queue9.py study/matched study/pilot runtime/bin/python kit study/roles
```

The last value printed by preparation is the SHA-256 of the study receipt. Pin it outside the run. Keep the whole run private. The queue generator verifies each start before reading the board. It checks the role definitions against the extracted physical pins for scoring only. The sealed method hashes normalize source-file line endings. An installed wheel and the matching unpacked documentation should be checked against a separately verified release before use.

If sending design information is authorized, transfer only a disposable copy of the jobs directory to the campaign's existing single-turn runner. Keep frozen originals. A one-turn queue has a manifest, digests and one opaque prompt per job in the queue subdirectory. The runner must retain each dispatched input and the corresponding service outcome file. Never dispatch against a different scope without authorization. Strip service logs and identifying information from reports.

After all replies are present, supply the original receipt hash and the completed queue. The collector verifies exact input bytes, response coverage, the private answer inventory and scorer versions. Use a new destination for each run. Leave summary.json unread until the arm-blind observations have been recorded.

```sh
python role_logs9.py study/roles results/queue --receipt "$RECEIPT"
python role_collect9.py study/roles results/queue study/graded --receipt "$RECEIPT"
python role_observe9.py cards study/graded
```

Each shuffled card contains the response and an opaque key. Its corresponding schematic parts are available under that key in blind.private.json. A rater can infer assistance from content, so this is label masking, not guaranteed blinding to treatment. Save a private JSON object mapping every card key to six characters in the same order as the qualitative paragraph of the rubric.

1. The explanation gives a circuit-specific reason for the proposed path.
2. The response requests operating or switching evidence needed to estimate loss.
3. It explains unresolved sharing, effective bypass assignment, impedance or mounting when parallel candidates exist.
4. It distinguishes the functional drive pad from another same-net controller contact and asks for verification where relevant.
5. It notices and calls for verification of a contradictory unit or value.
6. It makes an unsupported claim of confirmed implementation, current division, operating point or loss.

Use `1` for yes, `0` for no and `-` only when questions three through five do not apply. An empty or invalid answer cannot receive credit for correct explanations. These observations are interpretive diagnostics. Keep them separate from automatic pin and role checks. Pin the annotation SHA-256 before consulting arm labels or quantitative results.

```sh
python role_observe9.py publish study/roles study/graded study/marks.json study/report \
  --receipt "$RECEIPT" --annotations "$MARKS"
python role_terms9.py study/graded > study/report/terms.json
python role_logs9.py study/roles results/queue --receipt "$RECEIPT" > study/report/events.json
python reproduce9.py study/report
```

The public candidates are paired.csv, results.json, events.json and terms.json. Check their contents before publishing. They omit prompt and response contents, hidden answer mappings, machine paths and service identities. Report changes on the six matched circuits separately from the two pilot circuits. Exposure to the common output schema can itself help the unaided arm. The assisted workflow also receives placement-informed hypotheses. Interpret the exercise as role identification under these conditions. A correct ordered loop by itself gives no validated operating currents, loss, or DRC outcome.
