<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Continue from a model's first edit

The author and the deterministic planner should be able to respond to
each other's copper. The control run stays on the original input. This
pilot checks which geometry the next pass can legitimately start from,
and whether an apparent improvement really builds on a model proposal.

## Replay

Use a trusted, released campaign start and the matching first ordinary
attempt. The helper consumes recorded receipts. It runs offline from the
full source checkout with no editor, model or service requests.

```sh
export PYTHONPATH=haslam/src:tools/review/campaign:tools/review/campaign/r9
python tools/review/campaign/r10/copper/continuation.py \
  starts/CASE ordinary/CASE handoff/CASE
```

The start has a board, rule sidecars, loads, `geometry.json` and
`r9.json`. The first attempt has its translated `request.json`, the
original `shown.json`, `outcome.json` and any saved candidate with
sidecars. Keep the workspace local. Do not point this at a prospective
case, a human board or the referee's answer.

- Bind each submitted track to its opaque symbol. Verify the original
  and saved hashes, rule files, native selection and edit receipt. A
  clean, exact first revision becomes the common source for a new
  reviewer report and a fresh model geometry file. Retain the revision
  and the original control separately.
- If native DRC or incomplete routing rejected an exactly realized
  proposal, return to the input and combine `--edit` with `--assist`.
  Keep the designer's projection separate. Block operations that repeat
  the same rejected physical edit, including width aliases. Leave
  independent automatic alternatives visible if no projected edit passes.
  Missing or stale evidence never admits the saved candidate.
- Stage each edit offline into its own temporary directory. The resulting
  plan contains IDs, origins, explicit reasons for screening failures and
  hashes tying both possible next authors to the same source. A staged
  edit still needs native refill, DRC, policy checks and measurement.

Only the regenerated `geometry.json` is a potential model input. Retain
`trackids.json`, `review.json` and `lineage.json` locally. Validate every
subsequent attempt with its own receipt against the source it actually
edited. A genuine child of a projection retains the linked parent's
exact widths, track and drill multiplicities and ordered pour requests.
Other combinations can borrow corridors and omit requested edits. Added
copper can still change effective fills in either case.

## Development checks

The 15 common development starts span eight circuit families and include
three switching cases. Eleven first submissions had clean native results
and current edit receipts. Four had clearance errors. The latter all had
a projected edit and a later operation-preserving alternative. In the
released Fan example, the earlier combination in slot 5 reused some
corridors. Slot 31 retained the projection. The compact handle now
identifies slot 31 without reordering the menu.

All 239 requests staged offline against the common input for each
continuation. The 11 admitted first revisions accounted for 159 children.
The other four cases had four projections, four verified supersets, one
corridor-based combination and 71 independent controls. The median CPU
time per case was 10.84 s for review and 2.49 s for the complete offline
staging check. No model tokens were consumed by the replay.

For a diagnostic shortlist, retain the first three IDs, any compact
or reference handle, and the verified projection child when present.
Compare each clipped candidate to the model's native-picked revision
at 0.25 mm. Each metric can favor a different candidate. The lowest
available DC loss in that set improved on 9 of 11 clean parents and
all four fallback cases. Worst drop improved on 6 of 11 clean parents
and all four fallbacks. Shared resistive transfer magnitude improved
on only four of eight applicable cases. On the four rejected first
edits, the verified child always lowered projected DC loss relative to
the projection, but only one child improved on the native choice. Keep
the independent controls. These are availability diagnostics from
known development data. They do not measure automatic selection quality.

## Three saved native pilots

For three admitted first revisions, a separate editor pass had already
refilled one generated augmentation and returned a clear result with
zero opens. All three have matching saved hashes and exact additive edit
receipts. The two Loadbank edits were reproduced exactly by the opt-in
layer search. The rest of this pilot uses provisional screening.

The figures below use the same reviewer on actual refilled geometry.
The operating probes and signed receiver orientation are kept constant.
Each table entry uses the finest tested pitch of 0.125 mm. Lower DC
loss held at 0.5 and 0.25 mm too.

| Board and seed | First DC µW | Model choice µW | Augmented first µW | Model vs augmented mutual pH |
|---|---:|---:|---:|---:|
| Bridge 6311 | 9.970 | 7.394 | 6.285 | 1.018 vs 1.050 |
| Loadbank 2749 | 57.345 | 45.951 | 43.036 | 4.112 vs 3.901 |
| Loadbank 6311 | 55.007 | 43.210 | 41.551 | 3.369 vs 3.542 |

Bridge's receiver has no shared conducting leg with its drive.
The Loadbank signed common transfer fell from 0.637 to 0.470 µΩ and
from 0.647 to 0.456 µΩ compared with the respective chosen revisions.
However, both trials used about 230 mm² of the previous back ground
sheet and added 26 or 24 through drills. Coupling worsened nominally in
two cases. Its changes can be smaller than the difference between grids.
The old independent Bridge control also had lower DC loss than this
augmentation. Keep these trade-offs visible. This small development
sample cannot establish a general win rate, measured emissions, a
production stack qualification or an independent field validation.

## Exact reuse in the optional layer search

The contacts for a net's layer pairs share one fixed mesh, active set
and reserved board until the planner inserts a drill. Reuse spatial
indexes, sheet unions and identical clearance queries only inside this
scope. On the two four-layer examples, the four rail sweeps each
retained all 144 candidate records, including ordering, barycentric
weights, dimensions and resistance. Median CPU speedups on five
interleaved runs per rail were 1.57×, 1.62×, 1.92× and 1.83× for
collection alone. The full layer proposal also needs a sheet solve,
guard checks and repricing. The default review does no layer search.

## Refilled draft controls

In the development replay of the four first assisted drawings, the first
review built its copper options before computing solder-land checks.
Moving those checks earlier restored forecasts on all seven eligible
options. Preserve missing forecasts in the older frozen runs.

A separate comparison of each saved geometry against itself exposed a
signed reversal on Filterpair. The observed rail difference was about
10⁻¹⁸ V. On four grids, deleting a particular ideal pad disconnected
the observation branch from every current source. The same held for
the specified shared-return drive. A sign or voltage threshold would
also erase real weak transfer. Instead, compress connected components
of the free-vertex graph for reachability only. Deleting one ideal
electrode still separates precisely the same components. A low-link
traversal finds passive branches with that sole boundary. Subtract its
potential. The remaining branch has zero boundary potential, zero
source and hence zero sheet and barrel energy. Uniqueness gives zero
relative potential at every branch node. The raw and restored fields
must both pass the existing current-residual check. AC excitations and
thermal paths retain their full models.

The topology-only replay retained the 35 ordered automatic and 41
combined edit proposals. Offline staging reproduced all 32 selected
receipts. Both copies of Filterpair now remain on the equal-geometry
frontier at 0.5 and 0.25 mm and with 0.125 mm refinement. Shared DC
transfer is exactly zero while magnetic mutual remains +0.419, +0.438
and +0.441 pH. The three other decisions were unchanged. Split's real
56.0 and 57.2 nΩ transfer at the first two pitches survived. All four
unfilled controls remained unresolved. These are identity and stale-fill
controls only. They do not establish superiority or native acceptance
of a new candidate.

For 51 net and pitch combinations with unloaded pads, the median
topology check took 1.10 ms and the slowest took 9.54 ms. Summing
per-case median CPU times gave 2.1% of the warm full DC solve time
(seven topology checks and three solves per case). The focused test
file checks 144 seeded graphs against independent vertex deletion and
both driven and idle branches on physical fixture geometry.

## Power contacts and sense taps

A tap can be equipotential in the ideal-land model while a small
electrode inside the same land sees a considerable drop. Use the same
declared `sense`, `contacts` and load cases for every trial.

The taper search recovers signed face currents from the sheet assembly.
It spreads the electrode exits and adds overlapping same-face paths,
sized from the original load-weighted RMS current density. It reserves
the unloaded branch and checks its complete ideal-electrode witness after
clipping. A parallel contact and its access arms are kept together.
The search compares new sheet and barrel losses over all affected
conductors including displaced planes, tracks and drills.

Four ordinary taper trials across the two released monitor starts
passed native refill and independent qualification. At the wider setting
the independent DC scores fell from 9.186 to 8.263 mW and from 11.306
to 10.067 mW. Both ideal unloaded taps stayed at zero. The first
start's positive offset with the centered half-size contact, at
0.125 mm pitch and 2 A, rose from 28.53 to 62.77 µV on the preview.
Reserving each original land plus its largest boundary displacement
over the user-supplied windows yielded 28.67 µV at 8.428 mW, compared
with the same preview's input of 8.836 mW. The second start yielded
29.62 µV versus 29.46 µV at 10.197 versus 10.781 mW. The milder
offset comes at some cost in current concentration. These setback
numbers are projected at one pitch. Keep the independent results and
the contact study separate.

Tests in `test_review_r10copper_taper.py` include shifted contact windows,
permission checks, loaded and ideal branch voltages, signed offsets,
measurement of every changed rail and staging on a separate copy.

## Paired returns and reciprocal trim

Use the declared `return_trials` workflow in the skill's copper
reference. The source and receiver share at least one measured conductor
with a saved outer sheet. A conventional automatic child provides feed
copper. The other face can carry a broad second sheet or one localized
to the two terminal paths. The trial checks all affected terminals,
proposed through contacts, unloaded taps and any displaced planes. A
compact hull requires separate permission. Even a hull-constrained
addition can substantially increase switched area. Keep the variant
without these additions and recheck charge, relief and continuity.

The first public pilot reused 16 released starts over eight families.
Two face options per board plus separate compact controls produced 36
projections passing offline preflight. Two meshes at 0.5 and 0.25 mm
gave lower DC loss than input for all 36. Compared with the input,
32 showed lower absolute shared transfer across separated intervals
and 26 showed lower absolute mutual inductance. Four had higher mutual
and six overlapped. The profiled median per board was 7.14 CPU seconds,
including preview checks. Timing excludes the independent mesh replay
and the additional reciprocal option below.

The second pilot took the lowest absolute shared transfer among the
paired trials at the first pitch. The signed reciprocal derivative
identifies regions to trim from proposed pours. Rebuilding the clipped
sheet on both meshes gave a separated transfer reduction over that
parent on ten starts, an increase on two and overlap on four. Mutual
inductance worsened on three. The trim preserves the other options.

Twelve starts had a qualifying archived unassisted alternative. Counting
the best available estimate on each axis separately, the paired menu
with trim offered lower DC loss on nine, lower absolute shared transfer
on seven and lower absolute mutual on four. Six mutual comparisons
overlapped. The first paired menu without trim had three lower shared
transfer results. Some archived unassisted edits directly altered compact
strokes that the paired search must leave in place. These counts measure
which alternatives the software can offer on released inputs.
The new geometry used predicted fill throughout. Native refill, DRC and
independent field checks remain necessary.
