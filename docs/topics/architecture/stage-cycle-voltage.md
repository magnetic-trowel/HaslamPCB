# Conditional chopped-port voltage across operating cases

Use `haslam.stage.cycle_voltage` as an opt-in diagnostic on shortlisted
layouts. Keep independent connectivity, return, device, current, loss and
thermal gates. Never promote a probe to a requirement. A lower AC swing
can coexist with higher dissipation or a worse nominal margin.

## Inputs and scope

Use the same closed CCM operating point, pattern order, paired copper
resistance matrices and passive component inputs as `cycle_energy.partition`.
Recompute the point and resistances when load, temperature or losses change.
Supply effective local capacitances at bias, individual branch ESR and a
full symmetric inductance matrix in H including the source path. Keep
the same physical terminals, polarities and bypass inventory across trials.
`edge_s` is an assumed common causal averaging window in seconds for
both currents. It preserves means and gives finite commutation slopes.
Neither ideal jumps nor zero edge width give a finite inductive peak.

For a signed UUID span table from `refill_ports.supply_table`, optionally
add `vertical_H(model, board.vias, routed.z, plating_mm=...)` once to a
residual matrix that excludes those barrels. Include every through span
with positive direction down the stack. The projection uses cross-net
mutual terms and frozen DC current paths. Regenerate it on every change
to geometry, fills, stack, mesh, terminals or current sharing. Check two
separate mesh pitches. Omit this addition for a complete extracted matrix.
Planar spreading, package coupling, plated pad currents, high-frequency
redistribution and a missing winding path are not recovered by this step.

## What the numbers mean

`ripple(model, edge_s=..., **case)` returns a numerical interval for
peak-to-peak AC voltage at the common chopped drive relative to ideal
reservoirs. It excludes DC offset. It cannot predict absolute transistor
stress, switching-node overshoot, controller response or compliance.
The existing ideal-edge RMS and thermal calculations remain separate.

Each smoothed forcing is quadratic over four pieces. Propagate the
circulation and charge states with matrix exponentials, solve the periodic
boundary condition, and evaluate both sides of every derivative jump.
Within a piece, the third derivative evolves without forcing. In normalized
cycle time its squared energy metric has blocks DᵀLD and C⁻¹/f² and its
derivative is nonpositive by resistive damping. This gives a uniform bound
on the third voltage derivative by duality. On a panel of length h the
quadratic interpolant through both ends and the midpoint has error at most
h³ max|V‴|/(72√3). Include its interior extremum. The interval excludes
roundoff, mesh and physical model errors. Failed solves and exhausted
budgets leave the comparison unresolved.

`probe(model, additional_H=..., edge_s=..., **case)` adds series L at the
external port from zero through the given increment. It samples endpoints,
logarithmic offsets and damped harmonic resonance neighborhoods, then
refines near the largest sampled swing. A witness is evidence of stress.
Unsampled peaks remain possible.

For `compare(control, candidate, control_H=..., candidate_H=...,
additional_H=..., edge_s=..., **shared)`, remove inductance_H from the
shared case and give each layout its full starting matrix. Replay the union
of both searches. Positive delta means higher candidate Vpp. A reversal
requires both signs at separated numerical intervals. Keep tied layouts,
retain the required nominal case and challenge any preference with other
source, capacitance, damping, edge and mesh assumptions. The diagnostic
does not change synthesis defaults or certify a continuous band.
