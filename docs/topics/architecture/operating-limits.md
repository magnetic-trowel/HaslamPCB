<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Operating limits on the delivered layout

Scope: the post-route report `haslam.stage.operating_limits`, which brackets the output current and ambient at which the
finished board stays within its thermal, via and DC limits, plus the optional source-impedance replays. Not here: supply
matrices and witnesses -> [stage-cycle-supply](stage-cycle-supply.md); the periodic converter model and `cooling_floor`
-> [stage-cycle](stage-cycle.md); the stage thermal scene -> [thermal-opportunities](thermal-opportunities.md).
Keys: operating_limits, haslam.operating-limits/1, boundary, point, fixed, converter, ideal_bound, ideal_upper_bound_A,
copper_limits, compare_meshes, summary, next_actions, host_blockers, HASLAM_OPERATING_REQUEST, --operating-request,
supply_cases, extra_bypass_pairs, rebalance_supply, sink_trials_W_K, branch_limits_A, source_limit_A, supply_heat,
Basis, current_field, thermal_witness, source_veto, supply_review, fixed_impedance_thermal, thermal_leads

## Callers and command line

| Caller | Output |
|---|---|
| `python -m haslam.elastic IN OUT --operating-request req.json` | `report.json["operating_limits"]` and one `[elastic.operating_limits]` log line; `host=` is the Elastic report |
| `tools/research/llm-design/synth/scripts/layout.sh` | `eval/operating_limits.json`; request from `HASLAM_OPERATING_REQUEST` |
| `tools/research/llm-design/synth/scripts/pipeline.py` | the same file for the selected seed, embedded in the physics record |
| `haslam.stage.host_front.audit` | reads `report.json["operating_limits"]`; rejects a stale `board_sha256` |

```sh
python -m haslam.stage.operating_limits final.kicad_pcb --intent design.haslam_intent.json \
  --request scenario.json -o limits.json [--sheet-pitch-mm 0.125] [--thermal-pitch-mm 0.175] [--thermal-budget 58000]
```

1. The report never edits the board or the intent. It records `board_sha256` and `intent_sha256` and fails if either
   file changes during the run. `verified` is always `false`.
2. The intent defaults to the board's sidecar. Missing operating facts give `state="unknown"`.
3. Without `host`, `host_blockers` holds `external host verdict required`. With a host, a judge error or open, a plane
   hazard, or a `stages.final` that is not `connected_after_refill` or has unauthorized vias or unknown currents each
   adds a blocker.
4. Any exception returns `{state: "unknown", missing: [...]}`; routing output is never damaged.
5. Seed ranking and manufacturing gates do not read this report.

## Request fields

Allowed keys (any other key is an error): `cell, feed, load, search_A, split, switch_tracks_output, rise_K,
ambient_search_C, ambient_cases_C, supply_cases, extra_bypass_pairs, rebalance_supply, sink_trials_W_K`.

| Field | Meaning |
|---|---|
| `cell` | commutation cell id; must match the single cell of the plan |
| `feed`, `load` | `{"REF.PIN": share}` terminal pairs; each rail and its return sum to 1 independently |
| `split` | repeated pad numbers -> per-pad shares in physical pad order (`cycle_export.bind`: logical pad -> shares keyed by physical pad UUID) |
| `search_A` | `[lo, hi]`, `lo > 0`, must contain the requested output current |
| `switch_tracks_output` | buck only: allows rescaling a stated `I_switch` equal to `I`; else an independent switch current is an error |
| `rise_K` | board rise limit, default `DT_MAX_K` = 10 K |
| `ambient_search_C` | default `[min(-40, T_amb), max(125, T_amb)]` |
| `ambient_cases_C` | extra current scans at fixed ambients inside the search domain |
| `supply_cases`, `extra_bypass_pairs` | source-impedance cases ([format](stage-cycle-supply.md)); bypass pairs need supply cases |
| `rebalance_supply` | boolean; needs `supply_cases` |
| `sink_trials_W_K` | `{name: {REF: extra W/K}}`; needs `rebalance_supply` |

Without a request the report is an automatic screen: the ideal cooling bound (one cell) or per-cell bounds (several).

## Assessment paths

| Plan | Result of `assess` |
|---|---|
| no converter cells | `fixed()`: ambient scan at fixed sustained loads on the real sheet map, plus `copper_limits(scene.rows)` |
| more than one cell | `individual_bounds[cell]` = `ideal_bound` per buck/boost with intent `I_out_A`; `missing` += joint load model |
| one cell, no intent `I_out_A` | `missing` += explicit output demand |
| one cell, no `cell/feed/load/search_A` | `cooling` bound only |
| one cell, full request | `converter()` per mesh level, both pitches halved each level until two levels agree (`meshes_agree`), bounded by memory (`mesh.state` `converged`/`memory_bound`) |

`converter()` builds one `cycle_export.Export` and varies one axis per solve: output current over `search_A`
(resolution 0.01 A) and ambient over the span (resolution 0.25 °C, 4 steps). `point()` classifies each sample:

- `exceeds`: `peak_rise_K > rise`, a package `junction_C > limit_C`, or barrel RMS ratio > 1 (`via_rms`).
- `unknown`: non-converged state, energy residual > 1e-6·max(P, 1 W), or unresolved via sections.
- `within_model`: otherwise.

`mean_paths` reruns `dc_screen.screen` on the solved mean injection at the request and at the thermal edge.
`copper_limits` gives the per-net DC scale `1/max(√(rise_K/DT_MAX_K), via_util)` with all shares fixed.
`not_modeled`: other rail currents, independent switch drive, DCM, connector pulse sharing.

## Bracket search and report states

`boundary(evaluate, low, high, requested, resolution, steps=8)` samples a uniform grid plus the requested point, then
bisects the first `within_model` -> `exceeds` step down to `resolution`.

| `state` | Condition |
|---|---|
| `bracketed` | `limit` = last within sample, `bracket` = [within, exceeds], gap ≤ resolution |
| `search_ceiling_reached` | the highest sample is within; a ceiling is not a limit |
| `disconnected_or_unknown` | a non-within sample lies between two within samples |
| `no_sample_within_limits` | every sample exceeds |
| `unresolved` | otherwise |

`compare_meshes(coarse, fine)`: `overlap` when both brackets intersect and the fine pitch is smaller; `mesh_sensitive`
when they do not intersect; `DC veto at thermal edge` when `mean_paths.thermal_edge` is not within; else `unresolved`.

Top-level `state`: `exceeds` when the scan, a cooling bound or the DC check exceeds; `unqualified` when within but
with blockers, missing data, supply cases or a coarse-grid rejection; `conditional` when within and clean; else
`unknown`. `summary` (the LLM view) adds `next_actions` from `feedback()`.

## Ideal cooling bound

`ideal_bound(plan, kind, op, dev, rise)` calls `cycle_export.cooling_floor` (conduction loss only, film cooling of both
faces, ideal spreading). `ideal_upper_bound_A` bisects (36 steps) below `I₀ = √(2·h·A·rise / R_dcr(T_amb))`, times
`V_in/V_out` for a boost. The bound excludes currents and never authorizes one. `minimum_extra_W_K` is optimistic.
Per-cell bounds are never summed.

## Supply witnesses and fixed-impedance replays

With `supply_cases`, `source_veto.witnesses` checks each case at the requested point and at the thermal edge on both
meshes. `source_veto.review` merges them into `supply_review` = `{required_vetoes, probe_alerts, incomplete,
thermal_rebalanced: false}`. A case with `category: "required"` yields vetoes and a host blocker; any other category
yields probe alerts.

With `rebalance_supply: true`:

1. `thermal_witness.matched` selects distinct external-inductance witnesses (source RMS, via section stress, branch
   ratings, board loss) once per host and applies the union of increments on both meshes. A 512-harmonic
   `cycle_band.thermal_cases` enclosure joins the set.
2. `supply_heat.sweeps` holds each witness inductance fixed and reruns `boundary` over `search_A` with a
   `supply_heat.Basis` power balance (`max(256, harmonics)` terms).
3. `branch_limits_A` keys are branch indices: `"0"` winding, `"1"` external port, `"2"`… local bypasses. Giving both
   `"1"` and `source_limit_A` is an error. Each sample reports `source_state` and `branch_states`
   (`screened`, `unresolved`, `over_limit`; `unknown` without a rating).
4. External lead heat stays off the board: `external_excluded_W` is total external dissipation and
   `external_ripple_W` its AC share (counted in the converter power balance). Never subtract both.
5. `supply_heat.attach` writes `fixed_impedance_thermal` (one note per case and mesh), `fixed_drive_bands`,
   `hottest_observed_at_request` (required and probe cases kept apart) and `thermal_leads`.

## Current sensitivity at a thermal edge

When a fixed-impedance scan is bracketed by a single failure (board rise or one package),
`Basis.current_field(plan, op, dev, case, ref=..., drill_mm=0.3)` evaluates `current_field.field` at the limit current
with two adjoints: target temperature and temperature-dependent converter power.

| Array | Unit | Meaning |
|---|---|---|
| `sheet_A_mm2` | A/mm² per cell | output-current gain per added copper area (occupied cells masked) |
| `barrel_A` | A per through barrel | gain per added barrel at `drill_mm` |
| `sink_A_per_W_K` | A per W/K | gain per conductance to ambient (outer layers) |
| `package_A_per_W_K` | A per W/K | gain per package sink conductance |

`current_field.agreement` keeps a site only when the best cells overlap across meshes on one layer
(`common_cell_area`), and a package lead only when its minimum exceeds every alternative. Values rank small edits;
a moving hotspot or a change of conduction mode invalidates them.

## Finite sink trials

`sink_trials_W_K` adds the given W/K to `parts[REF]["sink_G"]` (junction to ambient, interfaces included) and reruns
the power balance at the original demand on a `Thermal.variant` network. Each trial reports `state, peak_rise_K,
failures, package_margin_K, source_state, branch_states, section_state, section_ratio` and residuals. The board and
request stay unchanged; an ideal path does not prove heatsink feasibility.

## Tests

`haslam/tests/test_stage_operating_limits.py`, `test_stage_supply_heat.py`, `test_stage_current_field.py`,
`test_stage_source_veto.py`, `test_stage_thermal_witness.py`, `test_stage_cycle_supply.py`.
