<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Electrical move screens: loop and sheet estimates for local stage edits

Scope: fixed-excitation screens in `haslam.stage.electrical_moves`, the neck-widening planner and its retry in
`tools/research/elastic/stage_electrical.py` and `haslam.stage.neck_profile`, used as opt-in
`stage_feedback.refine(planner=...)` proposal streams. Not here: switch-edge C and energy terms ->
[edge-moves](edge-moves.md); pose proposals and loop impedance guard -> [stage-loop-pose](stage-loop-pose.md).
Keys: electrical_moves, Prediction, LoopScreen, sheet_change, sheet_bounds, order, fit_scales, calibrated_loss,
loop_priority, stage_electrical, necks, neck_zone, loop_order, perturbations, relocate, clearance_retry, neck_profile,
constrained_strip, series_gain, local_gain, sheet_squares, displaced, affected_paths, attach_retry, check_retry,
foreign_losses, retry_profile, recheck_paths, margin_mm, policy, protected, local2d, direct_pose, floor_W

## Prediction: screen result

`Prediction(delta, gained_mm2, lost_mm2, reasons=())`; deltas are proposed minus present.

1. `valid`: `delta` non-empty and no `reasons`. `confidence`: `"screen only"` or `"direct solve required"`.
2. `units` maps each key: `loss`, `sheet`, `edge_W`, `*_W` -> W; `R_loop` -> ohm; `L_loop` -> H; `C_sw` -> F;
   `drop` -> V.
3. No screen authorizes an edit: refill, check connectivity and solve the candidate. Rebuild the screen on each new
   incumbent.

## LoopScreen: fixed-excitation pixel screen

`LoopScreen(window, analysis)` snapshots an `adjoint.window` and the maps of `adjoint.analyse`.

1. Coordinates `(layer, row, col)`; `screen.pixel(layer_name, x_mm, y_mm)` maps board mm (origin at a pixel corner,
   y down) to a cell. `screen.layers`, `screen.pitch_mm` give names and pitch.
2. `screen.score(edits, *, changed=())`: edits map a cell to a net index or −1 (remove). Δ = Σ map(added) −
   Σ map(removed) per objective.
3. Reasons that invalidate a score:

   | reason | trigger |
   |---|---|
   | `protected pixel` | cell not `adjoint.editable` (pads, vias) |
   | `unsupported attachment or net change` | added net ≠ `adjoint.add_net` of that cell |
   | `possible cut or island` | removal leaves the 4-neighbour same-net patch split or empty |
   | `adjacent additions on different nets` / `attachment changed` | adjacency conflicts |
   | `component count changed` | same-layer connected-component count of the net changes |
   | `no copper change`, `undefined <key>` | empty edit, non-finite map value |
   | any entry of `changed` | caller-declared non-raster change (terminal, via, source, exit) |

4. `adjoint.toggle(window, pixels, base)` re-solves a real toggle for checking; it runs no PCB refill.

## Calibration and ordering of loop estimates

| function | rule |
|---|---|
| `fit_scales(samples, floor_W)` | samples `(kind, predicted_W, solved_W)`, kind `add`/`remove`; per kind median of `solved/predicted` over `abs(predicted) > floor_W`; kept if ≥ 2 samples and median > 0 |
| `calibrated_loss(screen, edits, scales, *, changed=())` | `Σ ±scale_kind · map_loss[c]` over toggled cells; missing scale -> invalid |
| `loop_priority(delta_W, floor_W)` | sort key: `delta_W` if `abs(delta_W) > floor_W`, else 0 (unresolved and unscored keep input order between gains and losses) |
| `order(options, predict, objective, *, seed=0, policy=...)` | options `(move, distance, local_W)`; `sensitivity`: ascending predicted Δ, invalid last; `distance`: ascending; `loss`: descending local W; `uniform`: seeded shuffle |

Fit scales on development boards only; calibrating total loop loss does not calibrate R, L or C separately.

## DC sheet first variation and bounds

For existing sheet elements at fixed current injection, element dissipation `P_e`, fractional conductance
change `f_e > −1`:

1. `sheet_change(watts, f, *, current_A=None)`: `ΔP ≈ −Σ P_e·f_e` (`sheet`); with a two-terminal current,
   `drop = ΔP / I`. Non-finite, negative power or `f ≤ −1` -> invalid.
2. `sheet_bounds(watts, f)` -> `(lower, upper)`: `lower = −Σ P_e·f_e` (old potentials in the new problem),
   `upper = −Σ P_e·f_e/(1+f_e)` (old flows stay feasible, Thomson's principle).
3. Neither bounds a reroute, displaced pour, moving source or new connection.

## necks: widening proposals for loaded tracks

`stage_electrical.necks(pair, cells, checks, *, injection=None, policy="sensitivity", seed=0, margin_mm=0.025)`
yields `("neck", (net,), scale, request)` moves; `neck_zone` turns one into a `stage-branch` pour.

1. Candidates: unlocked straight tracks on exit nets, excluding switch nets and `parallel_lands` paths, longer
   than the 0.1 mm heat-grid pitch, with no same-net via within 1.5 pitch.
2. Stress: `dc_screen` paths use `injection` (from `haslam.physics.feeds.pad_currents`); terminal paths use the
   case with the largest `loss_W`. Local power `P` = solved sheet heat under the track.
3. Policy shapes and estimates:

   | policy | scales (× width) | shape | `predicted_W` |
   |---|---|---|---|
   | `sensitivity`, `loss`, `distance`, `uniform` | 1.25, 1.6, 2.25 | flat-capped buffer | `sheet_bounds` upper, `f = new area / strip area` |
   | `protected` | 1.6, 2.25, 3, 4 | `constrained_strip` | `−P·series_gain` |
   | `local2d` | 1.6, 2.25, 3, 4 | `constrained_strip` | `−P·local_gain`; `series_fallback` on error |

4. `constrained_strip`: buffer minus other-net copper on the layer expanded by `max(clearance_own,
   clearance_other) + margin_mm`; only a single hole-free polygon covering the centreline is kept.
5. `series_gain`: `1 − Σ(1/w_new)/Σ(1/w_old)` over 16 cross-sections, connected width through the centreline.
6. `local_gain`: `1 − R_new/R_old` from `sheet_squares` (finite volumes, ideal full-width end contacts, insulated
   sides), 8 pixels per track width, ≤ 30000 cells.
7. Dropped: new area < pitch², or (protected policies) gain ≤ 1e-6. Protected policies always sort by `sensitivity`.

## loop_order: loop-screen ranking of neck proposals

`stage_electrical.loop_order(pair, cells, checks, *, facts, injection, scales, pitch, floor_W=1e-9,
edge_cost=None)` reorders `necks(...)` for one cell (any other count returns the DC order).

1. Window: `adjoint.window(path, cell, intent=facts, pitch=pitch, nsub=1)`; raises unless `op_point.I_A` equals
   the quote's `I_switch`.
2. `edge_cost=None`: `calibrated_loss` with `scales`, recorded as `request["loop_delta_W"]`.
   `edge_cost=EdgeCost(...)`, `scales=None`: `EdgeScreen.score`, recorded as `request["edge_delta"]`.
3. Outside the window or invalid: `request["unsupported"]`, key 0. Sort by `loop_priority`: resolved gains,
   then ties and unsupported in DC order, then resolved losses.

```python
from functools import partial
from haslam.physics.feeds import pad_currents
from stage_electrical import necks                 # tools/research/elastic on sys.path
planner = partial(necks, checks=checks, injection=pad_currents(full, facts), policy="protected")
refine(pair, full, facts, cells, checks, heat, directory, limit, planner=planner)
```

## perturbations: direct-solve placement and via moves

`stage_electrical.perturbations(pair, cells, checks, step_mm=0.15)` yields moves that `relocate` writes on an
isolated copy; each is solved directly (no derivative follows a moving contact).

| move | content |
|---|---|
| `("direct_pose", nets, 1., {layer, uuid, pose, rotation})` | movable footprint on the cell side, not held: ±step in x, y, or ±90° in place; must pass `poses.Scene.legal` |
| `("via", (gnd,), 1., {layer, uuid, x, y})` | unlocked through via on the cell ground: ±step if `step < (size − drill)/2` and clear of pads |
| `("launch", (net,), 1., None)` | relaunch of each non-switch terminal path |

## Displaced foreign copper and clearance retry

For a profiled neck move, `refine` compares refilled copper on a 0.1 mm `thermal.Grid` of parent and trial.

1. `neck_profile.displaced(before, after, target)`: per (layer, net ≠ target), lost area > 1e-6 mm² (1 µm²);
   recorded as `record["foreign_losses"]` and the trial is rejected, even if the net gains area elsewhere.
2. If iterations remain and `margin_mm < 0.1`, `clearance_retry` replans from the incumbent at `margin_mm=0.1`
   with the same track, net, scale and stress and a different profile. No further margin increase follows.
3. `attach_retry` records `obligations` (nets), `affected_paths` (`affected_paths(module, nets)`: every screen row
   per net, unpriced nets as `state="unpriced"`) and `retry_profile` = the retry move with `recheck_paths`.
4. `check_retry(record, parent, trial)` discharges a retry only if every path is `nominal`, terminal paths carry
   injections, the path set is identical in parent and trial, and no `loss_W`, `drop_mV` or `rise_K` rises by more
   than 1e-12.

Tests: `haslam/tests/test_stage_electrical_moves.py`, `test_stage_neck_profile.py`, `test_stage_neck_retry.py`.
