<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# From placement to measured copper

Start with the same schematic, envelope, side constraints, stack, materials,
load cases and design rules. Carry the original routed design alongside
the automatic alternatives. Keep the inner-plane net assignments explicit.
On a multilayer board check which layers are actually used and how the
current enters and leaves each plane. Record stitching, thermal contacts
and return interruptions. The temporary placement preview uses outer faces.
A four-layer file alone does not demonstrate useful internal routing.

## Give every route a chance

Use a fresh directory. Example parents.json maps your labels to files
relative to the manifest. Only use trusted local paths. Coalesce aliases.

```json
{"draft":"base/board.kicad_pcb","designer":"edit/board.kicad_pcb","fit":"auto/board.kicad_pcb"}
```

```sh
haslam-review --families parents.json --assist --stage trials --loads loads.json --checks checks.json --charge sources.json --pitch auto --refine
```

The parent hashes and numbered subdirectories are in trials/families.json.
Read failures there even when the command exits nonzero. Each parent uses
the [same staging protocol](first.md). Keep the untouched parent even if
it has no edits. Save and refill each copy, reopen it, check connectivity,
edge and assembly geometry and native DRC. Report any failed or unavailable
checks. Purely local proposals do not establish native feasibility.

## Multilayer choices

The placement search uses the projected islands of internal pours. It
can explore a detour around a split. A projected island does not guarantee
shielding or electrical contact after the router, drill and refill.

Only offer supply planes for known low-impedance power rails. Preserve
analog, sensing, RF and switched high dv/dt nodes unless the user explicitly
wants to investigate a change. On a four-layer board, an example addition
to checks.json for a loaded supply with approved through vias is

```json
{"layer_trials":{"through_stack":["F.Cu","In1.Cu","In2.Cu","B.Cu"],
  "allow_through":["VCC"],"inner_rails":["VCC"]}}
```

When the design permits replacing a duplicate ground pour on In2.Cu, add
`"replace_inner":{"In2.Cu":"GND"}` inside layer_trials. Confirm a remaining
return for both faces. Never treat a split return, keepout or a locked rail
as spare space. Check the resulting plane trial in a separate file. After
native refill, verify both landings share the new sheet, current can enter
and exit, the return is unbroken and sensitive paths still have a reference.
If the planner declines an option, inspect assist.skipped. Preserve the
original copper. Additional supply area may worsen coupling or impedance.

For a smaller bridge, request `local_rails` on a loaded supply. This example
allows through vias on two editable, loaded rails and permits existing GND
fills on both inner layers to yield locally. Omit `yield_planes` if no
existing fill may move. Use the exact stack order and actual net names.

```json
{"layer_trials":{"through_stack":["F.Cu","In1.Cu","In2.Cu","B.Cu"],
  "allow_through":["VCC","GND"],"local_rails":["VCC"],
  "yield_planes":{"GND":["In1.Cu","In2.Cu"]}}}
```

The `local` copy adds a short supply pour between two through contacts,
adding vias if needed. It keeps the plane assignments. The search tries
two widths on each inner layer, limits the corridor to a quarter of usable
board area and rejects predicted splits, lost contacts or cuts exceeding
a quarter of any affected net's fill area on one layer. These bounds
limit the search. Even a narrow slot can interrupt a critical return.
Read `local_forecast` for both landings and displaced areas, then verify
them on the saved refill. Recheck return loss, transient pickup and charge
alongside supply loss. Keep the parent if either contact fails or a needed
reference is lost.

For a driven node with named victims give the same charge sources to all
parents. Keep the guarded option alongside the combined and balanced
options. Guarded constrains widening near victims and compares projected
charge and dissipation. Confirm predictions on the saved children.

## Measure before making another move

Use the [portfolio workflow](parallel.md) with all eligible parents and
eligible children. A probe that compares magnetic transfer should include
all layouts. Add the exact key such as "copper_partial_pH/commutation" to
verify_axes when that loop is present. Keep scope and measurement settings
identical. Add a groups.json file using the exact comparison IDs. Record
the actual common starting point as draft, even when the software lists a
different baseline. Roles are optional and must match across families.
Do not claim common ancestry if two different layouts merely look similar.

```json
{"draft":"draft","groups":{"draft":[],"designer":["d1","d2"],"fit":["f1","f2"]},
 "roles":{"d1":"combined","d2":"balanced","f1":"combined","f2":"balanced"}}
```

```sh
haslam-review --portfolio layouts.json --tradeoffs --charge sources.json --refine --families groups.json > fields.json
haslam-review --report fields.json --handoff --families groups.json
```

## Quick comparison

After staging and native checks, include every successful child and its
parent in layouts.json and groups.json. Set each role from the actual
trial, including guarded, plane or local. Use the same loads and pitch.

```sh
haslam-review --portfolio layouts.json --families groups.json --copper-preview
```

Read compare_next as a work order. It considers DC loss, maximum drop
and effective current concentration. A single pitch cannot resolve a close
call. Keep at least one option from each placement, the draft and all
sensitive alternatives for the refined comparison. A missing trial is
not a failed electrical prediction. The full measurements above take
precedence. Include the whole menu when verifying Pareto preservation.

Read routed_feedback.choices in the refined handoff. Inspect names
the first candidate to check. Lower and higher list separated measurements
against the draft. Each alternative lists its tradeoffs against that first
candidate. Return one compact recommendation and offer alternatives by
objective or the complete frontier. Ties and uncertain fields remain open.
Respect any stated design goals. With no priorities, explain the default
order by worst then total rank across families. A diagnostic_only result
only schedules further checks. dc_recheck.dc_choices covers DC alone.

If one or more layouts have a local hold, the first command can also
remeasure the unaffected families on fresh common grids. The second
command shows this as separate_check. The main decision stays held.
No child of a blocked parent enters the separate comparison.
For a held comparison with explicit pitch_mm, dc_recheck can show the
loss-only interval from two common pitches, including nanometre fill
overlay sensitivity when available. An isolated minimum here is a
candidate for further inspection. All other holds still apply. Omit
--families on the first command to skip this extra work.

Read routed_feedback. Use vs_draft for placement changes and vs_parent for
the effect of copper alone. Lower and higher describe numeric direction.
For example, higher source capacitance can be deliberate. For each
placement_reversals entry the relative ordering changed after the same
kind of edit. Keep both placements for further checks. Range overlap
makes direction uncertain. Review unmeasured and withheld before using
any difference.

Use check_first to schedule independent verification. Offer one useful
alternative from specialists when the user's priorities suggest it.
Never report a held drawing as selected. With diagnostic_only, measured
directions can guide another check while the full decision stays on hold.
If a fit is missing, retain the other valid parents and designate one as
a new reference. Disclose that it is a separate experiment.

For another placement cycle, get fresh evolve data from the chosen
**saved copy** using [routed loss feedback](first.md). Check the board
hash, loads, pose and terminal mapping. Focus the next change on residual
hot branches and quiet inputs. Do not carry a pre-edit loss estimate
through a changed pour. Verify any apparent improvement after rerouting.
