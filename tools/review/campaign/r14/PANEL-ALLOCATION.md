<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Placement menus and charge resolution

Electrostatic comparisons use the same origins and pitches for every
candidate. If a placement moves the driven pads a long way, the common
set of regions requiring fine panels expands. With a bounded number
of panels, the solver can lose resolution on a different PCB in the
same menu. An extra depth of refinement near one electrode may reduce
the number of panels available to another.

## Development comparisons

Group the [earlier 45 layouts](CHARGE-REPRO.md) by circuit to make nine
simultaneous comparisons. This is a different geometric experiment from
the original single-layout controls. Use all three grids, a full
one-volt solve at each, the same 1,800-panel nominal fine limit and
existing geometry retry. Compare medians with the archived reference
grids, contact coverage and panels. Preserve overlapping intervals,
electrode sign failures and geometries that could not achieve a
distinct refined grid.

* The shipped routine builds a shared tree around **all** driven and
  receiving geometry. It allows up to two additional subdivisions on
  clipped tiles near a receiver. Keep it as the control.
* In `aligned`, only test the local source and receiver within the same
  layout in the clipped-tile test. Keep the shared tree. In `once`,
  allow one extra subdivision in that test. Combine them in `aligned_once`.
* In `local`, share the origin, pitch and outer grid, but use the
  current drawing's source, receiver and any additional named focus for
  local subdivision. In `minimum`, do this and initialize the common
  step with the smallest individual source scale.

| Method | Held designs | CPU s | Receiver median / p90 / max absolute discrepancy, % | Direction agrees | Screen alone | Reference alone |
|---|---:|---:|---|---:|---:|---:|
| Released | 0 | 98 | 10.32 / 17.82 / 48.69 | 408 | 19 | 79 |
| Aligned | 2 | 85 | 9.84 / 15.86 / 48.69 | 393 | 18 | 89 |
| Once | 0 | 109 | 11.89 / 19.40 / 47.86 | 438 | 11 | 49 |
| Aligned once | 2 | 95 | 11.40 / 15.61 / 47.86 | 428 | 35 | 54 |
| Local | 0 | 85 | 9.82 / 15.82 / 72.98 | 406 | 17 | 81 |
| Minimum | 0 | 91 | 8.81 / 17.28 / 52.07 | 428 | 17 | 59 |

[The reader](allocation14.py) verifies archived layouts by digest, checks
registration and evaluates disjoint ranges. The 739 within-circuit
pair comparisons include the drive, reference sum, exterior charge and
individual receivers. Both aligned ablations hold two Motion drawings
and leave 734 comparisons. Counts with no direction on either side are
omitted from the table. No two separated directions oppose one another
in this development set. These are dependent measurements and a layout
with many alternatives contributes more comparisons. The receiver
sample has 71 readings, 67 for the two ablations with holds. CPU totals
cover geometric allocation and successful charge solves, excluding
loading, unsuccessful attempts and the separate reference.

Reducing depth increases the number of confirmed directions and worsens
typical receiver error. With one extra level the maximum exterior
discrepancy increases from 11.23% to 26.32%. Starting at the minimum
source scale improves typical receiver discrepancy, but the source
median moves from 8.96% to 10.21%. None of these alternatives was
used to select a drawing in the fresh campaign.

## Rechecking placement and routing decisions

Later we repeated three variants on the 22 multi-layout placement
portfolios and 26 multi-layout edits. These circuits had already
been used in the experiment. This is a post hoc sensitivity check.
No variant gets to change an eligibility rule, handoff or primary grade.

[The replay](mesh_replay14.py) reproduces the original client input order
even when JSON object keys were sorted. Fifteen placement comparisons
needed that correction. The [assay](registration14.py) checks the
input hashes and matches the control pitches, origins and valid full
precision intervals to the archived client. One eligibility mismatch
and all nonphysical electrode signs withhold the entire affected
portfolio in every relevant arm. Charge coverage here says nothing
about other comparisons a client may refuse.

| Variant | Placement / edit usable | Placement / edit CPU s | Confirmed separated | Opposite | Referee only | Screen only |
|---|---:|---:|---:|---:|---:|---:|
| Released | 17 / 22 | 359 / 590 | 442 | 0 | 154 | 2 |
| Once | 19 / 22 | 231 / 210 | 484 | 5 | 220 | 1 |
| Minimum | 20 / 23 | 542 / 623 | 614 | 0 | 209 | 1 |

Of the 1,098 requested comparisons, 261, 168 and 75 respectively
were held before scoring. The count includes repeated drawings in
different experiments. CPU time covers grid construction and successful
field solves only. The shallower subdivision saves time and introduces
five opposing directions on placement portfolios. Keep it disabled.

The common set contains 125 matched drawing observations per quantity.
Compare the midpoint of each client interval with the independent
reference center. Values below are percentages of the latter.

| Variant | Drive median / maximum | Receiver median / maximum | Exterior median / maximum |
|---|---:|---:|---:|
| Released | 10.0 / 34.6 | 13.2 / 33.1 | 3.64 / 25.0 |
| Once | 10.5 / 34.6 | 14.0 / 144 | 3.30 / 35.9 |
| Minimum | 10.0 / 36.6 | 11.5 / 47.0 | 3.47 / 25.7 |

Local refinement helped most on the moved placements. It increased
the largest receiver discrepancy on Gain 58309's edit from 21.4% to
47.0%. No new default was selected from these answers. On future
circuits compare both registrations without seeing outcomes, report
the union where both have support, and withhold a recommendation
when a sign or relative ordering depends on the mesh. Do not retry a
failed numerical check until it happens to support a preferred route.

Run under the 0.12.7 source environment with single-thread numeric
libraries, on the frozen 0.12.4 input folders. Keep the output and
its sibling with suffix `-ordered` together.

```sh
python mesh_replay14.py "$WORK" "$WORK/panel-replay"
python registration14.py "$GRADE" "$WORK" "$WORK/panel-replay" panel-check
```
