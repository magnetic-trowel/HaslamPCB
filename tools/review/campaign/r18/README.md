<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# R18 · Joint placement and copper experiments

[Enrollment](ENROLLMENT.md) · [Author protocol](runner.md) · [Offline instructions](../../../../plugins/haslam/skills/review-pcb/references/first.md)

## Frozen software and tests

R17 uses 0.15.2. R18 uses 0.16.0. The treatment wheel SHA-256 is
`8c3714b5a5dc2f9310218e060a5ad2142283f51430fce04e71d10c87bfd10d98`.
The skill zip is `9c91e36e2a60dae31747d6e87b421f0fe1ab8c5972b81a3faaeb69be2bf62781`.
The portable suite passed 1,067 tests and 13 subtests. Planning was
tuned on the prior R17 drafts. First, sample usable space on projected
branches and offer a local mutation per field. Second, identify movable
blockers in the expansion corridor and give a current-density-driven
step an explicit slot. Freeze before launching the new panel. The
treatment has no knowledge of circuit names, corpus identities or
benchmark seed values.

## Five changes

1. [Joint placement and copper](../../../../haslam/src/haslam/review/joint_search.py).
   For a complete temporary trace, clip transverse cuts against board
   edges, keepouts, transformed foreign contacts and neighboring trial
   traces on the relevant face. Sample at a spacing no larger than one
   nominal width. Use the connected interval containing the centerline.
   Limit spread at each end by a 45-degree envelope and integrate length
   over available width. This admits one-sided widening. It estimates
   squares, ignoring current imbalance between tree branches. Uncovered,
   plane and changed-count branches get neutral growth credit. Preserve
   separate exit penalties. A real host route, edit and refill are still
   required. The experiment applies actual copper optimization again
   after both R17 and R18 placement revisions.
2. [Physics-directed mutation](../../../../haslam/src/haslam/review/evolution.py).
   Density and loss use solved parent rails. At each generation the
   search considers endpoints and nearby movable blockers. It estimates
   effects of local translations and rotations across all loaded legs.
   The provisional heat model uses declared sources. No steady current
   estimate proves RF behavior. Up to five new local proposals per
   generation receive projected route checks. Both editions get three
   generations and one final reroute. These are matched opportunities,
   not identical CPU costs.
3. Include ordered drive and receiver pads, sensitive nets and heater
   contacts as possible mutation targets. Offer moves using geometry,
   unsigned and signed magnetic projections, exposure and heat. Prioritize
   projected routing access, then ordinal ranks per family. A candidate
   may increase the old direct span cost. Keep the parent.
4. [Matched direction hints](../../../../haslam/src/haslam/review/selection.py).
   Both ends of each nonnegative magnetic range must move together on
   all available passes. Signed transfer needs stable nonzero polarity.
   Do not rank held reports. The prospective test uses the saved R18
   revision versus fit on the same grids. A hint only orders follow-up
   checks. Compare it separately with independent non-overlap.
5. The same module schedules portfolio inspection. On a complete saved
   comparison use each candidate's count of distinctly better choices
   per observation, grouped into families to avoid counting many taps as
   many unrelated physical objectives. Expand support with refined
   ranges when available. Minimize worst family count, then sum, prefer
   the baseline on ties and resolve remaining ties by file identity.
   Include specialists that improve a rank and retain the underlying
   alternatives. Hints have no influence on this order. This does not
   certify a winner or replace a user's specifications.

## Controls and scoring

The initial author call is shared. The second experiment revises the
same R17 draft using unaided Astra, R17 or R18. Astra receives native
feedback and the shared drawing. R17 and R18 each have one optional
combined and one balanced copper edit on their own revised drawing.
These are additional opportunities beyond a literal Astra reroute.
Keep the following views separate.

* `separate.csv` uses one assigned placement attempt per method per phase.
* `menus.csv` compares physical opportunity on the draft, revision and
  two copper copies for each software version. The best per-axis
  drawing can differ. Never interpret the minima as one layout.
* `leaders-all.csv` includes all eligible revisions, edits, the shared
  parent and qualifying published controls on matched grids.
* `selection.csv` compares a real first inspection from the prospective
  combined menu with the original and alternative controls. The selector
  can inspect old and new candidates. It has no access to referee scores.
  Distinct physical offers only. Holds and missing decisions stay visible.
* `selector.csv` is the separate, smaller offline pair experiment.
  Preserve isolated confirmations, unresolved references and reversals.
* Each decision is conditional on the imposed scenarios and geometry.
  Thermal rise is a board-level calculation. Coupling and charge
  proxies do not measure emissions or susceptibility on operating hardware.

Use the R17 paths with r18 added to the campaign Python path. Preserve
the original sidecars, native and numerical records. Use the independent
reader for --evidence. Run analysis in a new directory. Co-grade
independent-pooled-* before comparing across unequal grid supports.

```sh
python replay18.py "$root/runner/runs" "$R18_CLI" "$out/replay.csv"
python results18.py "$root" "$out" primary
python results18.py "$root" "$out" gallery
python local18.py "$root" "$work" --evidence
python local18.py "$root" "$work"
python local18.py "$root" "$work" --grade "$out/selector.csv"
python cross18.py "$root" "$out"
python cross18.py "$root" "$out" --queue
python plot18.py "$root/grade" "$out"
python hero18.py "$root/grade" "$out/direct"
python gallery18.py "$out"
```
