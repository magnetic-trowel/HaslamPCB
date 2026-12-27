# haslam last mile: exact grid joins with negotiated rip-up

Scope: defensive publication of the last-mile stage (mechanism, parameters, runs, verdict) and its soft critical tier. Not here: why budgets do not help, `blocked` report, hosts -> [last mile and restarts](../../topics/routing/last-mile-and-restarts.md).
Keys: last mile, lastmile.close, _SoftRouter, _join, _conflicts, GridRouter, critical_grid.py, MARGINS, WIDE, VIA_COSTS, RIP_COST, MAX_RIP, HIST_WEIGHT, HIST_MAX, MAX_JOINS, LAST_MILE_MAX, last_mile_rounds, via in pad, soft critical tier, SOFT_FACTOR, soft_fixed, physics_guard, soft_final_ok, TXN_JOINS, stranded, haslam critical soft (restarts)

**Status:** worked (the soft critical tier: partial, thin evidence).
**First published:** 2026-10-24, commit [6195e0b](https://github.com/magnetic-trowel/HaslamPCB/commit/6195e0b0588903ef27e5424b04e07093ce5cc802) on branch `claude/vigilant-mayer-i91rrr` (history costs [ba32e1e](https://github.com/magnetic-trowel/HaslamPCB/commit/ba32e1e70bf875537826f4679dfc219a03343b14); on by default since [c9c49d6](https://github.com/magnetic-trowel/HaslamPCB/commit/c9c49d6bd21128a526a9b1386a56e8ec875068db); soft tier [546ce1d](https://github.com/magnetic-trowel/HaslamPCB/commit/546ce1d5c85a51529055c59a7a6685f5c5ecb02b)).
**Merit methods:** part of "haslam bridge (restarts)" and "haslam critical+bridge (restarts)"; the soft tier is **"haslam critical soft (restarts)"** (`haslam.route.critical_cli route --last-mile-soft`). Merit comparison: [213 boards, October 2026](../joint/merit-213.md).

When Freerouting stops (COMPLETED or STAGNATION) with 1–3 items still open, more time does not help. The last mile reloads the board as KiCad sees it, splits each open net into connected parts, joins them with an exact grid A* router, and rips and re-routes foreign copper PathFinder-style when needed. A+B: bridge cp1 0.727 → 0.909, cpk 0.818 → 0.970, no physics cost.

## Idea and how it works

Leftovers after repair: a signal connection Freerouting found no path for, or plane-net copper only KiCad sees as cut off (a pad outside its fill, a split-pour island; Freerouting treats a plane as one conduction area). `lastmile.close`:
1. Parts as KiCad sees them: reload the routed board, refill every zone with the project's rules, split each open net into connected parts. Any two items of a net join wherever their copper touches on a shared layer, as KiCad 10 joins them (a track crossing a fill, an X of tracks, a track over a pad). Every part counts except a lone fill piece: a track or via that reaches no pad is an open connection in KiCad's ratsnest too. Such stranded copper is pruned when unlocked, not joined (`stranded`, `prune`, #264).
2. Joins: each smaller part is joined to the rest by `GridRouter.connect` (below). Search window grows around the part and the nearest other part (`MARGINS` 1, 3, 8 mm), then `WIDE` = 15 mm in every direction; rip-up searches use 1 and 3 mm only (`RIP_MARGINS`). Via costs from `VIA_COSTS`.
3. Rip-up search: if plain joins fail, the window's unlocked foreign tracks and vias become soft (`_SoftRouter`): crossing costs `RIP_COST` = 20 per cell (crossing a 0.25 mm track at 0.2 mm clearance costs as much as an 18 mm detour). Only items the new copper actually violates (`_conflicts`) are ripped, at most `MAX_RIP` = 40 per join.
4. Negotiated re-route: a ripped net is re-queued; its copper's rip price becomes `RIP_COST·(1 + HIST_WEIGHT·times)`, `HIST_WEIGHT` = 2; after `HIST_MAX` = 3 rip-ups it is untouchable. `MAX_JOINS` = 40 per `close()` for other callers; the repair loop passes `max_joins=None` and bounds each round by time instead, max(15 s, ½·(time left − 30 s)) ([9570924](https://github.com/magnetic-trowel/HaslamPCB/commit/9570924d20859a04f58c538493a6d285eb026bad): kata0510 took 40 joins in 20 s with 39 open). A rip-up is a transaction of at most `TXN_JOINS` = 24 joins; a net is queued again after progress, or once without (`RETRY_NO_PROGRESS`), and a part that cannot be joined is passed over for the net's next smaller one. Nets no earlier round reached go first (`round_robin`). Joins of the same `close()` may themselves be ripped. A route whose own vias break same-net via pitch or hole-to-hole is re-searched with dearer vias or refused.
5. Via in pad: a pad walled in by its own footprint (a microphone's centre pad inside its ring) escapes through a via in the pad, as the human board does.
6. Acceptance: when a round ripped nets and more than 60 s are left, what stays open goes to a nested repair loop with the new copper locked (no last mile or pour stitching inside it). When the round has too many errors, the joins KiCad faults are dropped and the board is judged again (`drop_joins`, more than 30 s left). Round 1 joins without rip-up (`last_mile_free_first`, [b3ab1f9](https://github.com/magnetic-trowel/HaslamPCB/commit/b3ab1f995a0a4b64acc888b103d74f34c38d00d4)). Rounds run until `FAILS` = 2 rip-up rounds in a row are not kept, nothing joins, less than `LAST_MILE_MIN_S` = 30 s is left, or none open; `AUTO_ROUNDS` = 50 is only a backstop. No bound on open connections ([c78dfb8](https://github.com/magnetic-trowel/HaslamPCB/commit/c78dfb8610d73d97ea2b80a716d08dce289c31a4): `last_mile_rounds` = 4 and `LAST_MILE_MAX` = 40 were removed; a bound of 40 open skipped transistorfet z280, usbarmory and zephray with minutes unused). With ≥ `GREEDY_MIN_S` = 120 s left a rip-up keeps its joins and the reroute takes the ripped nets; otherwise rip-ups are transactions ([6943a63](https://github.com/magnetic-trowel/HaslamPCB/commit/6943a638e513297819029cc118623d6c5908eaa2)). A round is kept only if KiCad DRC on the re-opened board is better and has no more errors, or no more beyond the input's (`errors_no_worse`); the next round starts from that board, so a join can open the net it ripped and the next round closes it. It runs on boards with errors too, after [rip-errors](haslam-repair-loop.md) ([db8c15d](https://github.com/magnetic-trowel/HaslamPCB/commit/db8c15df9f74572347adcbcd054bc0bdb981e2f3): adafruit ds2482s, one mask bridge beyond the input's 4, kept it from 7 open connections).

**Grid router** (`critical_grid.py`, shared with [critical copper](haslam-critical-copper.md); full description → [critical-net routing § router](../../topics/routing/critical-net-routing.md#the-router-grid-search-with-exact-verification)): one cost grid per allowed layer at 0.05 mm (coarsened above 1.5 M cells); a cell blocked when a centred track would come closer than R = w/2 + KiCad's requirement (from `effective.py`) plus margin m = √(R² + res²/2) − R (~2 µm at R = 0.3 mm), which guarantees the straight move between two free neighbouring cells is legal (a flat 0.71-cell inflation would close the 0.2 mm gaps of 0.5 mm-pitch pins). Costs: foreign pour 0.4/cell, ground pour 1.2, 0.4 mm halo round other nets' pads 0.6, via 1.5 cells (critical copper: 3–5 for rails, islands and fallbacks; only where one fits on every layer). A* over a stack of 8-connected layer grids joined by through vias; a diagonal needs both orthogonal neighbours free; heuristic = octile distance to the target bounding box (admissible since every multiplier ≥ 1); numba kernel (`critical_kernels.py`) with pure-Python fallback. Cell path → polylines, ends at the pad-entry anchors of `pad_entry` (default `centreline`; pad centres only with `centre`), string-pulled while exact shapely checks (`track_violations`, 2 µm above each requirement) find nothing; a failing route is refused.

**Bugs that hid the last mile's effect** (all fixed in [2ec702e](https://github.com/magnetic-trowel/HaslamPCB/commit/2ec702ed7c5406b50cdbeb47603f7d01c25e1bf1)):
| Bug | Effect | Fix |
|---|---|---|
| Open cap of 8 | Skipped bms-c1 (15/11 open); offline the last mile alone took 27 → 0 in 25 s [C] | `LAST_MILE_MAX = 40` (since removed, c78dfb8); a pour net in many pieces is re-queued |
| Escaped net names | KiCad's DRC report shows `A/B` for the board's `A{slash}B`, so nothing matched (noisecard after critical copper) | `lastmile.unescape` maps report names back |
| Rounds trading an open for an error | Repair key summed errors and opens, so olimex kept a round with a starved thermal; the last mile then never ran (needs 0 errors) | Round kept only if its errors do not rise |
| Two route vias closer than same-net pitch | Hole-to-hole errors | Route searched again with dearer vias, or refused |

### Soft critical tier (`--last-mile-soft`)

`critical.soft_critical` passes the critical copper uuids (`soft_fixed`) and a physics guard to the bridge.
- When only critical copper blocks a join, a last rip-up tier may take it at `SOFT_FACTOR` = 3× the rip price; the ripped critical net is re-joined by the grid search.
- Guard (`haslam.joint.scorecard.physics_guard`): completion and errors never worse; routed physics (`critical_recheck.board_physics`) at most 10% worse per connection gained; a board that becomes clean is always kept. It also refuses a round that opens more hops of a priced loop. The finished board is judged once more against the board before the first kept soft round (`soft_final_ok`); if refused, that board goes through the last mile without the soft tier.
- If the guard rejects, the next round runs without the soft tier.
- Soft copper across processes: `haslam.em.pnr --lock` writes its copper locked with soft uuids (`critical_write.soft_uuid`, RFC 9562 version 8, first 32 bits `6b616573`). `haslam.route.cli route` and `lastmile` read them back (`bridge._add_soft`) as `soft_fixed` with the same guard (`critical.soft_marked`, brief and place terms of the board). Freerouting and the repair rounds still route around that copper.

## What we tried

A+B (33 boards), k = 3, 1800 s, fork heap 2 GB: bridge and critical + bridge, each with and without the last mile. C6 (libresolar-bms-c1, doorman, bldcm-power, aftonsparv, canhw-processor, oasis-pcb), k = 2, 3600 s. Soft tier locally on six A+B boards and on C6.

## Results

| Arm | cp1 | cpk | completion | errors | Source |
|---|---|---|---|---|---|
| A+B bridge | 0.727 | 0.818 | 0.989 | 0 | [last-mile-ab-57487e6](../../../bench/results/2026-10-24-last-mile-ab-57487e6.md), [57487e6](https://github.com/magnetic-trowel/HaslamPCB/commit/57487e612dcfaf10b80b6726da7f76f6c32c9d0d) |
| A+B bridge + last mile | **0.909** | **0.970** | 0.999 | 0 | same |
| A+B critical + bridge | 0.667 | 0.697 | 0.970 | 2 starved_thermal | same |
| A+B critical + bridge + last mile | 0.758 | 0.818 | 0.988 | 2 starved_thermal | same |
| C6 bridge → bridge + last mile | 0.50 → 0.50 | 0.50 → 0.833 | 0.982 → 0.993 | 0 | [last-mile-c6-57487e6](../../../bench/results/2026-10-24-last-mile-c6-57487e6.md) |

- A+B: the last mile closed 21 of 29 open attempts (90 of 107 joins); boards clean on every attempt 20 → 29; physics medians vs the same arm without it 1.0. After critical copper it closed only 11 of 31 (121 of 204 joins): locked critical copper blocks paths.
- C6 last-mile arm also had `rounds=auto`, `router_share=auto` and outside pad shapes, so the gain is not the last mile's alone; cp1 0.50 in both arms.
- Soft tier (thin): locally paw3222 clean with better physics (1.857 → 1.699); no help on pmw3610 boards. C6 at 2ec702e, k = 2: critical + soft 6/12 clean vs bridge + last mile 8/12, 0 errors; only arm to route libresolar-bms-c1 clean (2/2) but failed bldcm-power and aftonsparv. A+B physics medians vs human: decap 0.961, cells 0.877, rail 0.975. No A+B suite cp1/cpk for the soft arm exists.

## Verdict

Worked. Freerouting's leftovers are few and local, and many are plane connectivity it cannot see; an exact local router that reasons with KiCad's own connectivity closes them cheaply. Left: siderakb-pmw3610 and badjeff-pmw3610 with critical copper (every join forces rip-ups nothing absorbs). Soft tier evidence is one board; whether its clean-board exemption costs physics on the suite is unmeasured.

## Code

`haslam/src/haslam/route/lastmile.py` (`close`, `_SoftRouter`, `_join`), `repair._last_mile`, `critical_grid.py`, `critical_kernels.py`, `critical_space.py`, `critical.soft_critical`. On by default in `python -m haslam.route.cli route` (`--no-last-mile` disables); `critical_cli route --last-mile-soft` for the soft tier. Tests: `haslam/tests/test_route_lastmile.py`, `test_route_critical_grid.py`. Background: [PathFinder](../../topics/routing/pathfinder-negotiated-congestion.md).

## Related

[Repair loop](haslam-repair-loop.md), [bridge](haslam-freerouting-bridge.md), [critical copper](haslam-critical-copper.md), [restart portfolio](haslam-restart-portfolio.md), [joint loop](../joint/haslam-joint-loop.md) (same physics guard).
