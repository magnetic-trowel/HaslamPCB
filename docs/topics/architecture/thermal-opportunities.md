<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Stage thermal screen and copper requests

Scope: the electrothermal stage scene `haslam.stage.thermal`, its copper requests (default spreader policy and the
finite-probe policy `thermal_opportunity`), the cooling bounds, and the connector export helpers in `thermal_export`.
Not here: post-route current and ambient brackets -> [operating-limits](operating-limits.md); the closed-loop copper
search that consumes requests -> [stage-connectivity](stage-connectivity.md#closed-loop-copper-refinement).
Keys: haslam.stage.thermal, package_plan, Scene, Screen, evaluate, annotate, spreading, summarize, cooling_budget,
placed, thermal_requests, thermal_opportunity, survey, patches, stitch_sites, rooted, fulfillment, check_gain,
obstruction_moves, --thermal-opportunities, opportunities, stage.cooling.diagnose, thermal_export, overlay,
split_contacts, export_plan, host_cycle, haslam.stage.thermal/1

## Load plan and scene

1. `package_plan(full, facts)` builds one sustained load vector from the source circuit before extraction: package
   powers (`P_sustained_W` replaces the modeled part heat), power slopes, junction resistances `R`, sink conductances
   `sink_G`, ambient `T_amb_C`, film `h_W_m2K`, pad injections, `supply_limits` and `shortfalls` (loads a weaker
   upstream feed cannot deliver).
2. `Scene(board, fills, plan, exits=None, pitch=0.35, budget=14500, sheet_pitch=0.25)` rasterizes the layers, solves
   each rail's DC sheet with `dc_screen.screen` and deposits its loss into the thermal grid. `exits` given means an
   isolated stage with an estimated boundary; `None` means a routed board.
3. `Scene.solve(extra=None)` is a steady solve with package and copper temperature coefficients, plated barrels, film
   and declared sinks. `extra=(layer, polygon)` adds copper at fixed current distribution (a screen only).
4. `summarize` returns schema `haslam.stage.thermal/1`, `verified=False`, `scope` (`stage_with_estimated_boundary` or
   `routed_board`), `excess_K = max(peak − DT_MAX_K, package excesses)`, `unresolved_packages`, `unresolved_rails`,
   `supply_limits`, `shortfalls`, `cooling_budget` and `requests`.

## Evaluate, annotate and Screen

`evaluate(board, fills, plan, exits, *, ids, anchor, requests=True, refine=True, opportunities=False, **mesh)`:

| Step | Rule |
|---|---|
| state not `estimated` | return as is |
| `total_W == 0` | `state = "unexcited"` |
| `excess_K > 0` and `requests` | `opportunities=False` -> `spreading()`; `True` -> `thermal_opportunity.survey()` |
| `refine` and (target met or a request meets it) | re-evaluate at `pitch/2`, `budget = 4·cells`; add `coarse_rise_K`, `coarse_pitch_mm`, `mesh_delta_K` |

`annotate(module, path, plan, opportunities)` runs `evaluate` on a stage file with its `escapes` as exits; a
`cell_stress` injection (declared load on an undriven stage) sets `load_scope = isolated_stress_no_additional_winding_heat`
and may not overlap an existing load. It adds `source_lands`, `stage_lands` (`exposed.stage_evidence`).
`Screen(full, facts, opportunities=False)` caches `package_plan` across poses; a failure writes
`{state: "unresolved", requests: []}`.

## Default spreader requests

`spreading()` iterates `_rooms()`: for each return net (cell `ret`/`gnd`, minus switch nets) and each layer with
that net's copper, the room is the outline inset by edge clearance plus the widest exit port, minus other-net
obstacles, keepouts and a corridor from each foreign port to the outline. The request is the room smoothed by
`width/2` and connected to existing copper. It is kept only if the solve lowers `excess_K` by > 1e-5 K with no rise in
peak, junction or hot-part set. A successful request is shrunk by 5 bisection steps of a disk around the hotspot.
Sort key: `(remaining_K, added_mm2)`.

## Finite-probe requests

`stage_synth.py --thermal-opportunities` and `stage_feedback.py --thermal-opportunities` pass `opportunities=True`.
`survey(scene, fills, before, cells, exits, anchor, areas=(4.0, 12.0, 32.0))` tries, per room:

| `kind` | Geometry |
|---|---|
| `peak` | disk at the nearest reachable free point to the board hotspot, bisected to each target area |
| `nearest` | same, centred at the nearest existing copper (skipped when within pitch/2 of `peak`) |
| `bridge` | strip joining the copper piece nearest the hotspot to the largest other piece |
| `stitch` | 1…n through vias from `stitch_sites`: front layer only, inside existing front and back copper, clear of pads |

`connected(old, patch, width)` keeps only area reachable through a neck of diameter `width` (net `track_min`).
A probe is rejected (`opportunities[].rejected`) on an unbalanced solve, gain ≤ 1e-5 K, or any rise in peak,
junction or hot-part set. Accepted rows are sorted by `(−gain_K, added_mm2)`, duplicates of
`(net, layer, vias, round(added_mm2))` moved to the end.

Request fields:

| Field | Meaning |
|---|---|
| `geometry`, `stitches[].xy` | anchor frame (mm) when an anchor is given; layer flipped for a back-side anchor |
| `connected_mm2`, `added_mm2`, `neck_mm` | touched existing area, new area excluding overlap, neck width |
| `required_vias`, `connectivity` | `through_both_faces` with stitches, else `same_layer` |
| `gain_K`, `shared_package_gain_K` | drop in worst excess; per-package junction change (negative = warming) |
| `remaining_K`, `target_met` | `max(0, excess after)`; `excess after ≤ 0` |
| `exclusive_group` | `one_per_stage_then_resolve`: requests are alternatives, never summed |
| `uncertainty_K` | `null` until `check_gain` compares a refilled pair |

## Using a request on the board

1. `haslam.elastic.stages.thermal_requests(design)` yields each request through `thermal.placed(request, place, flip)`
   in board coordinates, with `stage` and `rank`.
2. `thermal_opportunity.obstruction_moves(board, placed_request, steps=(0.25, 0.5, 1.0))` yields board-frame
   translations of unlocked SMD parts whose foreign pads the pour covers (`requires_reroute`, `requires_resolve`).
3. After refill, `fulfillment(request, previous_grid, current_grid)` gives `delivered_mm2`, `outstanding_mm2`,
   `delivered_vias`, `outstanding_vias` on co-registered grids. Heat is never prorated by the filled fraction.
4. `check_gain(request, before, after)` requires matched pitch, scope, ambient, film, shortfalls, packages and rails,
   and returns `measured_gain_K` and `uncertainty_K = |gain_K − measured_gain_K|` (refill and mesh error, not a
   confidence interval).

## Cooling bounds

| Function | Bound |
|---|---|
| `thermal.cooling_budget(plan, goal)` | `G = 2·h·A`; `minimum_extra_W_K = max(0, ΣW/goal − G)`; `equivalent_extra_board_mm2 = deficit/(2h)`; `requires_sink_model` with sinks or negative slopes |
| `cooling.diagnose(plan, goal)` | stability: `Σ slope/(1 − R·slope) < 2hA`; floor: `Σ W/(1 − R·slope) ≤ goal·2hA`; states `unstable_even_with_ideal_spreading`, `insufficient_surface_cooling`, `junction_feedback_limit`, `not_ruled_out` |

`diagnose` runs in `stage_feedback.refine` and is stored as `feedback.cooling`. Both bounds use the whole board's
area; an internal plane adds no exterior area.

## Connector export helpers

| Function | Role |
|---|---|
| `split_contacts(board, weights)` | alias repeated contact numbers on a private copy; fractions in pad order |
| `export_plan(full, facts, cell_id, connector)` | full-output stress plan through a connector, reporting clipping |
| `host_cycle(...)` | asynchronous buck diagnostic with separate physical connector returns |
| `overlay(board, net, amps, scale=1.04)` | parallel zones on unlocked straight output runs, for `critical_write.append_items(zones=...)`; used by `host_feeds.planar_trials` |

## Tests

`haslam/tests/test_stage_thermal.py`, `test_stage_thermal_opportunity.py`, `test_stage_thermal_export.py`.
