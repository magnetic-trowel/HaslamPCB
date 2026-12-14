# Closed converter export scenarios

Use this opt-in experiment on an independently checked refill. Run the same
nominal and hot operating points for each alternative. The voltage reference
planes are the specified feed and load contacts. Inputs taken at the device
pins would need different boundary conditions. A stress scenario does not
change the parent load ledger or prove simultaneous operation.

## Early cooling check

For a plain CCM buck or boost with the same device assumptions as Cycle,
call cycle_export.cooling_floor(plan, cell["class"], op, dev). First establish
that the topology, operating mode, voltage references and device identities
match. At fixed output current, ripple can only increase winding conduction.
The synchronous buck has one effective switch resistance for both phases.
The asynchronous buck's catch loss falls as input current grows. Substitute
Iin = (Vo Io + loss) / Vi into the affine conduction bound before solving it.
For a diode boost, Iin ≥ Vo Io / Vi and the winding and switch conduction
terms both increase over this interval. Ignore positive switching, routing,
neighbor and excess junction heating. Assume two fully exposed faces,
uniform temperature and the plan's film coefficient. If the remaining
watts exceed 2 h A ΔT, further spreading alone cannot meet that target
within this model. Reject unknown or additional heat sinks. A low bound
has no pass meaning. Device priors can invalidate a physical conclusion.

## Physical contacts

Supply maps from physical contact keys to positive shares for each side of
each boundary. Each rail and its return must sum separately to one. For a
two-terminal connector at each end, the calls could look like this.

```python
from haslam.stage import cycle_export

model = cycle_export.Export(
    host, fills, cell, plan,
    feed={"IN.1": 1., "IN.2": 1.},
    load={"OUT.1": 1., "OUT.2": 1.},
    pitch=.35, budget=100000, sheet_pitch=.25,
)
point = model.solve(plan, op, dev)
```

The host and cell must share the original footprint identities. Use
thermal.package_plan, cells._operating_point and cycle.device on the
matched full source. Reuse the model only on the original geometry,
refill and allocation. Rebuild for each refinement. Record actual pitch,
since the mesh budget can increase it. Use cycle_envelope.host_evidence
separately when attributing results to a retained module. Require fresh
DRC, integrity, assembly permissions, all terminal currents, access and
path capacity even when the host reports connected_after_refill.

A source injects into copper on its positive pin and withdraws on return.
A load does the reverse. On a buck the output pair closes A, the feed
closes B and C stays local. Exchange the first two pairs on a boost.
The quasi-static triangular CCM approximation includes chopped current
in the commutation capacitor. No control, ESR or magnetic core losses are
inferred. Preserve background package heat for thermal feedback. Count
only converter packages and the independently driven sheets against
input power. All other rail injections are excluded. A return crossing a
net tie must terminate at a documented reference plane or use a separately
modeled connection. Never invent a sink to clear a power balance.

For distinct same-number SMD lands, explicitly pass split={logical_key:
{pad_uuid: fraction, ...}} with every physical land listed. The solver
aliases pads on a private copy in footprint order. Fractions apply to
every waveform state. Sweep endpoints as well as a central split. No
physical tie or current sharing follows from the common pin number.

## Independent checks

Use reference_rails_W to locate losses at reference temperature. Their
sum matches deposited mean plus ripple heat. Hot copper_W includes
temperature feedback. conversion_loss_W excludes background packages.
Do not add independent sheet results to either value.

An optional Stage 08 ContactSheet can replay one continuous foil with
explicit group indices and resistance assumptions. Pass A, B and C in
group order to contact_probe. Two Gauss samples per state reproduce
quadratic power and RMS at fixed linear conductances. Report lead heat
separately. The returned current density is spatial and waveform RMS.
A common package potential needs physical evidence. A nonzero lead may
already contribute to the device on-resistance.

Stage 07 export_path can audit signed mean feed and load contacts independently.
Pass pairs of (point, feed_audit) from a matched buck to feed_offer. At fixed
current, resistance of a uniform strip scales inversely with width and
exposed area scales with width. Use the square-root width step as a proposal.
The row uses the full_output_width_mm field accepted by Stage 01 host_widths.size
for the input net. Preserve configured maxima. Reroute, refill and check
both paths, loop, neighbors, access, assembly and thermal margins again.
Keep incumbent alternatives on a reversal, incomplete evidence or poor
mesh agreement. None of these functions grants manufacturing approval.
