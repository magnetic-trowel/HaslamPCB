<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Portable review checks

The frozen comparison predates the following releases. Screen tests made
on layouts from the campaign are development and calibration, never a
replacement for the original arms. See [the version choice](COMPARE.md)
and [the independent gate audit](NATIVE.md).

## Sharing one skill folder

Use [the build steps](../../README.md#one-folder-for-an-agent) and the
[installation note](../../../../plugins/haslam/skills/review-pcb/references/setup.md).
The compact distribution includes the runnable reviewer, the instructions
and task references. Extract the folder, with its script and references
together. No service account, checkout, KiCad, model server or network
is required for offline analysis. The Python 3.11+ interpreter and
compatible versions of NumPy, SciPy 1.12+ and Shapely 2.1+ are external.
A saved report handoff needs only Python. The full package ZIP contains
the wheel and verification scripts. Neither ZIP bundles the numerical
libraries. Authoring and release checks remain separate.

## Release 0.10.11

The [host-report check](ROUTING.md) joins the one-call comparison in this
release. The report reader requires only Python. The scientific libraries
are still needed for actual board analysis.

| Artifact | Bytes | SHA-256 |
|---|---:|---|
| Portable skill | 840716 | `4dfd960ff9843be8d35b5e70e550bbc83113bee3f9cdc5d7f418e36bdc06adc0` |
| Offline examples, skill and wheel | 880802 | `1509bee687994a17fcd47e8277063d52b5c2a518df2069bbf7409322054b6893` |
| Wheel | 767481 | `2daa3a8b0902a00d41d9b97b0e471b7b893b0fc989cff9f9ac4c96a0e6107c84` |

984 tests and four subtests passed. Both distributions passed the smoke
and rule table checks without external tools on PATH. All 19 examples
matched and five saved readbacks worked in the portable command with
only the standard library. The standard-library check caught an early
entry point that required the numerical packages before decoding a
route log. The release uses the same pure-Python reader from both entry
points. Archive digests and the skill validator passed.

## A single paired call

The [direct comparison](../../../../plugins/haslam/skills/review-pcb/references/pair.md)
ships in 0.10.10. It calls the existing terminal check, baseline
comparison and optional one-volt test on the two saved files. Manifest
and direct baseline comparisons now check copied islands on changed
layers. An editor can attest to an actual refill on the exact inputs.
A staging receipt alone does not do that. The compact report has no
overall recommendation, reports native status as unchecked and never
prunes an alternative on a subset of the requested measurements.

| Artifact | Bytes | SHA-256 |
|---|---:|---|
| Portable skill | 835172 | `370540afa1d101596d7175d65fa6c87016d575d0c1153a7ee4d9bea6805af605` |
| Offline examples, skill and wheel | 875073 | `d7aa1b88b366c4920dc877161aed49002069a004ab11f98cde9b90acc238d9d5` |
| Wheel | 763794 | `059f7eb268d4c4b2813605cd4e79bedc74e164e7b32318e45abd21c26b12f58a` |

All 980 targeted tests, 4 subtests and 30 campaign checks passed.
The installed command and portable skill passed offline smoke checks,
19 matching CLI examples including paired charge and four readbacks
with the standard library. The skill validator and archive checksums
also passed. The tests used no KiCad or network services.

### First-use probe

Two fresh agents received copies of the same latch input, a saved
alternative, stated load case, loop, sense, heat and alternative refill
record. Neither received the other reader's conclusions. No schematic,
actual slew, native signoff or gate margin was in the brief. Both
retained the original, saw lower DC loss (about 71%), greater gate
pickup and two additional land warnings, and identified remaining
signoff work. The independent grade agrees on the directions of loss
and electric coupling.

| Development trial | Reviewer invocations | Shell calls | Elapsed |
|---|---:|---:|---:|
| 0.10.8 | 14 including help and one rejected view | 18 | about 330 s |
| 0.10.10 | 1 | 7 | about 138 s |

The second reader used the direct call with automatic pitch. It ran
in 54.661 s and emitted 5,244 bytes. A separate replay at 0.25 mm
matched all 17 displayed measurements of the earlier portfolio and
all four ranges from the standalone 0.10.9 charge test. It took 59.7 s
and 448 MiB peak RSS. The first reader had tried to read a DC report
as a portfolio and had inspected extra signals. The second reader
had a shorter navigation path and still had to combine the supplied
heat and loop files. These are two different readers on a single
development input. Neither exact model-token counts nor a controlled
timing advantage can be inferred from this usability exercise.

## Earlier distribution check

The 0.10.8 build produced the following artifacts. Checksums identify
the files tested here, including this build's metadata.

| Artifact | Bytes | SHA-256 |
|---|---:|---|
| Portable review-pcb | 829446 | `0b424e1d53a9010c2fa6868f0fdedd04beb7a35b986466bfc98211acd57016e4` |
| Installed command and skill ZIP | 868907 | `ff9467a3cbce216fcaf50a445c58e4bba07df56695dbbafcccdee46b2d6d2121` |
| Python wheel | 760341 | `d98e1692542f005028636a5c14ca4a3483d10be2bfe45987275ea7b25f14a417` |

* 973 tests plus four subtests passed on the release snapshot. This
  covers the review tests plus the affected sheet, geometry and
  staging checks. It is a subset of the full host repository.
* In separate environments, the installed command and the portable
  archive passed offline smoke tests, including the new charge
  comparison, without editor or external programs on PATH. The same
  18 examples matched and 4 saved reports were readable with just the
  standard library. Checksums, isolated launch from a folder containing
  a space and the host skill validator passed.
* 29 measurement and evidence tests, 14 independent area and examiner
  tests and the padless obstacle controls passed separately.

## Changes after the competition lock

Keep a mechanically clean authored drawing. Fit the drawing before
asking for another one. Compare competing return corridors on actual
copper. A second model can question intent at a particular weak point.
For low token budgets, retain the first sketch and compare alternative
seats at the served pins. Repeated voting on the same set can regress
yield. Keep the original when the revision changes an unrelated field
or a critical assumption cannot be checked.

* The thermal planner detects two requested electrical pitches which
  would lead to identical thermal subdivisions. A distinct thermal pair
  allowed both withheld filter starts to be nominated in a separate
  replay. A new joined-conductor hold identified the jumper without
  removing a legitimate short or resolving the two pump submissions.
* A candidate that saves power can expose a nearby gate. For a changing
  rail, check victim charge and return exposure even without an operating
  frequency. See [the one-volt study](CHARGE.md). The comparison requires
  common registered meshes. Named victims are clamped to zero. A
  different boundary condition requires a separate model.
* Batched free slots, clearance checks and ordered triangle adjacency
  replace repeated scalar geometry work. The staged seating comparison
  evaluates lower-priority criteria only on an exact tie, in input
  order. There is no new pruning by physical score or elapsed time.

## Timed replay

Use [bench12.py](bench12.py) with two installed commands and the
immutable request directory on Linux. Eight drawings range from a
small button assembly to the two largest boards. Give each implementation
two full, unprofiled opportunities. Reverse the order in the second
round, alternate which implementation leads across boards, and retain
all files and any failures. All model work and routing remain fixed
outside these timings. This measures placement processing only.

```sh
python bench12.py "$work/runs" replay "$old/bin/haslam-review" "$new/bin/haslam-review" button-50627 transceiver-31847 relay-31847 filter-31847 network-50627 hbridge-31847 actuator-31847 inverter-50627
python benchcheck12.py replay 0.10.6 0.10.7 comparison.json
```

The raw-output test deliberately reports different bytes for different
release tags. The second check verifies the input hashes, process exits,
each raw hash and the exact contents after replacing the single
`solver_version` value. No geometric field, numeric precision or order
is discarded.

An earlier profile on the relay input found 36 triangular channel
builds. The first implementation spent 108 s in mesh construction in
one profiled run. Bulk geometry cut that to 18 s in a later profile.
In the latter, path screening accounted for 56 s with 118 s in pose
proposals. Individual timings under concurrent numerical work fluctuate
substantially. Two exploratory runs combining timed stack diagnostics
and profiling failed with signal 11. Replaying without the asynchronous
stack dump succeeded. Neither process submitted a competition candidate.
Use the uninstrumented comparison for release estimates.
