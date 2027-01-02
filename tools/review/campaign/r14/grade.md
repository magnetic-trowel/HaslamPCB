<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# R14 independent decisions

Use the R13 referee snapshot at `7bda693f` with a predeclared identity
check and a resource guard. Install the [exact line-set audit](../r13/grade_identity.py)
in a fresh copy of R10 before freezing the plan. Its native module
must hash to `48c7304ffda1f9940eb4cd105c9f3509b48a0bc9366dae4ef5755b76adfaebe6`.
A courtyard reconstructed differently after line reordering can pass
the parts comparison **only** on identical local line records and
complete identity of the remaining contract. The physical checker
still examines the real board, including its actual derived courtyard.
This does not waive clearance, assembly or access issues.

Run `python grade_install.py "$ref/plan12.py"` on a private copy of the
R12 modules before freezing the plan. The default 0.20 mm pitch
would exceed the original 6144 MiB resource guard on Chime's four
layers. The unmodified planner asserts that all eight boards must
fit both nominal grids, aborting the *entire* study. The installer
keeps unavailable pitches missing from the nominal grade, allows only
the original admissible ladder for paired results and still refuses
a board with fewer than two eligible pitches. The frozen field plan
SHA-256 for this run was
`b35aafdcc5015cd2a88920e8811432ad1d9d4a5e351363df1136ca5524f75ac3`.
This is the SHA-256 of all bytes of plan/fieldplan.json, including its
own checksum member. Each binding.json pins it as fieldplan_sha256.
The canonical digest of the decoded payload excluding that member is
`837b378627a07f63628155ae286385937b75bde2b7487899cad20c7f6745db88`.
That digest appears as sha256 inside the plan and as fieldplan in the
judgment, geometry and field headers. It is distinct from the executable
program digest. `grade_plan_check.py WORK` verifies these bindings for
each sealed cohort, including host placement and added-plane controls.

## Inputs and scoring

All eight circuits and three starts are included. Input pin SHA-256 is
`f65ec62c892b20b5c7cdf9a911d54584ca4d23d7fa28203fe47f280a3da6d1fe`.
The R13 control planner wheel digest is pinned in [grade14.py](grade14.py).
Record the tested wheel digest independently. The raw drawing and both
assisted attempts consume one slot each per circuit/start/round. No
substitution after observing grades. Human copper is a repeated
as-saved reference. Repeated layouts and human references do not count
as independent observations. Mechanical access, complete routing,
actual electrical pad continuity, original and refilled DRC, fixed
copper and project rules remain mandatory. No open candidate can be
a physics winner. Carry missing attempts in yield denominators.

Follow the [R13 reproduction steps](../r13/grade-replay.md), replacing
the pins digest and input directories, using `sources14.json` and
`grade14.py` with `--digest SHA256` on export. Use distinct output
directories for rounds, interventions and human-only probes. Reuse
per-artifact numerical packets only via the referee's native checks.
Grid selection depends on topology and the set of eligible designs,
so repeat it on a combined group even when all probe jobs were cached.
Never mix results from unmatched grids into a direction comparison.

## Separate thermal coverage

Keep the original referee score. Run the [area-balanced replay](../r12/referee/HEAT12.md)
and [passive split](../r12/referee/SUPPLEMENTS.md) on *all* eligible
terminal packets. Require the exact original PCB, mesh and scenario
stamps. Reconcile heat, terminal power, area, solver residual and
contact support before reporting any value. Compare the union of
area-weighted and equal-contact sensitivity values at two shared
pitches. Report resolution spread and contact spread separately.
A single mesh, failed heat balance, disconnected active fragment,
ambiguous coupling, omitted source, or missing original terminal
never supplies a comparative interval. No upgrade of the primary
thermal or Pareto result. Exclusions stay visible. No exposure proxy
can establish EMC compliance. No predicted board temperature is a
junction temperature.

## Portable check

Use a separate process with the reviewed package and run
`python grade_portable.py RUN portable.json --workers 2` on a sealed
run after the native checks. A single artifact shared by multiple
arms is evaluated once. This reads the declared DC loads and package
watts, with no PWM excitation on these inputs. It evaluates the
ordinary portable conforming sheet FEM, without importing referee
implementations. It checks both board area and conservation at two
requested electrical pitches of 0.25 and 0.125 mm, and reports the
actual thermal spacing, mesh fingerprints, worker high-water RSS,
solver residual and wall time. The outcome never feeds the assay.

Before examining any new submissions the old and new versions were
replayed on 17 held R13 layouts from Flyup, Touch, Humidity and Serial.
The prior 16 supported pairs were unchanged in every returned field.
Serial previously exceeded the node cap. It returned 28.628 and
28.739 K rise at 1.777 and 0.889 mm regular spacing with preserved
material contours and unchanged electrical pitches. Maximum worker
RSS across all trials was 741428 KiB. This is a memory coverage
improvement only. No speed advantage was demonstrated.

## Reproduce the staged assessment

Run the registry and numerical tools under a separate interpreter with
the frozen referee paths and native KiCad, as for R13. `work` holds
`plan`, `ref12`, `ref10` and the exact-line installer output in
`lines2`. Put `lines2` ahead of `ref10` on the module path.
Only the portable check imports the software under test. The temporary
paths in receipts and manifests are local and should not be published.

```bash
digest=ed3fb81f18f763dbc0ceaead3b2ba751e81fe3cdb961f1f1fb447e61d5d03dfa
python "$campaign/grade_gates.py" "$work" "$work/../runner/runs" "$digest"
python "$campaign/grade_queue.py" "$work" first-gain --board gain
python "$campaign/grade_queue.py" "$work" second-gain --board gain --second
python "$campaign/grade_queue.py" "$work" both-gain --board gain --both \
    --reuse "$work/first-gain" --reuse "$work/second-gain"
python "$campaign/grade_heat.py" "$work" both-gain --workers 2
python "$campaign/grade_evidence.py" ranges.csv "$work/both-gain"
```

Repeat for all circuits. `grade_gates.py` may run on each completed batch.
It emits a private `gates.csv` for native-qualified routing controls.
This lists only submitted designs. Use the scheduled slots tables from
the completed first and second rounds for yield. First, second, and
combined studies make independent topology-only grid selections. Use
the combined study when comparing a retry against the initial route.
Adding a candidate can eliminate paired support. Never splice the first
member of a pair from one cohort to the second from another.

For a separate copper study invoke `grade_queue.py` with an output
name beginning with `edit-` and `--intervention FILE`. FILE is a JSON
array with board, seed, parent_arm, parent_sha256, arm, file and sha256
for each proposal. The file must be an absolute local path, with
unchanged sidecars copied from a strict parent. Controls and human
references are bound automatically. Submit a separate file for each
different parent within a board and seed. To check additional
deterministic starts, use names beginning with `independent-` and
`--automatic FILE`, omitting the parent fields. Neither replay alters
the planned blank-layout denominator.

The ranges file keeps primary model values separate from additional
readings. For example, if cut-face finite volumes cannot resolve one
plated wall, the frozen decision is unresolved even when two PEEC
grids succeeded. The `supplement-only` rows read both matched terminal
packets directly, require two distinct meshes, and must reproduce the
ordinary electrical values exactly whenever both methods are available.
There is no direction, confidence or Pareto credit for these rows.
The geometric, thermal and electrical support flags must still be read
alongside the numbers.

Two independent FV diagnostic commands take RUN PLAN BOARD. The
[near-grid replay](grade_fv.py) retains the finest requested pitch and
moves the second lattice closer to that pitch. The [active-grid replay](grade_fv_active.py)
keeps both lattice phases, contact models, passivity checks and overlay
replays on separate 0.15 and 0.125 mm grids. Instead of assuming that
every layer covers the full outline, this requests fixed pitches and
uses the original solver's active-cell refusal at each solve. Dense
multilayer copper can remain unresolved. Neither sensitivity replaces
the reference or contributes direction credit. Do not silently discard
failed contacts or compute a total from a subset of nets.

## Replaying the queue

The original, retry and combined cohorts always use the frozen selector
and original solver. The secondary queue starts only after native receipts
exist. Run `grade_fleet.py WORK --slots 11` in the same Linux environment
as the referee. The process locks WORK/fleet-manager, counts concurrent queue
workers, and interleaves common-parent edits, additional starts, additional
parents and feedback revisions in that order. Native grading runs separately
with `grade_queue.py ... --until native`. The supplementary scheduler
does not create nominations or change submitted files. WORK/hold-secondary
temporarily stops new supplementary launches and WORK/no-more-edits stops
the queue after draining. Report workloads per cohort, including waits and
failed attempts. Concurrent worker seconds cannot be added as elapsed time.
WORK/fleet-slots may lower the process slot ceiling. A large blocked board
does not prevent smaller ones from using available lanes. The campaign
started with eleven reserved slots and subsequently allowed up to fourteen
as the native routing jobs released CPU. Existing studies were not restarted.

Where the original versus human pair lacks two pitches, do not combine
unlike resolutions. `grade_automated.py OUT STUDIES...` exports a distinct
generated-only sensitivity table for the original selector's all-candidate
scope. This excludes human boards and requires the same two meshes in a
study. Values in generated.csv are never a substitute for paired evidence.

The WSL run serialized new native batches using WORK/serialize-native.
WORK/linux-path excludes /mnt/ entries from the child PATH to avoid network
lookups during KiCad invocation. These switches changed scheduling and
process discovery only. No design, acceptance gate, deadline, fixture or
frozen binary changed. After the host restarted, completed receipts were
retained and interrupted stages resumed from authenticated packets.

Supplementary jobs with `--secondary` use the same checkset function with
the [audited mesh implementation](REPLAY-SUPPORT.md). This is forbidden on
primary jobs. The original function identity remains in the program field.
The additional acceleration field binds the separate implementation, event
receipt and launcher. Only unaccelerated donors are accepted. Consult
acceleration.json for the count of prior diagnostics, fresh calls, source
identities and timings. The original primary criteria apply even to withheld
diagnostics. This path changed neither the sampled pitches nor the field
solver. On the finished combined Scan group, fresh scalar evaluation of all
156 cells and a replay of 122 with 34 fresh both exactly reproduced the
original topology decisions, including refusals. Measured CPU seconds were
422.05 original, 162.00 scalar and 89.36 partial replay. This does not
measure whole-board end-to-end acceleration.

Run `grade_registry.py WORK OUT STUDY` with primary, controls, ablation
or feedback to bind each slot to an independent native receipt or a
missing submission. A manifest with no proposals still contributes all
its eligible trial slots. The supplementary registers verify the published
control hashes against the original primary source ledger.
The separate host and pour registers bind the repeated human poses
and added-plane study respectively. Repeated identical boards are one
physical observation, even where their enrollment includes three seeds.

## Standalone Register check

The primary Register pairing admitted one common pitch, 0.15 mm.
The primary comparison lacks matched two-grid electrical and thermal
evidence against the human layout. A separate post-hoc diagnostic
`grade_single.py WORK` checks that this topology was accepted for
the signed human job and replays that point with the original window,
electrical and heat code under a 6144 MiB address-space limit. The
result and independent heat receipt stay in human-register-015,
outside all primary study and reuse paths. This experiment cannot promote
primary coverage, count as a replicated result or enter a primary two-grid
comparison. The [additional human comparisons](human/notes.md) separately
report a retrospective two-grid check for a compatible subset.

## Release checks

Run `grade_release.py WORK INDEX --public DIRECTORY` after grading,
thermal and automated-only exports finish. This checks the expected
nonempty cohort set against enrollment, control manifests and cost
ledgers. It verifies receipt bindings, plan hashes and the unchanged
assessor, checks public gallery and interval files against their sources,
and records artifact counts and hashes in graded-cohorts.csv.
Labels include repeated controls. Counts must not be added across
cohorts as independent trials. Use `--partial` only for progress checks.
The elapsed columns reflect each completed referee stage including cache
hits. The additional selector time accounts for separately audited replay.
These are evaluation costs. They exclude earlier interrupted stages, queue
delay, rendering outside the referee, supplementary heat and model time.
Runs overlap, so summing their durations does not measure wall time.
Missing reasons overlap and refer to original strict artifacts including
strict controls. Secondary heat eligibility additionally includes human
references accepted as saved. It does not restore missing primary evidence.
