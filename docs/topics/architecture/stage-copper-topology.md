# Experimental single-layer copper proposals

The opt-in module `haslam.stage.copper_topology` explores additional copper
between a driven DC land and a fixed exit. No production search calls it.
Keep the original stage until a candidate has been qualified on its own
refilled board. Do not use the DC surrogate to optimize a switching node.

## Generate one trial

Use a KiCad 10 stage and matching project sidecars. Resolve the terminal from
the circuit and the load from the operating scenario before calling the
adapter. A terminal is a pair of strings giving reference and pad number.
Duplicated lands on the selected layer are unsupported.

```python
from haslam.board.kicad_file import load
from haslam.route import drc
from haslam.route.critical_recheck import fills_of
from haslam.stage import copper_topology as ct, interface

board = load(str(src))
old = fills_of(str(src))
window = ct.exit_window(board, old, exits, net, terminal, amps,
                        pitch=0.05, margin=2.5, minimum=feature_mm)
area = 0.35 * window.variable.sum() * window.pitch**2
proposal = window.propose(area, method="density", rank_components=True)
# Use a new destination with copies of the original project and custom rules.
proposal.write_soft(src, dst, net, layer)
report = drc.summary(drc.run(dst, dst.with_suffix(".drc.json"), cache=False))
if report["errors"] or report["unconnected"]:
    raise ValueError(report)
after = fills_of(str(dst))
added = ct.refill_delta(old, after, net, layer)
contract.check(load(str(dst)))
interface._verify_ports(dst, exits, fills=after)
post = window.solve(window.base | window.mask(added))
```

The site must supply the original interface contract, actual exits and a
manufacturing minimum. Keep the full exit set and verify approach direction,
landing width, pad identity, locked items, rule warnings and assembly policy.
Reject solver failures and displaced copper. Recompute the full DC plan,
independent terminal stress, switching quotes and coupled thermal response
as in `stage_feedback.refine`. Verify on finer matching meshes. Do not add
independent stress losses to simultaneous heat. These calls never authorize
via-in-pad, introduce vias or change component poses.

## Comparison and limits

* `uniform` ranks by distance from fixed copper. `boundary` repeatedly
  exchanges pixels using smoothed sensitivity at the conducting frontier.
  `density` uses a filtered cubic conductivity model and a bounded volume
  update. The two-contact derivative is for a resistive sheet at 20 °C.
  Fixed pads are equipotential only inside the selected contact masks.
* The budget is in added square millimetres before opening. A fixed threshold
  overrides the final pixel count. Distinguish the relaxed field, selected
  polygon, actual fill and whole-board result. Match finished area separately.
  Current maps show half the absolute incident edge currents per cell.
  Heat maps show deposited joules per second, not temperature.
* A custom `Window` takes a connected conductor, authorized design polygon,
  source and sink shapes, pitch in mm, thickness in µm, positive current in A
  and minimum feature in mm. Exclude all protected corridors before use.
  The board adapter reserves landing disks and keeps new copper within the
  local copper hull. It cannot encode every external approach or custom rule.
* Four-neighbour connectivity rejects diagonal-only paths. The converter
  opens by half the requested feature, retains an attached component and
  bounds simplification to a tenth of a pixel. Component ranking compares up
  to eight surviving polygons. Refill still decides necks, gaps and islands.
  Reject coarse grids that miss contacts or bridge a physical gap.
* Prefer `write_soft` when other zones compete. It raises existing priorities
  together if zero is occupied and refuses a shift around protected objects.
  `proposal.zone` provides the high-priority tuple for a controlled comparison
  with `critical_write.append_items`. A clean DRC alone cannot exclude changes
  to remote ground fill. Compare every layer with `refill_delta`.
* Run `python -m pytest -q haslam/tests/test_stage_copper_topology.py` with
  pcbnew available to exercise the deterministic refill and analytic fork.
