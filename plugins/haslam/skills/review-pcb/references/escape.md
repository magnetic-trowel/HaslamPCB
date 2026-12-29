<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Keep a terminal clear and close an open path

Use the board’s real rules, signal assignments and permitted width. A pin
can be blocked while its package still clears every courtyard. The
`pin_exits` example from `--sketch` samples four local axes with the
net-class width against pads in the same package. Rotate the directions
with the part. Other packages, holes and final pours can still block them.
Keep a clear direction for the return as well.

## Before routing

When a particular terminal pair needs room, put an `escape` array in
the [layout request](blank.md) or its `layout` member in a draft.

```json
{"fixed":["J1","U1"],"requested":{"R3":[15,7,90]},
 "escape":["CLK","F.Cu",0.2,"U1.5","J1.2"]}
```

Use a net name, face, width in mm and two exact pad names. This checks one
candidate from the normal placement search. If the lane is blocked, the
solver may translate a movable intervening part without rotating it. It
compares the extra distance on the requested path and adjacent two-pad
connections. It leaves fixed parts and the two endpoint owners alone
during this step. As in any placement, explicitly hold every position that
must stay put. A draft needs `"fit":true` to accept a changed seed.
Unsuccessful searches identify blockers for the next placement.

This test **adds no copper**. A clear path can disappear if routed last.
Draw it before crowded neighbors or explicitly request the connection on a
copy. In a draft with a missing unprotected two-pin connection, inspect
`open_hint` for a possible trace to review and include in `paths.traces`.

## Compare two placements near a switching loop

When the schematic identifies both loops, put `"pickup":"control"` in
the layout request, or in `layout` within a draft. Pass the same
`--checks` as for the [electrical review](checks.md). The named
`loops.control` entry needs ordered `drive` and `receiver` legs, confirmed
`external_links` between distinct packages and unambiguous contact layers.

In `routing.pickup` on a placement, or `pickup` on a draft, compare
`magnitude_span_nH` across legal candidates with the same loop definitions.
The tool tries both routing orders, two integration pitches, and with and
without straight package closures. It uses obstacle-aware, nominal-width
paths and straight projections onto the intended reference sheet. It
does not insert a via, infer how sheet current spreads or change a pose.

If the spans separate, try routing the lower candidate and inspect the
strongest leg pairs in `inspect_pairs`. Overlap leaves the decision open.
An unresolved terminal or blocked path means the preview is unavailable.
This range covers only these scenarios. A real route can reverse the
ordering and even the sign. Do not rely on cancellation. Check the actual
refilled board, especially resistive voltage on `shared_nets`, before
choosing a layout.

## Retain a partially routed board

When authorized to draw one open pair, supply `link.json`. Name the same
five fields in `connect`. Include `route_sensitive` only if this signal is
in the checks’ `preserve_nets` and the first route is explicitly approved.

```json
{"connect":["CLK","F.Cu",0.2,"U1.5","J1.2"],
 "route_sensitive":["CLK"]}
```

```sh
haslam-review board.kicad_pcb --paths link.json --checks checks.json > option.json
haslam-review --report option.json --next
haslam-review board.kicad_pcb --report option.json --variant connect --stage linked > receipt.json
```

Pass the original `--intent` on the planning command when applicable.
The default `connect` follows clearances closely. When a `miter` option
appears, it replaces runs of tiny bends with fewer straight sections.
Each centerline stays inside the other trace’s footprint. Compare
`segments` and `added_mm` in the short report. Inspect the entire path
with `--report option.json --variant miter` before choosing it for
staging. A bend can slightly increase the length. This operation
preserves the stated layer, width and named anchors. It adds no via and
moves no existing solid, footprint or label. It cannot edit a locked net
or a zone net. A protected signal must consist of exactly two pads and
have no existing route. Do not use this operation for constrained lengths,
differential pairs or a controlled impedance geometry without separate
review of those requirements.

When possible, start with saved, refilled copper. Check
`initial.fill_preview` for likely lost return paths and
`initial.return_web` for a route around an endangered contact.
`initial.unverified_planes` lists missing support. Any predicted separation
is a warning to check the actual refill.

The copy discards saved fill caches. Refill, run native DRC, compare every
terminal group and protected plane against the source, then rerun the
[physics checks](checks.md). A trace can reconnect its own net while
cutting another net’s return. Keep the original until the complete copy
passes. If a path fails, revisit the blank placement or author a different
legal multilayer route. Never respond to an open by silently narrowing a
trace.
