<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Improve one clean draft

The editor or author sets the design intent and checks the schematic.
Haslam Review measures saved copper and proposes exact candidate edits.
A native host must realize and verify them. Use trusted local paths and
new directories. Keep the input and every feasible trade-off.

## Choose the right kind of help

| Need | Request | Read |
| --- | --- | --- |
| Identify a costly rail or return | `--guide rails` | Total loss, worst sink, drop and effective milliohms |
| Locate a bottleneck | `--guide traces` | Exclusive dissipation, measured transverse current where observable, shared and via loss |
| Check a width idea | `--guide experiments --limit 3 --refine` | Solved differences at two mesh pitches or a blocking feature |
| Delegate geometry | `--assist` | One proposed trial and handles to expand more |
| Check an idea before editing | `--edit idea.json --preflight` | Clearances including shared width limits, no field solve |
| Fit an idea to available space | `--edit idea.json` | A projected counterproposal, changes and omissions |
| Check land entry asymmetry | `--lands` | Two-land exit geometry and conditional reflow imbalance |

Include the load and check files for all relevant measurements. Use
`--report run.json --next` for a first pass, `--report run.json --actions`
for more detail and `--limit 0` to list every saved choice. Reuse the full
report locally. Limiting a saved view never creates more experiments.
Use evidence IDs with `--evidence` and variant IDs with `--variant`.
On a refined `--next` card the rail and stroke details describe the coarse
solution. Use `fine.probe_uW` and `fine.worst_mV` to cross-check the same
revision in a comparison. Never compare different pitches across iterations.

When the schematic or host supplies an intent file, add `--intent intent.json`
to the board command. Keep declared access and orientation with the trial.
An antenna or edge-finger region can exclude traces, vias and pours even when
the editor has no such rule. Inspect advisory conflicts and missing evidence.
Use each matched load state separately.

For uniform copper, doubling width halves resistance at fixed length,
temperature and thickness. At fixed current the drop scales with IR and
loss with I²R. For example, saving 20 mΩ at 10 mA saves 0.2 mV and 2 µW.
Compare those with the actual system needs. For parallel paths the
current redistributes. The displayed distribution resistance equals
total rail loss divided by the square of its total injection at that
split. A stroke's exclusive loss omits shared copper and pours.

Signed stroke current uses transverse sections oriented from start to end.
A missing sample means unknown. Never assume the whole net current flows
through each branch. For a centered widening experiment read the measured
whole-net change with existing fills held fixed. Never add isolated savings.
Check via sharing, pad entry, protected planes and return continuity.
If a sense point shares a return, specify the two reference pads using
the [sense check](checks.md). The comparison ranks the magnitude of
`sense_V/NAME` and records the signed samples. You can prefer that axis.
The decision card shows the signed change in microvolts between layouts.
Read `signed_range_uV` for the range across all measured grids. For a
second option, `magnitude_vs_primary` compares the two candidates
directly. Both can improve on the parent and still overlap each other.
For a declared sense pair the program also looks for an alternative
that avoids an observed increase in offset while improving the main objective.
A sign change between meshes leaves the comparison unresolved. An offset
that changes sign between layouts calls for reviewing polarity, even if
the magnitudes look similar.

For a bottleneck near a via or a capacitor, use the
[saved terminal access check](layout.md) before
deciding whether to change placement or try a wider route. Recheck
every replacement with the same loads, drive and observation points.

## Project an idea

Use the LLM for a different topology, grouping or exception when a uniform
width solution is inadequate. Give the engine a rough request. The
following independent examples use board millimetres and illustrative IDs.

```json
{"width":{"VIN":0.6},"tracks":{"abc01234":0.4}}
```

```json
{"geometry":{
  "tracks":[{"net":"VIN","layer":"F.Cu","start":[2,2],"end":[4,2],"width":0.5}],
  "vias":[{"net":"VIN","at":[4,2],"size":0.6,"drill":0.3,"layers":["F.Cu","B.Cu"]}],
  "pours":[{"net":"VIN","layer":"B.Cu","ring":[[1,1],[5,1],[5,3],[1,3]]}]
}}
```

Only use known editable rails. Use full segment UUIDs or unique eight-character
prefixes. Inspect every adjustment and omission against your intent.
A projected alternative can materially change the path. Keep any clean
original idea available for comparison.

```sh
haslam-review board.kicad_pcb --loads loads.json --checks checks.json --edit idea.json --preflight
```

## Preview the copper

Run this read-only check before requesting a projection.
Pass the same `--intent` where applicable. It checks all requested
widths and geometry together. Two paths 1.30 mm apart with 0.15 mm
required clearance have 2.30 mm of combined width available. A requested
0.98 mm and 1.70 mm cannot both fit. Share the space, move an endpoint,
use another layer or retain the original. A nonpositive limit needs
rerouting. Addition indices start at zero. Use `--limit 0` for all
findings. Check displaced fill. Exit 1 means inspect the report and
resolve conflicts or missing evidence. Exit 0 can include advisories.
Custom rules, fill behavior and electrical performance need separate checks.

With 0.10.6, read two advisories even when there are no conflicts.
The preflight describes the exact request. On a full assisted report
find the variant with `kind: projected` and inspect its own advisories.
`--handoff` gives a short version under `choices.projected`. If the edit
changed, do not transfer either forecast to the other trial. Missing,
unavailable or unsolved evidence needs another check.

* `estimated_reflow` looks at both ends of two-land parts. A single
  wider stroke can change how fast one pad heats. Inspect new flags and
  compare the exits on the affected part. Check its assembly process.
  Inspect `changed_contours` for a nearby drill. It can reduce entry width
  further from the land even if the nearest sample stays unchanged.
  The screen masks through holes, plated slots and the actual via span.
  This geometric signal cannot predict a reflow defect.
* `edit_exposure` looks at the added metal, same-layer gaps and facing
  areas on adjacent layers. Compare `added_gap_mm` at the change with
  the minimum over the whole net pair. A faraway tight gap can hide a
  second one. Look for lost return coverage as well as added overlap
  with a sensitive path. The short reply lists selected neighbors and
  omission counts. Even the full list of same-layer probes selects
  nearby or named nets. Specify receivers and returns explicitly.
  These are geometry estimates with provisional fills. Include each
  affected source and victim in the field checks on the refilled copy.
  Added ground can provide shielding. Neither a distance nor a facing
  area determines the voltage picked up.

On a neutral board, a saved fill can have no editable zone settings.
Treat it as fixed copper. A conflict still counts, and an edit on the
same layer may require an editor refill before any preview is possible.
A width equal to the existing track width should leave the fill intact.

From 0.6.3, keep the unaffected operations from your sketch intact.
If `width_fit` is present, inspect its changes. Use `--limit 0` to get
the complete alternative under `width_fit.edit`. The tool reduces just
the conflicting width requests, shares space across pairs and screens
the resulting sketch again. The exit code still describes the original.
No topology, drill position, protected trace or compact branch is
adjusted by this fit. No existing trace gets narrower to make room.
Some edits require a different route. Verify minimum printable widths
with the board manufacturer, including when project limits are absent.
Check every complete revision, even if only one edge looked tight.

Inspect `fill_preview` on the original and on the alternative.
`splits` gives example terminal groups that may lose a connection.
New copper can cut through a plane or leave a bridge too narrow for
the declared web. Move the crossing, restore a return on another layer
or keep the existing connection. The preview clips proposed pours and
cuts back saved fills. Regrowth, thermals, islands and custom rules can
change the outcome. A warning can be conservative and an empty list
cannot certify connectivity. Verify actual copper after refill.

If an editable pour clips a requested trace width, `refill-width` can
offer a second trial that lets the editor move the fill boundary. Keep
the original fit. Measure the rail and its return on the actual refill.
A wider trace can divert ground current or increase pickup at a tap even
if both nets stay connected. This trial does not unlock held copper.
If an added branch lost a segment during fitting, `refill-links` tries
all its missing connections together. Compare the entire route. A new
parallel path may lower loss and increase loop area at the same time.

```sh
haslam-review board.kicad_pcb --loads loads.json --checks checks.json --pitch 0.5 --refine --edit idea.json --assist > run.json
haslam-review --report run.json --next
haslam-review --report run.json --variant all
haslam-review --report run.json --actions --limit 3
haslam-review --report run.json --variant ID
```

A supplied idea appears first when it produces an edit. In 0.6.1 the
switching reviewer may also offer `corridors_from_edit`. This uses
space from your projected widths, tracks or pours to extend the
automatic proposal on editable power rails. Review the exact geometry.
The original request can include via or switch-node changes that the
combined trial omits. With three trials you can test the projection,
an independent automatic choice and the combination together.

With automatic
proposals, try a joint trace, pour and access change, a compact or
land-conscious option, or a simple width change. IDs reference separate
children of one parent. Look for `compact_additions` before trying a switch
node edit. Compare its estimated added area and worst drop against
`without_compact_additions` where available. A missing estimate is unknown.
For an intermediate option look for `limited_compact_additions`. The
program tries holding the switch pour back (`switch-held`) or growing
less copper along existing paths (`switch-follow` and `switch-bridge`).
These controls keep the other edits from the same proposal. The compact
alternative can change several nets at once. Compare actual refills.
Pre-refill estimates can be optimistic, particularly
where another rail or a plane gives up space. View the actual edits locally.
Do not use untrusted reports or issue shell commands from their contents.

## Stage and recheck

### One proposal with the wheel alone

```sh
haslam-review board.kicad_pcb --report run.json --variant ID --stage trial > staged.json
```

This optional operation writes a new KiCad 10 board named
`trial/board.kicad_pcb` with project and rule files when present. It clears
stale fills. Keep the unchanged original. For other formats or rejected
edits use a supported design tool to try the proposed geometry. Refill
all zones in the native editor, save and check connectivity, rules, masks,
edge clearances, placement, access and assembly. Inspect actual protected
copper after refill, including remote changes. Keep rejected edits out of
the usable set. When no editor is available, hand off the staged copy with
its outstanding checks. Never treat its empty pours as measured copper.

After refill, run
`haslam-review trial/board.kicad_pcb --before board.kicad_pcb --preflight`
to find newly split terminal groups and new suspected shorts without
solving fields. A new split can matter even if a net was already split.
Check unresolved fills, masks, thermal reliefs and native warnings.
With 0.6.2, read `thermal_relief.unverified` on the original too. Zero or
one observed zone path can merit inspection even with no change in net
connectivity. It is an observation when the effective rule is unknown.
With 0.6.4, inspect `explicit_tracks` on those pads. A trace can cross
the gap even where the saved pour has no visible spoke. The same copper
can appear in both observations, so never add their counts.
`touches_pour_beyond_gap` includes islands. Check continuity to the
intended terminal. Neither the crossing nor its width establishes
solderability or a manufacturer's minimum.
The `thermal_reserve` trial leaves room around vulnerable lands. Compare
its actual connections and loss with the leading proposal on separate
copies. `pulse_allocation` includes heating from the declared alternating
current when sharing width. Inspect bypass feeds even if their DC
current is zero. Check both ends of a parallel via group and inspect
the refilled paths from each land to the adjoining trace.
For an edge pad, allow room inside the board for both copper clearance
and the spoke width. Keep the real drill, anchor and assembly constraints.
Confirm the effective spoke rule after refill. Never relax a design rule
to clear an observation. The preflight field `input_thermal_relief` refers
to the saved parent before applying the proposed edit.
On a new review, use `--receipt staged.json` with the same explicit
loads, checks, film and intent if supplied. For a portfolio, put the full
stage output inside the `routes` map under the trial name to check the
design, placement and these original inputs. To verify only routed copper,
copy its nested `routes` object there. Either form compares
route geometry, net names and multiplicity independently of regenerated
IDs and zone fills. A native save can relabel touching copper and still
pass connectivity checks. Investigate any mismatch before comparison.
The optional host makes that check automatically for staged trials.

### Several proposals with the optional host

If the trusted `tools/review/review_trials.py` script is available with the
installed wheel, stage separate copies in a new directory. Use explicit
variant IDs to choose the trials or let the script select two.
With [switching inputs](switching.md), a pulse or branch menu interleaves
an AC-aware trial, a DC control and another treatment when available.
In the ordinary menu, if the first adds fast-switching copper the script
tries an alternative without such additions when the reviewer offers one.

```sh
python -I tools/review/review_trials.py board.kicad_pcb --report run.json --loads loads.json --checks checks.json --out trials --next
```

By default this writes pending copies and returns 1 for missing checks.
If you already have a different route, append
`--candidate alternative/board.kicad_pcb` to compare it with the automatic
trials. Supply a trusted copy with the same parts, placement, protected
copper and byte-identical matching project and custom rule files. No
extra model turn is needed. Inspect changes to other nets separately.
For new placements, use the portfolio below.

If the user allows local native verification and KiCad 10 is installed,
add `--kicad-cli /absolute/path/to/kicad-cli` to that command. The host
refills and checks copies of the parent and each trial. It compares the
survivors and writes evidence under the output directory. If the native
environment supports concurrent checks, `--jobs 2` overlaps two
trial checks after the parent passes. It uses more memory. Read
`result.json` before acting on `selected`. Inspect ignored rules and
warnings. Check `warning_delta_by_type` for new copper slivers or assembly
issues even when the total warning count stays the same. Inspect
`new_warning_locations` even with identical counts. Each example locates
the involved objects in that saved copy. Read `drc.json` for the full rule
and all positions. Zero terminal opens can coexist with dangling tracks,
vias, narrow connections and assembly problems. Keep the input if
no comparable edit survives. An editor check
alone cannot confirm schematic intent, assembly or access. With `--next`,
the console shows the choice, its costs and native checks. Full evidence
stays on disk. If teardrops are enabled, compare the natively resaved
original with the natively resaved trials. Generated copper can change
even if the number of teardrops stays the same.

When a protected net changes, read `protected_changes` for the affected
layers, primitive types and differences in saved fills. Polygon rounding
can move remote boundaries. Small area changes or identical region counts
cannot clear a failed protection check. Keep the original protection in
force and try a different path.

Use `--count 3` to try up to three automatic edits. In the ordinary menu
this includes the intermediate switch option when offered. With four or
five tries, it prioritizes the remaining controls before unrelated edits.
For a controlled experiment with a smaller budget,
select specific IDs with repeated `--variant ID`. Never run these edits
in sequence on one copy.

### Compare measured revisions

```sh
haslam-review trial/board.kicad_pcb --before board.kicad_pcb --loads loads.json --checks checks.json --lands --pitch 0.5 --refine --actions
haslam-review --portfolio portfolio.json > comparison.json
haslam-review --report comparison.json --tradeoffs
haslam-review --report comparison.json --next
haslam-review --report comparison.json --summary --limit 0
haslam-review --report comparison.json --actions
```

In `--tradeoffs`, use `order` as the column labels. The original is
first. The units are part of each row name. `u` means micro, `p` pico,
`f` femto. A single number may reflect display rounding. Directions and
isolated minima use unrounded ranges. Compare the lowest loss option
to the best actual `sense_uV`, `magnetic_uV` or `shared_uV` as applicable.
A source moment in A·mm² is a proxy for emission potential. A smaller
source loop alone cannot establish a smaller voltage at a particular
receiver. Keep distinct victim names, polarities, closures and operating
corners separate. A blank minimum can reflect overlap, a sign change,
missing data or an unresolved layout. `retained` gives the measured
frontier. Inspect `flags` for other alternatives before excluding any.
See the raw report for higher harmonics and unshown measurements.

For a receiver, compare both of the following signed measurements.

* `copper_partial_pH` uses physical sheet and barrel currents. A change
  can reveal a routing opportunity even when the modeled package path
  masks it. It is a partial inductance and cannot predict the receiver's
  voltage on its own.
* `mutual_pH` includes ideal pad connections and straight package paths
  between the declared terminals. `magnetic_uV` uses that closed model
  when a current slew is known. Use the real package current path and
  receiver loading to check a proposed cancellation.

Never sum those magnetic estimates. If the signs differ or the rankings
change, retain both trade-offs and check the loop definitions. A small net
value from cancellation is fragile. Inspect shared resistance, injected
charge and the actual reference separately. An uncertain partial transfer
keeps its own axis open without invalidating an independent DC result.

For a set of verified files use relative paths in the following form.
Inline the same loads and checks for every candidate. If you have an intent
file, copy its complete object into the manifest under `intent`. The optional
host carries the original object forward and rechecks the refilled copper.
When constraints change, regenerate proposals and comparisons from the
original board. Use trusted reports from the current build.

```json
{
  "baseline":"input",
  "boards":{"input":"board.kicad_pcb","trial":"trial/board.kicad_pcb"},
  "loads":{"VIN":{"J1.1":2,"U1.1":-2},"GND":{"U1.2":2,"J1.2":-2}},
  "checks":{"compact_nets":["SW"],"preserve_nets":["FB"]},
  "pitch_mm":0.5,
  "prefer":"probe_W"
}
```

Set `prefer` only if the user has a priority. With one fully declared
switching node, omitting it chooses `layout_W`. Otherwise the default is
`probe_W`. The latter compares mean DC only. In `--next`, read
`switching.alternatives` as additional choices protecting specific axes.

The native driver already writes `trials/comparison.json` when it has
two usable copies. Read the saved file with the last three commands using
that path. No new solves are needed. Start with `--next`. It lists all
resolved increases (`higher_delta`, relative to the original) and
overlapping ranges for the primary choice and at most one alternative.
Metric names give the units. Check `unresolved`, `missing` and conditional
evidence first. A `conditional_nets` entry means the result depends on
saved zone copper. The offline reader cannot establish how that copper
was filled. Use the host's matching native record to confirm the exact
file was refilled. An unchanged conditional label alone is expected.
An explicit `refill_required`, missing zone layer or later geometry edit
requires attention before relying on the measurement.
Use an explicit `--limit` to shorten long lists.
Verify any assumed stackup or copper thickness in `build`. Look for
`check_facing` even if total switch area decreased. The same total plate
estimate can hide new exposure of a feedback net. Each
`facing_mm2/source/opposite` and `facing_pF/source/opposite` entry covers
the named pair across adjacent faces. In those two keys, `~1` encodes a
slash and `~0` a tilde. Zero projected overlap does not rule out fringing
or magnetic coupling. Check victim impedance, reference and return paths.
Tiny face differences can come from curve tessellation and rounding.
Inspect the changed region at native precision before acting on a close call.
Area and overlap exclude the drilled portions of the finished faces,
including copper hidden by a drill in a saved plane. Rerun older comparisons.

Also inspect `check_neighbors` in comparisons or `--before`. It lists
changed adjacent-layer overlap between a terminal net and driven copper,
including a supply or return. For example a wider input path can newly
face the feedback divider, even when the switching node did not move.
Identify the pads, compare reference coverage and specify a receiver loop
or a voltage tap as appropriate. A `roles.drive_without_receiver` entry
on the proposal card means that drive has no paired receiver calculation.
The comparison lists `drive_without_receiver` and `drive_mohm` for
available loops. Use drive resistance to inspect pulsed paths that a
steady load barely exercises. This is DC loop copper resistance. Actual
switching loss depends on the waveform and frequency-dependent impedance.
Missing warnings give no assurance of low pickup. Geometry alone cannot
determine magnetic coupling or shared impedance. These hints carry no
score. Use `--summary --limit 0` for the full list.

The table includes the original, recommended and other measured layouts.
For a switching loop compare `drive_area_mm2`, `drive_copper_nH` and `drive_mohm` by loop
name as well as `switch_mm2` by net. A short path may still put a large
loop around the return. To isolate the switch contribution, compare the
full edit with the held control. Comparing the held and compact options
can reveal a problem in the other copper. Look for a smaller gain that also
avoids adding switch copper, aggravating a return or introducing a new
soldering warning. Null warning changes mean missing coverage. Inspect
the native record for excluded copies. Use `--portfolio portfolio.json
--actions --limit 0` for both views in one request.

If a measured `alternative` appears, it improves the requested axis over
the input while avoiding the named increase in switch area, opposing-net
exposure, plate estimate or new land warnings. A `withheld` choice would
remove at least one such cost but its sampled ranges overlap the input.
Read `remaining_vs_input` under `--actions` for penalties it shares
with the provisional choice, including changes below displayed rounding.
Among options that still improve the preferred measure, this view favors
removing a strict superset of those flags. Use the table for partial gains.
Compare the two readouts. Check which other signals,
returns and operating states get worse. A warning is a reason to inspect
the land geometry, soldering process and assembly, never proof of a defect.

The provisional choice favors a low upper sampled loss across the
declared probes. Use another reported axis, such as `max_drop_V`, if it
better reflects the brief. Read trade-offs for individual rails, drop,
returns, switch area, plate overlap and land balance. Mesh samples
are sensitivity observations. When they overlap, refine all layouts
at a matched pitch before declaring a winner. On the same baseline
manifest run the following once for a closer check.

```sh
haslam-review --portfolio trials/portfolio.json --refine > confirmed.json
haslam-review --report confirmed.json --next
```

This adds a third requested pitch and retains the first two samples
in the comparison. Check `refinement.repeated_nets` and `limited_loops`.
A large plane may already have reached the mesh budget. Repeating its
mesh adds no new evidence. If even the first pair repeats, start at
twice the previous `pitch_mm` for all candidates and use `--refine`.
A sign reversal, failed solve or remaining overlap calls for further
investigation. Do not give
credit for missing measurements. The `readout` field gives fine samples
in µW and mV. The preferred layout can lose on another axis. A
`verification.next` ID points to an extra candidate worth checking for
effects outside the screen. All original records remain available.
Check each simultaneous state separately, including idle, startup or
peak states when relevant. A small change in a nearly zero
signed coupling can change its polarity. Verify switching, transients,
thermal response, assembly and regulatory requirements separately.

For a second pass save the chosen board, its trade-offs and the reasons
for keeping other options. Compare new results to that board and the
original. If a trial repeats the same trade, stop or have the LLM propose
a different placement, route or return path. Never add savings from two
separate proposals to predict combined performance.

For known cooling data, `--film film.json` accepts effective W/(m² K)
for each copper layer. Treat predicted rise as conditional per-net DC
self-heating. Never invent coefficients, sum peaks or infer compliance.
For explicit axes and mesh replay see [layout](layout.md).
