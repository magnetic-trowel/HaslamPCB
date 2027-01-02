<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# R16 • Return current, spreading and independent alternatives

[Experiment](runner.md) · [Enrollment](ENROLLMENT.md) · [Copper edits](COPPER.md)

This study tests an offline PCB skill. The author supplies intent, orientations,
loads, cooling and physically meaningful drive and sense pins. Generic code
chooses candidate poses, explores copper edits and measures saved results.
There are no placements, circuit names or cost thresholds in the planner.

## What changed

1. [Provisional sheets](../../../../haslam/src/haslam/review/placement_sheet.py)
   solve unit DC current on declared zone outlines clipped by the substrate
   and trial obstacles. Each graph edge is checked against the entire
   polygon to avoid shorting narrow slots. Trial tree paths supply trace
   legs where available. Missing trace legs use independent detours.
   Directed segment moments give a regularized planar mutual estimate.
   Compare the two signed samples before proposing a direction.
2. [Automatic child staging](../../../../haslam/src/haslam/review/copper_followup.py)
   saves independent copies and an inventory for width, combined and
   receiver-sensitive edits. Native refill and DRC remain separate.
   Remeasure each saved copy against the same parent, intent and loads.
3. [Placement objectives](../../../../haslam/src/haslam/review/trial_place.py)
   include heat-source interaction and reflected sources near bounding
   edges. A surface-film solve then tests declared component power,
   landing locations and nominal zone spreading on the actual outline.
   Plane access is ideal. Heat assumes 1.6 mm substrate, 35 µm zone
   copper and perfect vertical mixing. These are pre-route scenarios.
   They do not include final via resistance, final copper losses, skin
   or proximity effects, or junction-to-board thermal networks.
4. Preserve the author and an independently replayable alternate.
   Use provisional quantities only to order routing experiments.
   Evaluate each complete drawing independently. Keep conflicting
   objectives separate.
5. [Selective comparison](../../../../haslam/src/haslam/review/selective.py)
   can repeat the baseline, possible minima and possible runners-up on
   additional grids using verify_axes. Always include all layouts for
   magnetic axes. Keep original and refined measurements separate and
   hold changes of leader. A portable replay is local evidence. The
   campaign uses an independent full solver on all eligible drawings.

## Version boundaries

* R15 control 0.13.0, wheel digest recorded in [runner.md](runner.md).
* R16 frozen 0.14.0, wheel SHA-256
  `36fdf790f4b22897113c6eeef02b87cc4c4446fbb11513206070911595b953fd`.
* R16 follow-up 0.14.1, wheel SHA-256
  `852113352a4ce9f08fff27922d3009ef904e152e820187b6eb98474d0dc9fb0c`.
  This retries missing non-plane detours at half and third pitch, keeping
  both field pitches fixed. The [offline replay](replay16.py) checks the
  exact original requests and original pair of placement IDs. No new
  author response, routing run or winner credit is inferred. The first
  and alternate estimates were both available at both pitches on 4/8
  starts initially and 7/8 with retries. A separate experiment doubling
  the two field grid densities covered 6/8. A fourth detour subdivision
  did not fix the final missing pair. The retry version changed the order
  of the leading pair on three starts. Neither extra coverage nor
  changed scheduling establishes better final layouts.

## Verification

Both packages passed 1,053 reviewer tests with 13 subtests. The final
skill zip SHA-256 is
`4e024a7aeeed277bc2e8012d1df28bb359e8e7dc8fa6ca3e8e00fa78bcd6255d`.
Use [the first placement guide](../../../../plugins/haslam/skills/review-pcb/references/first.md)
for CLI examples. The offline package has no CAD installation dependency.
Native and independent full field evidence require external tooling.

The metric and leader code is shared with R15. Rerunning it on the R15
cohorts produced byte-identical gates, axes and leaders. For each axis,
a lead requires nonoverlapping intervals, matched grids and agreement
of all applicable methods. Joint claims require a single witness.
A missing layout is a yield failure and cannot establish a physical win.
The human board is repeated across seeds. A human whose refill changes
is only an as-saved reference.

The strict experiment preserves source identity requirements. A separate
installed-layer diagnostic uses only physical copper layers when
comparing pad declarations. No candidate gains primary credit from
this diagnostic. The repeated pitches for missed barrel contacts are
also separate. Both preserve the originally routed copper.

Use the frozen native and field artifacts described in the enrollment
and add the R15 harness directory to PYTHONPATH. Run against fresh
output directories. The control report requires the independent
alternate cohorts. Use --installed separately for the layer diagnostic.

```sh
python results16.py "$root" "$out" primary
python results16.py "$root" "$out" gallery
python results16.py "$root" "$out" control
python replay16.py "$root" "$retry_zipapp" "$root/lead/patched"
```

The [local selector](local16.py) consumes native gate receipts before
running the portable program. Set R16_CLI to the frozen zipapp. Use
--evidence in the pinned referee environment, run the local screen in
the ordinary environment, then --grade with a separate output CSV.
Only independently qualified pairs are eligible.
