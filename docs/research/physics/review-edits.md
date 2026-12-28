# Measured copper additions

Use `haslam-review board.kicad_pcb --checks checks.json` with experiments
like the following. Replace names, currents and dimensions with the board's
actual operating state and allowable geometry. Do not probe intentional RF,
fusing, isolation or sense geometries without confirming electrical intent.

```json
{
  "edits": [
    {"kind":"offset", "net":"V", "injection_A":{"A.1":1,"B.1":-1}, "width_mm":0.6},
    {"kind":"parallel_via", "net":"V", "injection_A":{"A.1":1,"B.1":-1}, "spacing_mm":1.0}
  ]
}
```

Each object describes an independent experiment on the unedited snapshot.
Positive pad currents enter copper. An optional `pitch_mm` in each object
defaults to 0.125 mm. Trials repeat at half that pitch. Optionally supply
`film` inside the object for thermal spreading with a positive effective
W/(m² K) coefficient per copper layer as in [DC review](review-dc.md).
These settings and currents belong to the trial itself. They do not inherit
the main DC run's arguments.

* **Offset** ranks unlocked straight tracks by estimated exclusive sheet
  loss. On the first eligible stroke it tests both sides against the saved
  obstacles and chooses greater clearance to foreign copper. The requested
  width is total transverse width. Keep the original stroke and add a
  parallel one with half the original width in common. The overlap preserves
  the original contacts. A redraw as a single shifted stroke can change end
  geometry and needs a separate measurement.
* **Parallel via** ranks unlocked through vias by summed barrel loss. The
  spacing is center to center. A copy uses the same hole and land dimensions.
  The search checks incident trace directions and their perpendiculars,
  then a 16-direction circle. It requires positive annular overlap with
  existing same-net copper on both outer faces and excludes via-in-pad,
  stacked holes, foreign copper conflicts and via keepouts. This deliberately
  misses candidates requiring new connections. The first screened candidate
  is measured. Inspect the signed added barrel currents and the **total**
  net loss change. Sharing need not be equal.

Read the trial by zero-based index in `checks.edits`. Geometry records the
actual candidate in board coordinates. `skipped` counts screening decisions.
`delta_W`, `delta_V` and optional `delta_K` are after minus before at fixed
injections. Inspect `refined`, `sign_reversal`, `loss_direction` and any errors.
Overlapping mesh ranges or increased loss under the additive DC model need
further investigation. No improvement is established for unavailable probes.
No search guarantees an optimum. Never sum trial savings.

These experiments hold saved pours fixed and model via lands as ideal
contacts. They neither predict the effect of a refill nor verify all design
rules, manufacturing limits, current crowding around drilled lands, AC
behavior or circuit operation. Inspect pending checks, make any authorized
edit in the source editor, refill and run native DRC. Compare the resulting
snapshot under the same conditions before crediting a gain.
