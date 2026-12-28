# Independent R9 copper audit

This is the offline benchmark verifier. The lightweight board reviewer can run
without this verifier, KiCad or the field-solver environment. Keep solver
outputs, human copper and unselected alternatives outside the session creating
a design. Seal the layout files, operating assumptions and chosen flags before
grading. Use separate manifest files for pilot and held-out circuits.

## Reproduction

Use the same immutable HaslamPCB source tree for every competitor. The
independent pilot reference used tree
`3891459257315964637a9ef3351e4dc12a6427b0` and the Linux KiCad 10.0.9 CLI.
Set `HASLAM_R9_BACKEND` to the actual tree identifier and `HASLAM_KICAD_CLI`
to the KiCad CLI. Activate the full HaslamPCB Linux Python environment. Put
the directory containing these scripts, `tools/review/campaign`, `haslam/src`,
`tools/research/converter` and `tools/research/buck` on `PYTHONPATH`.
Preserve the R8 campaign helpers `cold8.py`, `verify.py`, `fv8.py` and
`cad.py`. Keep each worker on one numeric thread when measuring cost.

```sh
export HASLAM_EM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
export OMP_NUM_THREADS=1 NUMBA_NUM_THREADS=1 HASLAM_WORKERS=1
python test_verification9.py -v
python audit9.py sealed.json cache nominal.json --workers 2 --nominal-only
python score9.py nominal.json cache nominal-report.json
python audit9.py sealed.json cache all.json --workers 2
python score9.py all.json cache all-report.json
python aliases9.py all.json sealed.json labeled.json
python collect9.py cache comparison.json labeled.json
python reliability9.py all.json cache all-profile.json
python excitation9.py labeled.json cache source-audit.json
```

An input manifest is a JSON array. Each row contains a fixture basename
`board`, integer `seed`, experiment name `arm`, boolean `chosen`, path
`data` to the original case directory, and path `file` to the submitted
`.kicad_pcb`. Use absolute local paths for inputs. A seed identifies a
matched start. Keep a failed proposal as a separate unchosen record when an
experiment used its starting board as a fallback. A human board may be
matched to multiple starts. It remains one board when reporting sample size.
If the manifest includes `pcb_sha256`, the saved file must match. The
verifier also checks all input digests again after the final job.
The optional `aliases9.py` step binds the original ordinal, `id` and
`automatic` fields after measurement. These labels do not affect the
physical solve. Preserve aliases when showing choices. Count distinct
starts or schematics separately from the number of aliases.

For a sealed selection package, supply a separately recorded digest of
the freeze file to `provenance9.py` before and after the run. It checks
all package digests and the exact PCB and sidecar hash set per submission.
Its optional reference manifest contains archival human layouts only.
Use the same audit steps on this manifest when nonempty and add that
index separately to `collect9.py`.

```sh
python provenance9.py audit.json frozen.json "$PINNED_DIGEST" before.json --references humans.json
python audit9.py audit.json cache all.json --workers 2
python provenance9.py audit.json frozen.json "$PINNED_DIGEST" after.json
cmp before.json after.json
```

The case directory contains the following evidence.

* `human.kicad_pcb` or a neutral `reference.kicad_pcb` identifies the pad
  inventory and outline. A reference template has no human layout score.
* Original `reference.kicad_pro` and any `.kicad_dru` define the build.
  Use the human sidecars if reference sidecars are absent. Every submitted
  file must carry matching sidecars. `fixed.json` holds fixed anchors.
* `operating.json` describes controller, topology, rail names, nominal
  voltages and output current. Optional `rails` specifies per-scenario
  voltages. Any electrical winding correction requires an explicit value,
  reference and basis. Such corrections affect only in-memory model inputs.
* `roles.json`, `checks.json` and `loads.json` identify the switch nets,
  oriented commutation paths and balanced terminal current probes. Use mean
  DC probe currents and a separate pulse amplitude. A path has one
  `[net, positive_pad, negative_pad]` tuple per leg. Specify the component
  mounting layer for ambiguous through-hole loop contacts.
* `switching.json` specifies one or more measured or explicitly assumed
  operating points under `haslam.review.switching/1`, including nominal,
  with frequency, swing, pulse duty, edge durations and switched current.
  Pulse duty is between edge midpoints. Record whether the named drive uses
  the charging or delivery interval. They can differ in discontinuous mode.
* Optional `observations.json` declares sensitive `victims`, potential
  bootstrap `followers`, source and assumptions. An empty list means no
  corresponding declaration. Names must match the saved layout.

Each run checks the raw manifest, file contents and contract hashes. A
different scope needs a different index. Reuse the same cache directory for
nominal and all-corner passes. Each board is checked in its own process.
The worker writes each completed stage atomically and can resume. The
second pass reuses solved field samples only for matched refilled bytes,
process, model inputs, solver versions, drive and mesh. Each receipt binds
the sample content. An invalid receipt is an error. A fresh project or
different candidate still gets its own native check. Read the `cached`,
`sample_reuse`, `cpu_s`, `elapsed_s` and `peak_worker_KiB` fields before
aggregating performance. Per-process peak RSS excludes external KiCad
children. Clock times under concurrent workloads include contention.
Keep Python, NumPy, SciPy, Shapely, GEOS, the native CLI and the backend
tree unchanged. Runtime and script identities are part of the receipt.

`collect9.py` accepts multiple indices. It groups by board, seed and exact
operating support. Use `--nominal-only` to compare a fully swept candidate
to an otherwise identical nominal-only candidate at their common point.
Use `--partial` for progress reports only. Missing and failed entries are
explicit. An incomplete solve, a native rejection and a missing human
reference have different meanings. Keep the detailed indices and raw
evidence locally. Check for local paths and unpublished design material
before sharing any artifact.

`reliability9.py` profiles one sealed index. Its three sections separate
mesh or harmonic refinement, electrical model assumptions and physical
residuals. A signed change from `a` to `b` means `(b-a)/max(abs(a),abs(b))`,
with zero assigned when both are zero. The finite-volume phase and pitch
checks vary just one axis at a time. The board summary includes eligible
distinct evidence, so count multiple starts and repeated circuit families
separately. Whole receipt hits have historical timing only. The profile
excludes those hits from timings and reports full and partial sample
reuse separately. Neither numerical mesh spread nor a small harmonic
sum tail establishes the real high-frequency behavior of a component.

`excitation9.py` rebuilds the nominal and corner sources on the refilled
PCB. It reports signed external current phasors and the ideal-copper
distribution computed with the circuit passives. Its projection fits
one complex coefficient to the declared unit terminal pattern. The
residual measures sharing outside that pattern. A reversed orientation
can change the sign while leaving dissipation unchanged. The loaded
field can redistribute currents again.

## Checks and interpretation

1. Check the submitted file, refill an isolated copy, restore the original
   project settings and recheck the saved board with all native violations.
   Record opens, exclusion counts, ignored rules, copper inventory, pad
   contracts, anchor poses and conservative two-dimensional body checks.
   Report project acceptance separately from strict acceptance. A board
   with a conservative overhang may still carry useful diagnostic data.
   These checks do not establish enclosure clearance, assembly yield or
   agreement with unprovided manufacturing constraints.
2. Compute sheet loss and voltage drops with DSN triangle meshes at 0.50
   and 0.25 mm. Check supplied power against integrated sheet and via loss
   and record mesh hashes. Independently extract a Cartesian finite-volume
   problem from the saved copper, at two pitches and two phases. The base
   pitches are 0.100 and 0.065 mm. The unmodified reference outline and
   stack count determine a common coarsening when necessary for the FV
   cell budget. A second FV calculation retains finite via annuli up to
   the barrel wall. The first treats the whole land as an ideal contact.
   Keep the two results separate. The difference is contact sensitivity.
3. Use the unmodified full circuit and field solver with two through-copper
   slices, global pitches 0.30 and 0.20 mm and local cell pitches at half
   these values. Inspect the actual meshes and any dropped current or
   unresolved connectivity. Independently drive every declared loop leg
   at once at one ampere through the passive-free copper network. Tie all
   pads of probed nets to their own land potentials. The physical return
   redistributes over all connected copper. Joule energy includes induced
   currents on idle nets. Full-board terminal checks and the passive-loaded
   circuit do not necessarily drive identical current distributions.
4. Recompute the harmonic power from complex trapezoid coefficients.
   Each real harmonic contributes peak amplitude squared divided by two,
   multiplied by the copper resistance referred to the same drive. Compare
   the full solver's result at its inferred duty to this independent sum
   before applying the declared duty and separate rise and fall times.
   Check 199 and 799 harmonics. The base uses 1, 3 and 5 times the switching
   frequency, log interpolation and a square-root tail. Edge-only groups
   may share an exact solver interval call when its bands and all other
   inputs match. Record sample indices and verify each operating receipt.
   Temperature and component corners remain distinct from isolated edge
   sensitivities. Model plateaus or resonances above 5 times the fundamental
   can change the answer.
5. Recompute complete Maxwell columns including weak couplings, using
   full and area-corrected panels. Reapply the operator to verify each
   residual. Report signed off-diagonal values and reciprocity. For a
   grounded small-signal receiver, the displacement current magnitude
   scales with the absolute sum of the driven column entries times slew.
   Compare fixed neighboring nets to ideal equal-slew tracking followers.
   The tracking-mode group capacitance is `aᵀCa` with a unit entry for
   each tracking net. No receiver voltage follows without its impedance,
   timing, divider and loop transfer. Reconstruct magnetic pickup separately
   from the full complex fundamental and edge transfer. Keep the model's
   ripple peak distinct from the declared current step. Read the per-net
   transfers under `receivers`. A maximum over the board can belong to a
   different net from the explicitly declared feedback node.
6. Keep DC, commutation pulse loss, switch charge, inductance, magnetic
   pickup and electrostatic sensitivity separate. The single-loop nominal
   layout subtotal adds mean DC, AC commutation and one complete hard
   charge and discharge `C V² f`. It assumes full swing and no recovery.
   Use the fixed-neighbor copper model for this subtotal. Do not add
   turn-on energy a second time, inductor stored energy, device losses,
   temperature-scaled copper or potentially overlapping ripple losses.
   This subtotal is conditional on the declared excitation and omits other
   losses. A measured efficiency or junction temperature needs independent
   device and thermal evidence. Inspect `operating_check` for discrepancies
   between inferred and imposed DC paths, duty and supplied heat.

Report ranges across numerical methods and assumptions as observed spreads.
They are neither confidence intervals nor guaranteed physical bounds.
The point frontier compares medians only across matched axes. Conservative
dominance requires separated observed envelopes for every reported
non-identical objective and support condition. The comparator has no
weighted utility or prescribed pickup target. Report competing alternatives
when one improves watts and another improves coupling.

For each seed, `frontiers` includes the selected designs and a second
comparison over the full submitted set. The unprojected view retains
all separate observables. The `nominal_views` projections show the
conditional layout subtotal under four conductor assumptions, first
alone and then with the worst modeled magnetic pickup and the declared
electrostatic receivers. The `nominal_sensitivities` entries repeat the
latter comparison for each conductor and response scenario separately.
In the tracking sensitivity, modal group capacitance replaces the fixed
neighbor switch capacitance in the charge term. This is an input
energy scale for ideal simultaneous motion. Bootstrap circuitry,
relative phase and energy recovery would need a separate circuit model.
Read `nominal_scenario_W` by key because different scenarios can have
different insertion order. Only the fixed-neighbor assumption enters
the primary subtotal.

`duplicates9.py` checks repeated geometry independently of receipt IDs.
It includes the stack and component contracts, poses, world pads, copper
elements and normalized saved fill polygons. Native checks still run per
distinct submitted file. Equivalent admitted layouts in the same
cohort share a frontier position based on the median over unique
receipts and the union of observed spreads. Exact aliases never receive
extra weight for appearing in more arms. Raw measurements remain
available and `repeated_measurements` shows any replay spread.

## Optional diagnostics

For a selected arm and seed, `spectrum9.py` extends the imposed loop to
9, 20 and 50 times the switching frequency and checks the RMS integral.
`channels9.py` resolves each sheet, barrel, inactive net and lumped
part under alternate terminal models. It can run with or without
through-thickness skin correction. The coupled run reports current in each
modeled passive per source ampere. Compare branch-referred resistance by
dividing copper watts by the squared magnitude of the same branch current.
`matrix9.py` can independently refine observed Maxwell columns.

```sh
python spectrum9.py nominal.json cache spectra --arm proposal --pitch-mm .15 .10
python channels9.py nominal.json cache sealed.json branches --arm proposal --seed 1 --mode active coupled --pitch-mm .15
python channels9.py nominal.json cache sealed.json branches --arm proposal --seed 1 --mode active --orders 20 50 --nsub 4 --no-correction
python matrix9.py nominal.json cache sealed.json columns --arm proposal --seed 1 --pitch-mm .15 .10
```

The pilot-only `controls9.py` independently checks an authorized neutral
machine start against the recorded raw route, placement, lock provenance,
exact derived bytes and post-refill physical geometry. It does not release
any lock. Retain all user-authored lock requirements in normal operation.
