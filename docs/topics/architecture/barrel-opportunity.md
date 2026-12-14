# Ranking through-via additions

Use this optional second pass when a thermal gradient suggests a through
connection or several competing hot spots make the first derivative unreliable.
Keep the current sensitivity field for broad searches. Use the finite score on
a masked shortlist and the actual refilled geometry for decisions.

## One path through the stage

1. Run the existing load and thermal analysis on the unchanged host. Create one
   BarrelMap per converged case and grid. For fixed_drive, pass
   `on_converged=lambda s: maps.append(BarrelMap(s))` to capture redistributed
   sources exactly once. The hook receives a borrowed Scene. Only read it.
   Never load the same rail through a second feedback model.
2. Ask cut_routes.twins for separated alternatives. Keep their original
   coordinates and every physical key. Supply the same options to each case.
   On ordinary thermal candidates call evaluate with (x_mm, y_mm, drill_mm)
   triples, or field(drill_mm, mask=sites) for a finite cooling map.
   Positive values mean cooling. NaN means unevaluated. Exclude existing
   holes, pads and prohibited sites with the caller's mask.
3. Call rank_twins(scenarios, options, rise_K=budget) within each cost tier.
   It orders by the smallest remaining thermal margin over board and packages,
   across the supplied grids and scenarios. matched_gain_K is the observed
   range of changes to that margin in like-for-like comparisons. Check the
   same parent, registration, load and package assumptions before calling.
   The result retains ties and has no passing state.
4. Hand the ordered costs to share_moves.price_tiers. Its evaluate callback
   must rebuild geometry, refill, check assembly, clearance, access, pad
   authorization, displaced copper and connectivity, then re-solve the signed
   currents, impedance, package and thermal constraints at each required
   case. Only complete independent checks count. Escalate after veto.
   Never substitute the finite map for the LLM operating-limit calculation.

## Numerical scope

With temperature slopes removed from the conductance diagonal, let A be
the stable thermal matrix and T the baseline temperature rise. Each column
of B transfers one watt between adjacent layers at a proposed site. G
contains the plated-wall conductances. Reuse the shifted factor to form
Z = inverse(A) B. The predicted field is T minus Z times the solution of
(inverse(G) + transpose(B) Z) f = transpose(B) T. Recompute the peak over
all active cells. This captures shared spreading paths, peak migration and
temperature-dependent losses at fixed currents. Distinct holes landing in
one raster cell add in parallel and report one resolved site. Refine that grid.

The default response cache holds at most 16 MiB of column data per map.
Use cache_bytes=0 for one-off probes. The sparse factor and temporary dense
arrays for a joint solve are additional. Work grows with the number of
distinct site and dielectric pairs. Rebuild after any change to the host.
The approximation omits new lands, traces, hole removal, current redistribution
after edits and changes in airflow. Package and board margins can move in
opposite directions. A favorable estimate never qualifies a layout.

## Checks

Run `python -m pytest -q haslam/tests/test_stage_barrel_opportunity.py haslam/tests/test_stage_contact_closure.py`.
Stage 08 signed stack tests are optional. The core tests compare complete
thermal solves on two and four layers, a cutout, fixed heat, package slopes,
interacting sites, shared raster cells, cache and masked map behavior.
