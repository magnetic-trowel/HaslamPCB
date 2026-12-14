# Transition proposals under fixed placement

Use this opt-in experiment after a native refill, before pricing a larger
placement change. Keep the unmodified host and a neutral refill as controls.
No default behavior changes. The search produces disposable proposals only.

## Integration

Stage 03 supplies barrel_audit, barrel_move and port_cuts at 2bd756e8.
Stage 07 supplies host_cuts and host_repair at 2d5da259. Inject these from
an isolated peer overlay. Basic geometry tests run without the overlay.

```python
from haslam.stage import cut_routes as cr, barrel_audit, barrel_move, port_cuts
from haslam.stage import host_cuts, host_repair

def screen(board, fills, net, cases):
    return cr.inspect(board, fills, net, cases, audit=barrel_audit,
                      bundle_flows=port_cuts.bundle_flows, bound=host_cuts.bound)

before = screen(board, fills, net, cases)
for option in cr.covers(board, before, editable=editable, sizes=inventory,
                        plans=host_repair.plans, limit=plan_count):
    path = cr.stage(source, fresh_directory(), option, render=barrel_move.render)
    trial, actual = refill_and_reload(path)
    after = screen(trial, actual, net, cases)
    compare(option, cr.island_delta(before, after), after)
```

Supply balanced signed ref.pin currents in amperes, one dictionary per
physical case. Hold the contact identities and ordering fixed across trials.
The caller supplies fresh_directory, refill_and_reload and compare. Never
use a report after changing the source geometry. Positive side follows
the first sorted span. Compare by UUID and layer, ignoring transient graph
indices. New contacts are projected out only for original island comparison.
Inspect the complete new group list separately.

- A joint rejection rules out every convex mixture at the specified DC
  rise allowance. A surviving mixture can hide a failed corner. Use covers
  for all corners, including when the joint screen survives. Supply editable
  through-via UUIDs and authorized (outer diameter, drill) pairs in mm.
  Inspect tied and costlier choices after independent vetoes. The solver
  excludes supersets of returned plans. Use additional inventory trials
  when a larger parallel bank is warranted.
- For a clearance conflict try slide with a physical travel allowance in mm.
  It moves the nearest center and drags unlocked straight segment endpoints.
  Curves, ambiguous attachments and collapsed tracks require separate work.
  Proposed centers and tracks must be checked together.
- For fixed drill stock try twins on two-layer hosts. Supply center pitch
  in mm, angular sample count and editable IDs. It copies each affected
  through via and bridges both faces. Use ranks={uid: 1} to try a distant
  site after refill fragmentation. Larger ranks sample uncovered angles.
  Keep distinct_lands enabled. Intersecting ideal lands merge in the sheet
  model and can force exactly equal currents. Disabling this guard is
  diagnostic only. Local scores approximate exposure to neighboring pours.
- For planar alternatives call bypasses per group. The step in mm controls
  visibility search resolution. Lane sizing uses the host default rise.
  The alternatives generator is a witness-driven ablation for individual
  edits and serial controls. It assumes every unlocked through via on the
  group is editable. Filter permissions explicitly before staging.
  Disabling preserve_fill permits exploratory displacement only.

## Acceptance

Run native refill, DRC, opens, pad and locked-item checks, actual assembly
policy, original zone priorities, unchanged placement and hole rules. Measure
raw copper loss on every foreign layer including routed conductors. A small
local cut can disconnect a remote island. Keep every existing return,
clearance and thermal veto. Rebuild signed contact geometry, terminal losses,
hot sharing and periodic RMS with the full bank after every change. Use
unheated reference resistances and apply any half-barrel temperature
correction once. Require actual fabrication inventory, plating, waveform,
impedance, cooling and package limits. No passing DC bound certifies a design.

Run `python -m pytest -q haslam/tests/test_stage_cut_routes.py` with kit Python.
