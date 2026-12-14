<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Stage copper shield: return pours and terminal RL matrices

Scope: `haslam.stage.copper_shield`: return-pour proposals for a switching cell from two Maxwell excitations or an
ideal image current, their five-metric comparison, and the copper-only terminal R/L matrices (`port_rl`). Not here:
the reserved region and zone writer -> [stage-copper-reserve](stage-copper-reserve.md); the loop bank that drives
`port_rl` -> [stage-loop-pose](stage-loop-pose.md) and [stage-builder](stage-builder.md).
Keys: copper_shield, Coupling, coupling, ground_room, shield, image_density, image_front, measure, frontier, port_rl,
METRICS, R_ohm, L_H, edge_R_ohm, switch_F, transfer_F, contract, adjoint.window, adjoint.static_solve,
adjoint.solve_window, potentials_many, test_stage_copper_shield

## Callers and inputs

1. `port_rl` is the production entry: `builder.evaluate_bank` and `builder.shared_field` call it on a `BoardMesh`.
2. The pour generators (`coupling`, `shield`, `image_front`, `measure`, `frontier`) have no in-tree caller beyond
   `haslam/tests/test_stage_copper_shield.py`.
3. The pour functions take a cell window `w = adjoint.window(board_path, cell=…, intent=facts, pitch=…)`. They read
   `w.m` (mesh), `w.stack`, `w.sw_net`, `w.f_fund < w.f_edge`, `w.inj[f]`, `w.lumped[f]`, `w.rscale[f]`, `w.source`.

## Reserved room and written zones

`ground_room(board, fills, net, layer, **kwargs)`: calls `copper_reserve.reserve` with the return net's own fills on
`layer` removed (so they stop being obstacles), then adds those fills to `fixed`. A new pour may grow from an existing
return pour as well as from tracks, pads and vias. `kwargs` = `room, protected, minimum, guard_mm`
([reserve](stage-copper-reserve.md#reserve-the-allowed-region)). Write a returned shape with `r.zones(shape)`.

Both generators select empty mesh cells (`m.lab < 0`) inside `r.allowed` on `r.layer`, union the pixel squares,
buffer by `max(minimum, pitch)` and pass the result through `Reserve.clean`.

## Capacitance-priced pour: coupling and shield

Grounding one empty panel `k` with switch and victim potentials `u_k`, `v_k` (each net driven at 1 V, others grounded)
changes the Maxwell matrix by a rank-one update over the Schur complement `S_k > 0`:

- `ΔC_switch = u_k²/S_k` (added switch self-capacitance, "loading").
- `Δ|C_transfer| = −u_k·v_k/S_k` (mutual capacitance moves toward zero, "screening").

`coupling(w, victim) -> Coupling(signature, victim, switch_F, transfer_F, screening_F, loading_F)`:

| field | value |
|---|---|
| `switch_F` | switch self-capacitance from `adjoint.static_solve` |
| `transfer_F` | `−Σ q_switch` over victim cells; reciprocity with the victim solve checked at `rtol 1e-5` (`"nonreciprocal transfer"`) |
| `screening_F` | `u·v/P_d` per layer on empty cells (`P_d` = self coefficient approximating `S`) |
| `loading_F` | `u²/P_d` per layer on empty cells |

`shield(w, field, r, *, price)`: selects cells with `screening > price·loading`, `price` in farads of mutual reduction
per farad of added switch load. `S` cancels, so the selection is exact for one isolated panel; groups of panels
interact. Requires a matching mesh signature and `r.net ∉ {switch, victim}`.

## Image-current pour: image_density and image_front

`image_density(w, layer)`: switch-net filament currents of the edge band (`solve_window(w, ("L",))`) on every other
layer are projected onto `layer` through the half-space kernel

`K(r) = h / (2π (r² + h²)^(3/2))`, `h = |z_src,mid − z_target,mid| / pitch` (pixels),

integrated in closed form over each pixel. Complex x and y contributions superpose before squaring:
`density = |Σ K * I_x|² + |Σ K * I_y|²` (A² per pixel).

`image_front(w, r, *, fraction)`: cells with `density ≥ fraction·max(density)`, `0 < fraction ≤ 1`. The kernel assumes
an infinite parallel plane: no slots, intervening layers, vertical current or finite return impedance.

## Five-metric comparison: measure and frontier

`measure(w, victim)` returns one record per window (all ≥ 0, finite):

| key | quantity |
|---|---|
| `R_ohm` | loop copper R at `f_fund` (band `R`) |
| `L_H` | loop L at `f_edge` (band `L`) |
| `edge_R_ohm` | loop copper R at `f_edge` |
| `switch_F` | switch Maxwell self-capacitance |
| `transfer_F` | switch–victim mutual capacitance magnitude |
| `contract` | SHA-256 of source, nets, pitch, origin, layers, stack, terminals, drives and lumped `Z(f)` at both bands |

Each band's residual must satisfy `‖A x − b‖ ≤ 2·ADJ_TOL·‖b‖` with no opened terminal (`"unresolved loop"`).

`frontier(trials)`: `trials[name]` = list of `measure` records in identical order. Requires identical contract
sequences across trials and ≥ 2 distinct contracts. For candidate `i` and rival `j`, `δ = row_i − row_j` per record;
`i` is dropped when some `j` has, in every metric, `min δ > ptp δ` or `min δ = ptp δ = 0`, and the first holds in at
least one metric. Ties survive. Displacement current into the victim: `I ≈ transfer_F · dV/dt`.

## Copper-only terminal matrices: port_rl

`port_rl(mesh, patterns, *, frequency_Hz) -> (R [Ω], L [H])`:

1. `mesh` has no lumped parts; each pattern is a real dict of signed terminal currents over `mesh.terminals`, return
   currents included, non-zero.
2. `haslam.em.solve.potentials_many(tol=1e-10)` solves all patterns; any open or unconverged pattern raises.
3. `Z_ij = Σ_k d_i[k]·V_j[k]` (terminal work). Check `Z ≈ Iᴴ(R_branch I + jω L_partial I)` and `Z ≈ Zᵀ` at
   `rtol 1e-6`; symmetrize.
4. `Re Z` and `Im Z` must be positive semidefinite (eigenvalues ≥ −1e-10, `"nonpassive port response"`).
5. Return `Re Z` and `Im Z / ω` with signed off-diagonals. Modeled barrels are included; add no separate via-only L.
