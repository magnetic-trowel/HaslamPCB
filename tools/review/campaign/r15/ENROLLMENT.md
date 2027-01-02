<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# R15 independent panel

Four two-layer circuits from unused projects in the prior acquisition pool.
A circuit is the sampling unit. Two paired starts (17431 and 49367) per
circuit are sensitivity checks. Every attempt is retained in the ledger.

| Circuit | Original SHA prefix | License | Fixed | Free | Terminals | Test |
|---|---|---|---:|---:|---:|---|
| Memory | ce2cc5c7 | Apache-2.0 | 1 | 5 | 22 | SPI memory connector, bypass recharge, chip-select indicator loop |
| Arrays | 5c3297d3 | Apache-2.0 | 4 | 4 | 80 | Two feed paths, neighboring channels through resistor arrays |
| Clock | 5c320379 | Apache-2.0 | 11 | 23 | 108 | Linear regulator, AVR supply transients, crystal pickup |
| Tester | a70f124e | MIT | 6 | 53 | 172 | Multichannel cable tester, battery switch, debug input |

The short list was chosen for different sizes, meaningful test ports,
compatible native drawings and mechanical resets. Counts refer to unique
terminal keys. R15 did not use these circuits for layout tuning or
screening model responses. R10 source acquisition and prior R14
eligibility screening had already inspected their CAD files. The
duplicate checks compare pin groups, pinned graph and topology against
147 prior identities through R14 and within this enrollment. Training
data exposure is unknown.

The [current paths](terminals15.json) and [electrostatic probes](sources15.json)
are imposed, idealized comparisons with signed source and receiver legs.
The Memory test measures the copper feeding the bypass capacitor, using a
DC-equivalent transient recharge current. It avoids choosing one of
several physical pads sharing each U1 terminal number. It does not model
a continuous capacitor load. The Clock test starts at the regulator
output and excludes the input rectifier loss. The Tester does not excite
each cable channel. No board represents measured switching losses, an
operational firmware test, RF performance or enclosure thermal behavior.

## Registration

Use the KiCad and Python environment from [R14](../r14/ENROLLMENT.md).
Run `ports10.py` on the R14 newA and newB screen directories with
`terminals15.json`. Pass the resulting public.json to `sources12.py`,
the same history and earlier directories as R14, appending the R14
enrollment data directory. Run `enroll15.py ENROLL NEW_CHECK_DIRECTORY
EARLIER_DIRS...` against the same list. This repeats graph, probe,
held geometry and native DRC checks. The exact files are pinned in
[enroll15.py](enroll15.py). No original CAD project is redistributed.

## Independent assessment

Reuse the frozen R14 referee modules and exact identity test, copying
the referee directory to WORK/ref12. Use the R12 freeze command with
`sources15.json` and the pins.json digest
`9871d773e920cb5cb4932c842c64bf52eeaa18691cbe114873e3c146e5b56e24`.
The plan bytes and canonical payload are pinned in [grade15.py](grade15.py).
Evaluate plan/humans.json in WORK/human, including the as-submitted copper.
All four original boards pass as saved. Native refill changes each fill,
and Memory has one starved thermal on refill. These references do not pass
strict unchanged-refill qualification.

Run `grade15.py WORK EXPORT_DIR PLANNER_SHA256` with sibling
runner/runs. The control digest and trial digest are different. The
precomputation helper `grade_precompute.py WORK` only evaluates already
sealed, strict native jobs at their original DC settings. The referee
checks every immutable job before reuse. Each board gets one joint
cohort across both seeds and both attempts. Topology selects the field
grids before examining the objectives. The primary assessment uses
finite-volume and PEEC electrical results, electrostatic coupling and
steady heat according to the same rules as [R14](../r14/grade.md).
Separate area-balanced heat and generated-only matched intervals stay
supplementary. A missing comparison never constitutes an improvement.

The exported first and revision sheets show the individual attempt.
A failed or absent revision cannot replace an earlier board. The native
receipt column reports routing qualification, independent of whether
two compatible field grids and all required physics were obtained.

## Independent coverage

All 48 slots remain in the ledger. Three Clock slots had no submitted
route (both unaided first attempts and the first seed's unaided retry).
The other 45 passed the independent strict gates. Identical saved designs
share solver work. For example, both seeds produced the same initial
Arrays layout and also the same indexed alternative.

| Circuit | Strict slots | Distinct strict layouts | Complete primary physics | Matched area heat | Grid pitches in mm |
| --- | ---: | ---: | ---: | ---: | --- |
| Arrays | 12/12 | 7 | 7 | 7 | 0.30, 0.20 |
| Memory | 12/12 | 8 | 0 | 8 | 0.30, 0.20 |
| Clock | 9/12 | 7 | 0 | 7 | 0.30, 0.20 |
| Tester | 12/12 | 8 | 0 | 8 | 0.20, 0.175 |

The last two count columns use distinct generated layouts. The
independent electrical intervals are available on all 30. Only Arrays
had primary thermal coverage. Use the supplementary heat intervals
consistently across the whole panel when studying thermal sensitivity.
Ten Clock solves required the registered split-cell fallback because
the coarse cell would have joined disconnected substrate. All ten
passed. The largest relative heat balance error across the four studies
was below 2e-11. Conservation does not establish physical accuracy.

Run `grade_alternate.py WORK EXPORT_DIR ALTERNATE_COST_CSV MANIFEST_DIR`
for the separate, pre-indexed placement control. Each study starts only
after its primary export, verifies saved identities, and reuses matching
jobs. This control does not replace any submitted attempt.
`grade_release15.py WORK EXPORT_DIR --alternate` checks receipts,
submissions, measurements and copied evidence. Its path-free inventory
reports elapsed time for cohort stages, excluding earlier cached work.
These times are not authoring costs or cold-start benchmarks.
