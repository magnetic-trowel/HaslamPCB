<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Stage exploration: bounded speculative search over measured stage snapshots

Scope: `haslam.stage.exploration.search` (beam search that replaces greedy `feedback.search` in stage refinement),
its `Config`, acceptance gates, move ordering, the planar fanout proposals (`haslam.stage.fanout`) and the
cooling lower bound (`haslam.stage.junction_bound`). Not here: move proposals -> [edge moves](edge-moves.md),
[electrical moves](electrical-moves.md); host-level comparison of finished modules ->
[stage host feeds](stage-host-feeds.md); default flow -> [stage integration](stage-integration.md).
Keys: haslam.stage.exploration, exploration.search, exploration.Config, policy, beam, repair, monotone, conflict, throat,
residual, fanout, fanout_extend, extension_mm, exact_terminals, width, depth, patience, solves, seconds, memory_mib,
evidence, verdict, thermal_margin, with_reference_infill, prioritize, throat_first, redirect, host_check, promotions,
trajectory.json, --exploration, exploration.json, fanout.json, residual.json, haslam.stage.fanout, fanout.banks,
fanout.propose, fanout.extend, junction_bound, junction_bounds, terminal_guard.sweep, exact_pitch

## Callers and entry points

| caller | config | notes |
|---|---|---|
| `tools/research/elastic/stage_synth.py --exploration FILE.json` | `Config(**json)` | omitted: greedy `feedback.search` (default); `--feedback-steps N` (default 6) is the attempt limit |
| `stage_portfolio.augment` (paired-pose alternatives) | `Config(exact_terminals=True)` | always the beam search, with a neck planner |
| `stage_feedback.refine(..., exploration_config=, host_check=, promotions=, options_for=)` | caller's | `host_check`, `promotions`, `options_for` raise `ValueError` without `exploration_config` |

Shipped configs in `tools/research/elastic/`:

| file | policy | other fields |
|---|---|---|
| `exploration.json` | beam | width 3, depth 3, patience 8, solves 6, seconds 180, memory_mib 4096 |
| `fanout.json` | beam | fanout true, extension_mm 1.0, solves 6, seconds 250 |
| `residual.json` | beam | residual true, fanout true, solves 2, seconds 160 |

With a config, `refine` writes `trajectory.json` (config, context digest, root geometry hash, baseline summary,
`cooling` = `junction_bounds(heat.plan)`, steps) into its work directory.

## Config fields

| field | default | meaning |
|---|---|---|
| `policy` | `"beam"` | one of beam, repair, monotone, conflict, throat (see move ordering) |
| `residual` | False | crossing-first ordering, infill dedup, fine-grid thermal gain test |
| `fanout` | False | seed root with two `fanout` moves on overloaded nets |
| `extension_mm` | 0.0 | > 0 requires `fanout`; a fanout state is not accepted until a `fanout_extend` follows |
| `width` | 3 | speculative parents kept in the beam |
| `depth` | 3 | max edits on a speculative branch from the root |
| `patience` | 8 | attempts without promotion before stop |
| `solves` | 24 | returned evaluations (duplicates included) |
| `seconds` | 300 | cooperative wall limit; checked between steps, never interrupts a solver |
| `memory_mib` | 4096 | cooperative peak-RSS limit (`memory()` callback) |
| `exact_terminals` | False | uniform-pitch terminal confirmation (see exact terminal confirmation) |

Stop reason on the last row: `resource limit`, `solve limit`, `stalled`, `attempt limit` or `exhausted`.

## Search loop and acceptance gates

`search(seed, evaluate, cells, limit, expired, confirm, *, config, context, ...)`. All callbacks receive deep copies.
State: `archive` (root, then each promoted snapshot; last = incumbent), `beam` (speculative parents).

1. Root scope: `evidence(m)` hashes rows, ports, cells, load scope, solved rails and package sets; requires
   `verification == "isolated_refill"`, complete interface, estimated thermal, finite values. Every trial must hash
   equal (else `changed coverage or pending reroute`). Unknown DC boundary currents pass only as
   `unresolved / no boundary current`.
2. Trial rejected on DRC errors/unconnected, pending `obligations`, duplicate `geometry(m, context)` hash.
3. `verdict(root, m)` then `verdict(incumbent, m)`: `feedback.compare`, then per terminal case
   `Δrise_K > rise_delta_K(a) + rise_delta_K(b)` -> `terminal regression`; new `over_limit` or
   `max_via_util > max(1, old)` -> `terminal overload`.
4. If no violations (or `fanout` and electrically clear): `confirm(incumbent, trial, check)` against root and incumbent.
   Requires `0 < fine_before.pitch == fine_after.pitch < min(coarse pitches)`. With `residual` and no violations,
   `thermal_margin`: claimed coarse gain > 0.05 K needs fine gain `> max(0.05 K, |fine − coarse|)`; any fine hot
   package vetoes.
5. Remaining violations after confirmation -> `remaining violations` (row `partial` when confirmed electrically).
6. `host_check(trial, record)` (optional): return a nonempty string to veto, or `None` with
   `record["retained"] = True`; otherwise `missing host evidence`.
7. Accepted -> appended to archive, beam cleared, stale counter reset. `promotions` (list) receives archive[1:].

The confirm callback in `stage_feedback.refine` solves both geometries at half the smaller thermal pitch
(budget 90,000), applies `feedback.fine_check`, an optional loop guard and, with a config,
`terminal_guard.sweep(..., exact_pitch=config.exact_terminals)`.

## Exact terminal confirmation

`terminal_guard.check` re-solves each single-terminal DC case on both geometries at a common pitch:
`pitch = min(pitch_before, pitch_after, 0.125 if exact else 0.0625)` mm, solved at `pitch` and `pitch/2`.

| mode | sheet mesh (`physics/copper_sheet._triangles`) | extra gate |
|---|---|---|
| default | pitch coarsened to fit ~12,000 cells | none |
| exact | no coarsening; `Unsupported` if bbox > 120,000 cells or adaptive | fine nodes > both original solves, else `no refinement over original terminal` |

Both modes cap triangles at 80,000. Cache keys include `exact_pitch`.

## Move ordering and beam ranking

Parent order per attempt: incumbent then beam, swapped every other attempt (`repair`: beam first always).
`conflict`/`throat`: beam sorted by visit count, alternating with the incumbent. A `priority` parent (partial
repair, blocked-port retry, fanout continuation, neck/pose retry) goes first once.

| rule | trigger | effect |
|---|---|---|
| complement | parent has edits (and not residual-after-infill) | moves repeating the last kind+nets go last |
| `repair` | policy | reopen/crossing/flare first, then coupled moves, more nets first |
| `prioritize` | residual, > 1 overloaded exit | crossing first; keep a leading pose/link/neck/via move |
| `prioritize` | residual, last edit crossing, no overload, hot package | insert `infill` from the first spread |
| `throat_first` | throat; every overloaded path has `port_width < full_output_width`, `rise + δ < DT_MAX_K`, via util ≤ 1 | matching `flare` moved ahead |
| `redirect` | conflict/throat, same exit blocked ≥ 2 times on one parent | infill first, unrelated moves next, coupled moves last |
| fanout seed | `fanout`, root, `fanout_available` | prepend `("fanout", nets, slope)` for slope 0.70, 0.63 |

Rejected trials with depth < `depth` (policy not `monotone`) enter the beam. Rank key:
`(dominated, len(violations), stress, watts, −step)`; dominated = some pool member has equal violations and pitch
and Pareto-dominates the score (`heat`, `watts`, `loop`, `stress`, per-path `loss_W`). One node per
`(kind, nets)` of the last edit; keep `width`.

Retries on a failed evaluation: `retry_protected`/`retry_clearance` requeue the move (plus single-net `launch`
moves); `retry_profile` (neck) and `retry_inside_hull` (pose, `bound_tree=True`) requeue a revised move; a
`blocked` spread/grow/launch/reopen queues an `infill` (skipped as duplicate under `residual`). A planner
exception becomes a `planning` row and never drops the parent.

`with_reference_infill(options_for, heat, cells)`: when a planner returns an `exclusive_group` spread on an
electrically clear parent, prepend the stock `feedback.proposals` spread as an `infill`.

## Planar fanout (haslam.stage.fanout)

| function | does |
|---|---|
| `banks(board, exits)` | group exits with one pad, one straight unlocked track on the port layer, no via or locked zone; key (footprint, layer, axis, sign) |
| `propose(board, exits, rows, nets, slope)` | rays from each land, driven trace centred, siblings fanned by `slope`; driven traces tapered to obstacle distance (peak 2.25 × rated width, floor = layer minimum); length `max(1, 2·max width)` mm; no new vias |
| `extend(board, exits, nets, length, factor, rows, threshold)` | continue each port along its track by `length`; width × `factor` where `rise_K + rise_delta_K ≥ threshold` |

`stage_feedback` calls `extend` with `threshold = 0.85·DT_MAX_K` and factors 1.1, 1.2, 1.0, queued after a fanout
state returns `continuation required`. Rated width = `escape.lane_width` at `max(port load, path load_A)`.

## Cooling lower bound (junction_bound.junction_bounds)

Isothermal board, no external sinks, other sources removed (Rayleigh monotonicity). Per package with loss
`W + s·T`: `θ = R_package + 1/(2·h·A)` (A one-face area), `T ≥ W·θ/(1 − s·θ)` for `s·θ < 1`, else
`unstable_lower_bound`. Also reports `minimum_h_W_m2K` and `minimum_area_mm2` (one input varied at a time).
Part states: `above_limit`, `not_ruled_out`; plan states: `external_sink`, `invalid_boundary`, `unsupported_source`.
Diagnostic only; never changes search limits.
