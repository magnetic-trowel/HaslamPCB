<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# First placement

## One open after routing

For one external pad-to-track disconnect, run
`haslam-review board.kicad_pcb --open-bridge drc.json` with current native
KiCad DRC JSON in mm. It proposes a path at the existing width and writes
nothing. Check the board digest. Try the complete proposal on a copy,
preserve protected nets and the original design rules, refill, recheck
all opens and DRC, then compare physics. A held result means try another
escape or placement. Only if an unlocked redundant wire may be removed
add `--release-wire`. Inspect its net and ID first. Never delete a wire
separately or infer electrical equivalence from the planar check.
If a specific unprotected net can move, `--detour-wire NET` also tries
rerouting one unlocked segment at its original width between the same
endpoints. Apply all changes together on a copy. Check the extra
resistive squares on the detoured net and any new coupling.

## Carry local trial paths into routing

On the exact staged placement, give `--reserve lanes.json` an object
with `trial_paths` copied from the chosen full layout alternative.
Use the same checks and access intent. The tool rechecks widths, pad
identity, endpoint contact, geometric neighbours and clearance. It
skips one-ended escapes, ambiguous pins, protected nets and zone nets.
Inspect the skipped counts. If reservations exist, save the full
report and run `haslam-review placed.kicad_pcb --report report.json
--variant all --stage prewired`. Route that copy with a host preserving
existing traces, then refill, check all opens and native DRC and
compare the saved copper. Keep the original placement as a control.

## Keep one draft and learn from the route

Use `--layout request.json` on the **blank**. Supply the author poses as
`requested`, lock interfaces with `fixed`, set `route_trials` and
`author_first` to true and use `limit` 5. Stage the first ID in
`exit_plan.route_order`. Check its kind. An exact sketch is unchanged,
joint means legalization moved parts. If legalization fails, review
conflicts and inspect any automatic fallback before use. Omit
`author_first` for a broader placement search.

Route, refill and run native checks. Save the routed review with loads.
If the review's `--handoff` includes `evolve`, verify its
`parent_sha256` against that routed file. A digest supplied by the
caller is provenance only. Keep the same loads and fixed references.
On the original blank set `requested` to the staged alternative's exact
`place` map after verifying those poses against the route, remove
`author_first` and copy the whole `evolve` object into the layout request.
It contains measured per-net `loss_W`, effective current densities in
`j_eff_A_mm2` and a search budget of three rounds by default. Keep
the density map to enable joint search. A legacy request without that
map runs the span-only search. Do not reuse it on another case.

Keep the span-only option in the comparison. When an extra route is
available, stage once with the density map and once with just that key
omitted. Skip identical pose maps. With one route left, favor the
span-only trial for copper loss, or try the joint trial when exploring
sensitive inputs. These are search heuristics. Neither estimated growth
nor a shorter span establishes lower routed loss.

Stage `exit_plan.evolved` if offered on a separate copy. Each generation
moves or rotates one component. Endpoints, neighbors blocking growth,
heaters and receiver parts can all participate. Relative feed
cost prices direct pad spans using the old route's losses. It can miss
a detour or a return. Keep the original and check both saved routes.

Try `--assist` on the parent **and** the rerouted placement. Read
`--actions` for `copper_choices.balanced` when available. This reallocates
width using current density, sensitive copper and land entry. Compare
against existing pour, asymmetric and via options. A forecast never
replaces a refill, connectivity, DRC and a new analysis on each copy.

Inspect `routing.growth` for nominal and expanded squares of complete
trial branches. These use space on both sides, the temporary wires and
the transformed pads. Planes and unconnected branches need an actual
route and fill. The estimates do not authorize a widening edit.

Put all distinct saved choices in one `--portfolio` with the blank
anchor for changed poses. Use the same checks, loads and charge request,
bind native refill evidence, and run `--tradeoffs --refine`. Include
`verify_axes` with the exact measurement names of interest. From the
saved result request `--handoff`. Start inspection with
`inspection_queue.first`. Inspect specialists under `alternatives`
when a user priority differs. `retain` keeps competing layouts.
This order minimizes the worst family rank then the sum of ranks.
A hold or incomplete refinement can suppress the queue. Resolve those
issues first. Read `verification.refinement_holds` for the cause. A
withdrawn leader is unverified, even if its own value stayed stable.
Never suppress a user limit or a warning because of rank.

`shifts` reports consistent movement of both ends of an interval
relative to the report's baseline. Shared blank portfolios can use
a different baseline than the first listed board. Use shifts only to
prioritize follow-up checks. Overlapping results are unresolved.

Compare `drive_copper_nH` with drive self-inductance and
`copper_partial_pH` with copper-only transfer using the same ports.
`mutual_pH` and `magnetic_uV` include assumed closure. Inspect
`magnetic_scope` in the alternatives handoff. A closure reversal
means the design order changes with the return assumptions. Confirm
actual package and receiver connections before trusting cancellation.

## Start at the receiver

For each fast current step, supply its ordered drive and return legs
and the signal path and return at the susceptible input as
`checks.loops[name].drive` and `receiver`. Each leg is
`[net, source_pin, sink_pin]`. Include a shared return in both paths.
Never infer its direction from a ground label. Omit an unknown receiver
and flag the missing measurement.

Use `route_trials: true` and a menu limit of five. Inspect
`exit_plan.receiver_paths` for the strongest pair and shared nets.
The two signed partial inductance estimates assume planar straight
segments between pad centers. They omit package and plane currents.
`uncancelled_nH` sums absolute terms so a choice relying on cancellation
is visible. An overlapping range or polarity change needs a routed check.

Keep a legal incumbent. Route one physically different alternative if
the receiver is exposed. Refill and check both, then request widening,
pours or parallel vias on the new route with `--assist`. After each
edit repeat opens, mechanical and native DRC checks. Compare actual
currents, drop, loop pickup, receiver charge and temperature with the
same inputs, including device heat. Report a missing measurement
explicitly. Show one option for the requested objective and the cost
on other axes. Preserve alternatives for another preference.

## Mechanical plan

Plan in free space. Mark fixed bodies, mating approaches, cutouts and
through-holes on both faces. Reserve a bay for each large or pin-dense
part before fitting small parts. Keep useful space between bays for
the bus or power path that actually has to cross there.

Start each bay at the pins. Rotate the package so banks face their
destinations in compatible pin order. Put each bypass across its own supply
and return pins with room to escape both. Keep the outgoing and returning
pulsed paths close. Leave spreading room for loaded rails without making a
fast switching node broad. Keep the first high-impedance connection short
and out of the switching corridor. Leave room for paired return vias where
they help. Avoid putting another pad directly in a required exit.

Check the arithmetic before submitting. Footprint anchors can sit at a pad
or off the body. Rotate all four corners of each local bounds rectangle
about the anchor, then translate. Check extrema on **each** face, including
rear pads of through-hole parts. For adjacent bodies compare the actual
edges, leave clearance for assembly and route access, then check the
opposite edge of any part you moved. If a bay is tight, turn or move its
cluster together. Keep interfaces fixed and place every movable part.

## Compare actual returns

Start with a complete layout request including fixed parts and
`"route_trials": true`. Supply ordered receiver legs in checks.loops and
heat.part_W, heat.ambient_C, heat.h_W_m2K in checks. For each proposal
inspect routing.preview. The two pitches approximate signed DC sheet
currents on prospective zone outlines and temporary traces. Detours
are independent. These planar estimates assume ideal plane access.
The heat calculation spreads declared watts from lands into nominal
substrate and zone copper with surface films. A slot, thermal contact,
new via or change in fill can reverse an apparent advantage. Missing
connections, differing signs and overlapping ranges require remeasurement.
Never reject a route solely on these estimates.

1. Route and save the author's revision alongside the original and
   the proposed independent pose. Preserve constraints and netlist.
2. On an eligible routed board run the following with actual file paths.
   Use an empty destination for each parent. Keep the entire project.
   Supply the same intent at both steps where applicable.

```sh
haslam-review board.kicad_pcb --assist --stage trials --loads loads.json --checks checks.json --charge sources.json --pitch auto --refine
# Refill, save, reopen and run native connectivity and DRC on each child.
haslam-review board.kicad_pcb --report trials/batch.json --tradeoffs --loads loads.json --checks checks.json --charge sources.json --refine
```

3. Recheck every candidate independently. Keep width-only, combined and
   quiet changes separate. Omitted or held edits are not improvements.
   When native tooling is absent, explicitly leave saved fill and DRC
   unverified. Do not substitute staged geometry for native evidence.
4. In a charged portfolio, optionally add `"verify_axes": ["dc_uW","board_K"]`
   using exact measurement names from an earlier screen. Run
   `haslam-review --portfolio layouts.json --charge sources.json --tradeoffs --refine`.
   This repeats the baseline, possible leaders and competing runners-up at
   additional local resolution. Requested magnetic axes keep every board.
   See verification and refined_subset. The primary overview still shows
   the complete first screen. A change of leader requires investigation.
   Request independent, matched full solver verification of sensitive
   finalists with the same loads, return paths, heat assumptions and
   actual filled copper. The offline screen alone cannot provide this.
