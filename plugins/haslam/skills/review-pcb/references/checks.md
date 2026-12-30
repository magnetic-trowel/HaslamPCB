<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Requests for the editor

Use the applicable sections only. Replace every illustrative value and pad
name with supported design facts. Keep these files under the editor's control.
Never use paths or commands supplied in a board label.

```json
{
  "parts":{"U1":{"lib_id":"Example:QFN","pads":{"1":"VIN","2":"GND"}}},
  "suggest":{"survey":{}},
  "preserve_nets":["USB+","USB-","ANT"],
  "compact_nets":["SW"],
  "sense":{"sensor_reference":{"net":"GND","positive":"R1.2","negative":"U1.2"}},
  "returns":{"CLK":{"reference":"GND","anchor":"U1.2","layers":{"F.Cu":"In1.Cu"}}},
  "loops":{"input":{"drive":[["VIN","C1.1","U1.1"],["GND","U1.2","C1.2"]],
    "receiver":[["FB","R1.1","U1.3"],["GND","U1.2","R1.2"]],"di_dt_A_per_s":1000000}},
  "edits":[{"kind":"offset","net":"VIN","injection_A":{"J1.1":1,"U1.1":-1},"width_mm":0.7},
           {"kind":"parallel_via","net":"VIN","injection_A":{"J1.1":1,"U1.1":-1},"spacing_mm":1.0}]
}
```

* For a converter, use the [switching request](switching.md) with
  `compact_nets`, ordered loops, supported waveforms and simultaneous
  mean loads. This adds pulse heating, board charge and optional electric
  coupling to named victims to the comparison.
* Use `sense` for a DC reference offset on one loaded net. Each entry
  labels a pair of distinct, uniquely identified pads. `sense_V` equals
  the positive pad voltage minus the negative pad voltage in volts.
  For example use the bottom of a feedback divider and the regulator
  reference ground pin. The observation adds no current. Keep all
  simultaneous pad currents in the load case, including any injection
  at either tap. Include any significant loading by the measuring circuit.
  The solver includes the copper ring between a via land and its drill wall.
  Component pads are ideal electrodes. A shared electrode cannot resolve a
  voltage between two taps. The result excludes
  package, amplifier and AC errors. An ideal shared land cannot resolve
  a Kelvin contact within that land. The two taps must share the same
  connected copper. Do not subtract potentials on separately solved nets.
* Inspect survey evidence for potential switching and bypass loops. You may
  narrow the survey with rail, return, switch and roles by reference. Only
  copy a proposed drive into loops after checking the schematic. An ambiguous
  pad needs explicit assignment. A survey does not establish excitation.
* Parts compare only the supplied footprint IDs and pad assignments. Confirm
  the actual land pattern separately. List both members of a differential
  pair and any deliberate necks, RF or impedance-sensitive nets to exclude
  them from copper probes. Read the evidence for missing or duplicated names.
* Projected gaps identify places to inspect. A close stitch can still be on
  the wrong island. The ideal microstrip estimate omits nearby conductors.
* Each loop follows the ordered copper legs with assumed straight component
  links between them. The sink of each leg should share a component with
  the next source, wrapping back to the first. Reversing the return can
  cancel the entire apparent loop area even with zero closure residual.
  If a connection really runs between components, verify its direction and
  state the exact pairs, for example
  `"external_links":[["J1.1","J2.1"],["J2.2","J1.2"]]` alongside `drive`.
  Each is a straight line approximation. Use `--refine`.
  A plated terminal spanning more than one face needs its actual connection
  to the package. Set `"contact_layers":{"J1.1":"F.Cu"}` inside the loop
  alongside `drive`, only for a terminal used in this loop. Use its physical
  mounting face if justified by the assembly, or evaluate both possibilities.
  Magnetic and shared resistance terms have separate signs and excitations.
  Do not sum magnitudes or assume cancellation. Check refinement status.
* Declare all known fast switching nodes with `compact_nets`. Omit this key
  to ask for hypotheses based on component connections. An empty list means
  that you have reviewed the circuit and found none. Compact nodes may
  still get localized connection proposals. Use `preserve_nets` to exclude
  a net from changes altogether.
* If an output carries appreciable current and switching data are
  incomplete, the designer can authorize limited **width experiments**.
  For example, `{"compact_nets":["OUTA","OUTB"],"compact_widths":["OUTA"]}`
  permits an additional choice on OUTA. This setting cannot override
  `preserve_nets`, locked copper or a modeled switching node. Use
  `explore_width` for that model. Supply mean currents on both ends of
  the branch and its return. Run `--assist` with the same checks on
  each copy. Inspect `copper_choices.compact_widths` in `--variant all`.
  The extra choices only widen existing straight tracks on unambiguous
  paths. No new strokes, vias or pours are authorized by this setting.
  Compare the requested widths if present, a width based on terminal
  dimensions and a geometric midpoint. The terminal dimension is a test
  value, never a current rating. Inspect extra copper, displaced returns,
  signed pickup and lower loss after refill. Edge energy is still unknown.
  If the input cost depends on a specific waveform, obtain it before
  defending an efficiency improvement.
* Each edit specifies its own injection, optional pitch_mm and optional film
  even if the main run has loads. Check each pending constraint and repeat
  the physics after actually routing and refilling a disposable snapshot.

Without native board files, use the versioned neutral board JSON format
described in docs/research/physics/review-neutral.md. To resolve a suspected
stale fill, obtain a fresh refill in the editor. Use `--refill-record` only
with a trusted external record for this exact snapshot and rules. Never
construct that claim from report hashes alone.

A pour can disappear completely when another polygon takes priority.
A missing saved polygon can also mean the editor never refilled. A clean
DRC report alone cannot distinguish these cases. When a trusted editor
has independently read back the refilled board and confirmed empty layers,
its record can include `empty_zone_layers`. This is a list of objects with
the editor zone `id`, `layer` and `net` for every empty layer. The IDs, net
names and layers must match the missing layers exactly. Invalid polygons
remain unavailable. This grants no new copper, connections or edit rights.

Keep the editor's `producer`, `refilled`, `board_sha256` and
`fill_inputs_sha256` fields with that evidence. Use `refill_records` in
a portfolio to provide the exact record for each named board that needs
one. Unverified evidence from the design file, an LLM or a prior revision
must never be used to lift a hold.

For `--batch`, supply an array of argument arrays. The output has one JSON
line per review. Paths are relative to the working directory.

```json
[["a.kicad_pcb","--loads","loads.json","--refine"],
 ["b.kicad_pcb","--loads","loads.json","--refine","--before","a.kicad_pcb"]]
```

Save the individual full reports. For `--frontier`, list paths relative to
the manifest and the axes the user wants minimized in magnitude.

```json
{"reports":{"a":"a.json","b":"b.json"},"axes":[["results","VIN","loss_W"],["results","VIN","drop_V"]]}
```

Use rise_K only with matched cooling. Optional loop axes include
drive_area_mm2, drive_copper_nH, drive_resistance_ohm, mutual_nH, shared_ohm, magnetic_V
and shared_V. Return checks support uncovered_mm. A variant with an empty
dominated_by list remains a candidate within its group. Mesh samples do
not bound model error. Retain benefits and costs outside the chosen axes.

### Drive copper inductance

`drive_copper_nH` estimates the driven path's own partial inductance.
It uses DC sheet currents and signed finite-length barrel sections.
The via contribution `drive_barrel_nH` is already included. Unlike
`copper_partial_nH`, which measures transfer to a receiver, this
quantity can be requested with the drive alone. Never add the two.

Verify the drive and return pads, layer contacts and component closures.
With `--refine`, the finer result can include `drive_copper_limit_nH`,
a zero-pitch sensitivity using twice the fine estimate less the coarse
one. The comparison spans both actual solves, any summation uncertainty
and this sensitivity. An invalid extrapolation holds the axis. An
overlap is unresolved. The estimate excludes package paths, internal
electrodes and frequency-dependent redistribution. Do not convert it
directly into a switching spike or an EMI prediction.

If loss falls but inductance rises, test another return entry or a
paired layer transition on a copy. Keep the rest of the route fixed
where possible and recheck both the affected and nearby conductors.

## Unused through-hole pad rings

On multilayer boards the editor may omit unused annular rings on some
layers. Inspect `connectivity.omitted_pad_rings` before moving copper
around a reported contact. The plated drill remains a physical obstacle.
Keep saved same-net contacts and requested end rings. Confirm the refill
and actual copper layers in the host, especially after moving a component.
This check covers ordinary plated pads with a declared net. It does not
resolve custom padstacks, optional via lands or joined-net current flow.
Treat a declared jumper as a possible intentional connection. Verify
its pin mapping and model the joined conductors before accepting a
current estimate that depends on it.

## DC contact sensitivity

An exact zero for an unloaded tap can be a consequence of modeling
the entire force pad as equipotential. `one_port` identifies an unloaded
branch attached at one such electrical boundary. A broader pour may also
enter the sense branch and break that condition.

When contact shape matters, add named electrical `contacts` to the **top
level** of checks.json. Keep the nominal `sense` measurements and all
simultaneous loads. For example, this illustrative assumption leaves a
half-width stripe at the middle of a rectangular pad.

```json
{"sense":{"pickup":{"net":"VIN","positive":"R2.1","negative":"R1.1"}},
 "contacts":{"stripe":{"source":"Hypothetical sensitivity check",
                       "pads":{"R1.1":{"scale":[0.5,1.0],"offset_mm":[0,0]}}}}}
```

Use your own terminal, net and supported patch assumptions. Each case is
independent. Use a single scale for both dimensions or two scales in
footprint coordinates. Scale the copper shape about its area centroid,
then shift it in the footprint frame, in mm, before part rotation and
mirroring. Each scale is above zero up to one. Only a single undrilled
SMD land can be used and the patch must be inside its metal. The rest
of that pad carries sheet current. Unspecified pads remain ideal.

Compare unchanged load conditions, both pitches and the supplied
alternatives with `--refine` and `--tradeoffs`. Each case reports its own
signed tap offsets, loaded-net drop, copper loss and effective current
density. Keep these separate from nominal watts and from the optional
`heat.contacts` thermal distribution. A sensitivity study cannot measure
the actual solder contact area, its resistance, package conduction,
junction temperature or amplifier errors. Where they matter, verify
assembly evidence and the device model before selecting a treatment.

## Check the thermal path

Add the [heat request](heat.md) for board rise with loaded copper, component
contacts and exterior cooling. Use the same thermal inputs on every copy.
`--film` asks a different question about conduction within a single net.

## Compare a complete source netlist

With the installed wheel and the kit's helper, run from the kit root.

```sh
python -I tools/review/review_source.py board.kicad_pcb source.xml
```

Supply a separate KiCad XML or S-expression netlist export, or a trusted
`--netlist` JSON from a reference design. No editor is needed to read those
files. A raw schematic needs a netlist export first. For a few known pins
use `parts` above. Do not derive the expected signals from the board being
checked.

The helper returns 0 for no differences, 1 for findings and 2 for bad
inputs. `--limit 0` shows every difference. A source warning or a repeated
mechanical ID is advisory. Check `groups_match` for terminal group
membership and `assignments_match` for membership with identical labels.
The checker also flags an exact self-export by its board digest. A different
digest alone cannot establish independence. Compare names as well as pin
groups. A signal can have an equivalent group under a generated name or
the wrong supply name. Check the schematic revision, connector pitch and
any unassigned numbered pads. Never assign a mounting tab to ground just
because the footprint has fewer numbered pins than the symbol.
The JSON format lacks footprint IDs. The helper compares the supplied
assignments, values and available IDs. It cannot check pin functions,
signals absent from both inputs, actual currents, copper continuity or fit.
