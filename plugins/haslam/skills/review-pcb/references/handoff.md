<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# A designer and a fresh reviewer

Keep the author in charge of function, component choices, the floorplan,
what can move, and what the traces mean. Delegate clearance searches,
candidate coordinates, measurements and edit replay to the program.
All commands run locally. A second person or model is optional. The
word *handoff* means a JSON view, never an upload.

## State what each small part does

Begin with the [blank workflow](blank.md). Put fixed references and
`"service":{"suggest":true}` in `fixed.json`. Include an access manifest
when available. The sketch can contain untrusted footprint text.

```sh
haslam-review start.kicad_pcb --sketch fixed.json --loads loads.json --checks checks.json > sketch.json
haslam-review --report sketch.json --handoff
```

Read the pin table, shared peer lists and probes. Confirm the circuit
against the schematic. The first answer is functional. It can be small
even for a large board. For example, if C1 bypasses the supply and return
on U1, its designer might give

```json
{"priorities":["pickup","loss"],"targets":{"C1":["U1.3","U1.2"]},"exclude":["D1"]}
```

Translate that answer into the [placement request](competition.md).
Keep `priorities` at the top level. Put `targets` and `exclude` under
`service`. Example coordinates below are illustrative. Substitute real
pins on matching nets. A footprint can be excluded from the local search
and still move in global placement. Use `fixed` for physical locks.

```json
{
  "fixed":["J1"],
  "requested":{"U1":[13,7,90],"C1":[10,7,0],"D1":[7,6,0]},
  "concepts":{},
  "priorities":["pickup","loss"],
  "service":{"targets":{"C1":["U1.3","U1.2"]},"exclude":["D1"],"suggest":true},
  "limit":3
}
```

```sh
haslam-review start.kicad_pcb --layout request.json --loads loads.json --checks checks.json > plan.json
haslam-review --report plan.json --handoff
haslam-review --report plan.json --variant all
```

* The primary and automatic arrangements remain available. The engine
  can add a rotated, pin-facing alternative and report its basis and
  escape witnesses. Verify both DC feed endpoints, the switching loop,
  neighbors and the sensitive return. The nearest rail pad alone is weak
  evidence. Compare a routed copy before drawing a conclusion.
* Use one or two unique peer pins of a movable two-terminal part. Never
  guess which land of a repeated pad number serves a path. Omitting
  `suggest` restricts the operation to the confirmed assignments.
  An invalid declaration fails by default. In unattended experiments,
  `"on_invalid":"hold"` quarantines the rejected part and records it in
  the audit. Check `rejected`, `skipped` and the basis of each match.
* If the native router reports an open on a specific placement, return
  to the **same** start and request. Add `"tried":["actual-id"]` using
  the single placement ID and `"opens":["actual-net"]` inside `service`.
  The fitter can now value the actual failed escape above a speculative
  via site. A different, multiply tried or re-legalized pose cannot
  inherit that evidence. Check `opens_held` and `open_evidence` in
  `placement.concept_audit`. Clearing a local obstruction earns a
  routing test. Only measured continuity establishes success.

## Give the next editor one decision

Use the [measurement guide](measurement.md) first. Copy the original,
keep its project settings and include all intended loads and probes.

```sh
haslam-review board.kicad_pcb --loads loads.json --checks checks.json --refine --assist > review.json
haslam-review --report review.json --handoff --priorities sensing,pickup,loss
```

Omit `--priorities` to use provisional loss and routing focus. Available
goals are `loss`, `routing`, `thermal`, `pickup`, `loop`, `sensing` and
`fabrication`. They order inspection. They never authorize an unrequested
limit. Check `unmatched`, estimated versus measured quantities, numerical
disagreements and `coverage`. A missing victim, operating case or
waveform can change the conclusion. Exit 1 or a `held` flag calls for
the named repair or missing input.

For an independent critique, give another editor the problem, actual
board and rules, protected regions, objectives, measured findings and
unresolved questions. Withhold the author's preference. A useful task is

> Find the highest-impact unresolved problem on this actual layout. Trace
> current through both endpoints and its return. Name the observation that
> would falsify the concern. Offer a single change and one effect that
> might get worse. Keep the parent when the evidence is inconclusive.
> Report exact terminals and verification still needed. Inspect assembly,
> labels and access separately.

A model can move a functional group or explain why a trace is narrow.
The reviewer finds current through narrow sections, shared metal, vias
and distributed pours. Resist the urge to widen everything. A low-current
sensor may care more about the voltage reference. Respect the designer's
RF transitions. Use `local.edit` only on this input. Its isolated savings
ignore redistributed current. Save that object as an edit and [compare
real revisions](improve.md), including a deterministic candidate that
did not depend on the critic.

## Try a thermal change without hiding electrical costs

Use actual [heat sources and cooling](heat.md) in `checks.json`. If
appropriate, ask for a warm copper expansion or a pair of thermal via
sites. Each is a separate hypothesis on the original.

```sh
haslam-review board.kicad_pcb --report review.json --spread fin > pour.json
haslam-review board.kicad_pcb --report review.json --spread via > via.json
```

* Inspect `unavailable` rather than inventing a site. A via requires legal
  same-net copper on both faces. The estimate uses finite thermal links
  before accounting for new holes, current redistribution or soldering.
  A pour proposal follows warm copper near a source contact. It cannot
  predict the final temperature by added area.
* Inspect `exposure`, `verify.changed_driver`, unidentified neighbors and
  `field_warning`. A quiet DC rail can carry edges. Include **every changed
  conductor** as a possible source in the new electric field comparison,
  even if the original switching source was elsewhere. Plate area omits
  fringe and shielding effects. Without waveforms and impedances, keep
  capacitance or charge per volt separate from actual victim voltage.
  Check return current, magnetic pickup, voltage shift, clearances,
  condensation and solder balance. A field proxy cannot certify leakage,
  insulation, emissions or immunity.
* Extract the returned `edit` only, write it as `idea.json` and pass it
  through `--edit idea.json --preflight` and `--edit idea.json --assist`
  with the original loads, checks and intent. A projected or declined edit
  is not the requested drawing. Verify actual saved fills and clearances.
  Check `estimated_reflow` and `edit_exposure` on both [previews](improve.md).
  The requested width and the one that fits can have different risks.
  Refill and remeasure every retained copy. If the main review needed a
  trusted refill record, supply the same record here. Never promote a
  width, via or pour merely because it was suggested.

## Close the decision

Require an unchanged schematic, matched project files, supportable
mechanics, zero opens and clean native DRC on the saved and refilled
board. Check `--legend` with the [assembly guide](legend.md) if relevant.
Use the saved portfolio's `--tradeoffs` and `--handoff` views. Keep
incomparable or uncertain alternatives. Where only the offline reviewer
is available, list the independent checks that remain open.
