# Temperature feedback for signed contact losses

This opt-in calculation checks one resistive contact network under a prescribed
current distribution at its external ports. It requires the signed callbacks
from Stage 08 at 64fa3ccd for the direct solve. The standalone callback loop
also accepts compatible Stage 12 responses. No default router settings change.

Use a Stage 04 Scene with no injected network power. Keep unrelated package
and bypass losses in the background. Remove any lead, interface, foil and
barrel contributions being replaced. The caller owns this accounting and
must match physical polygons, nets, coordinates, layers, package terminals
and copper reference resistivity. The solver checks thickness, same-face package overlap, active cells
and barrel dimensions but cannot prove geometry or ownership equivalence.

Each row of drives is a balanced terminal current vector in model order.
The second moment weighs these rows, including DC and cross terms. For
one unit drive, the entry is the squared requested RMS current.

```python
from haslam.stage.contact_closure import contact_point, fixed_drive
from haslam.stage.operating_limits import boundary

def evaluate(amps):
    result = fixed_drive(
        scene, stack, [[1., -1.]], [[amps**2]], owners,
        specific=contact_resistivity, lead_ohm=lead_resistance,
        board_fraction=interface_share,
    )
    return contact_point(result, rise_budget_K, span_limits_A)

scan = boundary(evaluate, lower_A, upper_A, requested_A, resolution_A)
```

Supply the package reference for each physical land in owners and a positive
RMS screen for every (via ID, start layer, end layer) in span_limits_A.
Use Stage 08 units for specific contact resistivity. Sweep uncertain contact
and cooling parameters separately. Report the limiting span, current at the
request, thermal margins and bracket across independent mesh refinements.
A search ceiling, a missing interval or a failed closure gives no maximum.

## Accounting

Register Samples as the signed callback at reference temperature. On every
iteration respond(ratios) returns arrays of reference watts at the **new**
currents in the original sample order and the independently computed hot
terminal power. Use the containing thermal cell for both lookup and deposition.
For each uniform span of reference resistance R, both reference halves must
carry the same I²R/2. The series resistance is R times the average of the two
end ratios. Multiply each half by its local ratio when depositing heat.
Fixed interface heat goes to foil and junction in the specified proportions.
All lead heat goes to the owning package. Check terminal work, deposited
watts, field convergence and heat rejection. Frozen sharing is diagnostic only.

## Regression and limits

Run pytest on haslam/tests/test_stage_contact_closure.py with the Stage 08
modules on the stage package path. The signed stack cases skip without them.
The synthetic two-via test deliberately places a load near a screening
threshold. Reversing the thermal gradient shifts current in the opposite
direction. A small change in peak temperature can conceal an RMS violation.
The 10 K via screen and the board rise budget are separate checks.

Retain verified=false. This is a subsystem estimate. The direct calculation
rebuilds the DC conductance matrix for each field. It holds the drive moment
fixed and does not recompute converter ripple, sharing across other networks,
frequency-dependent conductor loss or cooling. Require independent electrical,
package, fabrication and environmental checks before proposing a board rating.

## Half-barrel compatibility

Use an unheated reference mesh. Stage 08 at 50586c91 stores separate
half_ohm values. Reprice both halves, sum for the conductance solve and
remove each local factor before thermal deposition. The older 64fa3ccd
callback needs the span average removed instead. Never feed an already
priced mesh into this loop or add the same rail to Stage 12 rail_feedback.
The two solvers are alternative checks of the same dissipated power.
