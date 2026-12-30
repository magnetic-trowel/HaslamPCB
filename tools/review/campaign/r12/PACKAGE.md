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

## Release 0.10.15

The installed reviewer and one-folder skill now read conditional annular
rings on through-hole pads. [The native cross-check](CALIBRATION.md)
compares layer memberships by pad UUID. This changes the list of possible
contacts, so the earlier study and both previous release measurements
remain separately identifiable.

| Artifact | Bytes | SHA-256 |
|---|---:|---|
| Portable skill | 848265 | `5d1e0200facfeceabf29e2551b35cfb6de6ba258414d82f23e1e6763d41e133f` |
| Offline examples, skill and wheel | 888479 | `80d96ac185363e7f06fdf506eafadab8074edeea0bcd8fb7865233f78c76e60e` |
| Wheel | 773442 | `ed6c186a02a965deef53ef08cb28c119c058b3abed586ac4ce500defcd644254` |

All 998 focused tests and four subtests passed. The installed wheel
passed 33 additional checks. The standalone and installed tools passed
the isolated smoke tests with external programs absent from the path,
20 matching worked examples and five standard-library readbacks.
The skill validator and all three artifact digest checks passed.

## Release 0.10.14

The loop review now measures drive copper partial inductance separately
from area, mutual coupling and resistance. It integrates the vertical
sections at their actual lengths and thin-wall radii. A requested
refinement also tests a first-order estimate at zero sheet kernel radius.
Use raw and projected values together. See [the new checks](../../../../plugins/haslam/skills/review-pcb/references/checks.md#drive-copper-inductance).

| Artifact | Bytes | SHA-256 |
|---|---:|---|
| Portable skill | 847049 | `37df3e12a4dd06bfd9efb9713825f7cf3a52ba8eaf84e3a40448e95f465d348e` |
| Offline examples, skill and wheel | 887294 | `aa6a07da3856ae904b883b3760a6d670d1f2dd663609bc928c73eb046f10d721` |
| Wheel | 772450 | `4f93d51fe3ca4b1cd4c7d6db717af8e9563d366f4c14322d5fc933735176be18` |

The focused source suite passed 995 tests and four subtests. The
installed wheel passed eight source and 25 trial checks. The campaign
suite passed 39 tests and the independent examiner passed 22 separately.
The wheel and portable archive passed workflows with an empty program
path. All 20 worked examples agreed and five saved reports were read
without third-party imports. The skill validator and all three transfer
digests passed. The first package check identified a fragment-only
target mismatch in the offline index. The shipped guide links directly
to the checks file and the complete package passed on a fresh build.

## Release 0.10.13

[Refined one-volt comparisons](CHARGE.md) can now fit larger conductors
without a second dense matrix. The normal numerical budgets are
unchanged. A request for refinement can retry a geometric budget
failure once with a common partition of up to 5,400 panels. Assembly
uses bounded blocks. The solve retains half of the original coefficients
plus the diagonal to check the residual after Cholesky factorization.
A failed physical sign or bad conditioning does not trigger another
geometry choice.

| Artifact | Bytes | SHA-256 |
|---|---:|---|
| Portable skill | 844895 | `2738d8d07cbc25866ffd0452508291fc2023ad24dd0619c73d60ba54be04511e` |
| Offline examples, skill and wheel | 885013 | `97a2a7c27bef269baab846105f7bebb99db4da10346d1729ebf8bff142eec32e` |
| Wheel | 770699 | `2fd90a41559e1c133f1354e94488f223f03293204b42b3e9a30466390e7f1811` |

The focused suite passed 989 tests and four subtests. Archive and
installed examples matched in 20 runs, plus five readbacks using
only the standard library. Both isolated distributions passed smoke
tests and all three transfer digests matched. No external programs
were on PATH for the layout checks.

## Release 0.10.12

This version keeps independent proposals in a [common comparison](../../../../plugins/haslam/skills/review-pcb/references/pair.md).
A lower loss cannot eliminate a rival when its clamped receiver pickup,
exterior charge or drive capacitance could be worse. The reference
electrode stays descriptive. A hold suspends elimination and the user
retains the final tradeoff. A comparison never issues release approval.

| Artifact | Bytes | SHA-256 |
|---|---:|---|
| Portable skill | 843488 | `9ba79935f81ee919bcdfb74763366e5bd31b22591258d9c1a9f45f6f696de0ac` |
| Offline examples, skill and wheel | 883621 | `d8a1c9f5f68b82d64d168ce6f7f32f1888d5566816cc487685ccf8e9a316ef94` |
| Wheel | 769574 | `23833ec6736de774ee1100022e42ad65eed7706985f4dc13780f4dafac5a52a4` |

The review and geometry suite passed 986 tests and four subtests.
Both packaged workflows passed isolated smoke tests without external
programs on PATH. The installed and portable versions produced matching
results for 20 examples, including the common comparison. Five report
readbacks passed without site packages. The skill format and rule tables
validated. All three exported files passed SHA-256 checks after copying.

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

### Eight paired timing replays

All 32 runs completed. Replacing only the version tag left identical
bytes on all eight inputs, including the two whose downstream routers
failed. The reported time for a board is the median of two runs of a
given version. Peak RSS is per process.

| Sample | 0.10.6 s | 0.10.7 s | Speed ratio | Old peak MiB | New peak MiB |
|---|---:|---:|---:|---:|---:|
| button 50627 | 13.08 | 11.27 | 1.16 | 78.80 | 78.72 |
| transceiver 31847 | 36.05 | 35.08 | 1.03 | 89.30 | 91.29 |
| relay 31847 | 155.13 | 108.54 | 1.43 | 113.65 | 115.45 |
| filter 31847 | 317.95 | 215.31 | 1.48 | 176.14 | 186.64 |
| network 50627 | 528.58 | 220.95 | 2.39 | 142.71 | 145.55 |
| hbridge 31847 | 143.65 | 104.69 | 1.37 | 121.01 | 124.38 |
| actuator 31847 | 133.30 | 74.94 | 1.78 | 113.57 | 117.80 |
| inverter 50627 | 243.77 | 117.16 | 2.08 | 125.09 | 129.93 |

Median per-case ratio 1.45. Summed medians changed from 1,571.50 to
887.93 wall seconds and 1,570.74 to 886.93 CPU seconds. This 43.5%
reduction concerns the fitted placement step on saved inputs. It does
not shorten the CAD router or model calls and carries some memory cost.

Timing record SHA-256 `9c2cd7c7b4b2f48df2d2b5e7b199442dcd25bacc7e0e58293624757995705168`.
