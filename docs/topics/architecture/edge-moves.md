<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Switch-edge energy: R, L and C screens for commutation-loop edits

Scope: the opt-in switch-edge energy screen in `haslam.stage.edge_moves` (pixel-edit scoring, matched refill
comparison, mesh-resolution check, edge overshoot). Not here: the R/L loss screen and neck ranking it builds on ->
[electrical-moves](electrical-moves.md); copper loop impedance matrices -> [stage-loop-pose](stage-loop-pose.md).
Keys: edge_moves, EdgeScreen, EdgeCost, ChargePatch, compare_edges, compare_refills, across_meshes, edge_peak,
edge_W, resistive_W, inductive_W, capacitive_W, C_sw, R_loop, L_loop, cap_fraction, loop_fraction, swing_V, floor_W,
Schur complement, charge relaxation, kappa, kL, loop_order edge_cost

## Energy terms per switching period

Each term is candidate minus control (W). `EdgeCost(swing_V, cap_fraction, loop_fraction)` holds the switch
assumptions; both fractions lie in [0, 1], `swing_V > 0`. Window coefficients come from `adjoint.window`.

| term | formula | band |
|---|---|---|
| `resistive_W` | `κ·ΔR_loop`, `κ = I²·D·(1−D)` | f_sw (`f_fund`) |
| `inductive_W` | `loop_fraction · k_L · ΔL_loop`, `k_L = ½·I_pk²·f_sw` | edge band (`f_edge`) |
| `capacitive_W` | `cap_fraction · f_fund · V_swing² · ΔC_sw` | static |
| `edge_W` | sum of the three | |

1. `C_sw`: Maxwell self capacitance of the switch-node copper inside the window, other conductors at 0 V. Excludes
   device capacitance and moving common-mode drive.
2. The capacitive term assumes one full hard charge and discharge per period. `cap_fraction` and `loop_fraction`
   are the unrecovered energy fractions; the caller states them.
3. The cost is affine in `loop_fraction` and `cap_fraction·swing_V²`, so evaluating the corners of a box in those
   two variables bounds the box.
4. Never add `edge_W` to a DC, periodic supply, package or thermal ledger: the scopes overlap.

## EdgeScreen: scoring a raster edit

`EdgeScreen(window, analysis)` needs `analysis = adjoint.analyse(window, adjoint.OBJECTIVES)` with all three maps
(`R_loop`, `L_loop`, `C_sw`) and a static solution whose switch net matches `window.sw_net`.

1. `screen.score(edits, cost, *, changed=(), radius=2, budget=256)` -> `Prediction`
   (`haslam.stage.electrical_moves`). Edits map `(layer, row, col)` to a net index or −1.
2. ΔR_loop, ΔL_loop: first-order sums from `LoopScreen.score` (validity rules ->
   [LoopScreen](electrical-moves.md#loopscreen-fixed-excitation-pixel-screen)). Any reason there returns the raw
   invalid prediction.
3. ΔC_sw: finite change from `ChargePatch.delta` (next section). A failure there returns an invalid
   `Prediction` carrying the error text.
4. `changed` lists non-raster changes (moved terminals, vias, sources, exits); any entry makes the score invalid.

## ChargePatch: finite capacitance change by local charge relaxation

The layered electrostatic operator `P` is translation invariant and even in each lateral coordinate, so one
impulse per layer gives the kernel table `P[layer_a, layer_b, |Δy|, |Δx|]`.

1. Sites: toggled cells `E` plus unchanged metal `S` within lateral Chebyshev `radius` on all layers. Charges
   outside are frozen.
2. Schur complement: `K = P_EE − P_ES·P_SS⁻¹·P_SE`.
3. Removed set `R` with old charges `q`, added set `A` with voltage residual `d = [net == sw] − v_old`:

   `ΔC ≈ −qᵀ K_RR q + (d + K_AR q)ᵀ K_AA⁻¹ (d + K_AR q)`

4. All solves are positive definite. The frozen-charge optimum is a lower estimate of the signed change on the same
   mesh; a larger `radius` raises it. No upper error bound.
5. Limits: `0 ≤ radius ≤ 16`, `1 ≤ budget ≤ 1024` sites (default 2 and 256); over budget raises. Cost per query
   O(n³) time, O(n²) memory for n sites; setup is one solve per layer.

## compare_refills: matched control and candidate windows

`compare_refills(control, candidate, *, corners, floor_W)` re-solves R, L (`adjoint.solve_window`) and C
(`adjoint.static_solve`) on two windows built from independent native refills.

1. Required equal: `source`, `op_point`, `sw_net`, `f_fund`, `f_edge`, `win`, `pitch`, `kappa`, `kL`, `inj`,
   lumped loads at both bands, mesh shape, layers, terminal set, dielectric stack, per-layer skin scale.
2. `compare_edges` evaluates every `EdgeCost` corner. Decision on totals `[low, high]`: `gain` if
   `high < −floor_W`, `loss` if `low > floor_W`, else `unresolved`.
3. Returns `delta`, `scenarios`, `interval_W`, `decision`, `before`, `after`, `pitch_mm`, `match` (problem
   signature for `across_meshes`).
4. Pad identity, exits, ordered sinks, DRC and connectivity stay with the caller.

```python
from haslam.stage import adjoint
from haslam.stage.edge_moves import EdgeCost, compare_refills, across_meshes

corners = [EdgeCost(swing_V, cap, loop) for cap, loop in fractions]
rows = [compare_refills(*[adjoint.window(str(p), cell, intent=facts, pitch=pitch, nsub=1)
                          for p in (control_path, candidate_path)],
                        corners=corners, floor_W=floor_W)
        for pitch in pitches]          # strictly decreasing
verdict = across_meshes(rows, floor_W=floor_W)
```

## across_meshes: resolution check over refined pitches

`across_meshes(reviews, *, floor_W)` takes ≥ 2 reviews with identical `match` and strictly decreasing `pitch_mm`.

1. Per scenario: `drift = |total_last − total_prev|`, `margin = max(floor_W, drift)`.
2. `gain`: every total on every mesh `< −floor_W` and every final total `< −margin`. `loss`: mirror. Else
   `unresolved`.
3. Returns `decision`, `drift_W`, `final_W`. An empirical check, not an error bound.

## edge_peak: overshoot of a damped loop during a current fall

`edge_peak(*, L_H, C_F, R_ohm, current_A, fall_s)` -> peak |v| (V) of `LC·v'' + RC·v' + v = −L·dI/dt` from rest,
linear fall over `fall_s`, then free decay.

1. `ζ = (R/2)·√(C/L)`, `τ = fall_s/√(LC)`, drive `V_d = L·I/fall_s`, `ω = √(1−ζ²)`.
2. Underdamped and `τ ≥ π/ω`: `v_peak = V_d·(1 + exp(−ζπ/ω))`.
3. Otherwise: state at ramp end by matrix exponential, then the first stationary point of the free response.
4. Inputs are total effective R, L, C for the transient (package L, biased device C, damping). Output is a
   stress figure, not an absolute-maximum clearance.

## Use in neck ranking

`stage_electrical.loop_order(..., scales=None, edge_cost=EdgeCost(...))` orders neck proposals by `edge_W`
(-> [loop_order](electrical-moves.md#loop_order-loop-screen-ranking-of-neck-proposals)). Tests:
`haslam/tests/test_stage_edge_moves.py`.
