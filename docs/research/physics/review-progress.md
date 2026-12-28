# Haslam Review development

Start with [R8](review-r8.md) for the current offline workflow, the
matched editing and placement studies, and independent field checks.
See [R7](review-r7.md) for the original routed starting set.

## Keep review work focused

At major milestones and roughly every 45 minutes of active development,
step back and ask what a first-time agent can do better with the kit.

* Can it get a feasible, measurable improvement from the same board with
  less time, fewer tokens and minimal installation?
* Which comparison against unaided work and human layouts supports that?
  Account for rejected edits, worse rails and unmeasured effects.
* Which missing input or failure most often prevents a useful decision?
  Give independent checks to parallel workers where that helps. Defer
  side investigations that cannot change a recommendation.

Keep exact edits and measurement in the program. Give the model one useful
next step, what it costs, missing evidence and access to the alternatives.

## R1.1 — Saved copper

Active checkout is main-delivery on review/standalone-physics, based on
190d1e92. Follow pcb-review-skill.md. No publishing or privacy changes.
The hourly task continues through R5. Keep other worktrees intact.

Added haslam.review.fills.read_saved_copper and six focused tests.
Validated on copied USB, battery and solar boards against native KiCad
LoadBoard and SHAPE_POLY_SET.Unfracture without refill. Compared zone UUID,
layer, net and physical area. All 56 zone-layer keys and nets matched.
The 16 filled rows differed by at most 0.00000167 mm². All 40 solar rows
were empty in both readers. Standalone reads with subprocesses and network
blocked took 23, 10 and 69 ms respectively in one warm run. This tests
saved geometry only. Neither area equality nor a board hash proves freshness.
The first implementation parses a second tree. Profile memory on larger
boards before optimizing. Validate spatial differences and footprint zones,
and detect stale fills across edits before trusting contact graphs.

Next implement the shared read-only snapshot with pad shapes, holes, via
spans, track arcs, copper thickness and contact connectivity. Feed
physics.width.physics_net directly. Use explicit evidence for missing
coverage and provide a useful first command with comparison against a
baseline. Verify on analytically known and real circuits. Preserve the
existing full workflow. Earlier Linux sessions use ~/.cache/h19 on Ubuntu.
Reusable functions.exec keys include ws21, env352, r1test and r1audit.
Release346 completed with USB and battery independent checks and reselection,
three mesh-sensitive alternatives unranked. Collect outstanding release351
session 61601 and release343 session 73383 once. PR 362 already merged.

## R1.2 — Offline DC

Added the standalone snapshot, connectivity, DC current field, drop, loss,
comparison, refinement and unit-resistance CLI. See [instructions and paired
results](review-dc.md). 158 tests passed. The 16-board measurements and native
DRC JSON are under the Ubuntu cache review1 directory. Helper keys r1b,
r1final and r1paired use that directory. Earlier release351 and release343
were still active. Avoid duplicate jobs.

Remaining R1 work includes stale geometry detection across edits, coverage for
unknown geometry and fixture-level evidence for arbitrary multilayer stacks
and partial pours. Keep saved fills conditional. Continue R2 packaging after
these checks. The new standalone command has no capability to refill a board.

## R1.3 — Reused pours across edits

Comparisons now withhold affected solves on unchanged islands after input edits,
including foreign-net strokes and rule changes. This is conservative evidence
of possible stale copper. The same-file case and removing one track from each
of 16 disposable real boards identified the expected 44 affected board/net
pairs, with no flags on unchanged controls. The 160-test suite passed, including
blind vias and cross-net edits. Reran the paired offline benchmark after
removing the link to stage.spread and fixing interleaved CLI options. All 16
boards matched the preceding standalone numerical and connectivity records
exactly. Helpers r1edit, r1verify and r1final use the Ubuntu review1 directory.

All outstanding earlier sessions collected. Release351 passed three USB and
six battery layouts, independent checks and reselections. Three battery
alternatives still have mesh-sensitive metrics. Release343 solar finished in
6298 s wall time in the work ledger with 6310536 KiB peak RSS. Its output
matched the held checkpoint. Independent DRC found one open and one starved
thermal, so that diagnostic remains unsuitable for manufacturing.

Next focus on R2 lightweight packaging with an isolated install and offline
import tests. Retain remaining R1 follow-ups for explicit refill provenance,
footprint zones, per-stroke attribution, and a neutral snapshot format.

## R2.1 — Offline wheel and review skill

Added tools/review/build_wheel.py, an independent dependency manifest, isolated
install verifier and plugins/haslam/skills/review-pcb. The build stages a
selected subset of shared sources under haslam_review. A fresh Ubuntu Python
3.12.3 client environment was provisioned entirely from cached packages with
uv offline. Builder used setuptools 84.2.1. Client used numpy 2.5.5, scipy
1.18.1, shapely 2.2.0. Two builds produced byte-identical wheels, 212851 bytes,
SHA256 e85ad5560039c551d8d4481e174499f15e2b3cf750d298cab566cd54fab159e6.
The wheel size excludes dependencies. Client environment occupied 182 MiB.
No publishing. Local Ubuntu artifacts in ~/.cache/h19/review2/dist.

An isolated interpreter with no external executables, blocked subprocess
and network calls, no full haslam, pcbnew, numba, optuna or OR-Tools matched
the previous 16 connectivity reports, 153 DC paths and all three withheld
paths. Also ran USB with custom rules. A fresh CLI process solving and
refining one solar2 path took 0.36, 0.39 and 0.36 seconds. No web downloads
or native executable trial yet. Helper keys r2start, r2build and r2check.

Next R2 steps include a compact decision summary with retrievable evidence,
performance comparison with a standalone executable if available, and clean
cross-platform tests. Add wheel parity to regular regression coverage as the
review surface expands. Continue R3 models and probes under the same contract.

## R2.2 — Compact findings and evidence

The CLI and skill now support --summary, --limit 0 and --evidence ID on a
fresh solve or a saved full JSON report via --report. Replay avoids importing
the geometry solver. IDs group by physical subject. The header includes
board and load hashes, solver version and assumptions. Reports retain all
measurements and flag withdrawn or uncertain comparisons.

Built and installed the 215522-byte 0.1.1 wheel locally in review2/compact.
Across all 16 real boards with full fields requested, the 156 loaded results
including three withheld cases matched prior evidence and were individually
retrievable. Combined JSON lengths in this test were 57585850 characters for
field reports and 37908 for five-row views. This compares different output
detail levels, not runtime speed or model tokens. Replaying the small solar
example took 0.02 s. Passed 162 regression tests with 11 existing warnings.
Helper r2smoke covers the saved comparisons. Continue R2 portability tests
and R3 physics. No publication or further M20 runs needed.

## R3.1 — Track attribution

Opt-in --tracks integrates DC FEM element watts over each track's exclusive
area and keeps shared metal and pours in a separate bucket. Compact views
locate the largest exclusive contributor, including its layer, width, UUID,
lock and endpoints. This is not a forecast of recoverable watts. Analytical
overlap and pour fixtures and the broader suite passed 164 tests. Local
wheel 0.1.2 in review2/tracks matched the existing 153 solved paths and
three withheld cases from 16 real boards. The 1119 track rows, residual
copper and via barrels reproduced terminal power within 1.8e-8 relative.
Isolated install check with --tracks completed in 10.67 s. Helpers r3suite,
r3wheel and r3parity. No publication.

Next test a measured width probe on eligible unlocked tracks. Guard against
unknown custom clearances, controlled impedance, intentional steps and
stale pours. Keep effectiveness separate from feasibility and expose lost
coverage. Continue with thermal and return-path checks in the R3 plan.

## R3.2 — Measured track widening

The local 0.1.3 wheel provides repeatable --probe-width-mm experiments.
All 167 regressions passed. The installed wheel with subprocesses and network
blocked reproduced all original trial measurements across 16 boards in 43.57 s,
202296 KiB peak RSS. Of 612 width requests, 352 had no eligible stroke,
242 reduced loss on both meshes with non-overlapping ranges, 12 overlapped
and six were flagged for nonphysical increases. Independent native replay
of the largest predicted reductions and four direction reversals is in
review1/native-probes. See review-dc.md for details. The final verification
script separates original and edited copies, retested on linear. Helpers
r3wsuite, r3wbuild, r3wcheck, preport. Keep native tooling outside the wheel.

Next address thermals and return continuity with explicit boundary conditions
and coverage. Keep RF/intent screening and offset route alternatives in the
probe backlog. Do not treat a DC trial as permission to change geometry.

## R3.3 — Conditional thermal spreading

Local wheel 0.1.4 (220850 bytes) passed the offline replay using the
reference film for 16 saved boards. See review-dc.md for results and limits.
All 169 targeted tests passed, including a closed-form fin, current scaling,
thermal comparison and width trial. Helpers r3thermsuite, r3tbuild,
thermalcheck. Reference data review1/heat-ref and review2/heat-out.
Next address return continuity with explicit signal and reference intent,
including uncertainty over saved pours and layer transitions.

## R3–R5 — Local review candidate

The [acceptance report](review-acceptance.md) records the final installed
wheel, 26-board reference, independent DRC, matched policies, analytical
frontier checks and open limitations. The editor skill now documents
neutral inputs, role suggestions, reference and loop requests, guarded
one-sided widening and parallel vias, exact snapshot reuse and comparison
on explicitly selected axes. Saved pours remain conditional. No publication.
Local Ubuntu artifacts are under accept26, review2/final11 and
review2/isolated11. Helpers suite11, real11, drc9 and survey9 reproduce the runs
with the corresponding fixture directories. A native refill assertion
requires independent provenance. Never infer one from unchanged islands.
Blind editor choices prompted a second iteration. The summary identifies
the highest-loss blocked stroke, and evidence gives the individual reasons.

## R6

[Placement search and paired trials](review-r6.md) extend the skill with
rotations, joint moves, pre-route alternatives, compact action messages
and a measured archive with explicit uncertainty.

## R7 planning

The [Astra 6.3 roadmap](review-r7-plan.md) separates whole-board authoring
from shared-draft editing and specifies the comparison against unassisted
and human layouts. Replay the R6 electrical diagnostic with
`python tools/review/audit_r6.py PATH/TO/R6-boards.zip`.

## R7 and R8

The [144-session R7 study](review-r7.md) tested placement and authoring.
The [R8 plan](review-r8-plan.md) separates circuit interpretation, placement,
precision editing and comparison. See the [R8 results](review-r8.md),
[replay instructions](../../../tools/review/campaign/R8.md) and
[independent DC audit](../../../tools/review/campaign/fv8-results.md).
The [review skill](../../../plugins/haslam/skills/review-pcb/SKILL.md)
and [standalone reviewer](../../../tools/review/README.md) are the
user-facing entry points.
