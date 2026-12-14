<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Supply network on the chopped port: source impedance, bypass sharing, band bounds, fixed-impedance heat

Scope: the linear RLC model of the chopped rail and shared return of one CCM `Export`, its harmonic and periodic
current/loss solutions, bounds over an added external series inductance, source and branch vetoes, and the
fixed-impedance thermal rebalance. Not here: the `Export` host, patterns `A, B, C` and via sections ->
[stage-cycle](stage-cycle.md); request fields `supply_cases`, `rebalance_supply` and the load search ->
[operating-limits](operating-limits.md).
Keys: cycle_supply, extract, passive, replay, source_band, envelope, mesh_comparison, _InsufficientHarmonics,
cycle_energy, partition, states_A, total_A2, ac_A2, local_esr_W, external_port_W, capacitor_ac_V, cycle_band,
sections, board_loss, thermal_cases, branch_limits_A, source_limit_A, source_veto, scenarios, witnesses, review,
required_vetoes, probe_alerts, supply_heat, Basis, sweeps, attach, cross_check, extra_bypass_pairs, omitted_cell_caps,
additional_H, witness_added_H

## Branch order and the supply table: `cycle_supply.extract`

`extract(export, *, extra=())` restricts the `Export` patterns to the chopped rail (`vin` buck, `vout` boost) and `gnd`.

| Index | Branch | Source |
|---|---|---|
| 0 | winding (triangular ripple) | `A` |
| 1 | external chopped port | `B` with feed/load contacts |
| 2 | commutation capacitor (local) | `C` |
| 3.. | extra bypass `(rail_pad, return_pad)` of one footprint, caller order | `B` core + pair, sign ± by topology |

- Sheet matrix per net: `M_ij = Σ_k V_k^(i)·flow_k^(j)` from one `copper_sheet.evaluate(..., electrical_only=True,
  terminal_model=True)` solve per driven column at `sheet_pitch/2`; checks `M_ii = P_i`, reciprocity
  `‖M − Mᵀ‖ ≤ 10⁻⁶‖M‖`, then `passive` (real, symmetric, `λ_min ≥ −10⁻⁹‖M‖`).
- `sections`: every via span with signed DC `response` per branch and `capacity_A = via_current(drill, dT=DT_MAX_K)`;
  every via of the net must appear.
- `omitted_cell_caps`: cell capacitors on both rails left out of the patterns (`[]` = declared complete bank).
- Identity fields `host`, `mesh`, `exits`, `active_nodes`, `requested_pitch_mm`; `extract` refuses a changed host.

## Harmonic solution: `replay`

Case keys (SI): `winding_A, port_A, ripple_pp_A, frequency_Hz, resistance_ohm, inductance_H, capacitance_F`; matrices
in branch order, `resistance_ohm` excludes extracted copper, `capacitance_F` one effective value per local branch.

```
R = R_ext + Σ sheets      Z(ω) = R + j(ωL − C/ω),  C = diag(0, 0, 1/C_2, …)
B = I[:, :2]              D = I[:, 2:] − B[:, 1]     (port → local loop transfers)
x = B·[u, v] + D·y,       Dᵀ·Z·x = 0                 (u, v: cycle_barrels.coefficients)
```

- Requires `DᵀRD` positive definite (`"undamped circulating mode"`).
- Tail beyond harmonic `N`: `w0 = 2πf(N+1)`, `gap = λ_min(Dᵀ(L − C/w0²)D) > 0` else `_InsufficientHarmonics`. Tail
  current uses the inductive split `B − D(DᵀLD)⁻¹DᵀLB` on the residual of the exact second moment
  `[[σ², kσ²], [kσ², k(1−k)I² + kσ²]]`, `σ² = r²/12`; error `(‖DᵀR·tail‖/w0 + ‖DᵀC·tail‖/w0²)/gap`.
- `replay(model, **case, count=128)` → per-branch `rms_A`, per-section `rms_A` and `utilization` intervals,
  `reference_W` per net, `peak_utilization`, `tail_error_A`; state `no_sections | over_limit | unresolved | screened`.

## Periodic moments: `cycle_energy.partition`

Same case keys; `resistance_ohm` must be diagonal and nonnegative (explicit ownership); full mutual `inductance_H`
allowed; `DᵀLD`, `DᵀRD` positive definite.

1. Instantaneous drive `H = B + D·F`, `F = −(DᵀLD)⁻¹DᵀLB`, so `DᵀL·H = 0`: loop flux and capacitor charge stay
   continuous across jumps.
2. State `[z, q]`, normalized time: `A = [[−M⁻¹N/f, −M⁻¹C/f²], [I, 0]]`, `M = DᵀLD`, `N = DᵀRD`; both affine ramps
   integrated with one augmented matrix exponential; periodic orbit `cond < 10¹¹`.
3. Second moment from the Lyapunov equation `A·Σ + Σ·Aᵀ = −(G·Xᵀ + X·Gᵀ)`; covers all harmonics including DC.

| Output | Meaning |
|---|---|
| `mean_A`, `ac_A2`, `total_A2` | DC, AC and total second-moment matrices (branch order) |
| `states_A` | matrix square root of `total_A2`; solve each row as a signed drive, sum power unweighted |
| `sheet_W`, `sheet_ac_W` | per-net sheet loss `Σ M ∘ total_A2` |
| `winding_boundary_W`, `external_port_W`, `local_esr_W` | `total_A2_ii·R_ext,ii` per branch |
| `capacitor_ac_V` | ideal capacitor AC RMS (no ESR, ESL) |

With mean voltage referenced at the connector contacts, only `R_11·ac_A2_11` (external AC work) enters converter
power balance; `external_port_W` stays off board.

## Bounds over added series inductance

`additional_H` adds `t ∈ [0, ΔL]` to `L_11` only. Rank-one update per harmonic: `x(t) = (a + b·t)/(1 + g·t)`,
`g = jω·hᵀ(DᵀZD)⁻¹h`, `h = D[1]`.

| Function | Bounds | Output |
|---|---|---|
| `cycle_supply.source_band(model, *, additional_H, tolerance_A=TOLERANCE_A, **case)` | external RMS | `worst_rms_A`, `witness_added_H`, `converged`, `truncation`, `omitted_upper_A2` |
| `cycle_band.sections(table, *, additional_H, tolerance=TOLERANCE, count, **case)` | max span utilization | `worst_utilization`, `section_index`, state, `truncation` |
| `cycle_band.board_loss(table, *, additional_H, tolerance_W=TOLERANCE_W, ...)` | simultaneous sheet + local ESR W | `worst_board_W`, `truncation` |

Tolerances (numerical, of the bounds): `TOLERANCE_A` = 1 mA of external RMS, `TOLERANCE` = 0.1 % of a span's
rating, `TOLERANCE_W` = 0.1 mW of board loss.

- Branch and bound: each subinterval sums per-harmonic maxima (stationary points of `|(a+bt)/(1+gt)|²` from a
  quadratic numerator); lower witness uses one common `t` and is re-solved by `partition` (band) or `replay` (source).
- An interval is bisected until it is pruned (upper bound within the tolerance of the best witness) or resolves its
  own bound to half the tolerance (bound less its largest sampled point value with the same tail allowance; this
  tends to 0 as the interval shrinks). No interval count caps the search; an open interval at float resolution
  raises (`made no progress`). What stays open is the omitted harmonics' share, reported as `truncation`.
- Omitted harmonics (band), with `v = M⁻¹h`, `γ = hᵀv`, `w` the first omitted angular frequency:
  `err ≤ ‖obs·D‖·‖root_1‖·(‖N·v‖/w + ‖C·v‖/w²)/λ_min(M − C/w²)`, scaled by `x/(1 + x·γ)`; the tail norm is convex in
  that scale, so interval endpoints bound it.
- Bounds are analytical within the linear model; they exclude float, mesh and other-parameter uncertainty.

## Scenario envelopes

Scenario schema: `{name: {category: "required"|"probe", evidence: str, case, additional_H, source_limit_A?,
branch_limits_A?}}`. Harmonics converge per case (`cycle_supply.converge_harmonics`): from `HARMONICS_START` = 64 the
count doubles on `_InsufficientHarmonics` or an open band until the band closes to its tolerance; a doubling that
does not lower `truncation` raises; memory that cannot hold the next level stops at the last one that fits
(`resolution.state = memory_bound`, with the note). Each row carries `resolution` (state, harmonics, history).

- `cycle_supply.envelope(model, scenarios)`: external RMS per case, state `unknown_limit | over_limit | unresolved |
  within_source_limit | unsupported`, plus `replay` at the witness (`witness_section_state`,
  `witness_peak_utilization`). Group states `absent | incomplete | partial_bank | bounded`, `contenders`.
- `cycle_band.envelope(table, scenarios)`: spans plus `branch_limits_A` (`{index: RMS A}`, `source_limit_A` = index 1)
  compete as one observation set; group states `unknown_bank | partial_bank | over_limit | unresolved | screened |
  incomplete`, `margin = [1 − hi, 1 − lo]`, `violations` kept even in incomplete groups.
- `cycle_band.thermal_cases(table, scenarios)`: harmonics converged per target as above; needs `omitted_cell_caps == []`; adds point
  cases `name/spans`, `name/loss` with `L_11 += witness_added_H` and `additional_H = 0`; returns `supply_cases`,
  `challenges` (`parent`, `targets`, `added_H`), `incomplete`.
- `cycle_supply.mesh_comparison(control, refined)`: same mesh inputs, finer `requested_pitch_mm`; state
  `more_nodes | no_node_growth` (`stalled` nets). Node growth alone does not show convergence.

## Source veto adapter: `source_veto`

- `scenarios(cases, point, buck, hz)`: request `case` holds exactly `resistance_ohm, inductance_H, capacitance_F`; the
  balanced point supplies `winding_A, port_A` (buck: output, input; boost: input, output), `ripple_pp_A`, `hz`.
- `witnesses(export, request, points, hz, *, retain=None)`: `extract(export, extra=request["extra_bypass_pairs"])`,
  mesh identity record, `cycle_supply.envelope` per point label (`requested`, `thermal_edge`). `branch_limits_A`
  requires `rebalance_supply`, which also runs `thermal_witness.enrich`. Errors return `{"error": ...}`.
- `review(coarse, fine)` → `required_vetoes` (required cases over limit), `probe_alerts` (probe cases over limit),
  `incomplete` (unconverged, unresolved, unknown limit, omitted capacitors, stalled mesh), `mesh`.

Caller: `operating_limits.converter` when the request has `supply_cases`.

## Fixed-impedance thermal rebalance: `supply_heat`

- `Basis(export, plan, *, extra=())`: polarized host heat fields `maps[i, j]` (off-diagonal holds the bilinear term)
  for up to 6 branches; reuses the five `Export` maps, adds one solve per extra bypass and per missing pair; each
  field checked against the sheet matrix power. Needs a full host, complete bank, bypass refs not already heated.
- `_Point` (a `Cycle`) replaces sheet heat each balance step with `Σ maps_ij·moment_ij` from `partition`, deposits
  `local_esr_W` uniformly on each bypass land, and adds `external_ripple_W = R_11·ac_A2_11` to converter loss.
  `Basis.solve` balances to 1 µW, requires `energy_residual_W ≈ 0` (10 µW), and `cross_check` requires `partition`
  RMS and sheet watts inside the `replay` harmonic intervals.
- `sweeps(export, plan, op, dev, request, witnesses, rise, network, tables, *, selected=None)`: for each distinct
  witness (`thermal_witness.distinct`) holds `L_11 += witness_added_H` and searches output current over `search_A`
  (`operating_limits.boundary`); reports source, section and branch states, optional `sink_trials_W_K` (extra W/K at
  modeled junctions) and a `current_field` sensitivity when one target limits.
- `attach(review, coarse, fine)` appends fixed-impedance vetoes/alerts/incomplete keys, `fixed_impedance_thermal`,
  `hottest_observed_at_request`, `thermal_leads`.
