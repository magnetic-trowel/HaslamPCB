<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# R17 independent panel

Two paired starts (19531 and 47221) per circuit. Smaller and larger
refer to the number of movable packages. These deliberately chosen
two-layer cases exercise high-impedance inputs, adjacent logic, motor
current paths and return sharing. They do not estimate population yield.

| Case | Original board SHA prefix | License | Fixed | Free | Terminals | Stimulus |
| --- | --- | --- | ---: | ---: | ---: | --- |
| Light | 1e201955 | BSD-3-Clause | 1 | 5 | 21 | Supply pulse and differential photodiode pickup |
| Logic | d51027ae | MIT | 7 | 8 | 50 | NAND indicator current and neighboring logic input |
| Buffer | abfb9009 | MIT | 7 | 21 | 56 | Local reservoir supply and amplifier input bypass |
| Valve | cb017d4b | Apache-2.0 | 13 | 22 | 84 | Motor and coil currents and gate receiver |

The R10 acquisition tools and R17 intake inspected the CAD files. The
enrollment script checks pin groups and topology against 155 prior
identities through R16 and within the panel. No earlier enrolled case
matched. Training data overlap is unknown. No model output was consulted
to select the boards. During preflight we discarded an ultrasonic
driver because an overlapping DNP module failed the human mechanical
proxy and FV coverage was incomplete. We also discarded a preflight
run under the active enrollment Python environment. Its module pins
differed from the independent referee. Only the isolated registration
below was accepted before author sessions started.

The [imposed loads](terminals17.json) and [charge probes](sources17.json)
are copper-path tests. The drive and receiver each close at actual
package pins. These are comparison currents, slew rates and dissipation
assumptions, not operating claims about the circuits. Logic exercises
one active LED output. Buffer drives from the local rail capacitor.
Valve holds all four motor interfaces and idealizes the device,
winding and relay connections in a conducting state. These tests do
not establish transistor orientation, device behavior, saturation,
component safety, loop stability, radiated spectra or absolute
temperatures.

## Replay

Use the [R15 environment](../r15/ENROLLMENT.md) and R10 library
preparation. The acquisition commit hashes in board order above are

- `6436410953391c6dbaaeab28109faae5ce8cf74a`
- `611efa455093612cd0885d428c6d42782af64f9c`
- `06e680caf45afe10a83923cd1853e7f8479a4a46`
- `76a0126eb6b0c1f133dbc1a6bbd34c8eaff008fe`

Using local authorized projects, build fixtures via R10 ports10 with
terminals17 and R12 sources12 with the cumulative R9 through R16
history. Run `python enroll17.py ENROLL NEW_CHECK HISTORY_DIRS...`.
The enrollment digest is `c92ed51cfe1cb96c246061216a8be342ee1fb2e2281b53edb6a122233e383b42`.
The [isolated R14 referee](../r14/grade.md) runs separately from
enrollment and the skill. The frozen fieldplan file SHA-256 is
`5fc93363a0fcd9baf5756cccf57c44c3eac9b274c33ff53d3ad4a0c9bcbcfd2a`, with signed packet header
`a6c02694712139569b7088ddbdffb609a2900328bb80efd7f4af2bdf44408a75`.
Fresh common meshes are selected by the unchanged referee against all
eligible routes in a cohort. The two nominal pitches are 0.30 and
0.20 mm. No route-derived change to the registered ladder is permitted.

All four human boards passed native DRC and opens, part identity,
installed layers and 2D checks before release. Refilling the original
boards changed some GND copper on all four. The human reference uses
the copper as published. Both finite-volume and paired PEEC probes
were supported for the humans. Primary thermal was absent on Light,
so we report area-balanced thermal sensitivity separately. Two seeds
reuse one human board each. Keep seed counts distinct from the number
of unique layouts.

Run `python grade17.py primary WORK EXPORT --digest R17_WHEEL_SHA256`
against six slots per seed and `python grade17.py inventory WORK EXPORT`
after completion. R16 and R17 planner digests are pinned in grade17.
A .skip marker accounts for an unattempted drawing without inventing a
native failure. For the separate registered edit studies use
`python grade_copper.py WORK EXPORT BOARD BOARD_REGISTRATION_SHA256`.
The manifests co-grade the same R16 fit draft with independently
generated R16 and R17 copper proposals and the published board.
Any alias retains its original bytes and only counts once in the
field workload. Missing candidates never count as successful edits.

Run `python grade_join.py WORK JOIN_CSV AGGREGATE_COPPER_SHA256` to
verify shared parent identities and report mesh and common interval
agreement. Compare each edit on its own registered support if grids
differ. Do not pool unmatched measurements.

Two retrospective common-mesh supplements cover Light and Buffer.
After both original studies finish, invoke
`python grade_pool.py WORK EXPORT BOARD` for each. This reuses signed
packets only on identical jobs and pitches. Every saved primary route
and every distinct copper edit is included. Native holds remain holds.
Use the `independent-pooled-*` outputs for cross-study comparisons on
these two boards. The Light joint support is 0.15 and 0.125 mm. For
Buffer the joint support is 0.20 and 0.25 mm. Logic and Valve have
0.30 and 0.20 mm support in both studies. A pooled result is an extra
measurement of a saved candidate and cannot add a successful attempt.
