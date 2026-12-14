# Current redistribution across operating conditions

This is an optional comparison downstream of the [periodic supply model](stage-cycle-supply.md).
Keep all layout, connectivity, current, thermal, assembly and evidence checks.
A lower via current after heating cannot establish safe operation. A fixed
temperature case cannot establish physical attainability or stability.

## Screening a fixed network

Use the unchanged signed fields of one reference solve per sheet. All
fields must share the exact mesh, terminal identities, normalization,
orientation, excitation columns and contact model of that solve. Each
dissipative sample must occur once. Do not use unsigned power maps.
For each sample supply its new resistance divided by its reference
resistance. The resistance change must be scalar on that sample.
Keep capacitance, inductance, waveform, topology and imposed average
currents unchanged. This screen permits arbitrary passive mutual
inductance with positive projected inductance and damping.

```python
from haslam.stage import contact_temperature, cycle_sharing

fields = []
result = model.solve(drives, specific, groups=groups,
                     signed=contact_temperature.collector(fields, temperature))
response = cycle_sharing.project(table["sheets"][net], fields)
report = cycle_sharing.enclose(table, {net: response}, harmonics=128, **case)
```

Use an already matched table with the terminal matrix from that same
contact solve. The callback takes a sheet ID and an array of (x,y) mm
and returns degrees Celsius per sample. Copper uses the material law
at the reference temperature. Film and lead resistance stay fixed.
The sheet entries here include all resistance in the contact model,
including any leads. Keep separate owners when assigning board heat.
Check the linear material law against the intended range independently.
For models without the contact extension, construct Field directly with
an owner string, a (samples, components, drives) array in square root
ohms and a scalar or per-sample positive ratio. The reference matrix
must equal the summed Gram matrices. This check cannot detect a swapped
contact identity if the physical responses happen to coincide.

Use project_box(reference, fields, upper_ratios) for independent ranges.
Pass the lower ratios in fields and the upper ratios in identical order.
The matrix bounds apply to all joint choices in that box, including
correlated subsets. A box does not have one local heat center, so the
per-owner result is empty. A missing sheet in changes is fixed. Always
refresh after any routing, contact, refill, film, mesh, or drive change.
Discard failed callbacks and incomplete cases. Never use the previous
section transfers to predict redistributed via currents.

## Why the screen works

Let F be the stacked signed, energy-normalized responses, S the positive
diagonal resistance ratios and G = FᵀF. Reference currents still satisfy
KCL. They give the upper terminal resistance U = FᵀSF by minimum
dissipation. Reference potential combinations W give the lower matrix

    L = G W + Wᵀ G − Wᵀ Fᵀ inv(S) F W

by the dual potential principle. Choose W by least squares, allowing
redundant or unexcited columns. The trial current error and trial
potential-gradient error are orthogonal in energy coordinates. Thus the
true field for a fixed excitation lies on the sphere whose diameter joins
sqrt(S) F and inv(sqrt(S)) F W applied to that excitation. Project its
center onto any owner and use the global radius for a conservative local
power interval. For a resistance box, monotonicity of terminal resistance
allows L from the lower ratios and U from the upper ratios.

Solve the periodic model at the matrix midpoint. Let B be the summed
half-width, including an empirical numerical guard based on terminal work
mismatch. With D the external-to-local transfer columns, the true loop
damping dominates Dᵀ Rlow D. The difference of two driven solutions is
a loop current with zero mean. Reactive work vanishes over a period.
Cauchy-Schwarz bounds its damping norm by the midpoint AC energy norm
in B times the gain from minimum loop damping to B. This bounds branch
RMS and the additional change in each owner field. Sheet and owner
intervals are marginal. Do not sum independent maxima as one case.

For a tighter RMS interval, supply a harmonic count above the last
undamped resonance. Write the unknown resistance error as P C Pᵀ with
P Pᵀ = B and C one real symmetric contraction. For midpoint phasor x,
response H = D inv(Dᵀ Z D) Dᵀ P, y = Pᵀ x and K = Pᵀ H, the error is
−H z with z = C(y − K z). Two independent bounds apply.

1. Combine the first variation in mean square current across harmonics
   before taking the nuclear norm. Bound remaining terms using the
   geometric series for the feedback gain.
2. Complete the square in ||z||² ≤ ||y − K z||². Project this ellipsoid
   onto each complex current and bound magnitudes by the resulting disk.

Intersect both results with the damping bound. Bound the omitted tail
by the same energy argument using the periodic residual. Increase the
count when the tail check rejects the request. Floating-point guards
are engineering tolerances, not interval arithmetic. If the intervals
straddle a rating, retain the uncertainty and run explicit cases.

## Re-solving the hot rail

contact_temperature.resolve reassembles foil and barrel conductance
on the original finite-element mesh. It returns a new terminal matrix,
signed physical spans, and signed heat packets. Both halves of a barrel
carry the same current. Their powers are proportional to local resistance.
Use contact_envelope.heat on each packet and the full second moment once.
Never apply a second copper coefficient to these watts.

rail_feedback.solve is an optional host adapter. It needs plated_feed,
the signed contact_stack and the supply_heat interface with _Point.
Bring those dependencies together in an isolated integration worktree.
The minimal input is a complete Stage 04 Basis with unchanged export,
verified drive identities and explicit per-face wetting for every
through pad on the chopped supply rail.

```python
from haslam.stage import rail_feedback

trial = rail_feedback.solve(
    basis, plan, op, dev, impedance_case,
    faces=wet_faces, plating_mm=plating, inset_mm=inset,
    pitch_mm=mesh_pitch, specific=film_ohm_mm2, evidence=source,
)
```

impedance_case contains resistance_ohm, inductance_H and capacitance_F.
The original requested load, device and cycle determine the excitation.
Apply an inductance increment once. Use common conditions and probes on
both meshes. Retain the initial and final section checks, package limits
and unmodeled paths. The initial iteration uses reference-temperature
sharing. Compare against the original controls as well.

The adapter removes the original rail field by polarization. It updates
the rail conductance, signed sections, periodic input balance and local
heat in an outer iteration, checking the maximum change in cell temperature.
history[-1].rail_W contains the heated foil, interface and barrel partition
when state is conditional. Add other_copper_W, package_W and the sum of
bypass_esr_W to recover total_W. External AC work enters the converter
balance only. All film heat is assigned to the land as an explicit probe,
with zero terminal lead resistance. The return retains its original sharing
and ordinary copper heat feedback. This model omits current redistribution
within that return, frequency-dependent copper, nonlinear contacts and
transient thermal behavior. It checks a fixed point, not its uniqueness.
Nonconvergence, unknown evidence, mesh stagnation and unverified wetting
remain reasons to withhold a recommendation. No default path is changed.

The conditional result also includes rail_spans, one row per routing
via on the replaced rail. Each key is (via UUID, start layer, end layer)
in current orientation. mean_A is signed. rms_A includes DC. end_W
uses physical layer names and is already included in the barrel total.
That total also includes plated pin barrels. Compare signed means only
to matching independent DC cut columns evaluated at the converged input
and output. Account for reversed orientations before summing a parallel
group. Never add RMS values as signed DC currents or feed them to a
convex contact-split model. Rebuild after any drill edit.

### Half-barrel compatibility

Begin with reference-temperature barrels for collector and resolve.
With native half_ohm storage, resolve assigns freshly scaled end
resistances on the copy and uses the emitted powers directly. With the
earlier equal-half interface it instead apportions the hot series power
by the ratio of local to mean resistivity. A preheated input is rejected
by resolve. The callback alone cannot verify the source model's history.
Do not pass the resulting hot watts to an interface expecting reference
watts at redistributed current. Divide each copper sample by its own
resistance ratio first. Keep film and lead watts unchanged.
