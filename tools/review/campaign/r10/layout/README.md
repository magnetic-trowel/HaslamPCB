<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Testing an unrouted floorplan

Use this Linux developer harness to test how placement guidance affects a complete route. The portable reviewer alone needs neither KiCad nor a router. The harness deliberately uses both for independent native checks.

## Build the comparison

Use a common unrouted start, footprint identities, sides, netlist, outline, design rules, mechanical anchors and electrical scenarios. Remove prior movable placements from a blank-board challenge. A start with legal prior placements instead measures refinement. Retain pour outlines and regenerate all fills after routing. The reviewer refuses to orphan existing traces, vias or fixed copper artwork.

Give the model the same schematic, geometry, terminal roles and constraints in every paired comparison. Request absolute KiCad coordinates and rotations for movable references. Save each response as a private JSON object containing `requested`, a map from reference to `[x_mm,y_mm,degrees]`. Keep human layouts out of model inputs.

On a blank board, `preserve_nets` identifies sensitive routing goals. Connected components may move. Declare `fixed` or lock packages for hard mechanical constraints. All poses stay on the same side. Estimates of escape space, direct power paths and exposure help generate options. Only routing and refilling reveal actual copper and return paths.

| Arm | Placement decision with a frozen reviewer |
| --- | --- |
| `raw` | Write the supplied sketch literally using the native host |
| `fit` | First checked proposal. Keep a legal sketch or jointly correct collisions. Inspect `kind` for fallback construction if joint correction failed |
| `aligned` | Translate or quarter-turn the legalized movable group as a whole, preserving its internal geometry |
| `guided` | Start from that group move, then consider individual rotations, pad alignment, escape room and clearing obstructed current paths |
| `auto` | Independent construction with no model poses, using the netlist, current legs, outline and anchors |

Identical alternatives share a proposal ID and an `also` label. Explicit `aligned` or `guided` tests record an unavailable option if there is no corresponding choice. The legacy `hybrid` arm permits fallback to the primary proposal. `layout` selects the first recommendation. Record the actual kind and distinction between algorithms before interpreting results.

## Run each arm

Configure the ordinary Haslam development environment for KiCad, native routing and GNU `/usr/bin/time`. Install the packaged reviewer and its dependencies in a separate virtual environment. Keep the wheel hash, immutable scripts, all input digests, hardware allocation, Java settings and routing backend fixed for every arm. Use an output directory that does not yet exist for each trial.

The fixture needs `start.kicad_pcb`, matching project and custom rules if present, and `fixed.json`, `checks.json`, `loads.json` and `plan.json`. A fixed reference list or map is accepted. `plan.drive` may be empty. Terminal currents remain explicit for DC-only cases. An optional `roles.json` supplies `compact` and `preserve_nets` where consistent with checks. R9 fixtures use `switching.json` and optional single-node `observations.json`. These fixtures default to mean DC loads, nominal operation and two hard edges per cycle. Supply the actual scenario explicitly for other protocols. Running the pilot requires no original or human layout. The independent referee also needs an immutable populated reference or human board for identity checks.

The pilot imports a supplied `thermal.json` into the working copy of `checks.heat` and rejects conflicts with explicit checks. Original files stay intact. When a sidecar is missing from the start, the pilot uses the corresponding `reference` or `human` project rule file if available and rejects conflicting fallback rules. Neither reference PCB is used as a placement input. For the first blank-board trial use `--v1` with its frozen reviewer and scripts. That control excluded the separate thermal fixture and only used the start's own sidecars.

An optional `--intent FILE` provides declared orientation and access geometry to the design run. Include those same requirements in the model briefing and independent qualification. Declared insertion areas override guessed connector access. The solver generates constrained poses and verifies the actual shapes. Fixed connectors stay fixed. Verify mating, height, edge access and reflow independently on all arms.

```sh
for arm in raw fit aligned guided auto
do
    set -- --seed "$seed" --data "$data" --out "$panel/$key/$arm" \
        --arm "$arm" --wheel-python "$wheel_python" \
        --time 95 --rounds 2 --pitch 0.5
    if [ "$arm" != auto ]
    then
        set -- "$@" --pose "$model_pose"
    fi
    python pilot.py "$@"
done
```

The example runs from this directory. Supply `--cad /path/to/cad.py` when running from an isolated copy with a different directory structure. The harness invokes the reviewer using the virtual environment's interpreter in isolated mode for planning, staging on a copy and cold measurement. The native host preserves reference and pad identity, checks positions and sides, runs KiCad DRC, routes, refills, and runs KiCad DRC again. Pre-route opens are expected. Pre-route DRC errors prevent routing. Post-route DRC errors and opens prevent measurement. Preserve incomplete checks and process failures as well as accepted results.

`--plan-only` stops after the proposed decision. `--placement-only` also writes and verifies the posed PCB. Use `--wheel-python` for comparisons of released behavior. Development runs without it support older in-tree controls including the legacy settlement logic for `fit`. Optional `--reuse` is restricted to local development and exact saved poses on a matching fixture and route policy. The original frozen trial always ran each route independently. For the public transfer panel, `--share-route PEER` explicitly pairs a verified identical physical input and charges both opportunities. The two arms first generate their placements independently. The pilot checks every pose, side, source project, scenario, seed and route policy. It retains the independently staged file and uses the earlier posed input verbatim for the shared physical trial. This avoids treating writer differences such as text serialization as two independent routing samples. Shared native failures count in both arms. Reserved trials and `--v1` cannot opt into this feature.

Each trial records wall time, user and system CPU time and peak resident memory per process stage in `result.json`. GNU time reports the largest process high-water mark in the lineage. It does not sum simultaneous worker allocations. Count model time, retries, tokens, routing budgets and independent audit costs separately. Report actual elapsed costs alongside nominal budgets.

## Check and interpret

Freeze application choices before opening independent results. Keep all attempts in the denominator. `manifest.py` emits a list of native-clean boards with saved-board digests and an adjacent complete trial ledger. Each row is a candidate for its own arm. Use `--series` when combining independently routed retries so IDs and arm names remain distinct. Supply the independent referee with the eligible boards, ledger and separately committed selection policy. Refill, recheck original and regenerated connectivity, DRC, anchors, sidecars, assembly, geometric copper and independent field calculations.

```sh
python manifest.py "$inputs" "$panel" "$out/eligible.json" \
    --arms raw fit aligned guided auto
python manifest.py "$retry_inputs" "$retry" "$out/retries.json" \
    --arms raw fit --series retry
python compare.py --axis fixture \
    --left "$panel" raw --left "$retry" raw \
    --right "$panel" fit --right "$retry" fit > "$out/diagnostic.json"
```

The input manifest maps each key to `board`, `seed`, `data` (absolute fixture directory) and `pcb` (start SHA-256). Keep absolute paths, board files, model responses and identities in private scratch storage.

`compare.py` is an after-the-fact diagnostic. It picks the minimum loss from equal-count sets of attempts with matching starts and scenarios. The default axis is `layout_W`. Use `--axis probe_W` for DC copper or `--axis fixture` to use `layout_W` for explicitly switched fixtures and `probe_W` otherwise. Other losses, voltage drops and geometry measures remain separate. Fine-grid point estimates do not establish model choice quality, convergence, EMI, temperature, device losses or hardware performance. Retain the alternatives and review the uncertainty of each relevant axis.

## Try an unrouted connection on a separate copy

Keep the first board and the route diagnostics. Use `--reserve request.json` in a separate pilot directory with the same pose and seed. The request lists `opens` from the failed router attempt and any `exclude_nets`, including impedance-controlled pairs. On a fresh blank, `route_sensitive` can explicitly authorize a named open on a declared sensitive net. Never infer permission to change existing protected copper. Use an explicit exclusion for unrelated nets in a feedback-only experiment. The pilot invokes the packaged `--reserve` and `--stage` interfaces, checks the receipt against the actual placement, copies the resulting PCB, verifies component identity and calls the same native routing policy. The `--reservation-id` defaults to `all` and can select a specific ID like `R1`. An empty menu is a recorded `no reservation` result. The pilot never substitutes the unreserved control for that arm.

These are optional segments at the nominal rule width. The downstream router may move them. An open can indicate a missed local connection or a genuine placement bottleneck. Recheck the entire board, including every other net and magnetic return. A reservation can trade off a shorter local path against a larger loop elsewhere.

## Freeze the predictors, then inspect the independent results

Run `diagnostics.py` in a development checkout matching the generated poses. The prediction step uses only the guided slot's blank board, declared setup, model request and proposal. It rejects changed proposals. The optional mechanical test deliberately challenges a legal placement by requiring a quarter-turn of the most pin-rich movable reference, reserving the envelope of the least pin-rich reference, and then combining those constraints. It compares the same final polygon checks against proposals generated with and without the constraints. These are synthetic feasibility tests.

```sh
python diagnostics.py predict "$inputs" "$panel" "$out/forecast.json" --mechanical
# Lock ballot choices and run the independent referee before the audit.
python diagnostics.py audit "$out/forecast.json" "$referee/scores.json" "$out/diagnostic.json"
```

The trace tree minimizes octilinear terminal separation on each loaded trace net. It includes zero-injection taps, sums signed current across each branch and uses current squared times length divided by rule width. The result is expressed in A² times squares. Planes, vias, detours, large pads and the actual routing tree can change loss and coupling. The diagnostic compares this estimate with direct span and reports where a choice based on this estimate alone would differ from the original ballots. It leaves the real selection in place. Larger or smaller signed measurements need interpretation. Report overlaps and failures alongside separated comparisons.

## Separate trace feed from shared returns

This optional developer experiment starts from one unreserved legal placement. It reads the starting PCB, placement, geometry constraints and checks. It never reads a routed result to generate a proposal. Run each policy in its own output file.

```sh
python tandem.py "$first/$key/fit" feed "$out/feed.json"
python tandem.py "$first/$key/fit" joint "$out/joint.json"
python tandem.py "$first/$key/fit" protected "$out/protected.json"
python tandem.py "$first/$key/fit" lane "$out/lane.json"
```

Route a proposed placement by supplying its JSON to the same pilot with `--arm raw --pose "$out/lane.json"`. Here `raw` means literal pose placement by the bridge. Label the arm as software-assisted in the experiment manifest. Keep the same source, seed, route settings and reviewer wheel as the control. Preserve every attempted failure and retain the original.

* `feed` reduces the trace-tree current cost alone.
* `joint` also protects estimated drive and receiver path lengths and the magnitude of shared resistive transfer.
* `protected` also protects unsigned contact fan area, direct-route obstructions, compact span, exposure and return exit availability.
* `lane` first runs the joint search. It then looks for lower shared transfer along admissible one-coordinate intervals. Each straight terminal path has a convex length function under fixed rotation and a fixed orthogonal coordinate. Its sublevel interval prunes impossible translations before checking actual trees and clearances. Only loops with nonzero initial transfer activate this refinement.

The finite rectangular sheet in `sheet.py` uses an insulating perimeter, uniform conductivity and a signed response between two terminal pairs. It approximates a coincident tap by a disk of equal pad area. Shared spans on other nets use signed unit flow on the trace tree. Only compare transfers in squares when the nets have the same sheet resistance. Actual connections into a plane, slots, plane cuts, vias, conductor thicknesses and proximity effects can change or reverse an improvement. Use filled copper and independent extraction for final comparisons. The synthetic tests include an independent finite-volume convergence check on ideal sheets.

## Compare 3D return projections on released placements

This research diagnostic stays outside the production fitter and the
published decision policies. Use the first blank-panel attempt manifest,
one row per physical opportunity with `board`, `seed`, `arm` and `file`.
The containing directory of each file must have `placed.kicad_pcb`.
The first trial directory supplies the declaration for literal placements.

```sh
python projection.py predict "$all_trials" "$first" "$out/projection.json"
python projection.py audit "$out/projection.json" "$referee/scores.json"
python -m pytest -q -s test_projection.py
```

The first declared drive closes across component pad centres. The flat
calculation uses a direct return chord. The wire model also counts the
side area between the front and back copper centres. The sheet model
replaces the return chord's signed planar moment with a harmonic
potential difference on a rectangular conductor. This represents unit
current between two point contacts with an insulated perimeter. There
is no cutout, slot, via resistance, or switching-frequency redistribution
in this diagnostic.

For 25 interior point pairs across five aspect ratios, the RMS error of a
separate finite-volume calculation of the signed planar integral declined
from 0.00379 to 0.000790, 0.000217 and 0.0000479 mm² at pitches 0.25,
0.125, 0.0625 and 0.03125 mm. The area is half that integral.

On the released blank panel, 112 pre-route estimates across eight boards
and two seeds led to 171 within-start pairs after filtering to eligible
post-route measurements and removing duplicate jobs. Direction requires
disjoint area intervals with consistent order at every common support.
The 33 unresolved pairs remain separate. A forecast tie is an abstention.

| Return approximation | Correct | Reversed | Abstained | Median absolute relative error |
| --- | ---: | ---: | ---: | ---: |
| Flat | 80 | 30 | 28 | 58.8% |
| 3D wire | 108 | 26 | 4 | 52.8% |
| 3D sheet | 114 | 23 | 1 | 31.2% |

The percentage column compares each unique estimate with the median of
the referee's interval midpoints. Magnitudes remain biased low. The pairs
reuse the same boards and there are reversals even on separated cases.
These development results support investigating 3D geometry before
routing. They do not justify dropping candidates or ranking actual EMI.

## Check a drawing before the first zone fill

Use `plane_check.py` on the released direct-drawing panel. The development
script reserializes the literal geometry and reads each assisted draft at
its recorded hash. It saves predictions before loading any result boards.
For each eligible assisted draft it makes a separate negative control by
removing the front-face additions and transitions of the dual-face net with
the most front-side terminals. Preserve these as synthetic tests outside
the model comparison.

```sh
python plane_check.py "$direct" "$out/planes"
# Supply the printed forecast SHA-256 and the native CAD helper.
python plane_check.py "$direct" "$out/planes" --compare "$sha" --cad ../../cad.py
```

The second command needs `HASLAM_KICAD_PYTHON` and `HASLAM_KICAD_CLI`.
It refills the synthetic copies, runs native DRC, and compares predicted
separations with native opens and the independent post-fill terminal graph.
An optimistic connection can still be severed by clearances, cutouts, fill
priorities, thermal reliefs or island removal. Always refill and check the
actual copper. The packaged draft check has no native dependency.

On the initial four-board direct panel, 24 of 32 drafts had split nets
with an available plane. All 24 were conditional and connected after a
real refill. None of the 32 had native opens. Three literal boards still
had unrelated DRC failures. All 16 synthetic top-face removals produced
native opens on the predicted net, 88 open items in total. The isolated
wheel reproduced all 48 forecasts. Median preflight times after the
board was already loaded were 1.30 ms for literal drafts, 1.44 ms for
assisted drafts and 14.91 ms for negative controls, including an extra
original-outline check before rejection. These fault tests demonstrate
missing access to a layer. They do not cover all kinds of split fills.

An assembly conflict remains blocking if one or both envelopes came from
fallback geometry. For the public encoder example, the J1 rectangle and
C1 courtyard overlap by 0.07764 mm². The closed fabrication outlines
clear by 1.91636 mm, and J1's estimated rectangle clears C1's fabrication
outline plus pads by 0.06399 mm. An isolated `--inspect` run reproduced
six independent pair measurements. Inspect `assembly_gap` on the conflict
and `preflight.assembly_gaps.pairs` for source geometry and uncertainty.
An estimated body or a fabrication drawing cannot authorize an exception.

## Check reference translation separately from placement

The placement experiment named `legend` can move whole components. The
later [reference command](../../../../../plugins/haslam/skills/review-pcb/references/legend.md)
can translate only authorized reference text on the finished copy. The
effects on placement and electrical geometry must be zero. Never substitute
one experiment for the other.

For native replay, prepare a JSON list of records with a unique safe
`id`, a local `file` and its `pcb_sha256`. Prefix IDs with the cohort
name and a hyphen. Use only released native-filled boards, with matching
sidecars. The comparison creates two isolated project copies per board.
It verifies every decoded S-expression, including stored fill polygons,
after excluding the two authorized coordinates from each translated
Reference property. It also compares the original project files byte for
byte. The KiCad CLI runs on the isolated copies only.

```sh
python legend_check.py "$legend_manifest" "$out/legend" --jobs 2
python legend_report.py "$out/legend"
```

Use the developer environment with `HASLAM_KICAD_CLI` set. The product
does not need KiCad. Identify warnings by rule and native item UUIDs.
Match warning items to Reference and Value properties by UUID. Count a
conflict involving two references once. Classify each conflict by the
first category it matches in this order.

1. An unlocked reference, including any that could not be placed.
2. An unsupported reference.
3. A reference on a locked owner, in a locked group or locked itself.
4. A Value field.
5. Other artwork.

The first 19 cases included seven related variants of one skill exercise,
the first assisted direct drawings and the selected literal public designs
at the lower seed. The search used the loader's estimated font boxes to
decide when a move was warranted. Wider boxes protected possible new
locations. The first pass found individual positions, then a second pass
attempted paired shifts while preserving every successful relocation.
No changes to text size, angle, layer, visibility, graphics, placements or
electrical geometry were permitted.

| Released cohort | Copies | All silk warnings before → after | Unlocked reference warnings before → after |
| --- | ---: | ---: | ---: |
| Skill exercise | 7 | 69 → 28 | 41 → 0 |
| First direct | 4 | 48 → 24 | 30 → 6 |
| Public, lower seed | 8 | 114 → 99 | 17 → 2 |

Every original and translated copy passed native connectivity and DRC
error checks. No new silk warning identity appeared. Across those cases
49 locked-reference, 10 Value and 84 artwork warnings remained. The
isolated wheel reproduced all 19 board hashes and took a median 0.412 s
per in-process projection including readback. Board loading, the query,
and temporary verification were included. Native verification was excluded.
Repeated layouts share schematics and do not constitute
independent samples of new board families.

The same algorithm then ran on 12 additional direct drawings and eight
higher-seed public copies. Editable reference warnings fell from 88 to 19
and 31 to 3 respectively. Across all 39 drawings, 135 moves reduced editable
reference warnings from 207 to 30 and all silk warnings from 494 to 317.
The remaining 104 locked-reference, 20 Value and 163 artwork warnings
were outside scope. Both copies of all 39 drawings passed native error
and connectivity checks. No new warning identity appeared. The integrated
wheel reproduced the 39 proposed outputs byte for byte in 0.546 s median
in-process time per board.

An intentionally separate diagnostic used seven unrouted placements
rejected before routing. At four motor placements with strict silk rules,
translation removed all 18 editable reference errors. Two placements
cleared native errors and two retained 16 locked-reference errors between
them. The other three placements retained their original courtyard
conflicts. These checks give no routing credit. See the
[legend guide](../../../../../plugins/haslam/skills/review-pcb/references/legend.md)
for scope and retained constraints.

## Diagnose terminal escape and return cuts

The [escape guide](../../../../../plugins/haslam/skills/review-pcb/references/escape.md)
describes the distinct authorizations to inspect local exits, move a
blocker during placement and add one open connection on a copy. Preserve
the parent and route a fresh placement from scratch when an existing
terminal has no path at the specified width.

For a released native-clean manifest of `[{id, file, pcb_sha256}]`, use
the host development environment and set `HASLAM_KICAD_CLI`. Use only
authorized benchmark copies. Keep a separate denominator for fixtures
without an eligible branch.

```sh
python escape_check.py released.json bend --save-open --jobs 2
python escape_check.py released.json miter --save-open --few-bends --jobs 2
```

The branch challenge checks the original, removes one stable-hash-selected
constant-width, single-layer, two-pad branch from a fresh copy and checks
that exactly one open results. The harness requests those same terminals,
layer and width. It checks the new drawing with native refill and verifies
every retained segment and via. Its measurements include input loading in
the search time and replay during staging. They exclude native verification.

The 39 released drawings in the legend study supplied 16 eligible trials.
An initial path-only version recovered 15. It closed the sixteenth signal
but split the return to a connector. The revision checks the displaced
plane and tries reserving one declared plane web at the endangered pad.
Both revised variants passed all 16 trials after refill, with the same
warning counts by type and all 1,270 unrelated segments and 126 vias
preserved. Seven trials offered the additional miter option.

| Path policy | Segments | Total length, mm | Median plan, s | Median stage, s |
| --- | ---: | ---: | ---: | ---: |
| Archived paths | 69 | 200.004 | — | — |
| Clearance path | 369 | 188.527 | 0.741 | 1.010 |
| Miter when available | 49 | 189.364 | 0.697 | 0.809 |

The clearance run preceded the additional display option. Timings reflect
machine contention and are descriptive. Six other historical attempts
with an actual open on one schematic all recovered by adding a named
0.25 mm path. Their original ground fills remained geometrically identical
after refill. One additional placement had no admissible same-face escape.
Moving the interfering part alone transferred the open to the next pin.
With adjacent clearance and path length included in the placement search,
the same router budget and seed produced a complete route and 12 vias
instead of 14. Estimated supply loss rose from 3.67 to 4.12 µW at 10 mA
on the 0.25 mm grid. Direction agreed at 0.50 mm. These comparisons use
released, repeated layouts, including an infeasible parent. They cannot
establish a general success rate or physical dominance.

## Count starts and costs

For the initial frozen two-sketch cohort, run the path-free ledger against the two input/session directories, two physical trial directories and every ballot directory. The optional `--audit` binds every choice to the list released for independent grading.

```sh
python ledger.py "$origin" "$retry" "$first" "$second" "$out/ledger.json" \
    "$vote1" "$vote2" "$vote3" "$vote4" --audit "$referee_inputs"
```

Count each physical trial once for total experiment cost. Per-policy replays include the literal first trial when a retry used its diagnostics. Offline measurements on native-only choices are separated from time needed to make those choices. Include model time, token use and the largest process resident memory separately. Equal router limits can lead to different elapsed times. The frozen ledger validates this cohort's original slot names and decision policies. A new campaign needs its own declared mapping.

For the [public transfer panel](../PUBLIC10.md) the initial sketch is shared, while the two retries receive different information. The physical folders are `$first/<key>/{raw,fit,auto}` and `$second/<key>/{raw,fit}`. Model sessions are separate under the origin, literal retry and coached retry directories. Keep any unavailable reservation planning result in `$second/<key>/reservation-unavailable`. An actual attempted route can never be replaced. Run the following check after the final ballot seal.

```sh
python public_ledger.py "$origin" "$literal_retry" "$coach_retry" \
    "$first" "$second" "$ballots" "$out/public-ledger.json"
```

This ledger validates all five menus. The literal sketch has native-only feedback. The coached sketch pays for the first measurement and any reserved-connection plan, even for the native-only chooser ablation. The automatic arm uses one placement without a model. Its single result still gets measured. Logical opportunities include the full charged cost. The unique execution total removes shared stages and includes planning work that yielded no eligible reservation.
## Optional pre-route pickup diagnostic

Give `layout.pickup` the name of a `checks.loops` drive/receiver pair.
See [escape.md](../../../../../plugins/haslam/skills/review-pcb/references/escape.md).
The diagnostic runs after placement and does not authorize a copper edit
or rank a candidate. The production wheel needs no native program.

For local calibration, prepare an array of records with `id` (opaque
referee job), `board` (schematic), `key` (loop name), `file` (posed
blank), `files` (SHA256 by board and sidecar extension), `checks` (path)
and `checks_sha256`. Only after predictions have been saved and hashed,
join the independent post-route field files by job ID in a separate object
whose values contain `file` and `sha256`. Use fresh output names.

```sh
python pickup_check.py predict poses.json projection.json
python pickup_check.py compare projection.json "$PREDICTION_SHA256" fields.json score.json
```

Development observations on released starts only, with both routing
orders, with and without package closures, and 0.5 / 0.25 mm
quadrature. A sign change expands the magnitude span to zero. Compare
only separated absolute ranges on the same circuit and loop.

| Panel | Poses | Independent field files | Pose projections | Field-separated pairs | Lower correctly / incorrectly | Overlap / tie / missing | Median projection |
|---|---:|---:|---:|---:|---:|---:|---:|
| public02 | 58 | 51 | 50 | 145 | 31 / 0 | 62 / 28 / 24 | 25.5 ms |
| layouts01, receiver declared | 64 | 64 | 64 | 186 | 0 / 0 | 183 / 3 / 0 | 14.5 ms |

These pairs reuse placements. Only three public02 circuits had separated
predictions and none of the second panel did. Eight public02 placements
needed unsupported layer transfers. Of 37 and 63 cases respectively with
stable signs on both sides, polarity disagreed on nine in each panel.
Never assume cancellation. Timings exclude parsing and pose generation.
The experiment used solid or thermal non-footprint zones. A subsequent
guard rejects disconnected and package-owned reference sheets.
