<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Stage broadband: reduced copper network, switching spectrum and hosted comparison

Scope: `haslam.stage.broadband` (passive reduced R/L model of commutation banks, coherent PWM spectrum, impedance
peaks, edge-resolved ripple), `haslam.stage.host_front` (metrics, front, export load) and
`haslam.stage.hosted` (route each alternative in the full host, score worst case over seeds and grids).
Not here: when the run invokes this (`knobs.stage.electrical`, `electrical_request`) ->
[stage integration](stage-integration.md); single-frequency bank comparison -> [stage builder](stage-builder.md);
export loss model (`cycle_export`) -> [stage cycle](stage-cycle.md).
Keys: haslam.stage.broadband, broadband.extract, broadband.project, Model.at, source_bank, pwm, spectrum, excitation,
summarize, native, impedance_peaks, phase_trials, feedthrough, edge_span, resolve_edges, edge_ripple_V, ripple_V,
haslam.stage.host_front, host_front.audit, archive, measurements, export_summary, export_load, haslam.stage.hosted,
route_host, hosted_front, compare_modules, front.json, frontier, diagnostic, blocked, shares, split, max_relative,
anchors, checks, clock_multiple, phase_turns, edge_fraction, test_stage_broadband.py

## Reduced model extraction

1. `native(path, cells, cap_ids, shares, *, pitch, band, tol=TOL, source=None, contacts=())`: fresh `BoardMesh`
   on the delivered refill; one `loop_pose.bank` per cell over the union of cell caps and `cap_ids`;
   `source=(supply, return)` replaces the first capacitor pair by the connector (`source_bank`); returns
   `(model, errors, banks, identity)`.
2. `shares`: `{"REF.PIN": fraction}` for multi-pin package terminals in the loop (nonnegative, sum 1 per terminal),
   derived by the engine from land area (`electrical_request`) and passed to `loop_pose.bank`. Repeated lands of one pin number are tied ideally in the AC field.
3. `extract(mesh, banks, anchors, checks)`: requires copper-only mesh, ≥ 2 anchors, ≥ 1 check, disjoint, and
   `anchors[0] < checks[0] ≤ checks[-1] < anchors[-1]`. Solves every drive (`potentials_many`) at anchors and checks;
   any open or unconverged drive raises.
   `adaptive(mesh, banks, band, tol)` chooses them: anchors at the band ends and its geometric middle, a held-out
   check between each pair, and every check missed by more than `tol` becomes an anchor; two passes without
   improvement raise.
4. `project(snapshots, R, flux, ...)`: basis `Q = [Re x₀, SVD(Im xₖ, Re xₖ − Re x₀)]` (singular values
   > 1e-8·σ₀); `R_r = Qᵀ diag(R) Q`, `L_r = Qᵀ L Q`; both must be symmetric PSD else `nonpassive projected network`.
5. `Model.at(f)`: `Z = R_r + jωL_r`, Schur-eliminate internal coordinates, map back by `transform`; `f` outside
   `[anchors[0], anchors[-1]]` raises.
6. `errors[f] = {held_out, max_ohm, relative = ‖Z_model − Z_direct‖_F / ‖Z_direct‖_F}`. Held-out residual
   is a fit check, not a mesh error bound.

## Coherent PWM spectrum

Pulse (per switch): `duty`, `current_A`, `ripple_pp_A`, `phase_turns`, `edge_fraction` (fractions of the local
period), optional integer `clock_multiple` (harmonics of the common clock). `pwm` requires
`0 < edge_fraction < min(duty, 1 − duty)`, `|ripple_pp_A| < 2·current_A` (CCM). Waveform = linear ramp over the
conducting interval convolved with a centred box of width `edge_fraction`; RMS coefficient per harmonic h:

`I_h = √2·d·e^{−j2πh(φ + d/2)}·sinc(h·e)·(I·sinc(h·d) + j·ΔI/2·(cos πhd − sinc(hd))/(πhd))`, `sinc x = sin(πx)/(πx)`,
d = duty, e = edge_fraction, φ = phase_turns, ΔI = ripple_pp_A.

`spectrum(model, series, pulses, *, fundamental_Hz, harmonics, frozen_Hz=None, resolve_edges=False)` solves
`loop_matrix.simultaneous` per harmonic (AC only; DC separate). `summarize` returns `branch_rms_A`, `sink_rms_V`,
`vpp_sample_V` (32·H-point inverse FFT), `vpp_upper_V = sample + √2·Σ|V_h|(πh/N)²` (interpolation bound of the
retained sum only), `copper_W`, `external_W`, `verified=False`.

`phase_trials(model, series, pulses, settings, ...)` reuses one multiport transfer per harmonic across explicit
phase plans; one phase per switch; raises on negative copper power.

## Edge-resolved ripple (resolve_edges)

`feedthrough(model, series)` gives the leading terms of the driving impedance `Z(s) ≈ R_f + s·L_f`,
`R_f = Hᵀ R H`, `L_f = Hᵀ L H`, H = minimum-magnetic-energy currents for the imposed loads (shared supply and
internal circulation included). `edge_span`:

`v(t) = R_f·i_smooth(t) + L_f·di_smooth/dt + IFFT(V_h − R_f·I_h − jωL_f·I_h)`

evaluated on the 32·H grid plus both one-sided limits at every slope discontinuity. Returns `edge_sample_V`,
`edge_upper_V` (adds curvature and residual-tail interpolation bounds). The prompt term extrapolates the fitted
R/L beyond the band; package resonances and skin effects beyond the mesh are absent.

## Impedance peaks

`impedance_peaks(model, series, grid)`: per sink, unit current at that sink only; grid inside the model band;
with a physical source first (`series[0][2] is None`) the grid gains `impedance_search.with_modes` samples; each
sampled local maximum refined by bounded `minimize_scalar`. Returns `[{peak_ohm, at_Hz}]`; no global peak bound.

## Host metrics and front (host_front)

| function | output |
|---|---|
| `audit(path, modules)` | requires `report.json` next to the board, matching `operating_limits.board_sha256`, `host_feeds.check_host`, no plane hazards, estimated final thermal; `gaps` = explicit rise exceeded, unknown interface currents, unresolved rails/packages, outside class limits; metrics `rise_K`, `junction_C`, `host_W` |
| `measurements(data, cases, max_relative)` | rejects when max held-out `relative > max_relative`; per case `ac_copper_W`, `ac_parts_W`, `capacitor_A`, `ripple_V` (max `vpp_upper_V`), `rms_V`, `edge_ripple_V` (with `resolve_edges`), `peak_ohm` (with `grid_Hz`); `scales` list or `{ref: factor}` |
| `export_summary(points, *, buck, edge_s)` | the converged pair (last two levels of `export_load`): 2 conditional export points at distinct pitches; metrics `export_conversion_loss_W`, `export_junction_C`, `export_peak_rise_K` (max over points), `barrel_rms_A` (max section RMS); one pulse from the fine point |
| `export_load(path, *, feed, load, split, start_mm)` | one `cycle_export.Export` per level, heat grid and copper sheet at the same pitch (cell budget = the level's cells, no coarsening); starts at `start_mm` (narrowest contact land), halves until `conversion_loss_W` and every package junction rise change by < `TOL` (relative), or the next level (4x measured memory) exceeds `MemAvailable`; levels cached per board content; `export_summary` of the last two levels; `resolution` = levels, `state` (`converged` / `memory_bound`), pitch |
| `archive(rows, *, limits, objectives)` | scopes must match; `blocked` = gaps or `metric > limit`; `frontier` = nondominated unblocked; `diagnostic` = nondominated all; `verified=False` |

Never add `ac_copper_W` to `export_conversion_loss_W`: they overlap and use different load assumptions.

## Hosted comparison (hosted)

1. `route_host(unrouted, modules, directory, *, seed)`: unrouted input only; writes tagged `modules.json`; runs
   `python -m haslam.elastic IN OUT --stages modules.json --no-stage-pick --outline fixed --seed S --finish negotiate`
   with `HASLAM_PHYSICAL_PAD_BONDS=1 HASLAM_STAGE_WIDTHS=1 HASLAM_STAGE_ASSEMBLY=1`; returns `host_front.audit`.
2. `hosted_front(unrouted, alternatives, seeds, directory, *, cases, extraction, objectives, limits, max_relative,
   audit_loads, route=None)`: per alternative and seed: route, assembly permissions check, independent DRC (no
   unconnected or errors), `audit_loads(path, modules)` keyed like `cases`, then `native` + `measurements` at every
   `extraction.pitches` (≥ 2 distinct). Any failure moves the alternative to `failures`. Score = worst value per
   objective over all seeds, grids and cases. Writes `front.json`. Each `native` call refines its own grid from its
   start pitch to `tol`; the two starts give the mesh-convergence pair.
3. `compare(unrouted, modules, job, directory)` / `compare_modules(unrouted, request.json, directory)`: one buck cell,
   `extraction.source` = `export.feed` keys = (input pad, return pad) on the cell's `vin`/`gnd`; loads from
   `export_load` for every case.

Request fields (`electrical_request.job` builds them from `knobs.stage.electrical`):

| field | content |
|---|---|
| `alternatives` | name -> module JSON file (relative to request) |
| `seeds`, `objectives`, `limits`, `max_relative` | seed list; metric names; `{}` (a stated limit is an exceedance objective in `electrical_request.frontier`, not a gate); `broadband.TOL` |
| `extraction` | `cells`, `source` [pos, return], `shares` (engine-derived, by land area), `cap_ids`, `pitches` (start, start/2), `band` [f_sw, h·f_sw] Hz, `tol` |
| `export` | `feed`, `load` ({pin: 1}), `split` (engine-derived, by land area; DC and thermal replay only), `start_mm` |
| `cases` | name -> `source_RL` [Ω, H], `scales`, `frequency_Hz`, `harmonics` (`harmonics_for`), `grid_Hz`, `resolve_edges` |
