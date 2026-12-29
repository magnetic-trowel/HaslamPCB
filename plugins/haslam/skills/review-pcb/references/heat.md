<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Thermal questions for a layout comparison

Put a `heat` object in the same checks file as the loops and sensitive nets.
Get the ambient, surface cooling, board stackup, via plating and heat coupled
into the board by each part from the design or a clearly labeled scenario.
For example, the following is an illustrative sensitivity test.

```json
{
  "compact_nets":[],
  "preserve_nets":[],
  "heat":{
    "ambient_C":25,
    "h_W_m2K":{"F.Cu":10,"B.Cu":6},
    "part_W":{"U1":0.2,"L1":0.07},
    "contacts":{"U1":{"1":0.2,"4":0.8}},
    "source":"Illustrative still-air comparison",
    "assumptions":["The package injects 0.2 W through pins 1 and 4"]
  }
}
```

Use a single film coefficient for identical external faces or give both.
A zero coefficient models an insulated face. Some heat must escape. List
part watts **entering the PCB**. If a package also heats a case or airflow,
send only its board share. Pad fractions must sum to one per specified part.
For an omitted distribution, the screen spreads power over its mounting-face
land area. For a copper-only study use `"part_W":{}` and state the omission.
Do not count copper losses twice. With switching data, account separately
for where hard charging power is dissipated. The board model includes mapped
extra pulsed copper heat, it does not assign all switching loss to the switch.

```sh
haslam-review board.kicad_pcb --loads loads.json --checks checks.json --pitch 0.5 --refine > report.json
haslam-review --report report.json --next
```

Read `checks.heat.board` in the full report for the actual assumptions,
copper and source watts, balance, hot point and per-part contact rise.
Compare the second mesh at the identical load. A board with highly unequal
contact loading can have a different winner on peak and contact rise.
Induced loss distributed by area leaves local uncertainty. Compare credible
contact splits, cooling and load states as separate runs.

Run `--refine` on every layout. On a baseline portfolio set
`"prefer":"board_rise_K"` to prioritize peak board rise. Use
`"prefer":"contact_rise_K/U1"` for the average at one heat source.
For explicit axes in a portfolio without a baseline, or saved reports
with `--frontier`, include the applicable triples.

```json
{"axes":[["heat","board","peak_rise_K"],["heat","U1","contact_rise_K"]]}
```

The first is the board peak relative to ambient. The second uses the
actual heat contact weights at U1. Require two distinct, denser meshes
and check sensitivity to cooling and contact assumptions. An unresolved
induced heat location can prevent a thermal ranking. The separate
`["results","VIN","rise_K"]` screen applies only to that net with `--film`.

Before routing, check the isothermal lower bound when supplied. Even if
the entire board had one temperature, its rise with only the specified
faces for cooling would equal the board watts divided by total surface
conductance. A peak cannot be lower than the conductance-weighted average.
Changing trace geometry cannot fix a shortfall in total cooling under
those assumptions. Check enclosure, cooling, heat sinking or board area.

When the actual hot point is local, inspect how it reaches the plane.
Try a broader land connection or parallel thermal vias **and then recheck
the return**. A new via or pour can cut a path on another layer, couple a
sensor to a switch or change reflow balance. Verify pad finish, paste and
drill rules with the fabricator. Board temperature, contact temperature,
reflow balance and semiconductor junction temperature are different quantities.
This steady calculation cannot certify junction temperatures, transient
overload, enclosure performance or product safety.
