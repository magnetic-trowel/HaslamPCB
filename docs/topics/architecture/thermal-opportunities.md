# Finite thermal opportunities

Add `--thermal-opportunities` to a fresh stage synthesis run to replace the spreader proposal policy. The flag is off by default. The Python entry points are `thermal.Screen(full, facts, opportunities=True)` and `thermal.evaluate(..., opportunities=True)`. The load plan, thermal solver, terminal stresses, loop quotes and existing eligibility checks stay in place.

## Reading the result

The thermal result retains the existing schema. Each request describes one alternative. Never sum the gains of different requests or add package benefits to the peak reduction. Rebuild the menu after accepting any edit. The stage identifier scopes the exclusive group.

- `geometry` and `stitches[].xy` use the declared frame in mm. Use `thermal.placed` with the current placement and layer flip, including for a back-side pose. Stitch-only alternatives carry empty pour geometry and require through vias. Consumers that cannot write stitches should skip those alternatives.
- `connected_mm2` sums touched terminal-connected components on the requested layer. `added_mm2` excludes overlap. For a stitch, added pour area is zero. `neck_mm` is the minimum requested connection width. Geometric erosion screens narrow channels. Recheck the resulting neck and barrel capacity on the refill.
- `gain_K` is the predicted decrease in the worst signed board or junction excess. `shared_package_gain_K` gives the individual junction changes, including warming. `remaining_K` clips the worst excess at zero. A predicted target has no verification authority.
- `opportunities` records distinct raster trials, including rejected probes. The default areas are 4, 12 and 32 mm². Compare achieved increments because obstacles, necks and rounding can prevent an area match. The field seed is the nearest available increment to the board peak. The control seed is the nearest existing return. A separate bridge probe joins the closest region to a larger reservoir. Off-pad stitches require copper on both faces.
- `uncertainty_K` stays null until a comparison exists. On matched summaries, `thermal_opportunity.check_gain` returns the absolute discrepancy between prediction and measured change in worst excess. This includes mesh and refill effects. It is not a statistical confidence interval. The synthesis confirmation records the board peak discrepancy separately, including any simultaneous edits.

## Integration

Use the same source, injections, project, fabrication permissions and cooling conditions throughout a pair. Record feeder shortfalls, unspecified exports, package model sources and unsolved rails. The finite probes reuse the current heat source map and re-solve temperature dependence and the layer network. They cannot establish electrical connectivity or qualify a board. A floating island cannot be used as a terminal root.

On the parent board, obtain placed choices from `haslam.elastic.stages.thermal_requests`. If a pour would cover a foreign pad, `obstruction_moves(board, placed_request)` returns advisory translations for unlocked surface parts. Enforce placement intent and reroute before considering them. For each attempted edit use KiCad refill and DRC, validate the pad contract, fabrication and exit approaches, and repeat electrical and thermal evaluation. Use `fulfillment(placed_request, previous_grid, current_grid)` on co-registered grids to measure partial delivery. Never scale the old forecast by the filled fraction. Recompute both scenes at matching finer pitch with fresh fills. Keep the original design when the edited geometry fails or the numerical improvement does not survive.

The isolated boundary estimates continuation into remote laminate. A complete board requires its own operating facts, real sinks and adjacent loads. Neither a favorable gradient nor a finite solution overrides an unverified current path, process or temperature limit.

## Replaying a qualified fallback

To isolate proposal quality from earlier routing decisions, first synthesize without the flag. Keep the original source input, sidecars, exported stage and work directory together and unchanged. Given a root with one `sample/stage.json` and its adjacent `sample/stage.work`, try two more feedback steps on the same winner in fresh directories.

```sh
python tools/research/elastic/stage_feedback.py "$ROOT" "$RUN/control" 1-0 --jobs 1 --steps 2
python tools/research/elastic/stage_feedback.py "$ROOT" "$RUN/probe" 1-0 --jobs 1 --steps 2 --thermal-opportunities
```

The project number uses sorted files starting at one. For direct synthesis exports the second number indexes successful modules starting at zero. For aggregate exports with a groups table it indexes that table. Verify cell identity first. The result is a separate candidate, with the original fallback left intact. This replay assumes default placement context. Repeat the parent placement and capacity checks before integration.

## Adjoint maps

Use an immutable `thermal.Scene` with the same plan, exits and KiCad fills as the control. The optional API works on routed and isolated scenes. The solver already provides the linearized network and sheet gradient used by `excite.heat.value_maps`. Here the objective is a specific junction or the current hottest board cell, with equal weights at ties.

```python
from haslam.stage.thermal_sensitivity import sensitivity, frontiers, ranked_patches

peak = sensitivity(scene)
junction = sensitivity(scene, ref=part_ref, drill_mm=0.30)
for net, k, mask in frontiers(scene, fills, cells, exits):
    values = junction.additions()[k][mask]

for net, layer, goal, polygon, score in ranked_patches(
    scene, fills, cells, exits, ref=part_ref, areas=(4., 12.), seeds=2
):
    trial = scene.solve((layer, polygon))  # fixed-flow screen only
```

One steady solve and one adjoint solve per target give derivatives across all layers. The adjoint includes copper and component temperature coefficients. Sheet coverage is a continuous variable on a discrete mesh. Arrays use layer, row, column order. Cell centers are origin plus pitch times (column + 0.5, row + 0.5) in mm. Positive means cooling. A small coverage increase df has predicted benefit `copper_K_mm2 * pitch_mm**2 * df` in K. Existing copper is masked by `additions()`. The 2-D barrel field uses the same adjoint and sums contributions across all dielectric gaps, per fraction of a through barrel at the given drill. It omits landing changes and fabrication constraints.

A finite patch can saturate a weak thermal path, move the hotspot or redistribute current. Use derivatives to rank seed locations, never as a guarantee of finite gain. The frontier filter considers return copper, room and approach geometry. It does not prove a legal connection. Run the full feedback checks on each proposed edit. A nonconverged, unexcited or runaway scene cannot yield a map. Independently check rail coverage and operating assumptions even when it can.

## Finite copper edits

Use this optional proposal step on an immutable, freshly excited Scene. No default search policy changes. For a routed board, prepare a normalized board with fresh KiCad fills and a matching source with its intent sidecar. In the kit Python environment run the following from the repository root.

```sh
python tools/research/elastic/stage_patch_probe.py "$SOURCE" "$REFILLED" --cell "$CELL" --area 4 --pitch .175 --budget 58000
python -m pytest -q haslam/tests/test_stage_thermal_opportunity.py haslam/tests/test_stage_thermal_sensitivity.py
```

The probe prints fixed-flow comparisons for each proposal, including setup and solve times. It does not write geometry. Match power assumptions and achieved pitches when comparing alternatives. The cell selects the return net. The default target is the hottest modeled junction, which may belong to a different cell. Supply `--ref` for a specific package.

```python
from haslam.stage.thermal_sensitivity import PatchModel, finite_patches, sensitivity, mesh_evidence

field = sensitivity(scene, ref=part_ref, finite=True)
link_only, center, star = field.finite  # K per whole empty cell
offers = finite_patches(scene, fills, cells, exits, ref=part_ref)
model = PatchModel(scene, ref=part_ref)
gain = model.gain(layer, new_union, removed=old_union, rings=8)
evidence = mesh_evidence([(old_coarse, new_coarse), (old_fine, new_fine)], ref=part_ref)
```

Use complete before and after all-net metal unions on the same layer. Rasterizing vector differences can misclassify cells centered exactly on the old or new boundary. A pure ownership change has no sheet effect and can have a large electrical effect. Re-solve both nets. Full-cell estimates use exact changes of harmonic edge conductance followed by local relaxation. For each connected candidate the patch solver retains neighboring cells on all layers and package nodes. It adds global modes for the temperature field, adjoint and uniform offset. Increase rings to check truncation error, particularly for removals. A full-domain solve loses the speed advantage. The original derivative, cell estimates and patch predictions all refer to the original target. A moving peak can change the ranking.

For an optional converter response, pass `response=cycle_response.correction(scene, network, derivative, vin=vin, ref=part_ref)` to PatchModel or finite_patches inside the matching Stage 12 observation callback. This uses a frozen current feedback slope. Rebalance the winner independently. A matching field alone cannot prove input identity.

Rebuild after any pose, contact, port, routing, hole, source, sink, mesh, weight or target change. Compare actual refill against the request with fulfillment. Use matched thermal summaries in mesh_evidence, including each required load separately. Keep the incumbent on a reversal or unresolved comparison. No order certifies a design. Confirm all electrical, package, cooling, assembly, exit access, neighbor and host checks with independent evidence.

## Matched connector stress test

Use a disposable refilled host with external load evidence. In the kit environment run

```sh
python tools/research/elastic/stage_export_probe.py "$source" "$refilled" \
  --cell "$cell" --sink "$output" --splits "$fractions" \
  --cycle-source "$input" --check-waveform
```

Supply JSON mapping each ambiguous component.pin to a list of fractions in physical pad order. Use {} when unambiguous. Bracket uncertain splits including both endpoints. These are prescribed current shares, never inferred package bonds. The scenario replaces an implicit connector estimate with the full converter output. It does not authorize the load. Omit the last line for a standalone static screen. The optional switching run requires cycle.py and operating_cases.py from Stage 12 J112-final on the stage package path. The Scene hooks here suffice. Use one external-diode buck in continuous conduction. Check extra loads and device priors independently.

With positive current into copper, put output withdrawal and its return in the output basis, input feed and its return in the input basis, and leave the pulse basis local. Solve input power including losses. Compare the five-map result against two direct quadrature solves per state at the converged duty. This checks quadratic sheet heating with fixed current patterns. It cannot validate the waveform, inductance, lead impedance, interface resistance or winding DCR. Mean path limits omit RMS crowding. Record actual mesh pitch and repeat with finer pitch, increased cell budget and finer sheet pitch.

For paired copper experiments, stage a control and two separate copies. Pass thermal_export.overlay(board, output_net, amps, scale=scale) as zones to critical_write.append_items with scales 1.04 and 1.44. Only narrower unlocked straight runs receive requests. Refill each independently. Check displaced return copper even if output drop improves. On the wider refill, build a static full-board Scene with the distributed export_plan injection. Compare two independent return stitch seeds on a two-layer board with one return.

```python
import numpy as np
from shapely.geometry import Point
from haslam.stage import thermal, thermal_opportunity as op
from haslam.stage.thermal_sensitivity import sensitivity

result = scene.solve()
ref = max(result["packages"], key=lambda r: result["packages"][r]["junction_C"])
field = sensitivity(scene, ref=ref)
m = scene.grid
net, k, layer, _, old, room, block = next(thermal._rooms(scene, fills, scene.plan["cells"], []))
assert k == 0 and len(m.names) == 2
land = op.rooted(m, layer, net).intersection(op.rooted(m, m.names[-1], net))
score = np.where(m.cells_in(land) & m.active, field.barrel_K, 0.)
proposals = {}
for name, data in [("hot", field.rise_K[0]), ("barrel", score)]:
    if np.nanmax(data) > 0:
        y, x = np.unravel_index(np.nanargmax(data), data.shape)
        target = Point(m.x0 + (x+.5)*m.pitch, m.y0 + (y+.5)*m.pitch)
        proposals[name] = list(op.stitch_sites(m, net, old, room, block, target))
```

Apply each proposal separately with new via IDs, then refill. Require fresh connectivity, clearance, assembly permissions, access, neighbor, drop, loop and coupled thermal checks. Keep the control on any unresolved gate. For a separate single-layer fixed-power experiment, expose Stage 08 J108-727f contact_sheet.py on the stage path and run test_stage_interface_partition.py. It checks interface partition at both endpoints and midpoint with lead loss at the package. Do not add those packets to an existing sheet loss for the same metal.
