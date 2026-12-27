# Find candidate power loops

Include `{"suggest":{"survey":{}}}` in the checks file for a connectivity
survey. Use the schematic or other trusted records to narrow ambiguous
roles. Each ID is an independent survey. For example

```json
{
  "suggest": {
    "input": {
      "roles": {"U1": "switcher", "C1": "capacitor", "L1": "inductor"},
      "rail": "VIN",
      "return": "PGND",
      "switch": "SW"
    }
  }
}
```

Every field is optional. Net names are exact. Supplying a rail, return
or switch net restricts the search to that assignment. Supported roles
are `switcher`, `load`, `high_side`, `low_side`, `capacitor`, `inductor`
and `ignore`. Naming a device restricts the device search to explicit
roles. Similarly, naming capacitors or inductors scopes that category.
Include both switches when specifying a discrete half bridge. DNP and
repeated references are excluded. No schematic or library downloads occur.

The survey uses Haslam's netlist and supply-name rules. It looks for a
capacitor sharing supply and return with an IC, an IC switch node with
an inductor, or two switches connecting the capacitor terminals through
a common switch node. Automatic discrete detection requires drain/source
pin evidence. A rail across the inductor from the switching node is
excluded as the commutation rail. An output capacitor may still appear
as a bypass candidate when the IC senses that rail. Check this distinction
against the datasheet. Other topologies may need explicit ordered legs.

Each hypothesis identifies the components and nets, with reference or
user role evidence, values and pin functions in the survey. Verify against
the actual assembly, switching states and schematic. A capacitor shared
by several loads can produce several hypotheses. These are alternative
current paths. The tool does not infer which is active, how much current
flows or which effective capacitance applies. Repeated or ambiguous
contacts withhold the drive. Check `unresolved_contacts` and specify
appropriate verified terminals manually.

Copy a confirmed `drive` into a [loop check](review-loops.md) and add
receiver and excitation facts when available. The loop solver checks
actual saved copper independently. A survey may find a candidate on
an entirely unrouted board. An empty survey means coverage is unresolved.
