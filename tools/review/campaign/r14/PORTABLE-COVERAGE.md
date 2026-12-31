<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Portable screening against independent physics

The released **0.12.1** package was assessed separately on sealed R14
layouts. Its two-grid temperature estimates can distinguish some large
changes. They also separate some layouts whose reference intervals
overlap. Use those cases to decide what warrants investigation. The
assay's original holds, directions, yield and Pareto results are unchanged.

## Matched decisions

Count a distinct unordered pair once within a cohort, board and fixture.
Each comparison originated in the same start with two nominated eligible
layouts. Repeated human references, tied copies and shared layouts mean
these comparisons are correlated. The counts are descriptive. Missing
assays and failed native candidates cannot contribute a sign. Scheduled
yield remains in the campaign's separate attempts table.

Each entry below counts **agree / opposite / screen only / reference only /
neither**. A direction requires separated ranges within a method. “Screen
only” means that the screen separates a pair but the reference ranges
overlap. “Neither” includes touching ranges. An unavailable axis is shown
separately. DC uses the signed result across all five reference methods.
The two thermal columns answer different questions.

| Sealed layout cohort | Unique eligible artifacts | Distinct eligible pairs | Primary temperature | Thermal sensitivity | DC conduction loss |
| --- | ---: | ---: | --- | --- | --- |
| Clip, combined | 13 | 31 | 24 / 0 / 2 / 0 / 5 | 22 / 0 / 4 / 0 / 5 | 26 / 0 / 3 / 0 / 2 |
| Gain, combined | 14 | 35 | 30 / 0 / 5 / 0 / 0 | 26 / 0 / 9 / 0 / 0 | 32 / 0 / 1 / 0 / 2 |
| Lights, combined | 15 | 40 | 40 unavailable | 25 / 0 / 14 / 0 / 1 | 38 / 0 / 2 / 0 / 0 |
| Scan, combined | 6 | 7 | 7 unavailable | 5 / 0 / 0 / 0 / 2 | 7 / 0 / 0 / 0 / 0 |
| Sockets, first | 4 | 3 | 3 unavailable | 3 / 0 / 0 / 0 / 0 | 3 / 0 / 0 / 0 / 0 |

In separate copper studies at start 12721, eleven eligible edits could be
compared with the unchanged parent for each of Gain and Clip. One other
proposal per circuit was ineligible. All eleven DC directions agreed on
each circuit. Both temperature readings gave nine agreements and two
screen-only calls on Gain. On Clip they gave nine agreements, one
screen-only call and one overlapping pair. Those studies have their own
supports and are excluded from the layout table.

On Clip, all 13 combined layouts had disjoint absolute primary and portable ranges. For
the separate Clip copper study the portable parent-minus-joint-edit
difference was +0.0015 to +0.0380 K. The corresponding primary range was
−0.0155 to +0.0443 K, so this change lacks a defensible primary direction.

## What the ranges measure

The screen uses the submitted PCB, declared DC injections and part-to-board
watts. There is no PWM heat in these assays. It requests electrical pitches
of 0.25 and 0.125 mm. Geometry and capacity determine the regular thermal
spacing before physical contours are inserted. The table reports actual
steps and the median within-layout spreads in kelvin. Thermal step ratios
near one provide weak refinement evidence.

| Cohort | Portable steps (mm) | Portable peak spread (K) | Reference grid spread (K) | Reference deposition spread (K) |
| --- | --- | ---: | ---: | ---: |
| Clip, combined | 0.62589 / 0.31294 | 0.0235 | 0.0349 | 0.0123 |
| Gain, combined | 0.25000 / 0.23817 | 0.0033 | 0.0902 | 0.1328 |
| Lights, combined | 0.25000 / 0.15307 | 0.0611 | 0.3372 | 0.2046 |
| Scan, combined | 0.25000 / 0.15943 | 0.0060 | 0.0261 | 0.0344 |
| Sockets, first | 0.56379 / 0.28190 | 0.0119 | 0.0398 | 0.0064 |

For example, on Gain the portable midpoint exceeded the primary midpoint
by a median 0.483 K. Their absolute ranges were disjoint on 13 of 14
layouts even though all 30 decisive primary directions agreed. A small
within-screen spread cannot bound the difference between models.

* Primary comparisons use the frozen paired scope. A complete thermal
  comparison requires both complete primary records. DC can be read
  separately when the land, wall, both overlay checks and PEEC all exist
  on the matched support. A cross-method reversal stays unresolved.
* The [separate heat replay](../r12/referee/HEAT12.md) covers both
  area-weighted and equal-supported deposits at two common reference
  pitches. The center uses only the two area-weighted results. Grid
  spread is the change between those two values. Deposition spread is
  the larger change between deposits at a fixed pitch. Any
  [passive split](../r12/referee/SUPPLEMENTS.md) is labeled separately.
* The area replay unions pad shapes per layer and net. It clips them
  to substrate and accepts matching electrically represented cells.
  Equal support divides each part's watts among occupied layer-cells
  across layers and also changes how Joule heat is shared by supported
  branch ends. It gives no special weight to pin numbers. The portable
  screen instead distributes part heat by land area on the mounting
  face. These declarations contain no per-pin or through-contact override.
* The reference area model excludes non-plated cutouts and retains full
  dielectric plus barrel conductance at plated holes. The portable
  model cuts all bores. Its temperatures describe steady board rise.
  Neither model establishes junction temperature or compliance.
* Directions are compared only after matching supports **within** each
  method. Absolute offsets are diagnostics on the same artifact and
  scenario. No grids from different solvers, starts or studies were
  combined into a new interval. Two samples provide no statistical
  confidence interval.

## Why primary thermal evidence is missing

The primary solver rejects any positive branch heat in a cell whose
center is off substrate. A boundary cell can still have useful laminate
area. The area replay accounts for the entire power on supported branch
ends. Where a cell contains disconnected laminate, passive splitting
requires no mapped conductor, via or deposited heat in that cell. It
preserves the individual face segments. Every accepted interval also
requires the original terminal, two distinct meshes and valid power,
area, contact and residual checks.

In the paired scope the center-mask hold affected 28 of 30 Lights grids,
5 of 12 Scan grids and 6 of 8 first-round Sockets grids. Only the human
layout had a full primary pair on each of those boards. All 30 paired
Lights grids used passive splitting. The sensitivity returned complete
ranges for all eligible artifacts on these three cohorts.

As an older control, the R13 Touch mixed study had seven affected probes.
All seven had about 1.28 nW of replayed branch heat off the center mask
and zero off the clipped domain. The secondary calculation supplied eight
paired intervals where only one primary thermal pair existed. In the R13
Humidity exact-line study all eleven recorded grids had primary thermal
holds. Five were resolved by clipped area and six by passive splitting.
All four layouts obtained secondary intervals. These checks use the old
sealed reference records and carry no new primary credit.

## Missing and separate cases

The human-only replay measured seven of eight portable pairs. The
results, including the refusal, matched the earlier human screen after
excluding elapsed time, CPU time and peak memory.
On Chime the submitted mechanical hold independently precludes a physical
comparison. Even with a single background division per axis, four levels
share 46,820 unique contour vertices. That requires 187,280 unknowns
against a 160,000 limit. The noded contours had no consecutive duplicate
coordinates. Removing all 795 strictly collinear degree-two vertices would
still require 184,100 unknowns. Removing distinct vertices also changes
the finite element space. No limit or geometry was changed.

Rails has a portable reading and a secondary reference interval, but one
finite-volume terminal contact remains unresolved. Portable success cannot
repair that gap. Other cohorts without matching complete receipts at this
audit cut are unmeasured here. Human-only runs are separate from layout
yield and pair counts.

## Reproduction

Use the [sealed grading setup](grade.md), including the original reference
sources, completed judgments and supplementary heat packets. Use a fresh
output directory outside the study. Run the screen with a separate
interpreter containing the exact installed wheel. The compare command
uses the Python standard library.

```bash
python -m unittest discover -s "$campaign" -p test_portable_coverage.py
script="$campaign/portable_coverage.py"
"$portable_python" -I "$script" screen "$work/both-gain" "$wheel" "$out/gain.json"
"$portable_python" -I "$script" screen "$work/both-lights" "$wheel" "$out/lights.json"
python "$script" compare "$out/check" \
  --study "$work/both-gain" "$out/gain.json" \
  --study "$work/both-lights" "$out/lights.json"
"$portable_python" -I "$script" contours "$work/human" "$wheel" chime
```

Repeat the screen and add a `--study ROOT REPORT` for each cohort. The
remaining study names for this cut include `both-clip`, `both-scan`, `first-sockets`,
`edit-gain-12721-raw`, `edit-clip-12721-raw` and `human`. Keep the
generated receipt beside each report. The default screen invokes
[grade_portable.py](grade_portable.py) with one worker. Optional
`--reuse PRIOR_ROOT PRIOR_REPORT` on the screen command accepts prior
results only for an identical fixture, submitted file set, PCB, installed
package, dependency versions and assessor. The original artifact function
handles misses. Replays preserve source timing and peak memory, and the
receipt identifies the prior job. Use the run's elapsed time for cost.
The Clip combined screen reused two exact artifacts from the human and
Clip edit cohorts and measured the remaining eleven. Running all thirteen
afresh is also supported.

The resulting CSVs list source digests, jobs, probe evidence, all labeled
pairs and per-cohort counts. Ineligible, duplicate and identical-artifact
pairs remain visible. Keep raw results private. The packet checksums
detect stale or changed data relative to trusted inputs. They do not
authenticate an untrusted study. This comparison writes no referee data.

| Pinned input | SHA-256 |
| --- | --- |
| Review wheel 0.12.1 | `bcb7fbd186b19146356eacd189c32c5db89555c2a5f02441d54898ac127290cd` |
| Portable assessor | `b2a44fb7345d4197abf73e60acfd832b22ea52c3fb52d5d75d8c0ba45f54eb40` |
| Field plan file | `b35aafdcc5015cd2a88920e8811432ad1d9d4a5e351363df1136ca5524f75ac3` |
