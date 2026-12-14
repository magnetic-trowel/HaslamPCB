<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Stage builder: proposal interleaving and commutation-bank comparison

Scope: `haslam.stage.builder` (proposal stream merge, commutation-bank RL/impedance/ripple comparison between two
refilled stage snapshots, shared-bank fields, host replay adapter) and the minimax menu search
`haslam.stage.impedance_search`. Not here: the beam search that consumes these callbacks ->
[stage exploration](stage-exploration.md); broadband reduced models and hosted comparison ->
[stage broadband](stage-broadband.md); per-bank loop matrices -> [stage loop pose](stage-loop-pose.md).
Keys: haslam.stage.builder, interleave, record_edits, band_peak, operating_case, evaluate_bank, METRICS, comparison,
electrical_guard, shared_field, shared_paths, phase_envelope, host_replay, haslam.stage.impedance_search, with_modes,
challenge, tones, loop_R_ohm, loop_L_H, cap_share, peak_ohm, vpp_V, test_stage_builder.py

## Callers

| function | caller in tree |
|---|---|
| `interleave(streams)` | `stage_feedback.refine` proposals (`stage_corridor.Experiments` poses, neck planner, `options_for`) |
| `record_edits(edits)` | `stage_feedback.refine`: converts dataclass proposals to dicts before `trajectory.json` |
| `shared_paths(banks)` | `broadband.extract` |
| `evaluate_bank`, `electrical_guard`, `comparison`, `shared_field`, `phase_envelope`, `host_replay` | library API; `haslam/tests/test_stage_builder.py` only |

## Proposal interleaving

`interleave(streams)` yields round-robin from each zero-argument generator factory. A stream raising
`ValueError`, `ArithmeticError`, `RuntimeError`, `OSError` or `LookupError` yields one
`("planning", (), 1., {"failure": "<Type>: <msg>"})` move and ends; other streams continue.

## Bank impedance and ripple per operating case

`series` = `[(R_src, L_src, None), (ESR_i, ESL_i, C_i), ...]`, source first, capacitors in bank order.

1. `band_peak(r, l, series, grid)`: single-port driving-point |Z| on the loop basis
   `D = [e_i − e_0]`, `R_m = Dᵀ(r + diag ESR)D`, `L_m = Dᵀ(l + diag ESL)D`, `K = diag(1/C)`. Samples = grid ∪
   `impedance_search.with_modes` ∪ undamped modes `√eig(K, L_m)/2π` ∪ |roots| of `L s² + R s + K` inside the grid.
   Each sampled local maximum is refined by bounded `minimize_scalar` over its bracket. Returns `(peak_ohm, Hz)`.
2. `operating_case(copper_r, copper_l, series, grid, *, buck, edge_s, **case)`: `band_peak` plus
   `cycle_voltage.ripple` with all copper loss in one sheet (voltage only, never for heat). Returns `peak_ohm`,
   `witness_Hz`, `vpp_lower_V`, `vpp_V`.
3. `evaluate_bank(path, *, cell, shares, sources, scales, pitches, frequencies, grid, operating, contacts=(),
   extra_caps=())`: fresh `BoardMesh` per pitch (≥ 2 distinct pitches), `copper_shield.port_rl` per extraction
   frequency, every capacitor scale tuple × source `(ohm, H)`; adds `loop_R_ohm`, `loop_L_H`, `cap_share`
   (max |capacitor current| per unit RMS bank excitation). Returns identity `(cell, names, signature, parts, pads)`
   and `results[pitch][freq, scale, rs, ls]`.

## Screened comparison of two snapshots

`METRICS = (loop_R_ohm, loop_L_H, cap_share, peak_ohm, vpp_V)`. `comparison(before, after, allowances)` requires an
absolute SI allowance for every metric. Per key, with fine and coarse = two smallest pitches:

`screen_delta = Δ_fine + |Δ_fine − Δ_coarse| (+ Σ (vpp_V − vpp_lower_V) over both tables and pitches, vpp only)`

Reject (`outside allowance: ...`) when `max screen_delta > allowance`; the raw `loop_pose.compare` verdict stays in
`raw_rejection`.

`electrical_guard(scenarios, allowances)` returns `review(parent, trial, record)` for `stage_feedback.refine`'s
`loop_guard`: memoised `evaluate_bank` per (case, path, file SHA-256); `changed loop identity` if the bank identity
differs; first failing case's rejection otherwise; per-case summaries in `record["coupled"]`.

## Shared banks and phase envelope

1. `shared_paths(banks)`: banks must share names and parts; incidence rank must equal `len(names) + len(banks) − 1`
   (separable sources, no repeated sink). Patterns use abstract graph keys `("bank", name)`, `("load", i)`,
   `("return", i)`, `("cap", name)`, never pad labels.
2. `shared_field(mesh, banks, f)`: one `LoopMatrix` over all spans from `loop_pose.drive_basis` and
   `copper_shield.port_rl`.
3. `phase_envelope(field, series, rms_A)`: per branch, worst magnitude over independent source phases
   `Σ_k |T_jk|·I_k` (exact for one tone), independent-phase RMS `‖T_j‖`, and witness phases (verified by re-solve).
   Maxima of different branches need different phases; never add them as simultaneous power.

## Host replay adapter

`host_replay(replay, required)` -> `check(pair, record)` for `exploration.search(host_check=)`. `replay(pair)` returns
`(report, cases)`; rejects on `host_feeds.check_host` unknown currents (`unresolved host current`), case set ≠
`required`, or any `host_feeds.rank(case) is None`; sets `record["retained"] = True` and `record["scores"]` on pass.
Rank fields -> [stage host feeds](stage-host-feeds.md#host-audit-and-ranking).

## Minimax menu search (impedance_search)

| function | contract |
|---|---|
| `with_modes(hz, series)` | grid ∪ lossless circulating-mode frequencies; source L common to all modes; diagonal external L only |
| `tones(ports, rail, ground, series, hz, *, rms_A, dc_A)` | one sinusoid per frequency over DC; `rail`/`ground` extractions with `.pairs`, `.exact_pitch`, `.matrix`, `.signed`, `.limits`; returns `peak_ohm`, `peak_Hz`, `worst_W`, `section` (max signed section utilisation), `branch_A` |
| `challenge(root, alternatives, cases, measure, *, budget, exhaustive, confirm, neighbors, expired)` | minimise worst `peak_ohm / root peak_ohm` over cases; reject on `section > 1`, `worst_W` above root, or ratio ≥ best; previously failing cases tried first; `budget` counts `measure` calls; result `complete`, `candidate`, `ratio`, `verified=False` |

`neighbors(key)` visits local neighbourhoods of the current pick first, then the remaining menu in order.
`confirm(key, record)` must return `True` for a candidate to become the pick.
