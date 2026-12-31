<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Explore current paths on a routed board

Start with a connected, saved board, credible simultaneous pad currents
and any required keepouts. Give Haslam Review the actual switching loops,
sense contacts, loads, compact nodes and protected nets when known. Use
`preserve_nets` for impedance-controlled or tuned copper. Ask before
changing an intentional neck, thermal connection or return plane.

```sh
haslam-review board.kicad_pcb --loads loads.json --checks checks.json --pitch 0.5 --assist > run.json
haslam-review --report run.json --actions
haslam-review --report run.json --variant all
haslam-review --report run.json --variant ID
```

## Explore loss versus pickup

If edge-driven sources and sensitive receivers are known, add a
`sources.json` file with the exact board net names. For example,

```json
{"sources":[{"net":"SW","victims":["FB","ISENSE"],"reference":["GND"]}]}
```

```sh
haslam-review board.kicad_pcb --loads loads.json --checks checks.json --charge sources.json --assist --pitch 0.5 > run.json
haslam-review --report run.json --variant all
haslam-review board.kicad_pcb --report run.json --variant ID --stage layout > receipt.json
```

The short `--actions` view exposes the new trial IDs under
`copper_choices.coupling.profiles`. The full `--variant all` table has
`independent_offers` plus geometry projections for each trial.
Keep the original, `independent_offers.first` and `forecast`. When an
independent trial can grow the source, `joint` and `quiet` may also be
available. These try successively tighter envelopes around existing
traces, with less growth near the nearest named receiver. Other rails
retain the parent proposal. Names describe the search hypothesis only.
Missing variants can reflect an unavailable control, duplicate geometry
or a protected plane. See `assist.skipped` in the full report.

The trial's `coupling_forecast` gives projected extra source area and
closest distance to each original victim. Neither measures pickup.
Remeasure each staged copy after refill, native DRC and connectivity
checks using the same loads, checks, sources, stackup and project rules.

```sh
haslam-review layout/board.kicad_pcb --before board.kicad_pcb --loads loads.json --checks checks.json --charge sources.json --tradeoffs --receipt receipt.json --pitch 0.5 --refine
```

Use a separate receipt and empty directory per trial. The receipt binds
the exact source list used to propose the trial, including receiver and
reference names. A DC-only receipt check can verify its provenance without
running the charge model. Supply `--charge` in the comparison above to
evaluate those probes again. Pre-existing receipts without source records
cannot confirm which probes guided an edit.
If saving in a different KiCad version rewrites the project settings,
compare the rule files before continuing. A changed design or ruleset
requires a new matched comparison.

Check `requested_edit` in `--next`, `--handoff` or `--variant all` when
you supplied an edit. `not_offered` means no designer trial survived.
Any automatic ID represents a separate experiment. Inspect any added
switch area before considering it. An adjusted ID can expand a net
request into individual tracks, change dimensions or omit operations.

Inspect the charge holds, receiver ranges, field mesh sensitivity, loss
and return changes together. Preserve competing alternatives. A smaller
area can still increase coupling, and clamped charge alone cannot predict
receiver voltage, loop stability or radiated EMI. When a charge sign is
unresolved, `charge.sources[net].unresolved` names the affected IDs and
zero-based levels. Keep the whole comparison open. Use the remaining
validated ranges for diagnosis without eliminating any layout.

## Continue from a new layout

Use the same operating inputs from the first drawing through the saved
review. Supply one complete scenario, including both feed and return
currents. If the project has no intent file, omit `--intent` in both
commands.

```sh
haslam-review blank.kicad_pcb --draft draft.json --loads loads.json --checks checks.json --intent intent.json --stage layout > drawing.json
```

Check `ready` and `staged`. Keep the project and rule files with the
copy. Refill, save and check connectivity and native DRC before continuing.
Then run

```sh
haslam-review layout/board.kicad_pcb --receipt drawing.json --loads loads.json --checks checks.json --intent intent.json --pitch 0.5 --assist > run.json
haslam-review --report run.json --variant all
```

Keep the drawing receipt to check for changes in the saved routes,
design and operating inputs. It cannot certify a refill or a clean DRC.
If proposing your own copper change, add `--edit idea.json` alongside
`--assist`. Stage each selected option against this same saved layout.
For later `--before` comparisons, use a previous **refilled** revision.
An empty draft can leave earlier connectivity unresolved even when the
candidate has no new splits.

## Read the alternatives

The first option is a convenient starting point. Each option is a
complete edit of the same saved input. Stage one ID per copy. The first
few options may omit a useful trade-off. `assist.copper_choices` in
`--actions` gives one-based slots and IDs where available.

| Signal | What to check |
|---|---|
| `contact-transfer`, `contact-channels` | New contacts may help a long thin route reach a parallel sheet. Review every drill, short access trace, neck and displaced plane. A contact screen predicts marginal benefit before combined changes. |
| `reference` | An optional alternative protects a quiet sense tap or uses signed DC transfer to choose contacts and cuts. Compare `reference_forecast` to the saved input and automatic parent. Check absolute transfer and polarity using the same drive and receiver orientation. |
| `taper` | With a named `sense` check, `--assist` explores current spreading around power contacts and reserves the unloaded sense path. Inspect `taper_forecast` for signed probes, estimated concentration and retained ideal DC branches. |
| `return_plane` | An optional paired conductor uses an actual common sheet. Compare signed pickup and shared resistance in `return_forecast` and inspect the area of displaced planes. |
| `compact` | A smaller switch-node option can cost extra conduction loss while reducing switched charge. Look for `switch_trade` and `switch_forecast`. Check changed pickup and heat as well. |
| `contact-reflow` | Compare solder-land exit balance with the related option. Assembly risk and steady operating temperature are different checks. |
| `designer`, `designer_child` | `origin=designer` matches the submitted geometry, `projected` changes it and `derived` uses information from it. `relation=preserves_projection` keeps the projected widths, tracks, drill requests and pour order. Added copper can still change effective fills. `inspired_by_projection` can omit requested operations. |

With no common conductors there is no shared resistive path in the
modeled circuit. Magnetic and electric coupling can still matter. A
sign change close to zero can reflect mesh sensitivity. The signed DC
quantity does not predict cancellation at the switching frequency.

## A second shared sheet

If you know the drive and receiver, declare them under the same loop in
`checks.json`. After confirming the orientation and permitted layers, add
this option to that file and use `--assist`. Replace `pulse` with your
actual loop key. Leave the option out to avoid extra field solves.

```json
{"return_trials":{"loops":["pulse"]}}
```

The trial requires a common loaded, editable, non-compact conductor with
saved fill on one outer face. It can add copper on the opposite outer
face. The parent can include a feed reinforcement or paired vias. The
`mirror` proposal uses available board area. The `local` proposal follows
the terminal spans of the drive and receiver with a board thickness of
lateral spread. A shorter loop can still couple more strongly.

The optional `reciprocal` profile starts from the paired trial with the
lowest estimated absolute shared resistance. It compares drive and
receiver current distributions and trims proposed pours where the
shared voltage might fall at little cost in conduction loss. It preserves
the original conductors and proposed vias. Inspect the actual signed
transfer estimates. A trim can increase pickup or reverse its polarity,
even with improved DC performance.

To also explore a pour inside a particular compact conductor’s existing
convex outline, list that exact net under both `compact_nets` and
`return_trials.compact_envelopes`. This permission covers the layers
already carrying tracks on that net. It does not authorize widening a
compact stroke or drilling a compact pad. The `ordinary` profile leaves
these extra compact pours out. Check `estimated_compact_added_mm2` and
the exposed copper around nearby switching and sense nets. Additional
charge, field coupling and edge losses may remain unresolved.

Inspect `return_forecast.plane_displacement` for area and region counts.
An existing return can split even when every modeled terminal still
connects. Inspect crossings and plane continuity after refill. Compare
the signed shared resistance, mutual inductance and tap voltages
separately at multiple resolutions. A polarity reversal close to zero
needs further checks before claiming cancellation.

## Power contacts and Kelvin taps

Use the actual power and sense pad names. A named `sense` check opts
into extra sheet solves on eligible loaded rails. Keep the original
operating currents. The `wide` and `spread` trials sample two widths
around solder lands, via exits and concentrated current paths. A
`reinforced` or `quiet` profile may include tracks or vias from the
indicated automatic parent. Review changes to return copper and confirm
both ends of any parallel path. The same reviewer can expose an option
for each trade-off in `--variant all`.

When you supply `contacts` cases on a sensed net, inspect
`taper_forecast.contact_studies` for signed input and trial voltages,
assumptions and missing coverage. A `setback` profile can reserve the
original land plus the largest boundary displacement among the declared
patches. This search distance is independent of fabrication rules. A
setback can trade higher concentration for lower offset. Compare all
cases after refill, since a full-land zero can conceal finite-contact
error. The preview uses one DC pitch and omits solder resistivity.

`target_A_mm2` sizes a trial geometry. It is not a design requirement.
`j_eff_A_mm2` is the RMS of local current density weighted by Joule loss
over the actual modeled sheets and barrels. Read it with total loss,
voltage drop and worst hot region. A change to the denominator can
raise this average even when total loss falls. Recheck every comparison
after refill at multiple resolutions. Test plausible contact footprints
before trusting even a structurally exact zero on an ideal Kelvin tap.

## Optional experimental through-stack search

Only use this when the design owner has authorized through drilling,
the exact stack and all indicated plane changes. Existing choices work
without it. The following example is a property to merge into the same
checks file. Replace it with the actual permissions.

```json
{
  "layer_trials": {
    "through_stack": ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"],
    "allow_through": ["VIN", "GND"],
    "yield_planes": {
      "VIN": ["In2.Cu"],
      "GND": ["F.Cu", "In1.Cu", "B.Cu"]
    },
    "mirror_to": {"VIN": "B.Cu"}
  }
}
```

- `through_stack` must list the board's copper layers in order. The
  physical holes pass through all layers, including ones absent from a
  search pair. Blind and buried variants are outside this search.
- `allow_through` identifies loaded, unlocked rails eligible for new
  through contacts and their access copper. Keep compact or protected
  nets out. A usable through style and actual conductive landings on at
  least two layers are required. The trial must reach an inner layer.
- `yield_planes` permits predicted cuts only on these saved, editable
  net and layer pairs. Omit it to allow no displacement. A cut can
  consume significant area even when a plane remains connected.
- `mirror_to` optionally tries an existing outer pour's footprint on
  the opposite face where that net has no saved pour. The projected
  region is clipped against protected features and declared obstacles.

Read `copper_choices.layers`. If the option is blocked, keep the existing
alternatives and read `reason`. Do not grant additional permissions to
obtain a candidate. If available, inspect `additional_drills` and
`plane_displacement_mm2`. Expand the ID for `layer_forecast.pair_sites`
and `landing_layers`. Pairs guide the search. Actual predicted contact
layers can differ because a barrel joins every conductive landing it
touches. The final sheet calculation includes the proposed holes,
access traces, clipped fills and changed return copper together.

## Verify before choosing

Keep the staged `routes` receipt. A trusted editor's `--refill-record`
may carry that original `routes` object alongside the attestation for
the refilled copy. With it the reviewer compares actual nets, tracks,
drills and zone definitions before using the copy. A mismatch blocks
review. A match alone says nothing about fill quality, DRC or clearance.
Never turn a staged receipt into a refill claim.

Stage and recheck as described in [Improve one clean draft](improve.md).
Refill and run native DRC, inspect split nets, reserved access, relief,
mask and current distribution. Compare the same loads, operating corners,
loops and receiver orientations at two or more mesh pitches. Keep
trade-offs and uncertain comparisons visible. A sheet estimate is
provisional until the real geometry is analyzed. Missing thermal,
assembly, frequency or coupling coverage is unknown.

Look for `dc_one_ports` on a load result. In the ideal-contact DC
model, an unloaded branch with a single electrode boundary has the
boundary voltage throughout. This depends on the applied currents.
Its pads remain distinct. Check the reverse excitation, magnetic pickup
and thermal path separately. The result cannot establish the resistance
inside a real component land or the AC voltage of a sense trace.

When your first edit has passed native checks, rerun the reviewer on
that saved revision to explore a second generation. Keep the untouched
input and record which earlier edit actually produced the saved board.
If the first edit failed, go back to the last clean input with
`--edit idea.json --assist` and inspect the projection and the independent
automatic alternatives separately.
