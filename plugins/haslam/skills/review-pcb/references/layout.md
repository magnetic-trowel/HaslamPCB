<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Layout requests

Use real terminal names, board-space millimetres and degrees. JSON below
illustrates the interfaces. Substitute the user's circuit and constraints.
Never use numbers from examples as design requirements.

## Get context

```sh
haslam-review board.kicad_pcb --inspect > inventory.json
haslam-review --report inventory.json --actions
```

Parse the full inventory locally to retrieve exact pins and layers only for
the group under discussion. Review locked geometry, outlines, keepouts and
mechanical conflicts. A reported connector overhang may be intentional.
Map the physical plug, contact and hardware envelope using the actual drawing.
Supply `--intent intent.json` to check declarations, for example

```json
{
  "scenarios":{
    "run":{"source":"schematic load case","confidence":"declared",
           "loads":{"VIN":{"J1.1":1,"U1.3":-1},"GND":{"U1.2":1,"J1.2":-1}}}
  },
  "access":[{"kind":"plug","ref":"J1","side":"F","source":"connector drawing",
             "confidence":"declared","ring":[[4,2],[9,2],[9,5],[4,5]]}]
}
```

Scenario validation does not apply a load. Pass one scenario's loads object
as a separate `--loads` file. Check each relevant state. Where output power
varies, average energy over the duty cycle before computing efficiency.
Unknown operating conditions remain unknown.

## Explore placement

```sh
haslam-review board.kicad_pcb --plan moves.json --actions
```

Use a directed pair per copper leg. Close the loop through the corresponding
components. Keep distribution, return and sensitive paths distinct.

```json
{
  "move":["C1","U1"], "angles":[0,90,180,270],
  "drive":[["VIN","C1.1","U1.3"],["GND","U1.2","C1.2"]],
  "feed":[["VIN","J1.1","U1.3"]],
  "return":[["GND","U1.2","J1.2"]]
}
```

To check your own proposed absolute poses, use this alternative request
with the same command.

```json
{"requested":{"C1":[10,8,90]},"fixed":["J1"],"radius_mm":3,"step_mm":0.25}
```

Examine displacement and conflict records before accepting the result.
The search is local. A placement that fails within this radius may work
elsewhere. Geometry, congestion and loop area are planning aids. Recompute
routed electrical quantities after editing. Never translate area into an
inductance guarantee.

## Try copper changes

```sh
haslam-review routed.kicad_pcb --loads loads.json --checks checks.json --tracks --refine --copper --copper-limit 6 > variants.json
haslam-review --report variants.json --actions
```

Start with the biggest source of loss on an important path. Check the load
and return together. Inspect collateral plane changes and per-layer geometry.
Protect deliberate transitions, feedback and matched routing with
`preserve_nets`. Try alternatives separately on the saved parent. Verify
clearance, necks, actual via current, changed plane paths, thermal effects
and victim coupling after native refill. Preserve the board and sidecars.
Do not sum savings from independent edits.

## Compare candidates

```sh
haslam-review --portfolio portfolio.json
```

```json
{
  "boards":{"original":"routed.kicad_pcb","alternative":"branch.kicad_pcb"},
  "loads":{"VIN":{"J1.1":1,"U1.3":-1},"GND":{"U1.2":1,"J1.2":-1}},
  "axes":[["results","VIN","loss_W"],["results","GND","drop_V"]]
}
```

Use trusted local paths relative to the portfolio file. Retain the baseline.
Add `checks` and related axes for loop or victim priorities. Compare only
within a matched group. A finer requested pitch may yield the same mesh on
a large pour. The portfolio retries the group from a coarser pitch and keeps
the fine observations. Sample ranges describe sensitivity, not error bounds.
Repeated or sign-changing measurements require review.

## Handoff

Reopen the chosen copy in the native editor. Compare nets, pad identities,
component values, locked poses, routing rules, board outline, keepouts and
manufacturing files against the original requirements. Rerun native DRC,
refill, inspect mating envelopes and recheck every affected circuit under
the required corners. Include explicit status for unverified tests. The
lightweight reviewer cannot qualify a board for fabrication.
