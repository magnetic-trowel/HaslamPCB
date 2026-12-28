# Reference continuity on saved copper

Run `haslam-review board.kicad_pcb --checks checks.json` using the signal
and intended reference layers from the design. Example `checks.json` for a
four-layer board with a clock routed on the outer layers follows.

```json
{
  "returns": {
    "CLK": {
      "reference": "GND",
      "anchor": "J1.1",
      "layers": {"F.Cu": "In1.Cu", "B.Cu": "In2.Cu"}
    }
  }
}
```

Each key inside `returns` is a signal net. Give every routed layer a
reference layer. The optional anchor names one pad on the reference net.
When omitted, all reference pads must be connected. With no such pads,
the report warns that it can only describe copper geometry. A split
reference with an explicit anchor counts only copper connected to that
anchor. Review the warning and check that the receiver uses that same
component. Floating metal can hide a gap if no anchor is available.

* `projected_mm` sums signal stroke centerline lengths including branches.
  `uncovered_mm` sums the parts outside the nominated copper shadow.
  `gaps` locates each uncovered interval on its originating stroke.
  This catches arbitrarily angled cuts without choosing a sampling pitch.
  Arcs use the router's chord approximation. Overlapping strokes count
  separately. A trace centered over a narrow strip can have zero uncovered
  length while still lacking a useful plane.
* `transitions` lists layer pairs touched at each signal via or plated
  contact. A positive area of additional copper must meet each land. A
  candidate must make direct contact with both return layers. An unused
  annulus or blind via ending short cannot qualify. For a
  `direct_contact_candidate`, `nearest_mm` is the distance between land
  centroids in the board plane. Inspect the proposed contact and the
  copper leading to it on both layers. `same_reference_layer` leaves
  antipad interruptions to the projection check. `no_direct_contact`
  warrants checking for a multivia route or alternative reference transfer.
  `unmapped_contact` means a connected face lacks an explicit assignment.
* Missing or stale zone data, unsupported contacts and ambiguous anchors
  withhold a result. Saved pours remain conditional on a native refill.
  Rerun on a fresh snapshot after an edit and compare both metrics,
  transitions, terminal groups and warnings. A removed stroke can lower
  the reported gap length simply by opening the signal.

These are geometric screens. They do not trace actual current, calculate
detour length, model capacitive transfer or establish an impedance or EMI
limit. The optional microstrip values in the report describe an ideal
uniform cross section even where this screen detects a gap. Use the
appropriate field and loop checks when deciding between alternatives.
