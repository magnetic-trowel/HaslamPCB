<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# How much of the independent grade can run locally?

The original R12 choices were fixed before these measurements. Run
[screen12.py](screen12.py) on the strict non-human placement submissions
**and the eligible alternatives**. Deduplicate identical layouts within
each circuit and seed before counting directions. The individual value
check counts distinct solver jobs. The pair count is larger because one
saved layout can participate in multiple comparisons. Neither is a count
of independent circuits.

## The portable screen

The final native ledger provided 128 matched solver jobs. Twelve were
withheld even though they passed the independent native gates. All twelve
were Pump. A net-joining jumper has copper with no ordinary net identity.
The portable reader reported possible shorts. Refining a mesh cannot
resolve the intended electrical boundary. A future joined-conductor
solve should explicitly represent each terminal and verify the legal
join. Do not ignore all contacts on components that resemble jumpers.

116 jobs had matching FV evidence, 46 had complete primary support and
48 had complete all-candidate support. A matching job can still lack
an individual axis. Zero errors or a small median on one quantity say
nothing about missing probes.

| Screen and objective | Agreed | Opposite | Local overlap | Reference unresolved | Unsupported |
|---|---:|---:|---:|---:|---:|
| 0.10.4, fixed pitch, FV loss | 181 | 1 | 7 | 13 | 43 |
| 0.10.4, auto pitch, FV loss | 185 | 0 | 4 | 13 | 43 |
| 0.10.7, auto pitch, FV loss | 185 | 0 | 4 | 13 | 43 |
| 0.10.7, FV drop | 183 | 0 | 0 | 18 | 44 |
| 0.10.7, FV sense error | 184 | 0 | 1 | 33 | 27 |
| 0.10.7, primary loss | 63 | 0 | 0 | 8 | 16 |
| 0.10.7, primary RMS density | 42 | 0 | 3 | 26 | 16 |
| 0.10.7, primary loop area | 64 | 0 | 0 | 9 | 14 |
| 0.10.7, primary drive inductance | 0 | 0 | 0 | 13 | 74 |
| 0.10.7, primary copper mutual | 21 | 0 | 29 | 6 | 31 |
| 0.10.7, primary shared resistance | 58 | 0 | 0 | 15 | 14 |
| 0.10.7, primary board rise | 61 | 1 | 5 | 20 | 0 |

The primary grid is the registration support. The separate whole-pool
grid gave two concentration reversals and one thermal reversal in
0.10.7. On the nominated grid there was also a thermal reversal.
These views reuse boards. They do not give independent error rates.
See [the electric comparison](CHARGE.md) for the independent
electrostatic screen, including the development circuits.

| 0.10.7 objective | Nonzero samples | Median absolute relative difference | Largest |
|---|---:|---:|---:|
| DC loss, FV land contact | 99 | 0.39% | 6.59% |
| Drop, FV land contact | 99 | 0.26% | 6.63% |
| Sense magnitude, FV land contact | 104 | 8.05% | 75.17% |
| DC loss, primary PEEC | 41 | 3.09% | 6.81% |
| Drop, primary PEEC | 41 | 2.76% | 8.88% |
| RMS density, primary PEEC | 41 | 1.48% | 7.23% |
| Loop area, primary PEEC | 42 | 0.50% | 5.65% |
| Absolute mutual, primary PEEC | 34 | 20.81% | 14,588% |
| Steady rise, primary | 46 | 1.42% | 6.05% |

The median absolute mutual error was 0.489 nH and the maximum 4.985 nH.
A near-cancellation can produce a very large relative error on a small
coupling. Avoid inferring either amplitude accuracy or safety from a
direction count. Check signed closure, current distribution, package
wiring and excitation before making a decision. Good area estimates
did not supply an inductance measurement.

The fixed 0.10.4 replay charged 3,547 worker seconds for the 128 jobs,
median 22.2 seconds and peak 679 MiB. Automatic pitch on that version
charged 3,564 seconds, median 26.4 and peak 722 MiB. The 0.10.7 replay
charged 2,843 seconds, median 21.0 and peak 723 MiB, with the same
direction counts as the automatic 0.10.4 run. These are summed
per-job times on a shared host. See the [alternating profile](PACKAGE.md)
for a controlled timing comparison.

## Why drive inductance needed its own measurement

The area of a loop constrains its far-field magnetic moment. It does not
integrate magnetic energy or describe coupling to an individual receiver.
A large plane can conduct a distributed return. Closely spaced currents
can cancel. The portable calculation now contracts the signed drive
current with its own magnetic potential. It excludes ideal pad fan-in
and the assumed paths through components. The result is partial board
inductance at DC current shape. It cannot replace a frequency-dependent
switching or radiation simulation.

The first prototype grouped all currents into patches. For a single
barrel, the diagonal magnetic term then grew as length squared divided
by mesh pitch. No amount of mesh refinement cures that representation.
The next version separates the orthogonal sheet and barrel currents.
It uses the existing parallel-filament integral with physical length,
signed section currents and geometric mean wall radius. Splitting a
barrel at an intermediate layer now preserves its energy. The tests also
compare opposite current strips with a separate integral.

Regularizing the sheet kernel suppresses the local integral near each
current. That integral is linear in the omitted radius to leading order.
The final calculation reports the two actual measurements and, on a
valid refined mesh, a first-order estimate of the zero-radius limit.
It uses twice the fine value minus the coarse value. This is a sensitivity
to the mesh. It does not bound physical error. The interval keeps all
three observations plus the numerical summation uncertainty. Unverified
closures, incomplete refinement or nonpositive energy cannot earn a
direction from this projection.

### Reconstruction accuracy and directions

Each direction uses like solver supports, with the same excitation and
completed field checks. Error columns are absolute relative differences
from the independent PEEC median, excluding zero denominators. The
release error evaluates the extrapolation where available. Direction
uses the entire interval. The drawing circuits had not been used to
select this estimator. Their authoring outcomes had already been seen.

| Primary grid | Jobs | Median | Max | Agreed | Reversed | Local overlap | Reference unresolved | No local comparison |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Placement, point barrel | 42 | 33.06% | 482.67% | 34 | 0 | 27 | 13 | 13 |
| Placement, finite barrel | 42 | 14.71% | 33.70% | 42 | 0 | 19 | 13 | 13 |
| Placement, projected, full interval | 42 | 5.18% | 18.16% | 35 | 0 | 26 | 13 | 13 |
| Drawing, finite barrel | 12 | 6.7% | 10.2% | 29 | 0 | 0 | 5 | 0 |
| Drawing, projected, full interval | 12 | 2.90% | 5.40% | 21 | 0 | 8 | 5 | 0 |

On the separate nominated supports, 24 placement jobs had 5.33% median
and 17.86% maximum projected error. Twelve pair directions agreed, 14
overlapped locally and four were unresolved by the reference. Six
drawing jobs had 3.76% median and 5.4% maximum with six agreements.
On the all-candidate grid, 44 placement jobs had 3.29% median, 17.86%
maximum, 51 agreements, 22 local overlaps, 26 unresolved reference
directions and 13 unsupported. The 12 drawing jobs retained 21
agreements, eight local overlaps, six unresolved and two unsupported.
No separated direction reversed in these views. Supporting fewer
claims is a real cost of keeping the raw levels.

Among the **submitted** choices on nominated grids, the new estimate
flagged five of the ten assisted inductance increases against unaided
placement. The other five overlapped. It recognized the one decrease.
The two reference overlaps remained unresolved. On the drawings it
identified two of five decreases. Three decreases and the remaining
reference overlap were unresolved. These counts say what could have
been shown. The original authors did not see this measurement.

### Cost and frontier protection

On 128 saved placement jobs and 49 direct drawings, compare the 0.10.13
and 0.10.14 wheels at the same automatic pitch. The replay checked
artifact, project, loads, review requests, pitch, raw output and
measurement hashes. All previously shared measurement values agreed
exactly. The added axis was available for 112 placements and 43
drawings. The others include holds and repeated grids.

| Replay | CPU s, old → new | Median paired CPU ratio | Median elapsed s/job, old → new | Peak MiB, old → new |
|---|---:|---:|---:|---:|
| Placement | 1,021 → 1,228 | 1.239 | 7.7 → 9.9 | 723 → 723 |
| Drawing | 588 → 718 | 1.271 | 11.2 → 14.2 | 746 → 748 |

These are installed, one-thread numerical jobs with up to two workers
per arm and overlapping host use. The earlier timing table used a
different workload schedule. Do not infer a speedup between the tables.

The shadow test compares identical eligible pools with and without
the extra axis. Missing quantities and overlaps cannot eliminate
a competitor. On the primary placement grids the retained set changed
from 42 to 43 of 43 candidates. Both projections kept the 42 independent
primary survivors. The additional choice was also a survivor when the
independent grade included electric exposure. On drawings both kept
14 of 15 options and all 14 primary survivors, missing one of 15 with
exposure. On the all-candidate supports both kept 47 of 47 placements
and 17 of 18 drawings. The lost drawing is again a survivor with
exposure. This is a diagnostic projection on specific shared axes.
Do not infer that all physical tradeoffs are preserved by the application.
Run the separate electric check on the actual saved layouts.

## Why a legal connector looked shorted

All six held drawing jobs were from Thermometer. Its through-hole
connector requests removal of unused rings on inner layers. Retaining
every nominal ring creates plane contacts that do not exist. The reader
now checks end retention, explicit zone layers and saved same-net copper
before omitting a ring. It keeps the plated drill as an obstacle. See
[KiCad's pad layer logic](https://docs.kicad.org/doxygen/pad_8cpp_source.html#l00710).
This application is limited to ordinary plated pads. Optional via
rings, ambiguous padstacks and joined-domain current flow need their
own checks.

The installed native reader queried `FlashLayer` at each enabled
copper layer. The separate portable process reported its electrode
layers. [The comparison](rings12.py) joins on pad UUID so duplicated
pin numbers cannot exchange results. Across 49 drawings on six circuits
the native check covered 3,557 pad instances. Version 0.10.14 differed
on 30 instances with 48 extra layer assignments. Version 0.10.15 agreed
on every instance. The 48 ordinary false contacts disappeared. All 36
declared net-tie contacts and zero opens remained. The six affected
drawings still need joined-conductor analysis. The gate has not been
relaxed. Synthetic tests cover same-net traces, zone connections,
end layers, empty inner layers, unconfirmed rings and a foreign track
across a bare drill.

## Replay protocol

Use separate installations of 0.10.13 and 0.10.14 for the drive check.
Use 0.10.14 and 0.10.15 for the ring comparison. Run from this directory,
with an intact independent judgment ledger, the matching manifest and
the original board and project files. The drawing manifest has a board,
data directory, file and PCB SHA-256 for every candidate. Substitute
`direct` for `placement` when checking the drawing ledger. Use fresh
output directories and keep the two grades separate.

```sh
python screen12.py "$grade" old "$prior/bin/haslam-review" "$manif" --pitch auto --workers 2
python screen12.py "$grade" new "$env/bin/haslam-review" "$manif" --pitch auto --workers 2
python checkdrive12.py placement "$grade" old new verify.json
"$HASLAM_KICAD_PYTHON" rings12.py native native.json "$dmanifest"
"$ring_old/bin/python" -I rings12.py local prior.json "$dmanifest"
"$ring_new/bin/python" -I rings12.py local latest.json "$dmanifest"
python rings12.py compare result.json native.json prior.json latest.json
```

The check scripts require the original campaign files, which are separate
from the portable release. The following hashes identify the local
measurements. Timing and memory can change on replay.

| Original receipt | SHA-256 |
|---|---|
| Drawing drive check | `4094dc40ae0ceef486f3e2c3d1050ba57ecb2a5d8bf65084bd7c2d5b7debea33` |
| Placement drive check | `7471698e2353357640bbe0ea562096857ae7b599d81e3c46df2e21a16de52e4a` |
| Native pad comparison | `41ae0e726a882b23b51ddc8b7d2499bd5e6424990f636a2cd77d76ff38902ce8` |
| 0.10.15 drawing drive check | `78705b0dc0d5a754d25c3749455b16f74a1f9c3b7a7f24c58d6a1050020c4214` |
| 0.10.15 placement drive check | `75c56c4de617eb97d45e87cc67d4c5ea0fd8b55e56f40dbae5c2e538560856cb` |

## Closing the release check

The installed 0.10.15 reviewer replayed all 128 placement jobs and 49
drawing jobs. Matching by file, all 177 exported measurement records,
including unavailable results, and all 177 decisions to hold or proceed
agreed exactly with 0.10.14. The aggregated errors and direction counts
matched on every support. The change to pad layers removes erroneous
contact reports on already held boards. It did not create a new
electrical result. Twelve placements and six drawings remain on hold.
Drive estimates were available for 112 placements and 43 drawings.

On this replay, placement used 836 CPU seconds, median 6.4 elapsed
seconds per job and peak 724 MiB. Drawings used 486 CPU seconds, median
10.4 elapsed seconds per job and peak 745 MiB. Host contention varied
between replays, so these observations describe the cost of the run
and cannot establish a speed improvement. The check uses saved layouts.
A new authoring sample is still required to test whether the feedback
changes design choices.
