<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Stage corridor forces: pose and launch proposals for overloaded exits

Scope: `haslam.stage.corridor_forces` (straight-ray width measurement, part pushes, terminal links), its pairing
(`paired_pose`), the launch router (`flare`), and the opt-in `--pose-feedback` driver in
`tools/research/elastic/stage_corridor.py`. Not here: the feedback loop and acceptance rules ->
[stage-exploration](stage-exploration.md); additive DC copper -> [stage-copper-reserve](stage-copper-reserve.md).
Keys: corridor_forces, Proposal, propose, measure, access, access_report, terminal_groups, links, stage-link,
paired_pose, Paired, Lane, displacement, pairs, return_delta, check_exits, flare.launch, flare.route, bridge_crossing,
stage-flare, stage_corridor, Experiments, --pose-feedback, directed, blind, stationary, joint, paired, bound_tree,
retry_inside_hull, copper_limit, larger copper envelope, return_corridor, releasable, residuals, reuse_area,
move_stubs, cooling.diagnose, test_stage_corridor_forces, test_joint_feedback

## Pose-feedback modes

`tools/research/elastic/stage_synth.py --pose-feedback MODE` passes `pose_mode` to `stage_feedback.refine`, which builds
`stage_corridor.Experiments`. Omitted = stock feedback (`feedback.proposals`). All modes share the `--feedback-steps`
budget; every trial, including one rejected before simulation, spends one step.

| MODE | proposal queue |
|---|---|
| `directed` | `propose` ranked by width gain per movement cost |
| `blind` | same moved parts and translation lengths, random legal directions (seed `--seed`); no rotations |
| `stationary` | original poses; one rebuild per net tuple |
| `joint`, `joint-blind`, `joint-stationary` | as above plus `return_corridor.residuals` children |
| `paired`, `paired-blind`, `paired-stationary` | joint policy plus `paired_pose.pairs` proposals and return/exit records |

## Proposal record

`Proposal(original, proposed, touched, net, layer, segment, demand_mm, available_mm, recovered_mm, blockers, explanation, bridge=False)`:
`original`/`proposed` map footprint UUID → `(x, y, rot_deg, side)`; `segment` is the measured trunk; `blockers` are
`(kind, label, pad UUID or None, clearance, available diameter)`. `Paired` adds `companion`, `sweeps`, `return_overlap_mm2`.

## Width measurement and pushes: propose

`propose(board, cells, full, rows, *, aim, blind_seed, maximum=inf, history, limit, fills, paired, paired_sampling, slides)
-> (ranked proposals, diagnostics)`. Rows used: `state == "nominal"`, `over_limit`, finite `load_A`.

1. Movable parts: `poses.movable(…, bootstrap=True, driven=True)` plus unlocked cell `switches`; excluded: cell anchors,
   parts locked in `full`, off-board parts, parts with drilled pads.
2. Rays: 8 directions at 45° from each driven land's centroid on each copper layer; skipped if `dir·aim ≤ 0` or pointing
   into its own footprint; clipped to `wire.envelope` buffered by the lane width.
3. Widths: demand `w = max(layer floor, escape.lane_width(net, load_A, layer))`; thin `= max(floor, net track width)`.
   A ray blocked for `thin` by fixed geometry is dropped.
4. Fixed neck: `cut` = farthest projection of the ray's crossing of fixed obstacles buffered by `gap + w/2 + 0.003`;
   trunk = ray beyond `cut`.
5. `measure(line, obstacles, demand, moves)`: `room = min(demand, min_o 2·(dist(line, o) − gap_o))`. Hard obstacles:
   pads, locked tracks and vias, board edge; regenerable tracks, vias and fills are recorded as blockers only.
6. Push per movable blocker: unit vector from trunk to pad, depth `w/2 + gap + penetration + 0.005`. Options: each
   `slides` `(forward, lateral)`, turns 90°/−90°/180°, translations at 1, ½, ¼ of `min(maximum, depth)` with a neighbour
   pushed or following.
7. Accept if `legal` (`poses.Scene`, same side), not in `history` (2e-6 mm, 1e-6°), gain `> 0.001` mm and the ray stays
   clear for `thin`. Rank `= gain / (0.1 + Σ(|d| + |θ|/180))`.
8. Order: `bridge` proposals first, then rank; `paired=True` prepends `paired_pose.pairs`; `limit` truncates.
   `blind_seed` replaces each non-rotating proposal by the first of 24 random legal directions of equal length
   (`recovered_mm=None`).

Diagnostics per ray: `net, layer, segment, neck_mm, demand_mm, available_mm, blockers, fixed_neck`; a layer with no
usable ray gets `review="assembly or topology"`.

## Switch-terminal links and rotations

`terminal_groups(board, row)`: two terminal groups, each on one package, both packages on the same side, all lands SMD on
that surface; returns `(layer, [(footprint, land union)])`.

- `links(board, rows, envelope)` yields `(net, layer, polygon)`: convex hull of both groups buffered by
  `lane_width/2`, clipped to `envelope`, kept only if it covers the lands. Written as zone `stage-link`; nets already
  linked are skipped.
- When `max_via_util > 1`, `propose` also tries quarter turns of movable switch packages: centroid span must not
  lengthen and width gain `> 0.001`; rank `= gain/(n_moved·length + 0.1)`; `bridge=True`.

## Exit reach: access and access_report

`access(board, fills, fp, pad, goal, amps, grid=0.05)`: connected-area reach at full lane width per layer; one through
via allowed only if rules permit it, ≥ 2 layers and `|amps| ≤ via_current(drill)`. Returns `layers, widths, barrel_A,
via, maps`. `access_report(board, fills, cells, rows, exits, grid=0.075)` probes driven and return pads of overloaded
nominal rows to their exit port; `state` ∈ `no external port`, `geometric estimate`, `current unknown`.

## Paired obstruction: paired_pose

`pairs(rays, members, legal, repeated, maximum, fills, returns, *, sampling)`: two lanes of different nets on one layer
pushing a common movable part.

- `displacement(constraints)`: minimum-norm translation satisfying all half-planes `a·x ≥ h`; candidates are the
  origin, each line's foot and each two-line intersection.
- Samples `(fraction, tangent)`, default fractions `1, ½, ¼, ⅛, 1/16`; a same-side neighbour may follow; ray sources
  never move.
- Both trunks must gain `> 0.001`, keep their rays clear and keep spacing; rank
  `= min_gain_frac / (n_moved·(w_min/10 + travel + overlap/w_min))`, `overlap` = swept metal ∩ return fills (mm²).
- `stage_feedback` records `return_delta` (`return_zones`) and `check_exits` (`blocked_after`) per trial.

## Launch router: flare

`flare.launch(board, row, port, reserved, hint, scale, gaps, *, envelope=None)` returns tracks `(net, layer, w, a, b)`:

1. Current `= max(|port current_A|, load_A)`; target width `= ⌈1000·max(floor, lane_width·scale)⌉/1000` mm.
2. `route`: raster pitch `min(0.05, floor/3)` (≤ 400 000 cells); Dijkstra edge cost `1/min(local diameter, width)`;
   goals are exterior-connected free space at full width outside the stage body; `hint` keeps goals on the aim side.
3. Segment width `= min(width, ⌊2000·clearance⌋/1000)`; the first path whose last segment reaches full width wins
   (24 shortest ends, or all ends with `envelope`).
4. Layer choice: minimum `Σ length/width / thickness`.
5. `envelope` (link moves): goals clipped to `envelope.buffer(−width/2)` and its boundary blocks; reach is computed
   before clipping.

`bridge_crossing(path, exits, nets, aim)`: tracks of other nets crossing the exit ray move to the opposite outer
layer with a via at each free end; requires a verified port load `≤ via_current(drill)`; width
`= max(w, via diameter, current width, min(2·diameter, R_target/(R_old − 2R_via)))`. Feedback moves `flare` and
`crossing` also add a `stage-flare` zone buffered by `0.62·max width`.

## Copper-hull gate and bounded retry

1. For `pose`, `link`, `extend` and `joint` moves, `Experiments.hull` = convex hull of fills, tracks, vias and pads
   before and after. A trial with `hull_after > hull_before + 0.001` mm² is rejected (`"larger copper envelope"`).
2. A rejected unbounded pose sets `retry_inside_hull`; `feedback.search` requeues it once with `bound_tree=True`
   (one more step), passing the old hull as `copper_limit` to `wire.route`, `wire.spread` and `wire.movable_ports`.
3. `escape.channels(copper_limit=…)` requires `joint` routing and a convex limit; bounds `∩ limit.buffer(−0.0001)`;
   exit targets include the inner band `limit − limit.buffer(−w/2 − 1.5·grid)`.
4. `extend` and `joint` children start from the rejected trial and use the incumbent's hull as `copper_limit`.

## Rebuild, retain and children

| method | action |
|---|---|
| `Experiments.rebuild` | removes every track, via and non-footprint zone (zones must be named `stage-*` or `haslam-pst:*`; locked or unidentified copper refuses), writes the poses, reroutes all trees (`wire.route`, grid 0.1 mm for wire policy, else 0.05 mm) |
| `Experiments.retain` | writes only the moved footprint blocks (`write_retained`), keeps existing copper |
| `Experiments.followup` | after `"loop regression"` on a pose that cleared one of its own overloads: one `extend` (link) per other overloaded two-terminal net, ranked by `max(quote_W, L_nH, R_mohm)` ratio `> 1` |
| `return_corridor.residuals` (joint) | after `"no finite coupled estimate"` that cleared an overload without adding one: `joint` children with strategy `reuse_area` (any hull shape, area gate still applies) then `move_stubs` (`releasable` single-land stubs rerouted at ≥ old width on their surface, no vias) |

Children compare against the incumbent and never spawn further children.

## Cooling bound: cooling.diagnose

With pose feedback, `feedback["cooling"] = cooling.diagnose(heat.plan)` (whole-board, priced packages, two faces,
no sink). Package `W, s = dW/dT, R` (junction to board):

- Local limit: `R·s ≥ 1` → `junction_feedback_limit`.
- Stability: `G = 2·h·A` must exceed `Σ s/(1 − R·s)` → else `unstable_even_with_ideal_spreading`.
- Heat floor: `Σ W/(1 − R·s) ≤ goal·G`, `goal = DT_MAX_K` (10 K) → else `insufficient_surface_cooling`.
- Otherwise `not_ruled_out`; `verified` is always `false`. A sink in the plan returns `requires_sink_model`.
