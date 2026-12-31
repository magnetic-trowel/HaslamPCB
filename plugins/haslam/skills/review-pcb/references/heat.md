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

Inspect `thermal_grid` at each level alongside the electrical pitch.
When the regular grid reaches its memory limit, the coarser heat sample
requests twice the supported fine spacing. For a single-cell pair the
tool tries bisecting the longer span. Check actual divisions and triangle
counts alongside the requested spacing. The electrical requests stay
unchanged. Distinct grids are necessary
for this sensitivity check. They cannot prove convergence. A heat contact
with no supporting metal on the mounting face needs investigation even
when another pad of the same part has a good contact.

On boards with many contours, inspect `thermal_grid.capacity_retries`.
After a node or subdivision budget refusal the reviewer retries with
fewer background lines while keeping every material boundary and the
requested electrical pitches. The entries give the refused spacing and
reason. Use the reported accepted grid steps, mesh hashes, peak spread,
energy balance and residual when interpreting the result. If a second
denser mesh is unavailable, leave the thermal comparison unresolved.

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

## Check unknown heat sharing

When a package has several pins and no measured heat split, add
`"pin_sharing": "area_and_equal"` inside `heat`. The reviewer compares
two assumptions for the same input watts. The nominal estimate spreads
package heat over the mounting copper by area. The second gives each
distinct numbered pin the same share, with repeated lands of one pin
sharing by copper area. Supplied `contacts` always take priority.

Check `pin_sharing` in the result and `tested_board_rise_K` in comparisons.
The ranges include both trials and any requested through-pin scenarios.
Keep conflicting temperature rankings open. All unspecified components
change together, so this only tests those assumptions. Ask for package
heat paths if they would affect the design choice.

## Check heat through component leads

Add `"through_contacts": "lands"` inside `heat` to compare mounting-side heating with equal and opposite-land heating on plated through pins. Use `"lands_and_pin"` to also test an ideal solid copper lead filling each eligible bore, in parallel with the original plated wall. Leave the field out for the ordinary mounted-side estimate. The extra scenarios preserve each package’s watts.

The tool checks the same pin pattern on each independently solved layout. It requires matching package-local lands and drill geometry, exposed outer lands, loads, stack and mounting side. Vias and internal planes receive no extra sources. A contact-dependent ranking or unmatched study keeps the nominal values visible and prevents pruning on unsupported comparisons. Check `through_contacts` in the heat result or comparison table for status, assumptions and changed directions.

`independent_K` spans board rise across independently varying package fractions at the tested conductances. The lower endpoint is conservative. Ranking compares the same finite set of contact patterns across layouts. Neither covers arbitrary lead material, solder coverage, junctions or enclosure cooling. A shifted retry is recorded separately and leaves the nominal result intact.
