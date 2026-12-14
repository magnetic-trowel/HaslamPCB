<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Stage operating cases: fixed-copper sensitivity probes and headroom ranking

Scope: `haslam.stage.operating_cases`: one-factor operating probes of the facts, per-module headroom, nominal/robust
ranking, conditional winding and terminal-capacity estimates, and the immutable thermal-grid session used by the
cycle modules. Not here: cycle-averaged copper stress -> [stage cycle](stage-cycle.md); post-route operating
limits -> [operating limits](operating-limits.md); host-level ranking -> [stage host feeds](stage-host-feeds.md).
Keys: haslam.stage.operating_cases, probe, envelope, check_point, stamp, Mesh, assess, rank, winding, compare,
check_widths, terminal_capacity, compare_envelopes, required, challenge, margin_K, robust, pareto,
missed_failure, provenance.assumed, thermal_environment, DT_MAX_K, test_stage_operating_cases.py

## Callers

| function | caller in tree |
|---|---|
| `stamp`, `check_point`, `Mesh` | `cycle`, `cycle_barrels`, `cycle_export`, `cycle_supply`, `supply_heat`, `thermal_export` |
| all others | library API; `haslam/tests/test_stage_operating_cases.py` only |

## Operating probes

`probe(facts, *, load=None, hot=False, rail=None, endpoint=None)` returns a modified deep copy:

| argument | change | refuses |
|---|---|---|
| `load` = t ∈ [0, 1] | every load `haslam.stage.demand` assumed (`provenance.assumed`, `what="I_out_A"`) set to the point t of its own assumed interval on a log scale, `lo·(hi/lo)^t`; generated rail-share part allocations scaled by the same ratio | no assumed load, explicit `I_A`/`I_switch_A`, explicit rail `I_A`, an allocation without one owning load |
| `hot` | `T_amb_C` at the hot end and `airflow_h_W_m2K` at the low end of `thermal_environment` (stated in the facts, else the heat band's labelled priors, recorded in `provenance.assumed`) | — |
| `rail`, `endpoint` ∈ {0, −1} | `V_V` and `range_V` pinned to that end of `range_V` | missing `range_V`, nonpositive value |

A stated load never moves.

`envelope(facts, records, dense=False)` yields `(name, role, facts)`:

1. `nominal`, role `required`.
2. `load-low`, `load-high` (t = 0, 1; only with assumed loads), `hot`, and `<net>-low`/`<net>-high` for each input rail
   with a `range_V` that is not another record's output and whose users state no `V_in_V`/`V_V`; role `probe`.
3. `dense`: with assumed loads `check-<t>-base|hot` for t = 0.25, 0.5, 0.75, 1 (no `check-1-base`, the same as
   `load-high`); otherwise `thermal-<T>-<h>` for the corners of the typical and hot ends of the thermal environment;
   role `challenge`.

`check_point(kind, op)`: finite positive `V_in`, `I`, `f`; buck needs `V_in > V_out`, boost `V_in < V_out`.

## Module headroom

`assess(module)` -> `margin_K = min` of:

| term | value |
|---|---|
| board | `DT_MAX_K − peak_rise_K` (`DT_MAX_K` = 10 K) |
| package | `limit_C − junction_C` per package |
| path | `DT_MAX_K·(1 − stress)`, `stress = max(rise/DT_MAX_K, via_util², (full_output_width/port_width)²)` |

`control` names the minimising term. State `partial` with `gaps` for shortfalls, unresolved packages/paths,
unexcited exits, DC plan below declared output, no solved path, or an over-limit path with nonnegative margin.
Path terms are ranking penalties, not temperatures.

## Ranking and comparison

1. `rank(candidates, names, tolerance=0.)`: candidates with every named case `estimated`; metrics
   `(nominal copper_W, −worst margin_K)`. `nominal` = min; `pareto` = nondominated; `robust` = Pareto member with
   `copper_W ≤ best·(1 + tolerance)` and nominal margin `≥ min(0, best nominal margin)`, max worst margin.
2. `compare(candidates, names, challenges=(), tolerance=0.)`: `screen` = rank on names, `dense` = rank including
   challenges; `missed_failure` = dense margin < 0 ≤ screen margin (only with complete challenge coverage).
3. `compare_envelopes(documents, tolerance=0.)`: documents must match on `board_sha256`, `fine`, `cases`, `records`;
   compares per cell group; a rejected entry counts as missing.

## Conditional estimates

`winding(kind, op, limits=None)` (buck/boost CCM only): `d = V_out/V_in` (buck) or `1 − V_in/V_out` (boost), must equal
`op["D"]`; `ΔI = V·d(1−d)/(L·f)`; `ΔI ≥ 2·I_mean` -> `possible discontinuous conduction`.
`peak = I_mean + ΔI/2`, `rms = √(I_mean² + ΔI²/12)`; margins against supplied `saturation_A`, `switch_peak_A`, `rms_A`.

`terminal_capacity(board, exits, path)`: `conditional_A = min` of width bound (bisection of
`escape._current_width` on the port layer), sheet bound `load_A·√(DT_MAX_K/rise_K)`, barrel bound
`load_A/max_via_util`; linear DC scaling assumed.

## Immutable grid session

`Mesh(board, fills)` caches `thermal.Grid` per `(pitch, budget)`; a different board/fills object or a changed
`stamp` (SHA-256 of a pickle of the objects, in-process only) raises `new geometry requires new session`.
