<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Stage operating cases: operating-point check, mutation stamp and grid session

Scope: `haslam.stage.operating_cases`: the operating-point check, the in-process mutation stamp and the immutable
thermal-grid session used by the cycle modules. Not here: cycle-averaged copper stress -> [stage cycle](stage-cycle.md);
post-route operating limits -> [operating limits](operating-limits.md); host-level ranking ->
[stage host feeds](stage-host-feeds.md).
Keys: haslam.stage.operating_cases, check_point, stamp, Mesh, thermal grid session, test_stage_operating_cases.py

## Callers

| function | caller in tree |
|---|---|
| `stamp`, `check_point`, `Mesh` | `cycle`, `cycle_barrels`, `cycle_export`, `cycle_supply`, `supply_heat` |

## Operating point

`check_point(kind, op)`: finite positive `V_in`, `I`, `f`; buck needs `V_in > V_out`, boost `V_in < V_out`.

## Mutation stamp

`stamp(*items)`: SHA-256 of a pickle of the objects, in-process only (never deserialised from input). A model compares
its stored stamp with a fresh one before reuse; a mismatch means the board, refill or drive changed.

## Immutable grid session

`Mesh(board, fills)` caches `thermal.Grid` per pitch; a different board/fills object or a changed `stamp` raises
`new geometry requires new session`.

Removed from the production path (code at tag `archive/stage-builder-research-j101`): the one-factor operating
probes (`probe`, `envelope`, `thermal_environment`), module headroom (`assess`), ranking (`rank`, `compare`,
`compare_envelopes`), `winding`, `check_widths` and `terminal_capacity` ->
[stage builder research modules](../../research/stage-builder-research-modules.md).
