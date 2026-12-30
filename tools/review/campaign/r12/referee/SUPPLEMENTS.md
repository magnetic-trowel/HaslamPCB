<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Additional diagnostics for matched edits

These checks retain all strict holds, selected artifacts, primary intervals,
original omissions and common support choices. They add no primary credit.
One incomplete human job has its own [direct solver sensitivity](SPARSE12.md)
with three controls and a documented resource hold.
Run after sealing all choices and completing the original field and native
receipts. Use the same Linux environment and source versions as the
[reference runner](README.md), including assertion-enabled Python.

## Test first

With `ref` and `PYTHONPATH` set as in the reference instructions, run

```sh
python -m unittest test_area12 test_split12 test_contact12
```

The synthetic cases include a physical wall contact missed by a coarse
center grid, a slit that must completely block conductive heat transfer, four
passive corner fragments around a round cutout, an analytic constant-temperature
solution, exclusion of copper and vias, reversed directions and tied inputs.
The tests need no private PCB files.

## Replay a sealed group

Use `runs` for a private directory containing one subdirectory per sealed run,
`plan` for the matching plan directory, and `checks` for a separate private
output root. Choose `n` as one run name. None of these directories belong in
version control.

```sh
r="$runs/$n"
a="$checks/area12"
s="$checks/split12"
p="$checks/contact12"
mkdir -p "$a" "$s" "$p"
python "$ref/warm12.py" "$r" "$plan" "$a/$n"
python "$ref/balance12.py" "$r" "$a/$n" "$a/$n-balance.json"
python "$ref/split12.py" "$r" "$plan" "$a/$n" "$s/$n"
python "$ref/split_balance12.py" "$r" "$a/$n" "$s/$n" \
    "$a/$n-balance.json" "$s/$n-balance.json"
```

The split check reads only the failed [clipped thermal](HEAT12.md) cells
that would have joined disconnected laminate. It replays the original
mesh and load, preserving area, convection and vertical transfer. Each
passive piece exchanges heat only along its own shared face segments.
Segmentation requires no mapped copper, no via and zero heat deposited in
the split cell. It refuses ambiguous fragments, mismatched conductance
partitions and failed area, power or residual checks. This still uses
pitch-based lateral distances and the original assumed thermal properties.
Conservation alone does not establish convergence or junction temperature.

The split summary revalidates the preceding area summary. Its records carry
the original area result where available, plus repaired two-pitch intervals
marked `includes_split`. The `new_pairs` array contains only the added pairs.
An applied repair is a diagnostic, never a new candidate.

## Missing electrode check

A drill wall used as an ideal electrode can enclose no lattice center at a
specific origin even when the copper is continuous. Inspect the geometry
before interpreting a missed contact as an open circuit. Set `board` to the
fixture identifier in the sealed run and repeat for each affected family.

```sh
python "$ref/contact12.py" "$r" "$plan" "$p/$n" "$board" --diagnostic
python "$ref/contact12.py" "$r" "$plan" "$p/$n" "$board"
```

Choose families by the missing-contact symptom alone. For each family rerun
every strict artifact, including successful inputs and controls, and use the
same fine and geometric-mean pitches on both sides. The additional pitch
lies between the two original pitches. The diagnostic preserves both grid
phases, ideal land and wall alternatives, saved copper and applicable overlay
sensitivity. A passing sweep establishes finite-volume support at those two
pitches. The geometric-mean sample does not prove convergence beyond the
finest grid. Recheck the resulting interval against the independent shared
two-grid field solution. A side without that support remains unavailable.

## Count decisions

For the original six editing groups, after all preceding runs finish, use

```sh
python "$ref/edit_sensitivity12.py" "$runs" "$a" "$s" "$p" \
    "$checks/effects12.json" edita editb editc editd edite editf
```

Substitute your run names if different. Every case must retain the original
`input` identity and exactly one selection per expected arm, including a
retained original. Missing ballots must remain in the trial ledger and
cannot be counted as a successful unchanged board. The script rejects
incomplete selection sets and duplicate case keys. It also refuses to use
an additional contact sweep for only one side of a pair.

* Each direction compares the named selected arm against the named baseline.
  Lower copper loss, voltage drop and board rise are favorable individually.
  No weighting across objectives is applied.
* The input comparison uses `all` for shared field support, covering the input
  even if nobody selected it. The control comparison uses `nominated`.
  Finite-volume-only comparisons do not require electromagnetic grids.
* `original_fv` and `contact_fv` compare the original and supplemental
  finite-volume ranges. `original_both` and `contact_both` also require
  two shared field grids, matching load descriptions, stack, window and
  method keys. Unaffected families keep the original contact sweep.
* `area` and `split` compare two heater distributions at both shared
  pitches. The thermal comparison alone conveys no electrical coverage.
* `unchanged` counts all artifact-identical submissions independently of
  support. `same` counts only measured, eligible identical pairs.
  `held` means a failed strict gate. `missing` means insufficient matched
  measurements. `equal` records exact equality on distinct artifacts.
  `overlap` and `reversal` remain unresolved. Each axis counts all cases.

The data contain no PCB file paths, but the run and fixture identifiers
still require review before any public export. Keep all raw inputs, contact
sweeps and deployment-specific paths outside the repository.

## Matched layout supplements

The same observations can compare frozen layout decisions. Each run needs
a human label on every seed to preserve the denominator. The thermal join
binds the case, seed, job, arm and choice ID. A circuit identifier alone
cannot distinguish drawings returned on separate seeds.

For a direct run named `drawings`, keep the run and its diagnostic directories
together under `checks` as `sealed12/drawings`, `area12`, `split12`, `contact12`
and `human-contact12`. Use the matching drawing plan and repeat both contact
checks for each affected family. Complete the area and split steps above first.

```sh
n=drawings
r="$checks/sealed12/$n"
python "$ref/contact12.py" "$r" "$plan" "$checks/contact12/$n" "$board"
python "$ref/human_contacts12.py" "$r" "$plan" "$checks/human-contact12/$n" "$board"
python "$ref/layout_contacts12.py" "$checks" "$n" native hybrid hybridblind
python "$ref/layout_contacts12.py" "$checks" "$n" human hybrid native
```

Use the appropriate arm names for placement runs. The nominated scope
compares selected automated arms. The paired scope compares each arm
separately to the same submitted human geometry, retaining both its strict
status and its independent as-saved eligibility. Human repetitions across
seeds do not create additional independent references. Each output records
the full case count and missing ballots separately from measured pairs.
Field-only quantities in `field_extra` include current-density and magnetic
and electrostatic proxies. Inspect each signed direction independently.
An improved DC result is insufficient to claim lower interference.
