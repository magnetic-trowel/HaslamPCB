# R8 copper staging and native refill

Run from a campaign root after `runtime8.py` has produced the wheel output.
Use a separate, new output directory for each run. KiCad is required for the
independent comparison. The offline reviewer and its staging command work
without it.

```sh
campaign="$root/tools/review/campaign"
"$HASLAM_KICAD_PYTHON" "$campaign/staging8.py" wheel-run compare-projected
"$HASLAM_KICAD_PYTHON" "$campaign/staging8.py" wheel-run compare-auto --mode auto --drc "$HASLAM_KICAD_CLI"
```

By default the comparator pairs `wheel-run/KEY/projected/board.kicad_pcb` with
`live/KEY/guard-ordinary/board.kicad_pcb`. The automatic mode uses the first
automatic trial and its matching native label. Add `--keys KEY ...` for a subset.
`rows.json` includes every requested key, including excluded starts, missing
outputs, different requests, and editor failures. Count these separately.

The check binds both candidates to the same parent, verifies their request
and project sidecars, refills a private staged copy with KiCad, saves it and
reloads the result. It compares track and arc coordinates, widths, layers,
via lands and drills, lock state and the multiset of filled polygon edges by
net and layer, including holes. Generated identifiers, polygon ordering and
ring start points are immaterial. Protected edges must match the parent too.
Optional native DRC and open-net counts are independent of geometric equality.

## Development check

On six R7 drafts (down1/347, buck5/211, up1/211, usb1/211, linear/211,
analog1/211) plus explicit ground-preservation trials on buck5 and usb1,
the reviewer emitted 79 variants. All 79 matched the direct KiCad edits
after refill, covering 306 width edits, 183 added tracks, 271 pours and
8 vias. This comparison used all emitted kinds, including the alternatives
normally omitted from the short review. The campaign reader was exercised
separately on the first emitted request in each of these eight archives.
An additional native DRC sample of 24 reloaded variants (13 down1, 11
buck5) showed no errors or opens. That sample excludes other families.

Before adding protected-zone outline checks, seven further requests changed
the protected buck5 ground by 0.01585 mm² despite the new pour being more than
0.54 mm from its saved metal. The offline screen now withholds those requests.
Recheck after actual refill because zone clipping and corner rounding depend
on the native editor. These are development checks of edit fidelity. They do
not establish electrical accuracy, layout quality or generalization.
