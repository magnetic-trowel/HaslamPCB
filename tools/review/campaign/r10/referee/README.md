# Independent layout referee

Use this harness after layout generation and selection are complete. It runs in a separate Linux process with the full HaslamPCB backend, SciPy, Shapely, KiCad CLI and KiCad’s Python bindings. It refuses imports from the compact reviewer. Only the benchmark runner needs these dependencies.

## Inputs and operation

Freeze the exact artifacts before grading. Keep task descriptions, attempts, selection history, time and token use in a separate ledger. A manifest is a JSON list. An entry for a completed layout looks like this.

```json
{
  "board": "case-01",
  "seed": 13,
  "arm": "baseline",
  "id": "trial-2",
  "chosen": true,
  "stage": "layout",
  "data": "/audit/cases/case-01",
  "file": "/audit/submissions/case-01/baseline/trial-2.kicad_pcb",
  "files": {".kicad_pcb": "<hex SHA-256>", ".kicad_pro": "<hex SHA-256>"}
}
```

Use a single chosen entry per board, seed and arm. Bring every specified project file, including a custom `.kicad_dru`. A `pcb_sha256` field can substitute for a file map when only the PCB digest was originally recorded. For a copper edit set `stage` to `edit`, supply the original board path as `before`, and the path of the exact requested operations as `edit`. `assisted` controls the R9 edit protocol’s removal permission. Supply `before_sha256` and `edit_sha256` when available. A rejected edit can appear as a retained input with `edited: false` and no `edit` path only if the submitted board and every sidecar exactly match the before-image. An authorized request is independently matched to the actual saved tracks, vias, widths and pours. The source PCB, selected PCB, sidecars, fixture and request all enter the seal.

Each `data` directory supplies the unmodified part and pad contract as `human.kicad_pcb` or `reference.kicad_pcb`, preferably from an independent schematic-to-PCB export. Attach the corresponding project files. A `reference` sidecar takes precedence over a `human` sidecar of the same kind.

* `fixed.json` maps every fixed reference to a description. Include every locked populated footprint.
* `roles.json` contains `compact` and `preserve_nets` arrays. Edit rights default to the keys of the load manifest. A fixture can provide an explicit `editable_nets` list. Protected nets are always removed from the available set, including any rails required by the load model.
* `loads.json` maps nets to dictionaries of signed terminal currents in A. Use exact `REF.PAD` identifiers and balance each driven net, including the return. The entire operating point is solved simultaneously.
* `checks.json` can be empty. A `sense` entry maps each test name to `net`, `positive` and `negative` terminals on a loaded rail. A `loops` entry maps each test name to a `drive` and optional `receiver`, each an ordered list of `[net, source, sink]` legs. Specify `contact_layers` for every multilayer terminal and `external_links` as ordered `[sink, next_source]` pairs for off-component closures. Optional `di_dt_A_per_s` and `current_A` scale magnetic and shared-return responses.
* Pair `switching.json` and `operating.json` for switching tests. Use the R9 switching schema with drive name, source, assumptions and named corners including nominal. `observations.json` can declare `followers` and `victims` with source and assumptions. Omit all three for a DC-only fixture.
* Optional `thermal.json` specifies `ambient_C`, `h_W_m2K`, `part_W` keyed by reference, `source` and `assumptions`. In its absence the comparison uses the backend still-air film coefficient, both faces exposed, ambient 25 °C and copper heating alone.

Start in the repository root with the full solver’s Python environment active and `HASLAM_KICAD_CLI` and `HASLAM_KICAD_PYTHON` set to the native executables.

```sh
c="$PWD/tools/review/campaign"
r="$c/r10/referee"
export PYTHONPATH="$r:$c/r9/verification:$c/r9/fidelity:$c:$PWD/haslam/src:$PWD/tools/research/converter:$PWD/tools/research/buck"
python -m unittest test_referee10 test_stability10 test_ballot10
python "$r/preflight10.py" "$case_dir" --start "$unplaced"
python "$r/run10.py" "$manifest" "$out" --sha256 "$sealed_sha256" --workers 2
python "$r/score10.py" "$out"
python "$r/signals10.py" "$out"
python "$r/matched10.py" "$out" challenger baseline --write "$out/comparison.json"
python "$r/ballot10.py" "$out" baseline "$out/ballots.json"
```

Use `preflight10.py` on an unplaced export to validate the contract, anchors, sidecars, terminal identities, closure and heat declarations before any layout decision. It does not score the board. The CLI and Python bindings must be from the same KiCad release.

Use `--through seal`, `--through native` or `--through dc` for staged checks. Continue with the same immutable manifest and output directory to complete the field run. Use `--chosen` to grade selected records only. Use `--reuse OTHER_OUTPUT` for prior compatible results. Cache keys cover the submitted files, backend, numerical modules, fixtures and recipes. A changed input or program invalidates its measurements. Job directories contain private staged boards and reports. Keep them out of public artifacts.

For a baseline in a different sealed output, pass `--against BASELINE_OUTPUT` to `matched10.py`. The comparison revalidates both sets, lists unmatched keys separately, groups repeated seeds by fixture digest and reports challenger minus baseline changes in physical units. All physical axes have a lower-is-better convention. The conditional subtotals are diagnostics. Different field grids or unlike electrical supports cannot establish dominance.

Use `ballot10.py` when a trial includes several proposals. Grade all submissions to see the effect of selection. This supplemental report requires identical stages, fixtures and before-images within each board and seed. It compares every eligible alternative with the frozen selection and the baseline. For each axis, `selected-lower` means the pick separated from baseline. `alternative-lower` means a different offered choice did so while the pick did not. `no-separated-improvement` includes overlapping ranges. This accounting counts a ballot once per axis, even with many alternatives. A missed improvement on one metric may come with worse thermal, current or field behavior. Inspect the paired outcomes before drawing conclusions about the selector.

To isolate passive heat spreading, pass a separate `thermal.json` to `heat10.py` after a native audit. It reuses strict, saved, verified geometry. For example, the following evaluates every selected arm for one board and seed with identical declared package heat, zero copper Joule heat and a shared pair of meshes.

```sh
python "$r/heat10.py" "$out" case-01 "$case_dir/thermal.json" "$out/part-heat.json" --seed 13
```

The full switching experiment separately includes copper heat. Both modes use 390 W/(m·K) copper, 0.8 W/(m·K) lateral and 0.3 W/(m·K) through-thickness laminate conductivity, stackup gaps and copper thickness, and a 20 µm default plated wall. Package power is allocated uniformly over the distinct active pad cells of each part. No die-to-pad, interface or enclosure boundaries are inferred. The still-air assumption uses 10 W/(m²·K) at each face.

For optional integrity tests select a clean released copper edit with a fixed anchor, at least one added track, an existing filled zone and a project file. The control script works on temporary copies.

```sh
python "$r/challenge10.py" "$manifest" --row 0
```

## Reading the evidence

* `manifest.json` records input digests and the association of every label with a job. Exact repeated submissions share computation. Timings distinguish measurements from cache hits and include worker and child high-water RSS in KiB. Worker peaks are cumulative within a worker.
* `native.json` checks original DRC, native refill and saved-file DRC, including opens and excluded errors. It verifies pad and board identity, fixed positions, mechanical bodies, both assembly faces, keepouts, locked copper and project rules. A separate polygon connectivity graph reports every electrical net, including those without a load. Warnings and ignored checks remain visible. A stale pour does not count as a strict clean submission even if regeneration fixes it. Inferred side-entry corridors and planar checks do not certify enclosure, connector or 3D fit.
* `dc.json` solves cut-face finite volumes directly on the native unfractured polygons. Two pitches, two grid phases, via lands and drill-wall contact hypotheses expose discretization and contact sensitivity. An alternate one-nanometre overlay tests whether seams between adjacent pours could silently change current flow. Signed sense voltages are checked using reciprocity.
* `grids.json` reports topology screening. The same two valid field grids are required across the strict-clean members of a matched fixture. Failed submissions retain their audit evidence and cannot change the meshes used to compare eligible entries. The first candidate pitches are 0.30 and 0.20 mm, with predefined interleaved pitches down to 0.10 mm. Acceptance depends only on contact topology and omitted magnetic segments. Unresolved grids, cross-net merges and artificial links with omitted coupling cannot supply a win.
* `field.json` records full-board terminal excitation, copper Joule density, magnetic energy, signed loop moments including specified straight closures, selected harmonics, and static Maxwell columns for full and partial panels. All routed nets remain in the mesh. Current concentration is loss-weighted RMS of directional bar and plated-section current densities. A raw local maximum is diagnostic because sharp corners make it grid-sensitive. These values do not establish ampacity.
* `signals.json` is a compact post-solve extract keyed by the chosen jobs. It records per-net losses, current concentration, via and branch locations, signed voltage probes, reciprocal receiver transfer, magnetic moments, victim currents and temperature evidence. Each switching magnetic moment is an RMS contribution at a measured harmonic derived from the imposed finite-rise and finite-fall waveform. It is expressed in A·mm². It provides no far-field, shield, common-mode cable or compliance prediction. Bar peaks lie at mesh sample locations. A pair of peaks on different grids need not represent the same physical bottleneck.
* Board temperature is a steady conduction result for specified heat and cooling. It includes AC copper heat under the declared waveform. A declared part load enters at its available pad cells. Device losses, internal temperature, radiation patterns, measured emissions and closed-loop behavior need additional evidence. In particular, ideal victim displacement current characterizes sensitivity at a fixed potential. Partial mutual inductance models the PCB’s conductors. An unknown package or harness return can change measured coupling.
* Switching resistance is evaluated directly at the fundamental and third and fifth harmonics. The 199-term trapezoidal projection uses log interpolation, extends the measured tail with a square-root law and reports the extrapolated power. Simultaneous phases without a known correlation do not get an additive subtotal. Nominal DC + imposed AC + hard-cycle charging gives a conditional layout subtotal. A lower value need not mean higher converter efficiency.

The field solver takes positive z from the back copper toward the front copper. For a coordinate convention that reverses only z, a signed magnetic area is an axial vector. Transform its components as `(-x, -y, z)`. This geometric reflection does not conjugate a phasor.

`scores.json` distinguishes physical eligibility, incomplete support, identical artifacts, separated improvements, overlaps and opposing directions. It compares only matched fixture digests, seeds and supported physical axes. Per-axis ranges describe observed mesh and assumption variation. Variation alone cannot establish a confidence interval or rigorous error bound. A Pareto elimination needs every declared axis to separate or agree exactly and at least one strict improvement. A missing axis cannot create a win. Count failed and absent attempts from the full ledger, including attempts without a PCB file. Treat repeated seeds as clustered by schematic when reporting evidence of generalization.

## Secondary origin and contact checks

A low residual establishes a solution of the discrete equations. A subcell change in origin can still move a whole terminal row or redistribute apparent face widths. The following checks operate on selected, completed field jobs in separate directories. They never modify the primary score.

```sh
python "$r/origins10.py" "$out" "$origin_pass" --workers 2
python "$r/contacts10.py" "$out" "$contact_pass" --workers 2
python "$r/stability10.py" "$out" "$origin_pass" "$contact_pass" baseline "$out/sensitivity.json"
```

The origin pass independently factors the DC incidence equations at each original pitch and again with half-cell translation in both directions. Each grid must preserve topology. The contact pass checks declared compact or switching rails with two finer cut-face meshes, two phases, via-land and drill-wall sensitivity where present, and an independent triangular mesh and contact extraction. It uses all loaded rails if no compact or switching rail has an imposed load. Fine target pitches are 35 and 18 µm. A local cell budget can enlarge them, and a triangular mesh cap can give the same support twice. Missing or unequal support stays visible in `gaps`.

Each comparison records the signs at both origins and after substituting fine DC losses on the checked rails. `primary_sign_reversal` challenges a separated primary direction. `nominal_sign_reversal` also detects changes to apparent wins inside an overlap. `any_origin_reversal` and `any_contact_reversal` isolate their respective perturbations. The subtotal stress holds switching terms fixed. AC redistribution on the fine mesh and absolute physical error bounds require additional evidence.
