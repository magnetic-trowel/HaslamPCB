<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Does projected exit conflict predict routing?

Before routing, join pad centres with a tree on each net. Compare segments
and other pad boxes using the net class width and the larger required
clearance. Use a spatial index. Track projected same-face spacing deficits
in millimetres. Count segments that need an unassigned layer transition
separately. Track loaded and sensitive conflicts as distinct dimensions.
The model includes plane demand as chords. A penalty can count several
different ways to solve one blockage. This is a pressure estimate, not
a proof of channel capacity or a current rating.

[Replay](pressure13.py) uses the saved choices in the earlier R12 study.
It checks both PCB hashes and verifies the movable poses against the
placed file. It never reroutes them. Compare within circuit and seed
only. Run from the R13 campaign directory with the checkout's
`haslam/src` on the Python path.

```sh
python pressure13.py "$r12/runs" pressure.json
```

The first implementation required a saved software request. It therefore
missed 35 distinct literal or retry placements. The initial 180 records
gave 113 agreeing open-count directions, 60 reversals and 181 ties.
The fix uses the fixed set in the common trial ledger. Scope is now
215 unique placed file digests within 40 starts on 20 circuits. Across
320 slots, 62 lacked a saved choice or final open count and 43 repeated a
placement. The median time for the conflict calculation alone was 58 ms.
Reading, geometry setup, the fitter and actual routing cost extra.

| Comparison on the corrected sample | Fewer opens predicted correctly | Reversed | Projection tied |
|---|---:|---:|---:|
| Different open counts | 149 | 100 | 0 |
| Only one connected | 81 | 39 | 0 |
| Only one connected, loaded conflicts alone | 76 | 44 | 0 |
| Only one connected, sensitive conflicts alone | 54 | 46 | 20 |
| Only one connected, unmatched transitions alone | 0 | 11 | 109 |

264 additional pairs had equal open counts. Pair counts reuse jobs and
circuits. Connected means zero opens here. It makes no claim about
DRC, net identity or physical performance. Routing noise and wall-clock
contention also affect these counts. Keep literal and fitted controls.

## What changed on the new boards

The frozen R13 comparison tested the pressure suggestion first. In
release 0.11.0, `exit_plan.route_order` starts with the first legal
checked proposal and places the pressure experiment and independent
construction in a deduplicated queue. Explicitly tried IDs and
intent-rejected poses are excluded. The full geometric alternatives stay
available. The same menu also works when comparing several concepts.
This revision followed first-round evidence. A fresh authoring trial
is required to assess its effect on yield.

Replaying the Serial board at an enlarged thermal grid step exposed
a different constraint. Its four-layer conforming mesh required
39,761 vertices even with a single rectangular background cell,
or 159,044 unknowns before ordinary background refinement. A 16 mm
step still exceeded the 160,000-unknown portable budget. A 32 mm step
fit but left just three by one subdivisions. Keep the unresolved heat
flag. No decision here substitutes that coarse background for a
converged temperature.
