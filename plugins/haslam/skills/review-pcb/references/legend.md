<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Inspect silkscreen and place reference labels

Run this on a KiCad 10 copy after placement and again on the final layout
with project and rule sidecars present. Keep the original board and any
electrical study receipt. Native fill and DRC are separate checks.

## Inspect before requesting changes

Write `inspect.json` containing `{}` and run

```sh
haslam-review board.kicad_pcb --legend inspect.json --next
```

Read `remaining`, `examples` and `blocked`. Omit `--next` for the full
list. `assembly` flags an estimated label under a part. It is a readability
warning. An electrical or mechanical pass requires its own verification.
`other_ink` groups other text and graphics by owner and rule. One group
can represent many individual strokes. A clean reference check does not
assert that the entire silkscreen is clean.

If a primary placement reports `routing.fixed_silk`, compare the proposed
mask opening with the fixed artwork at `example.xy_mm` before routing.
Try another legal placement or orientation if the electrical and mechanical
trade-off warrants it. Keep fixed mating locations and protected artwork.

## Translate only authorized references

For permission to reposition particular labels, write `labels.json` as

```json
{"move":["R1","C3"]}
```

Use `{"move":"all"}` only when repositioning all eligible visible
references is authorized. Inspect the proposed translations first.

```sh
haslam-review board.kicad_pcb --legend labels.json > proposed.json
haslam-review board.kicad_pcb --legend labels.json --stage relabeled > labels-receipt.json
```

Staging repeats the live check on the source and writes `relabeled/board.kicad_pcb`
and its project sidecars to a new or empty directory. With no permitted
translation, staging returns status 1 and writes no copy. `ready` describes
whether a move is available. Check `after` for unresolved issues.
`moves` reports old and new anchors in both board and footprint-local mm.

The planner changes only the X and Y of eligible, centered Reference
properties on their owner's silk layer. It preserves angles, sizes, text,
visibility, graphics, part positions, copper and stored fill polygons.
Locked owners, locked fields and grouped locks are respected. Unsupported
fonts, ambiguous labels and labels with no clear nearby space are left
in place. Inspect `skipped` for the reasons. Do not hide, shrink or
unlock labels to clear a report.

## Verify the copy

Compare the actual glyphs with the part bodies, board edges, mask
openings and other text in the editor. The offline search estimates text
bounds and uses the largest declared silk clearance. Irregular bodies,
tenting overrides, custom fonts, mask processing and conditional rules
can change the result. Confirm each reference still points unambiguously
to its part. Refill and run native DRC, checking opens and warnings too.

When the starting layout has a copper or draft receipt, use that
**original receipt and its required operating inputs** to check the final
copy. The label receipt alone only covers this translation operation.
It binds the route and assembly, without importing any previous loads,
checks, intent or film conditions.
