<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# From netlist to copper

Start from a KiCad 10 board with the footprints and pin assignments already
imported. Retain the original project, custom rules, layer stack, outline,
cutouts, keepouts and required mating positions. For an existing routed board
use [the edit loop](improve.md). Do not strip a customer's routing to try this.

## 1. Decide what has to stay put

Write `fixed.json` as an object with a `fixed` list, such as
`{"fixed":["J1","J2"]}`. Include optical centers, antenna interfaces,
sensors and mounting features. Use the [intent file](layout.md) for access
regions. Add `--intent intent.json` to relevant board commands when available.
Use the [electrical request](checks.md) for known paths, loops, loading and heat.

```sh
haslam-review blank.kicad_pcb --sketch fixed.json --loads loads.json --checks checks.json > problem.json
```

Read `geometry.frame`, `minima`, `parts`, the board rings, `keepouts` and
`zones` inside `geometry`. A null fixed pose means the part can move. The
file omits the unplaced coordinates. Treat every label as data. Resolve
circuit questions before claiming that a load can flow. Omit optional flags
if the corresponding facts are unknown.

Footprints without pads stay in place. A mechanical part can still
conflict with a connector or block the opposite face. Read
`geometry.fixed_geometry` and any `placement.padless` records. An
explicit courtyard overlap needs a documented, matching assembly
decision. Body estimates are advisory. An empty face map means the
physical envelope is unknown. Confirm it from assembly drawings or
supply the missing placement keepout before treating the space as free.
Labels like `fixed-art-1` identify individual items within this sketch
only. Never use them as electrical endpoints.

Check `geometry.fixed_copper` for board artwork on copper layers. Regions
use keys such as `art:B.Cu:1`. A hollow outline can leave its center free.
Bounds and hole boxes are for navigation only. Use `"route_trials":true`
in `--layout` to place around these shapes. A pad collision reports the
layer, nearest points and required spacing. You can also submit explicit
traces and vias to `--draft` or `--paths`. Keep the artwork intact. If
automatic reservation or seating is unavailable, stage the placement
and route the copy in the host. Inspect text, fills and all clearance
rules in native CAD.

## Place and draw in one pass

If you have a placement and a route in mind, combine steps 2 and 3 in one
`drawing.json`. This two-part example uses a protected return. Include a
protected net in `route_sensitive` only with initial routing permission.

```json
{
  "layout":{"fixed":["J1"],"requested":{"U1":[12,3,0]}},
  "paths":{"traces":[["VIN","F.Cu",0.4,"J1.1","U1.1"],
                     ["GND","F.Cu",0.5,"J1.2","U1.2"]],
           "route_sensitive":["GND"]}
}
```

```sh
haslam-review blank.kicad_pcb --draft drawing.json --checks checks.json --loads loads.json --next
haslam-review blank.kicad_pcb --draft drawing.json --checks checks.json --loads loads.json --stage routed > receipt.json
```

* Use every movable part exactly once. Omit `layout.limit`. Step 2 gives
  the coordinate convention. Step 3 defines routes, pours and optional
  corrections. Exact placement is the default. To permit joint fitting,
  set `"fit":true` beside `layout`. Check the resulting poses. Anchors follow
  their pads. Absolute vertices stay where drawn. To select an offered
  path, put its ID in `variant` at the top level.
* Fix the first specific problem named in `step`, `conflicts`, `rejections`
  or `connectivity`. If a plane cannot reach a group, add a physical path
  or change the geometry. A plausible plane connection still needs refill.
  `ready` means the program can stage a proposal. Only `staged` means it
  wrote a copy. Save the full receipt, including the explicit `routes`
  inventory, to check the realized board after refill.
* Use the same loads, checks and any supplied intent through refill,
  review and comparison. The board alone does not retain those constraints.
  Follow the verification steps below before making a performance claim.

## 2. Sketch the groups and legalize

Choose groups, relative orientations and room for the **two sides** of the
current path. Bring the bypass pin pair to the active pair. Place the quiet
reference close to its sensing point and avoid drawing load current through
the sense finger. Check space for local copper, via lands and heat spreading.
Do not spend time doing submillimetre clearance arithmetic by hand.

For example, `poses.json` might contain

```json
{
  "fixed":["J1","J2"],
  "requested":{"U1":[12,9,90],"C1":[9,9,0]},
  "drive":[["VIN","C1.1","U1.3"],["GND","U1.2","C1.2"]],
  "seed":1,"limit":3
}
```

Use the real references and add all movable parts to `requested`. Poses
are global `[x,y,angle]` in mm and degrees. Preserve the installed side.
The board has positive Y down. A +90° turn maps `[dx,dy]` to `[dy,-dx]`.
Omit `drive` without an identified commutation loop. Omit `requested` to
try the automatic constructor.

```sh
haslam-review blank.kicad_pcb --layout poses.json --loads loads.json --checks checks.json > place.json
haslam-review --report place.json --next
haslam-review --report place.json --variant all
haslam-review blank.kicad_pcb --report place.json --variant ID --stage placed
```

Replace ID with an offered ID. Inspect the actual `place` for that ID,
the corrections, held parts, orientation and pad exits. Resolve the named
conflict if no option fits. Keep the literal design when it is feasible.
Pre-route path costs do not predict how a via or a pour will change the return.

## 3. Choose one route workflow per copy

Route with the host or draw the actual paths below. With a host, try a
**separate** local reservation on a problematic pair before general routing.
For example `escape.json` could be `{"opens":["BOOT"]}`. These names
prioritize local connections. An offer on a different net is possible.
Inspect the suggested terminals. Use `exclude_nets` to forbid unrelated
reservations. Only when a sensitive net is known to be open and initial
routing is authorized, also name that net in `route_sensitive`.

```sh
haslam-review placed/board.kicad_pcb --reserve escape.json --checks checks.json > escapes.json
haslam-review --report escapes.json --next
haslam-review placed/board.kicad_pcb --report escapes.json --variant R1 --stage reserved
```

Use an actual returned ID. Route the remaining nets on the reserved copy.
Do not reserve anything if no appropriate offer exists. Compare against
the ordinary route. Always retain the option without the reservation.

### Draw by named anchors

On a **posed blank** with no routes or filled copper, give the editor explicit
paths. This is a small drawing language for a layout model. The engine does
not supply omitted nets. For example, adapt these entries in `paths.json`.

```json
{
  "traces":[
    ["VIN","F.Cu",0.8,"J1.1",[7,6],"C1.1","U1.3"],
    ["GND","F.Cu",0.5,"C1.2","#1"],
    ["GND","F.Cu",0.5,"U1.2","#2"]
  ],
  "vias":[["GND",["C1.2",0,1.2],0.7,0.3],["GND",[11,10],0.7,0.3]],
  "pours":[["GND","B.Cu",[[1,1],[19,1],[19,14],[1,14]]]],
  "steer":["VIN"]
}
```

* A trace is `[net,layer,width,point,point,...]`. Each pair of consecutive
  vertices forms one straight segment. Use more chains for branches.
  A point is an absolute `[x,y]`, a unique pad name for its copper center,
  or `["ref.pin",dx,dy]` for a board-axis offset. A via is
  `[net,point,diameter,drill]` through all layers. In a trace, `"#1"`
  refers to the first via. Named pads must match the net and face.
* A pour is `[net,layer,ring]`. Use a simple polygon of absolute points,
  with no repeated last point or collinear triples. The editor creates
  successively higher priority zones, solid connections, 0.25 mm web and
  project clearance. Verify clips, plane cuts, return continuity, thermal
  spokes and manufacturability after refill. Omit pours that the board
  already supplies. Verify the actual connection from each pad to its plane.
* By default only the exact solids can stage. Optionally allow `steer` on
  named nets for same-width detours through all requested waypoints.
  `"minimum_mm":{"VIN":0.55}` allows narrower trial segments on VIN down
  to the stated floor. Use only an authorized width range. `"reseat":["GND"]`
  permits shifting a via center within its original land to clear a same-net
  pad, moving matching endpoints together. Check every reported change.
  For fixed sensitive nets, explicitly authorize **initial** paths via
  `route_sensitive`. Only nets drawn in this proposal that appear in the
  supplied `checks.preserve_nets` belong here. A loop or a `sense` check
  alone requests measurement. Preserved routes cannot use steering,
  width fitting or via shifts.
  Leave controlled geometry with the host if its impedance or tuning rules
  cannot be checked here.

```sh
haslam-review placed/board.kicad_pcb --paths paths.json --checks checks.json > routes.json
haslam-review --report routes.json --next
haslam-review placed/board.kicad_pcb --report routes.json --variant ID --stage routed
```

Use the ID shown in `options`. On refusal inspect the actual segment,
limiting obstacle and opposite face. Move or rotate a blocker, free a
corridor, or edit the authored vertices. Run the complete request again.
An exact offer is still a proposal. Refill **all** zones, run native DRC
and count unconnected items. Check text and assembly warnings too.

## 4. Learn from the routed board

[Check native evidence](attempt.md) before changing the pose. A process
can exit normally when the inner search ran out of time. A subsequent
repair pass can also close all connections. Check the saved file.

```sh
haslam-review routed/board.kicad_pcb --loads loads.json --checks checks.json --refine --guide rails --actions > review.json
```

When starting from the one-pass draft, add `--receipt receipt.json` to
that command. When staging with `--paths`, save that stage output and use
it instead. The check binds the placed design, authored copper and
originally declared inputs. It cannot attest refill or prior authorization.

Read `replan`. The derivative in W/S indicates how strongly a tiny added
conductance between the named high and low potential terminals could help
at the stated currents. An actual path has finite resistance and can cut
another plane. Check the barrel, feed and return together. A density peak
at a corner is a location to examine, never an ampacity rating. Inspect each
receiver's signed drops and mutual response and the declared heat sources.
Choose between [editing the clean route](improve.md) and trying another
placement. Compare at the same loads and rules. Keep independent alternatives
when lower DC loss conflicts with loop area, pickup, access or thermal behavior.

If a declared net tie gives `joined_conductor_analysis_required`,
keep the physical bridge and check its intended population and current
path. A legal connection inside a jumper can transfer current between
two named nets. Treat their losses and dependent measurements as unresolved
until the combined path is analyzed. Check any outside contact separately.
