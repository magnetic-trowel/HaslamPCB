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

Scenario validation does not apply a load. Pass one scenario's exact loads
object as a separate `--loads` file. Repeat `--intent` for access on every
realized board. Declared `antenna` and `fingers` regions reserve copper on
the specified side. Use a board keepout for all-layer exclusions. Check the
saved refill. For example, with the declarations above, use

```sh
haslam-review board.kicad_pcb --intent intent.json --actions
haslam-review board.kicad_pcb --intent intent.json --loads run.loads.json --checks checks.json --refine --assist > run.json
haslam-review trial/board.kicad_pcb --before board.kicad_pcb --intent intent.json --loads run.loads.json --checks checks.json --refine --actions
```

Each portfolio applies one load case. Check every relevant state. Where output power
varies, average energy over the duty cycle before computing efficiency.
Unknown operating conditions remain unknown.

## Explore placement

For an [unrouted board](blank.md), use `--sketch`, `--layout` and
`--paths`. The following commands also work from an existing layout.

Try a joint request before hand-tuning coordinates. Supply the fixed
references from the actual enclosure, the load case and any known ordered
switching loop. A `requested` map confines proposals to those references.
Omit it to have the program explore current partners or connectivity.

```sh
haslam-review board.kicad_pcb --settle settle.json --loads loads.json --checks checks.json --actions
```

```json
{"fixed":["J1"],"requested":{"U1":[10,9,90],"C1":[8,9,0]},
 "drive":[["VIN","C1.1","U1.3"],["GND","U1.2","C1.2"]],"limit":3}
```

When a bypass leg or a heavy branch takes a long detour, add
`"pair_access":true` to this JSON. In 0.6.6, `saved_pair_access` shows
what crosses a shortest pad-to-pad line at the **current** poses. The
zero-based `leg` identifies a drive pair. `dc_A` is shown only when a
branch allocation follows from a single source or sink. The first five
pairs interleave both lists. Check `omitted` and `unresolved`.

Use `linked` for saved connectivity including vias. A `sheet` value
of true means there is also a path on that face. Null means contact
uncertainty. A clear line has no width, rule margin or guarantee of
lower loss. A crossed fill may be carrying the return current. Check
the `hold` lists, locks, fixed interfaces and access before trying a
pose. Reconnect, refill and compare loss and pickup on the copies.

The command proposes absolute poses. Check `correction` for omitted parts,
changed angles and the largest displacement from your request. A rollback
shows `retained_correction`. Both placement modes require a new access and
orientation check on the resulting positions. Try each proposal on its own copy.
Rebuild routing from the new positions. Check pin orientation, collision
and access, route and check each candidate. A better pre-route estimate
can still lead to an unroutable board. Preserve the original. If a move
does not fit, inspect the blocker and try a different grouping. For
explicit placement paths or a radius search use the following planner.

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
When `--next` reports `pad_edges`, check the named land against the
board edge, slots and applicable native rules. Moving unrelated parts
cannot resolve a fixed connector's clearance. The report identifies
explicit project limits and uncertainty about custom or missing rules.
On a bare placement, a `placement_id` and split count mean that the
pose still needs routing and verification.
The search is local. A placement that fails within this radius may work
elsewhere. Geometry, congestion and loop area are planning aids. Recompute
routed electrical quantities after editing. Never translate area into an
inductance guarantee.

## Try copper changes

Use [the edit loop](improve.md) for a recommended copper edit and
automatic alternatives. To inspect individual connection choices,
the following command offers the lower-level copper search.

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
Repeated or sign-changing measurements require review. When using a named
`baseline`, save the full comparison, then use
`--report comparison.json --summary --limit 0` for a small table or
`--report comparison.json --actions` for the provisional decision.
For saved reports regenerate each with version 0.5 or later to match
protected copper, poses and keepouts. Use the same rules on every copy.

## Handoff

Reopen the chosen copy in the native editor. Compare nets, pad identities,
component values, locked poses, routing rules, board outline, keepouts and
manufacturing files against the original requirements. Rerun native DRC,
refill, inspect mating envelopes and recheck every affected circuit under
the required corners. Include explicit status for unverified tests. The
lightweight reviewer cannot qualify a board for fabrication.
