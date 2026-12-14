<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Stage copper reserve: additive DC copper around a routed net

Scope: `haslam.stage.copper_reserve`, which reserves free space on one net and layer, proposes additive zones and
tracks ranked by solved foil loss, and audits the refill. Not here: return pours priced by capacitance or image
current -> [stage-copper-shield](stage-copper-shield.md); pose and launch moves -> [stage-corridor-forces](stage-corridor-forces.md).
Keys: copper_reserve, Reserve, reserve, Reserve.clean, Reserve.zones, audit, ribbons, field_order, proposals, sheet_field,
lowest_priority, fronts, complements, reinforcements, without_dangling, compact_tracks, restore_support, trim_tips,
guard_mm, track_dangling, test_stage_copper_reserve

## Callers and status

1. No production flow or stage-synthesis path calls the module. Its one in-tree caller is
   `copper_shield.ground_room` ([stage-copper-shield](stage-copper-shield.md#reserved-room-and-written-zones)).
2. Every function proposes geometry only. The caller writes it (`haslam.route.critical_write.append_items`) on a fresh
   copy, refills in KiCad and reruns DRC, connectivity and the stage physics.
3. Units: mm, mm², A, W. Tests: `haslam/tests/test_stage_copper_reserve.py`.

## Reserve: the allowed region

`reserve(board, fills, net, layer, *, room, protected, minimum, guard_mm) -> Reserve`

| step | rule |
|---|---|
| validation | `ValueError("invalid reservation")` unless net, rules, stackup, valid `protected` and `room`, `layer` in `stackup.copper`, `0 < guard_mm < ∞`, `track_min ≤ minimum < ∞` |
| region | `escape.inside(board, room)` (room clipped to the outline) |
| obstacles | `protected`, `copper.pour_keepouts`, every foreign object from `escape.obstacles` on `layer` within `c + guard_mm` of the region (via keepouts skipped), buffered by `(c + guard_mm)/cos(π/64)`; for a fill `c = max(c, max zone clearance of that net on layer)`; arc tracks use their true outline |
| own fills | the net's existing fills on `layer`, buffered by `guard_mm`, are obstacles too |
| `fixed` | union of the net's fills, tracks (width/2 capsules), pads (`pad_poly`) and vias on `layer` |
| `allowed` | `region − ∪obstacles` |
| `priority` | lowest integer ≥ 1 that no zone uses |
| `clearance` | `copper.net_clearance(board, net)` |

`Reserve.clean(region)`: morphological opening by `r = minimum/2` (`buffer(−r − 0.002)` then `buffer(r)`) inside
`allowed`; keeps polygons that touch `fixed` and add > 1e-6 mm². Raises `"no connected addition"` or `"protected boundary"`.

`Reserve.zones(shape)`: rejects invalid shapes, shapes outside `allowed` and parts not touching `fixed`; returns one
`append_items` zone tuple per polygon: `(net, layer, rings, "reserve", priority, minimum, {"clearance": clearance})`.

## Refill audit

`audit(before, after, net, layer) -> (gain, displaced, changes)` over fill dicts `{net: {layer: [Polygon]}}`:

- `changes[n, l] = (area(old − new), area(new − old))` for every net and layer.
- `gain` = added area on `(net, layer)`.
- `displaced = Σ removed (all keys) + Σ added (keys ≠ (net, layer))`.

## Ribbon generator and loss ranking

`ribbons(board, r, *, step)`: for each unlocked straight track of `r.net` on `r.layer` with `width ≥ minimum` and
length ≥ `step`:

1. Sample the centreline at spacing ≤ `step`; anchor on each side at `p + n·(w/2 − minimum)`.
2. Bisect the disk radius `ρ` (to 0.002 mm) moving outward along `n`: legal while the centre is in `allowed` and
   `distance(centre, ∂allowed) > ρ + 0.003`. Nested disks make the bisection valid.
3. Keep the convex hull of two successive disks if both `ρ ≥ minimum/2` and `allowed` covers the hull.
4. Return the unioned parts that touch `fixed` and add > 1e-6 mm². No area quota.

`sheet_field(board, fills, r, loads, *, cell_mm)` builds the `solve(shape, pitch)` callback from
`dc_screen.screen` (ideal pads, nominal state only):

- `loads`: list of drive dicts `{"REF.PIN": A}`, one per state; each pin a pad of `r.net`, `|Σ I| ≤ 1e-9`.
- `shape` is added to the net's fills on `r.layer`; the screen runs at `pitch = 2·pitch` with a heat grid of `cell_mm`.
- Returns `(loss_W per state, node count per state, foil xy_mm, watts[samples, states])`.

`proposals(board, r, solve, *, pitches, step)` yields `(k, shape)`:

1. Pool = `ribbons(step)`; `full = r.clean(∪pool)`.
2. For each pitch (strictly decreasing, ≥ 2 pitches) solve control (`None`) and `full`. Node counts must rise with each
   pitch (`"mesh did not refine"`). Saving per state: `g_h = P_control − P_full`.
3. `spread = ptp_h(g_h)`; require `min_h g_h > spread` for some state (`"unresolved saving"`).
4. `field_order(pool, fixed, xy, watts, spread)`: drop samples inside `fixed`; greedily take the ribbon maximizing
   `max_state(covered W / scale)`, `scale = max(spread, eps·ΣW, tiny)`; stop when every state's uncovered power ≤ spread.
5. Yield prefixes of that order: `k = n, ⌈k/2⌉, …, 1`. Smaller prefixes give a fallback when a remote refill changes.

## Geometry alternatives

| function | output | rule |
|---|---|---|
| `fronts(board, r)` | `(radius, shape)` | buffer of the unlocked straight tracks, radius `minimum, 2·minimum, …` up to the bounding diagonal, last step = all of `allowed`; duplicates skipped |
| `complements(board, r, anchor, *, gap_mm, step)` | `(side, mode, anchor ∪ extra)` | for `right/left/top/bottom` boxes beyond `anchor`'s bounds plus `gap_mm`; `mode` = `ribbons` (pool inside the box) or `region` (`box ∩ allowed`) |
| `reinforcements(board, r, *, step, margin)` | track tuples `(net, layer, width, start, end, None, False)` | see below |
| `lowest_priority(source, dest, fills, r, *, editable=())` | `(path, Reserve with priority 0)` | see below |

`reinforcements` (requires `0 < margin < minimum/2`): per unlocked straight track, offsets across the trace in steps
of `margin` up to `w/2 − margin`; each sample takes the offset with the largest clearance to `∂allowed`; end samples stay on
the original endpoints. Chord width `= 2·(distance(chord, ∂allowed) − margin)`; runs with width > `w + margin` merge while
the merged chord stays within `margin` of the run's peak; width floored to 1e-6 mm; emitted only if wider than `w`.

`lowest_priority`: copies `.kicad_pcb/.kicad_pro/.kicad_dru` into a new directory (`exist_ok=False`). If any zone
already has priority 0, every zone must be unlocked, not footprint-owned, carry a UUID listed in `editable`, and the board
must have no keepouts; then all priorities rise by one (`copper._raise_zone_priorities`) and are verified. The control's
refill must satisfy `gain + displaced ≤ 1e-6` against `fills`.

## Track cleanup after DRC

Inputs: writer tuples with a unique UUID at index 5 and `locked = False` at index 6; `report` is the parsed KiCad DRC
JSON. A `track_dangling` UUID outside the proposal set raises `"cannot attribute dangling tracks to proposal"`.

| function | action |
|---|---|
| `without_dangling(tracks, report)` | withdraws each flagged track and every proposal track connected to it through shared endpoints |
| `trim_tips(tracks, report)` | withdraws only the flagged tracks |
| `compact_tracks(tracks, *, inset=0.0)` | one net and layer; removes capsules smallest first when kept capsules buffered by `r + inset` cover the circumscribed capsule `r/cos(π/96)`; a reverse pass restores deletions no longer covered. `inset` is a distance budget in mm, not a loss bound |
| `restore_support(original, compact, report)` | re-adds original tracks sharing an endpoint with a flagged one; if none, tracks whose centreline is within width/2 of that endpoint; must strictly grow the set |
