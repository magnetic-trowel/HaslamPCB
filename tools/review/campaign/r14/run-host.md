<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# R14 host contribution diagnostics

These post hoc controls separate a benefit of the shared host from a
benefit of the placement skill. No model saw a human reference during the
paired trials. Both controls reuse enrolled boards, outside the frozen
competition. They add no nomination or rescue to any historical arm.

## What the host supplied

Every blank already contained a GND zone. Native inspection of **all 130
authenticated primary files**, including held candidates, found 115
with a filled back-layer GND zone and 15 Chime files with filled GND on
both internal layers. Repeated board files under different paid slots
are counted per slot. Layer and outline presence does not establish
current continuity, effective area or heat spreading.

| Circuit | Human copper zones | Common blank | Authenticated output zones |
| --- | --- | --- | --- |
| Chime | Ground on four layers and a front +3V3 region | One inner GND | Two inner GND |
| Clip | Front and back GND | Back GND | Back GND |
| Gain, Lights, Scan | Back GND | Back GND | Back GND |
| Rails, Register, Sockets | None | Back GND | Back GND |

Rails has three rule areas. These are excluded from copper zone counts
and preserved. Matching layer labels do not imply identical outlines.
The common route path uses HaslamPCB's native bridge, Freerouting and
repair including plane connection work, followed by KiCad refill and DRC.
The placement model supplies poses. It has no claim on the common starting
pour or the host's ordinary routing. A comparison to the unmodified human
file therefore measures the whole workflow. A comparison between two
generated arms holds these facilities in common.

## Separate controls

1. **Pour only.** On each human board lacking copper zones,
   [the native helper](runhost_cad14.py) duplicates the actual common
   blank GND zone, binds it to the original ground net and refills.
   It does not reroute, move parts, or widen tracks. KiCad saves with
   project updates disabled. Removing the single added zone from the
   saved result must reproduce all serialized top-level objects of the
   native-normalized original, independent of object order. Native
   footprints, terminal geometry and original project sidecars are checked.
   An earlier staging attempt rewrote the project settings. Those copies
   were rejected before submission. Each board has one accepted edit
   across the three seed labels. It contributes one independent geometry.
2. **Host on human poses.** [The diagnostic driver](runhost14.py) takes
   only the reference positions and orientations of the free components
   and submits them through the ordinary literal placement stage on the
   enrolled blank. All fixed references must already align. Each placed
   board and returned route is compared to the original via native UUID,
   reference, side, pose and pad geometry with net names. Any mismatch
   blocks publication. The original trace network is not imported.
   Use the same first-turn native policy and reviewer as the paired
   benchmark, one attempt per seed and two workers. No reservation,
   full-solver score, additional optimization or LLM interaction occurs.
   This isolates the host and human placements together. It does not
   reproduce the original designer's routing strategy.

Use the primary environment, [feedback study's child PATH](run-feedback-results.md)
and a fresh private diagnostic directory. The driver gates submission on
the actual native policy hash, materials and project bundle. The independent
referee gets separate manifests with the original rules. Failure counts
remain in the cost ledgers.

```sh
python runhost14.py "$runner" "$work" "$cad" "$r13" setup
python runhost_split14.py "$work" pour
python runhost14.py "$runner" "$work" "$cad" "$r13" route
python runhost_split14.py "$work" host
"$HASLAM_KICAD_PYTHON" runhost_zones14.py "$runner" "$work/verified-zones.json"
```

The optional `completed` split mode releases complete sets of three
audited seeds for independent grading while the other boards finish.

## Placement reuse limits

All eight authored references aligned with the enrolled blanks at
preflight. Seven used only front-side footprints. Sockets also had two
back-side connectors, J1 and J2. Both were already fixed at their
original 180° orientation on the back, so no side swap was required.
Rails has 50 footprints. Besides its 41 movable and six fixed references,
three zero-pad objects must remain unchanged. Looking only at named
electrical anchors would miss them. The native checker uses all footprint
identities, including these objects.

Legacy file syntax is normalized by the native writer. Copper objects
can change order during serialization, so comparing source file bytes
alone would reject equivalent boards. The added-zone control compares
sorted full top-level objects after native normalization. These data do
not test moving a component between sides. A future blank that changed
side, omitted a footprint or pad, or displaced a non-movable anchor must
fail closed. No approximate placement substitution is allowed.

## Execution and limits

[The diagnostic ledger](run-host-evidence-ledger.json) records each
initial zone outline area, native placement counts, accepted boards and
execution costs. The layer numbers in that receipt are native KiCad
IDs (front 0, back 2, first two internal copper layers 4 and 6).

All 24 staged and routed human placements passed geometry and project
checks. The common pilot found one open on Chime 58309. It returned
20 measured, three unresolved and one DRC status. These statuses do not
replace the independent eligibility and field audit. The two-worker
host runs charged 3,541.79 summed worker seconds, 4,787.69 summed
CPU seconds and 826,768 KiB maximum stage RSS. The host costs exclude
the separate post-run pose audit and independent solver.

The three accepted pour-only operations took 5.13 total seconds within
the native helper, excluding process startup, rejected setup attempts
and independent grading. Each of those three durations appears under
all three matching seeds for comparisons. Count the cost only once
per circuit. A paired performance difference under this control can
be attributed to supplying and filling the common ground region under
the same rules. It does not measure the skill's layout contribution.

### Independent final-board readback

Run `python runhost_check14.py "$runner" "$work"` after publication.
[This second check](runhost_check14.py) reads the actual submitted
PCB files with the Haslam snapshot reader, independently of the KiCad
writer, and compares them directly with the enrolled human originals.
It does not use the placement request or intermediate pose as the
expected answer. All 33 rows (27 distinct output files and eight source
boards) had identical reference and final pose digests, matching footprint
IDs, sides, terminal numbers and nets, and unchanged sidecar digests.
See [final pose receipts](run-host-verified-poses.json).
