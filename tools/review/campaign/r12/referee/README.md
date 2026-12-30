<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Independent placement and copper benchmark

The benchmark operator runs this in a separate Linux environment, after the designer returns a PCB. The installable reviewer needs none of the verification dependencies. Read [the evaluation policy](POLICY.md) and the [R10 reference definitions](../../r10/referee/README.md) first.

## Reproduction

Use the full HaslamPCB Python environment with Python 3.12, NumPy, SciPy, Shapely 2.1 or later, KiCad CLI and matching KiCad Python bindings. Set `HASLAM_KICAD_CLI` and `HASLAM_KICAD_PYTHON` to the two native executables. In a clean checkout from the repository root, run

```sh
c="$PWD/tools/review/campaign"
ref="$c/r12/referee"
export PYTHONPATH="$ref:$c/r10/referee:$c/r9/verification:$c/r9/fidelity:$c:$PWD/haslam/src:$PWD/tools/research/converter:$PWD/tools/research/buck"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 HASLAM_EM_THREADS=1 MKL_NUM_THREADS=1 NUMBA_NUM_THREADS=1
python -m unittest test_referee12
```

The tests exercise assertion-enabled Python, artifact tampering, an isolated reviewer import ban, unchanged copper unions, charging, invalid signs, mismatched field origins and opposite comparison directions. They can run without CAD files. The integration test below also requires enrolled artifacts and the native executables.

Set `cases` to the private enrollment directory, `sources` to the declared electrical probes, `pins_sha` to the externally recorded SHA-256 of `pins.json` and `path` to a new private output directory. Validate the frozen inputs **before asking a model for layouts**. Run

```sh
python "$ref/run12.py" freeze --inputs "$cases/inputs.json" --pins "$cases/pins.json" \
    --pins-sha256 "$pins_sha" --sources "$sources" --plan "$path/plan"
```

The enrollment consists of the following files.

* `inputs.json` maps neutral board IDs to absolute fixture directories or directories relative to this index.
* `pins.json` is keyed by the same IDs. Each value contains an `inputs` map of filename to SHA-256, the `original` submitted PCB digest, integer `seeds` and an optional count `movable`. Pin every physical source and sidecar, including project rules. R12's enrollment tool writes this record.
* Each fixture follows the R10 contract with an immutable human original or a separate reference. Use balanced, nonzero mean load terms at the actual pad identifiers. Include physical closure declarations for all drive and receiver loops. Keep zero-current sensing terminals in the observation declarations. These experiments exercise independent operating-point and edge probes. Run the R10 switching study separately for prescribed PWM waveforms.
* The electric-probe JSON is a map with an entry for each board, for example `{"unit-1":{"sources":[{"net":"PH","reference":["GND"],"victims":["FB"]}]}}`. Omit `dv_dt_V_s` when unknown. Use an empty sources array for unsupported observations. Do not invent missing waveforms or load levels.

After nominations are sealed, use the R10 exact-board manifest, including proposed and rejected alternatives where physical submissions exist. Use neutral ASCII letters and numbers, periods, underscores and hyphens for arm, board and candidate IDs, starting with a letter or digit. The separate attempt ledger must include failures that produced no CAD file. Set `manifest` to the JSON list and `sha` to its prior digest. Use `--humans` only if appending the original layouts for all enrolled seeds. Omit the flag for a synthetic fixture with no human baseline.

```sh
python "$ref/run12.py" measure --out "$path/run" --plan "$path/plan" \
    --manifest "$manifest" --sha256 "$sha" --humans --stage seal
for stage in native fv support field report gallery
do
    python "$ref/run12.py" measure --out "$path/run" --plan "$path/plan" \
        --stage "$stage" --workers 2 --memory-mib 7168 || break
done
```

Use `--stage all` for the five numerical and eligibility stages. The gallery is a separate step. Use the same output directory to resume a stopped run or a new directory for a new manifest. Append `--reuse "$old/run"` for exact native, DC and per-pitch field reuse with matching inputs, program fingerprints and receipts. Keep measurements from different solvers and origins separate. Never use optimized Python with assertions disabled.

Use two single-threaded workers on a shared host, up to four when there is headroom. The field dispatcher prioritizes nominees and larger jobs within the declared budget. Its memory projection accounts for grid size and stack. It checks available host memory before dispatch and stops when a queued field solve cannot fit. The memory setting is a dispatch estimate. It is not a process memory limit. Each stage records elapsed time. Native and DC stage records also separate worker CPU and peak resident memory. Field receipts include per-grid CPU, elapsed time, resident memory and recovery status. Charge reused artifacts once. Record model, workflow and failed-attempt costs separately.

## Changes to the electric environment

For fin or extra-copper experiments, supply a sealed list of pairs. An entry has `board`, `seed`, `arm`, `before_id` and `after_id` from one manifest. Include `before_files` and `after_files` maps when available. A null `after_id` records an attempted option with no submitted geometry. The pair must bind to exact authored files and a common edit parent. Compare pre- and post-edit filled copper, barrel geometry and all changed nets. The unit-potential tests on ground or quiet DC rails are sensitivities. Actual pickup depends on excitation and receiver termination.

```sh
python "$ref/run12.py" measure --out "$path/run" --plan "$path/plan" \
    --stage changed --pairs "$pairs" --pairs-sha256 "$pairs_sha" --workers 1
python "$ref/run12.py" measure --out "$path/run" --plan "$path/plan" --stage gallery
```

[Released development checks](development.json) cover four actual before/after comparisons on two older designs. On Pixels, spreading the 3.3 V pour reduced conductor losses and heat for both authors. A 5 V probe alone showed little change at IO2. Exciting the added metal exposed an increase in induced charge at IO2 and EN. On Preamp a lower conductor loss coincided with greater magnetic loop area and stronger pickup. These examples motivate the changed-conductor test. They are development evidence only.

## Interpreting the output

For a sealed edit panel, the [additional diagnostics and tests](SUPPLEMENTS.md)
cover empty via electrodes, disconnected laminate cells, unchanged choices
and paired outcomes with their original coverage. They grant no primary credit.

* `support/` records geometry-only rejections and every tested pitch. Nominal, eligible nominees, nominees with originals, all valid alternatives and original-only groups each have separate availability. A failed common mesh cannot substitute a favorable single-mesh result.
* `judgments.json` retains gate failures, intervals, model-specific differences, missing evidence, thermal and current peaks, fill-only and overlapping heat, per-net comparisons, and distinct complete Pareto survivors. The midpoint classifier gives each branch a single attribution and keeps unresolved centers separate. Plated sections may include through-hole transfers.
* `gallery/index.html` is an offline comparison view. Its local SVG drawings derive from the exact submitted copper snapshot. Export only the reviewed gallery folder with neutral names. Private receipts include solver paths, raw net identities and experiment artifacts. Keep them outside a public checkout.
* Smoke-test a frozen installation on a small development fixture with one admissible proposal, a deliberately held proposal and its original reference. Check both board and support hashes, the submitted-save comparison, the exclusion of held boards, and that every counted axis has two distinct qualified meshes. Numerical overlaps remain unresolved, even if rounded medians suggest a preference.
