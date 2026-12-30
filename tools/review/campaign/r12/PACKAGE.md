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
