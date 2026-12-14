# Via currents on a closed CCM host

Use the contact, scope and loss conventions in [stage-cycle-export](stage-cycle-export.md).
The winding-side boundary carries triangular ripple. The other external port
carries its mean. A remote load and a local reservoir are different boundary
conditions. Never infer either from the part name.

## Signed screen

A conditional Export point includes a barrels report. Positive current goes
from start to end in increasing stack depth. Each section has a position,
drill, layer pair and native via UUID where available. Normalized compound
contacts can lack UUIDs. Ordinary plated pad contacts remain ideal.
Coincident vias on one net are ambiguous. Missing driven sections and
inconsistent superposition invalidate coverage. Check unresolved_nets even
if an overload has already been found. A no_barrels result only describes
the driven nets.

For winding current i with mean I, port fraction k, binary port state s,
and signed unit responses A, B, C, the instantaneous current is

    A i + B k I + C (s i - k I).

The two endpoint arrays follow increasing i within each state. Use on
weight k and off weight 1-k. For chronological order reverse the falling
ramp (off for buck, on for boost). Integrating a linear ramp from x to y
gives mean (x+y)/2 and mean square (x²+xy+y²)/3. The emitted reference_W
is the section share of the existing rail heat at reference resistivity.
Adding it to the map again would double count. The limit is the existing
via sizing heuristic at the project rise target. Keep peak currents and
independent thermal, assembly, connectivity and device gates.

## Frequency replay

    point = model.solve(plan, op, dev)
    ac = cycle_barrels.spectrum(model, point, net, count=64)

Use the same live Export instance and a driven mean net. Its mesh, contact
allocation and operating point are checked. The equal-foil projection
eliminates sheet nodes once using the DC conductance G and incidence P.
For diagonal section resistance R the response to a series drop is

    H = inv(R) - inv(R) P.T inv(G) P inv(R).

After dividing all impedances by the common foil skin factor, solve
(Id + H ΔZ) j = j_DC per complex RMS harmonic. Here ΔZ is the change
in vertical impedance including the same partial inductance matrix as the
full coupled sheet solver. Require 1 to 128 sections. Check convergence
by increasing count. Omitted source A² cannot bound the error at one via.
The skin-weighted harmonic_reference_W includes DC. No lateral inductance,
cross-net coupling, measured edge rates, capacitor impedance or AC thermal
feedback is added. Treat replay as a diagnostic.

## Conditional geometry experiment

For a two-layer direct fanout, cycle_relief.branches rotates and scales
a second arm to a via on the same connected opposite pour. It only proposes
items. Check physical membership and authorizations, then stage each edit
separately. Refill and check integrity, assembly, DRC and opens. Compare
other pours, every driven rail, section utilization and the rebalanced hot
case to the untouched control at matched resolution. A parallel path can
remove one bottleneck while series transitions elsewhere remain limiting.

## Combining research branches

The Stage 07 dual path screen adds detail_barrels=False to dc_screen.screen.
Keep both optional keywords when combining, with sections=False alongside
detail_barrels=False. Keep both result blocks. Stage 07 reports absolute
DC values and Export needs the signed sections before taking RMS.
