<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# R20 · Hybrid placement, planes and copper

[Results](RESULTS.md) · [Copper](COPPER.md) · [Input and grading](ENROLLMENT.md) · [Runs and ablation](runner.md) · [Skill](../../../../plugins/haslam/skills/review-pcb/references/families.md)

## Question

Can the offline reviewer help the same model draw a better board?
Use actual saved copper under fixed excitation. Keep failures, uncertain
results and physically different options visible. Do not rank a board
with opens, failed physical identity, unverified connectivity or native
errors as a winner. A native pass uses the project's own rules and can
still have warnings or suppressed checks.

## Implementation

* Project contiguous return islands into placement and route exploration.
  Account for splits and consider doglegs. The host accepts component poses
  and reroutes independently. The predicted path itself has no guaranteed
  influence on the final traces. The separate supply trial can stage real
  copper on an idle inner sheet or replace a specifically authorized
  duplicate with supply copper plus through vias. It retains the original
  layout and its rules. Only accept the copy after a native refill,
  inspection of its new landings and return paths, and electrical recheck.
* Preserve ordinary and balanced edits alongside a guarded candidate.
  Reserve sensitive nets. Estimate source expansion relative to available
  space and use reciprocal charge checks. A post-observation fallback can
  instead offer return widths without claiming a charge forecast.
* Run a common-pitch DC pass on every saved routed family and its eligible
  children with --copper-preview. Check loss, maximum drop, effective
  current concentration and alternate fill unions. Preserve at least one
  representative of each family, the baseline, unresolved DC alternatives
  and guarded candidates. This list schedules work. The benchmark always
  evaluates the complete eligible set to detect missed opportunities.
* On refined data, retain all candidates, form a conservative frontier and
  explain an inspection candidate and alternatives using separated bands.
  Score the largest family rank first and total rank second. This is a
  presentation default. An overlapping interval does not establish equality.
  A separate DC comparison on two pitches can still be useful when a
  charge or magnetic failure blocks the whole decision.
* Expand the blind panel to four genuine four-layer boards of different
  sizes plus a two-layer switching control, two seeds each. The screen
  deliberately excludes earlier circuit identities. Atten and Radio share
  a source project. Model training exposure is unknown.

## Comparison contract

The first author session generates poses from a neutral reset. Compare
those poses directly with the older and newer fitted alternatives. Reuse
a route only when the route inputs are identical. A second author session
sees a shared fitted route and native diagnostics, without referee fields.
The deterministic revisions need measured fit losses. Do not interpret a
shared retry as an unaided end-to-end run. Model sampling varies even
when the router seed is held fixed.

For saved, independently eligible parents, use the same R19 combined and
balanced opportunities on the fitted, second-author and old evolved
placements. R20 includes those plus the new evolution and guarded option.
Alias physical duplicates before voting. Equal role comparisons and the
same-author copper comparisons control for unequal menu sizes. A best
available axis is a retrospective bound, not an automatic decision. In
particular, retaining the earlier menu protects available choices by
construction. It cannot demonstrate better autonomous selection.

The primary generation wheels were frozen separately. The old reviewer is
0.17.3. The R20 planner and scheduler are 0.18.0 with wheel SHA-256
`01db8ae60a8bc4ded8adceebc2c746b645476137d5cb002ccd4da01a602fc300`.
The primary copper generator is 0.18.0 with SHA-256
`9c1c740ad6f531654e42a20d8c3a7c934cf6fa691f3a16cb8511d67c54cec927`.
The same version labels refer to different development snapshots. The
registration hashes and recorded route equality are authoritative.
The plane reassignment used 0.18.3, the return fallback 0.18.4.
The packaged 0.18.5 includes both and the short-open diagnostic.
The entire fresh model experiment was not repeated after these changes.

## Replay and evidence

Use the enrolled corpus, permissions and independent native environment
from the linked protocols. Public receipts omit absolute paths, local
copies of source projects, prompts containing local coordinates and
private solver packets. These tables support an audit without distributing
the CAD projects. Full numerical reproduction requires the same input files,
builds and route environment.

* Run schedule20.py with the bound portfolio folder, an empty decision
  folder and the wheel. Use --control with the old wheel. Run assess20.py
  after independent scoring. Compare artifact and source hashes before
  interpreting the preview. The DC direction check uses PEEC intervals.
  The separate copper tables require multiple methods and may withhold
  comparisons that a PEEC-only screen can address.
* For the supplementary sheet study use supply20.py with the run root,
  treatment wheel and board. Use --isolated-hole-study only on the audited
  alternate native cohort. The trial uses the declared supply stimulus,
  not an inferred switching or RF net. Pass the resulting file lists to
  the independent queue. Run planes20.py on the two study folders and use
  sheet20.py for physical layer drawings. The line-driver and diagnostic
  modem grids differ. Compare within each board and study only.
* Separate supplemental tests cover the original placement timeouts,
  open repair, isolated mounting holes, alternate finite-volume grids,
  plane reassignment and guarded return widths. None replaces a primary
  failure or adds a new unseen circuit.

## Release checks

1,100 review tests and 13 subtests passed. The isolated skill archive
executed the preview on saved physical boards and the saved-report handoff
with site packages disabled. Field solving needs NumPy, SciPy and Shapely.
Native refill, independent DRC and the research solver are separate.
The skill ZIP SHA-256 is
`e7eea8e13f229946093b406ec91e4470de58c5f9f09c622b6f0fce7495c3ba21`.
