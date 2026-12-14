# Source impedance and capacitor sharing

A fixed mean at the external port and a fully remote pulse are useful controls.
Neither bounds the RMS current of a network with stored energy. Local capacitors
and the external connection can exchange current. The external current can then
exceed the pulse drawn by the switching device.

This opt-in diagnostic uses an already checked Cycle or Export, including the
specified load, physical contacts, routing and fresh fills. Keep all original
faults, geometry gates and thermal limits. No geometry is edited. Do not use a
result to claim an operating rating or to change the assigned demand.

## Minimal example

Start with a conditional point from the same model and the same operating case.
This synthetic one-bypass sensitivity varies the external series inductance from
1 to 500 nH. Supply effective capacitance under bias, independent evidence of
source and return impedance, losses and parasitics before treating inputs as
requirements. Use SI units.

```python
import numpy as np
from haslam.stage import cycle_supply as supply

table = supply.extract(model)
assert point["state"] == "conditional"
buck = table["buck"]
case = dict(
    winding_A=point["output_A" if buck else "input_A"],
    port_A=point["input_A" if buck else "output_A"],
    ripple_pp_A=point["ripple_pp_A"], frequency_Hz=op["f"],
    resistance_ohm=np.diag([0., .015, .005]),
    inductance_H=np.diag([0., 1., 2.])*1e-9,
    capacitance_F=[10e-6],
)
scenarios = {"example": dict(category="probe", evidence="synthetic RLC",
                              case=case, additional_H=499e-9)}
report = supply.envelope(table, scenarios)
```

Pass extra as a sequence of explicitly verified capacitor pad pairs, rail first,
return second. Each pair adds a row and column to both matrices and an entry to
capacitance_F. Omitted recognized cell capacitors flag partial coverage. Other
components outside the recognized inventory require independent review. The
caller owns the choice of active components and any correlation between cases.

Rows of patterns are signed unit injections. Column order in each quadratic
form is winding A, external B, commutation capacitor C and additional bypasses
in caller order. For isolated modules the missing balance closes at each
corresponding physical exit. Each real sheet matrix comes from terminal work
against every other drive, including the shared return. Use terminal_model=True
only with an electrical_only DC solve. Voltages normalized to 1 A have an
arbitrary reference on the driven component. Only balanced transfers between
connected contacts are meaningful. Check reciprocity, diagonal power and
positive semidefiniteness. Refresh after every geometry, refill, contact or
resolution change. No cross-host cache is persisted.

The optional plated adapter accepts the Stage 03 feed_stack backed by Stage 08
ContactStack. Pass the exact same refill, ordered tags, rail_ids, specific
contact resistivity in ohm mm² and routing via limits in RMS amperes by UUID.
It replaces one rail, leaves the return unchanged and groups faces of the same
pin. Physical pin barrels contribute power without routing via current ratings.
Keep lead resistance out of the stack. No wetting, solder or thermal partition
is inferred. Preserve Stage 03 signed_dc alongside terminal_model and
section_model in both copper_sheet signatures and the cached call.

## Limits of the computation

For complex RMS winding ripple and gated port harmonics u and v, form
x = B [u,v] + D y. B selects the first two columns. Each D column transfers
a unit current from the external branch to one local loop. Solve
Dᵀ Z x = 0 with Z = R + jωL + C⁻¹/(jω), using inverse capacitance only for
local loops. R sums both sheet operators and external losses. L must include
all relevant loop and mutual inductances. Sheet current distribution is
quasistatic. Neither inductance nor ESR is inferred from trace length.

replay bounds pointwise RMS and sheet power. Above the last resonance, the
minimum eigenvalue of Dᵀ(L − C⁻¹/ω²)D bounds the inverse circulating response.
Subtract computed harmonics from the exact triangular and chopped second
moments. Apply the inductive limiting split to that tail and bound the
resistive and capacitive residuals by the inverse response norm. Retry at a
larger harmonic count if the omitted region can still resonate.

source_band varies one external series inductance continuously. A rank-one
impedance change scales each external phasor by 1/(1 + g ΔL). The denominator
magnitude squared is a convex quadratic. Summing the separate harmonic maxima
on each interval bounds the joint maximum. Bisect the interval with the largest
upper bound until tolerance or budget. The high-frequency tail decreases with
added inductance. Output includes the lower witness, upper bound and convergence
flag. The bounds are analytical within this linear model, subject to floating
point and mesh error. They cover neither uncertainty in other parameters nor
arbitrary combinations of extrema.

envelope keeps required cases separate from probes and retains missing,
unsupported and ambiguous results. The controlling set concerns source RMS.
The replay at the witness can reject a via. It cannot clear every via throughout
the entire band. An absent source limit stays unknown. Do not add these losses
to Export heat. Replacing the original fields, iterating the operating point,
checking voltage excursion, measured component limits, control currents,
temperature and cooling remain necessary before qualification.

Keep exact_pitch if integrating a peer mesh option. The default clipping grid
can silently cap requested refinement. Use mesh_comparison on two extractions
from the same refill, contacts, wetting masks and boundary. Inspect stalled
nets and withhold resolution claims unless the actual meshes changed. Active
node growth alone does not establish convergence. Compare observables at both
levels. For plated contacts the caller must also rebuild the stack on the
new pitch and hold inset, plating and face geometry fixed.

## Periodic moments and independent worst cases

These optional diagnostics use the same real, fixed reference matrices,
branch order, effective capacitance and CCM inputs as replay. Use a diagonal
external resistance matrix for explicit ownership and a positive definite
inductance and resistance on circulating modes. A passive full mutual
inductance matrix is supported. Keep winding models out of the boundary
resistance if accounted separately. Supply evidence for every branch,
including the local return. Rebuild changed geometry and contacts.

```python
from haslam.stage import cycle_band, cycle_energy

# case holds the replay arguments without count
point = cycle_energy.partition(table, **case)
spans = cycle_band.sections(table, **case, additional_H=width_H)
loss = cycle_band.board_loss(table, **case, additional_H=width_H)
screen = cycle_band.envelope(table, scenarios)
```

At a point, split the current into an instantaneous drive and continuous
circulating states. Project the instantaneous drive into the null space of
DᵀL, where each column of D transfers one ampere from the port to a local
branch. This preserves loop flux across jumps. In normalized time, integrate
the two affine ramps with matrix exponentials, imposing periodic charge
and circulating current. Integrating the derivative of the state outer
product over one period gives a Lyapunov equation for its second moment.
The output includes all harmonics of this ideal waveform.

Use total_A2 for real quadratic power or ac_A2 alongside a separately
computed DC field. For each row of states_A solve the signed drive and
sum its power once, without weights. Those rows are a matrix square root,
not samples in time. Replace existing heat for the same drives. Allocate
sheet_W once, splitting contact heat first when included. Place local_esr_W
at the corresponding packages. Keep external_port_W off board. With mean
voltage specified at connector contacts, only the external AC term
R[1,1] times ac_A2[1,1] enters converter power balance. capacitor_ac_V
measures ideal capacitor AC RMS and excludes ESR and ESL. Recompute after
any change of excitation or model. A fixed drive does not close power or
prove a controller can sustain the assumed waveform.

The band adds zero through additional_H to the external diagonal only.
At each retained frequency a rank-one update gives (a + bt)/(1 + gt)
for normalized inductance t. Squared magnitude has a quadratic derivative
numerator. For simultaneous sheet and local ESR watts, factor the combined
loss matrix and sum numerator coefficients before finding stationary
points. Each subinterval bounds the sum by separate harmonic maxima.
A lower witness uses one inductance for every harmonic and is checked by
the periodic solver. The witness index identifies a sampled controller,
not necessarily a unique global maximizer.

For the remaining frequencies use the periodic residual at the lower
endpoint. Let M = DᵀLD, N = DᵀRD, C = diagonal inverse capacitance, h the
external row of D transposed and v = inv(M)h. At added inductance x,
the limiting inverse applied to h is v/(1+x hᵀv). Its finite frequency
error in norm is bounded by

    (||Nv||/w + ||Cv||/w²) / ((1+x hᵀv) lambda_min(M-C/w²))

where w is the first omitted angular frequency. Require a positive gap.
This follows by applying the complex inverse to the limiting solution's
residual and bounding its norm by the inverse of the real part's smallest
eigenvalue. Multiply by x, the port tail RMS and the projected observation
norm. The limiting tail norm is convex in x/(1+x hᵀv), so endpoints
suffice for its maximum. Bounds exclude floating point and physical model
errors. Increase count for tail error or budget for subdivision error.
Retain unconverged intervals and reject missing evidence.

Use the existing scenario schema. An optional branch_limits_A maps pattern
indices to RMS limits. source_limit_A is index 1. Bounds apply to modeled
rows and explicitly supplied limits only. Compare like scenarios, preserve
required and probe groups, and retain violations even for incomplete banks.
Do not rank an unsupported case as a gain. Check source, section and loss
witnesses independently in the coupled thermal solver at both resolutions.
Their union does not bound peak temperature. None of these outputs grants
physical clearance or models skin effect, finite edge rates, switching
transients, nonlinear dielectrics or temperature-dependent sharing.

### Freezing challenges for the optional thermal solver

For an integration with source_veto and supply_heat, start with the
requested operating point on a complete bank. Use a single reference
extraction to choose extra inductance values, then pass identical values
to both thermal grids. The calling code owns the unchanged point, bypass
order and physical contact registry.

```python
excited = source_veto.scenarios(request["supply_cases"], point, table["buck"], hz)
trial = cycle_band.thermal_cases(table, excited)
if trial["incomplete"]:
    raise ValueError(trial["incomplete"])
challenged = request | {"supply_cases": trial["supply_cases"]}
```

The returned map retains the original bands, labels and limits. Each
extra scenario has a shifted matrix and zero additional width. Use this
map in a fresh rebalanced run so excitation and loss are solved again.
Store challenges with the parent scenario to preserve provenance.
If a search exhausts its budget, the sampled witness may still be useful
for diagnosis. Keep the incomplete flag and original controls. Rebuild
after geometry or electrical changes. The total thermal search can cost
up to two extra point sweeps per band. This optional adapter does not
modify the thermal solver or import its modules.
