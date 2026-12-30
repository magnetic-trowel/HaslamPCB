<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Keep an independent option

## Before routing

Start with [the blank workflow](blank.md). Save the first model drawing
unchanged. On a copy, add `"exit_capacity":true` and `"limit":3` to the
layout request. Include loads, sensitive nets, fixed references, bypass
pins and switching paths when known. Route the actual alternatives.

```sh
haslam-review blank.kicad_pcb --layout layout.json --loads loads.json --checks checks.json > place.json
haslam-review blank.kicad_pcb --report place.json --variant ID --stage candidate
```

Use a new directory for each ID in `placement.exit_plan.route_order`.
The first slot preserves the checked control. Treat the pressure suggestion
as a second experiment. Do not spend both slots on the same ID. If the
plan is empty, keep your original and check it independently in the host.
Resolve declared conflicts before routing.

* `control` is the first available checked proposal. Inspect its kind.
  A fitted pose can differ from the model's drawing. A failed projection
  may leave only a constructed option. Keep the input independently.
* `independent` identifies an automatic construction when one survived.
  It can coincide with the control. Compare unique IDs only.
* `suggested` is one routing experiment from the nondominated exit
  estimates. It favors less total projected spacing conflict. Keep every
  other meaningful option. No routing success or physical gain is implied.

Check `routing.exit_capacity.examples` for competing nets. Try another
orientation, move a blocking part or give paired supply and return paths
another exit. Preserve intentional transitions and controlled impedance.
The estimate uses rule widths, straight spanning-tree segments, pad boxes
and both outer layers. Each conflict reports the extra separation needed
on that projection. Crossing routes can detour. A plane may carry many
branches. Layer changes still need via access and a real return.
Unassigned transitions are counted separately. Verify actual spacing,
layer changes, plane continuity and field behavior on saved copper.
Fixed board copper graphics stay in place. Check them again in CAD.

## After routing

Preserve a read-only original with project and rule files. Let the
designer and software each create a proposal from it before showing either
the other proposal. Use the [paired portfolio](pair.md) including charge
and refinement. To register copies, optionally add this object to that
manifest. Replace each placeholder with the SHA-256 of the exact saved PCB
after refill. Record the original hash before editing.

```json
{"proposals":{
  "input":{"role":"original","board_sha256":"ORIGINAL_DIGEST"},
  "designer":{"role":"model","board_sha256":"MODEL_DIGEST"},
  "automatic":{"role":"software","board_sha256":"SOFTWARE_DIGEST"}
}}
```

For the independent software ideas, run [automatic assistance](copper.md)
on the original without a supplied edit. Read `independent_offers` in
`--report run.json --variant all`. Route each distinct ID on its own copy.
`first` is the initial proposal. `forecast` minimizes estimated copper loss
among proposals with estimates. `compact` holds switch copper where available.
`contrast` tries a different operation when the others coincide. These
experiments may trade sensing accuracy for loss. Check the actual copper
under the same project settings and reject any change to fixed drawing
ownership. Refill and run native DRC before comparing.

Use the same keys as `boards` and an explicit `baseline` of `input`.
Label a subsequent combined edit `hybrid`. The reviewer checks the file
digests. Authorship and independence are caller declarations. On a hold,
fix missing evidence and keep every copy. Otherwise `offers.changes`
compares measured intervals with the original. Check lower and higher
axes, polarity changes and overlapping measurements. Named charge
probes retain their source separately. Keep the original even if dominated
in this screen. Never release a layout based on these estimates alone.
