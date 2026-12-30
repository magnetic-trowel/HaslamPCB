<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Independent R13 evaluation

Use the [unchanged independent evaluator](../r12/referee/README.md) and
[R13 enrollment](ENROLLMENT.md) in Linux. The referee never uses the
optimizer's predicted physics. It binds exact files and project rules,
checks the independent pin graph and mechanical geometry, runs KiCad on
submitted and refilled copper and checks for changed netless artwork.
An error-free KiCad report alone cannot qualify a candidate.

Start from the repository root with the numerical, solver and native
dependencies and Python paths described in the R12 reproduction steps.
Keep the test workspace and run folders private. The driver consumes
completed trial directories. It does not ask the model for another
attempt or promote an alternate after seeing grades. Use the same plan
for both rounds. The first command below precedes the authoring calls.

```sh
set -eu
ref="$PWD/tools/review/campaign/r12/referee"
campaign="$PWD/tools/review/campaign/r13"
# Set cases to the pinned enrollment, work to a new directory, and
# runs to the matched router run directory with <board>-<seed>/<arm>/.
python "$ref/run12.py" freeze --inputs "$cases/inputs.json" \
    --pins "$cases/pins.json" --plan "$work/plan" \
    --pins-sha256 104511dda36d767b75924c3ce5757726f00025ddfd3a0192667ce0ed83f9b44a \
    --sources "$campaign/sources13.json"
for round in first second
do
    opt=""
    if test "$round" = second; then opt="--second"; fi
    manifest="$work/$round.json"
    out="$work/$round"
    python "$campaign/grade13.py" export "$work/plan" "$runs" "$manifest" $opt
    sha=$(sha256sum "$manifest" | cut -d' ' -f1)
    python "$ref/run12.py" measure --plan "$work/plan" --out "$out" \
        --manifest "$manifest" --sha256 "$sha" --humans \
        --workers 4 --memory-mib 7168 --stage all
    python "$ref/run12.py" measure --plan "$work/plan" --out "$out" --stage gallery
    python "$campaign/grade13.py" plates "$out" "$out/exports" --runs "$runs" $opt
done
```

The public gallery contains normalized metrics and interval directions.
Contact sheets add every scheduled slot, including missing and rejected
designs. Use Pillow, librsvg, Cairo and DejaVu Sans for PNG rendering.
To render a separate diagnostic, pass `--display ARM HUMAN_ARM` in place
of `--runs` and name the two actual arms in that diagnostic ledger.

Parallel execution can measure previously frozen submissions in advance.
In this run we reused completed native, FV and per-grid field packets
using `--reuse` with the original IDs and code checks. The human-only
job was run in advance. The independent referee validated the unchanged
submitted-human DC packets on reuse. This does not reuse a grid selection
from a different cohort. The support search runs again on the exact
eligible set and includes human originals for the paired view.

On each circuit the reference physical window is fixed before layouts.
The primary grid uses 0.30 and 0.20 mm pitches. Coarse grids can fail
connectivity even when the actual layout passes. Additional views select
two common pitches using mesh topology alone. A missing modality or an
interval overlap cannot count as a physical improvement. The original
human copper is measured as saved and receives no automated design credit.
A candidate held by geometry or connectivity receives no physical grade.
Receiver coupling and capacitance are physical proxies under the stated
loads, not electromagnetic compliance tests.

The `slots` command joins every expected board, seed and arm with the
saved attempt and verified artifact digest. Missing layouts count against
yield. A human reference repeats across starts. Report those separately.
The `fronts.csv` sensitivity, generated beside the plates, uses the R12
`front12.sensitivity` code on each circuit and seed. For each support
it first restricts to distinct eligible non-human artifacts with complete
thermal, electric and local current evidence. It then checks the primary
axes, adds exposure and finally adds current stress. A singleton survivor
means no pairwise advantage was established. Human comparisons are in
the separate gallery directions table.

For additional studies such as bounded open completion and independent
post-route copper edits, use separate manifests and outputs. Include
the original matched human and unchanged control. A project rewritten
by a CAD tool is a different input to the native gate. To evaluate the
actual copper change alone, use the candidate PCB bytes unchanged and
the original rule sidecars on a separate copy. Repeat the native DRC
and refill checks there. No such diagnostic can replace the original
trial. A thermal result obtained by the [split-cell replay](../r12/referee/SUPPLEMENTS.md)
is a sensitivity only, and confers no extra strict or Pareto credit.

## Evidence for the R13 pilot

* [First round](grade-first.csv) includes every one of 32 scheduled
  automated attempts and eight repeated human labels. `saved_opens` and
  `saved_errors` describe native checks on the submitted PCB. The
  `passed` flag is stricter. A publisher can have clean saved geometry
  and fail exact refill. See `submitted_human` for the as-saved check.
  The independent first-round judgments file has SHA-256
  `3632dcae59c3b11ce3219af312af1f3e1093bb388e4cccbcd3856cb62bcb32eb`.
* [Second round](grade-second.csv) covers all 24 scheduled retry slots.
  Only Touch seed 65519 passes the independent gates for both the
  unaided retry and the capacity retry. They share 0.15 and 0.125 mm
  support with the published board. Both automated submissions lack
  primary thermal support, so neither is a complete physical win.
  The independent second-round judgments file has SHA-256
  `3bd37d9180171c8ec59d291972fa73cc5f7d05cb6d80e917906ce45a688ca621`.
* [Copper proposal intervals](grade-delta.csv) cover [the separate
  Flyup ablation](COPPER.md) on seed 32417, with common 0.30 and 0.20 mm
  field grids. Run `python grade13.py witness RUN grade-delta.csv`
  on its sealed report. This checks all ten pair directions on 19 axes,
  then emits 185 method-specific ranges. Both direction columns describe
  the arm on that row relative to its control **across all methods**.
  A separated increase on one and decrease on another is a reversal.
  Overlap on any method otherwise prevents a direction. A blank control
  column means comparison against itself. Lower magnitude does not imply
  better behavior on every axis. The ablation judgments file has SHA-256
  `1cf2f72395c57604b109a311d507dfcdbdda46c7872ca57180fe5c41245f54fb`.

## Exact courtyard identity diagnostic

The Humidity U1 courtyard has two 0.01 mm gaps at the top corners.
KiCad-compatible polygon reconstruction keeps the first point in a
chain. Reordering the same four local lines changed the polygon by
0.0198 mm². The fixed primary referee correctly retains its original
identity hold for this case. Do not relax its assembly clearance or
corner tolerance.

[Diagnostic installer](grade_identity.py) generates a new, independently
fingerprinted copy of the R10 referee. It requires literally equal
multisets of front courtyard line records, including start and end,
stroke, layer, UUID and multiplicity. It rejects ambiguous references
and non-line geometry. It then repeats the full parts contract on a
temporary clone with only those derived courtyard polygons replaced.
Only the single parts issue can be resolved. All native, body overlap,
access, placement and physical checks continue to use the actual saved
candidate. No PCB, original plan or primary receipt is rewritten.

```sh
python "$campaign/grade_identity_tests.py"
python "$campaign/grade_identity.py" "$ref/../../r10/referee" "$work/lines"
export PYTHONPATH="$ref:$work/lines:$PYTHONPATH"
```

Repeat freeze and measure in new directories with that Python path.
The diagnostic native module's SHA-256 was
`48c7304ffda1f9940eb4cd105c9f3509b48a0bc9366dae4ef5755b76adfaebe6`,
with a separate field plan
`984b0abff07d2e353c226caa71e201831b9439429ba64a2fa1f6afff749b16c3`.
The regression suite covers exact reordering, changed endpoints, changed
UUIDs, altered width, other layers, arcs, changed pin content and
non-mutation of the physical board.
