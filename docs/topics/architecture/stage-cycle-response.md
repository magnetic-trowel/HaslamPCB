# Balanced source response

For one verified, immutable refill, create a Cycle per mesh as in stage_cycle.py.
Keep the original output demand. A callback receives the exact local Scene at
the balanced input current, its thermal network and the derivatives of copper
heat, package power and package slopes with respect to input current. No
callback runs on a failed solve. Use only inside a single operating point.

```python
from haslam.stage import cycle_response, thermal_sensitivity

def observe(scene, network, derivative):
    fixed = thermal_sensitivity.sensitivity(scene, ref=ref, drill_mm=drill)
    extra = cycle_response.correction(scene, network, derivative,
                                      vin=op["V_in"], ref=ref, drill_mm=drill)
    sheet = fixed.copper_K_mm2 + extra.extra_sheet_K_mm2
    barrels = fixed.barrel_K + extra.extra_barrel_K
    results.append((sheet, barrels, extra.residual_slope_V))

result = basis.solve(plan, op, dev, observe=observe, tolerance_W=1e-9)
```

The fixed field comes from the optional thermal sensitivity implementation.
Use the same target, thickness, pitch, drill and mask for both terms. The
standalone tests need only the common base. A synthetic two-package fixture
in test_stage_cycle_response.py compares the extra term with the difference
between fresh balanced and fixed-current solves for both copper and barrels.
The private combination uses the sensitivity and opportunity modules with
Scene._network and Scene._steady shared. Keep solve_sources as the common
result summarizer. No planner hook or production routing changes are needed.

## Derivation and scope

At a fixed geometry let x include board and junction rises, A the thermal
conductance, D the diagonal of loss slopes and I input current. Let b include
ambient-adjusted power and boundary sources. Then (A − D)x = b. Evaluate
b' + D'x by centered changes of I at fixed x, including the duty, ripple and
switching terms. Solve the shifted system for x'. The derivative of input
power less load and losses is Vin − sum(b' + D'x + Dx'). Sink contributions
are constant. With target gradient w the extra adjoint right-hand side is
D times the all-ones vector scaled by (w·x') divided by that residual slope.
This includes the change in input current as cooling changes at fixed output.
Refuse nonpositive or nearly singular slopes and mode transitions. The sign
can be negative. At tied board peaks use the same equal-weight subgradient.

This tangent prices infinitesimal thermal conductance changes with fixed
electrical geometry. It cannot establish the benefit of a complete copper
pixel, a new conductive path or a mechanical drill. Refill, test access and
neighbors, rebuild the basis and solve the new layout. Recompute adjoints
even on identical geometry if the load, cooling, sources or target change.
A failed point cannot be replaced by the best supported operating point.

## Finite copper changes

Construct `Finite(scene, network, derivative, vin=op["V_in"])` inside the
observer. Call `copper(sites, ref=ref)` with one to eight empty substrate
indices (layer, row, column). Rebuild for each operating point and each mesh.
Use a short list from a signed sensitivity map. Evaluate the full field again
if the limiting junction changes.

For every edge touching the patch, compute the exact change of the harmonic
mean of the adjacent sheet conductances. Each changed edge contributes a
rank-one conductance matrix. A small Woodbury system using the shifted thermal
inverse gives the complete temperature change at fixed electrical sources,
including local resistivity feedback. It also updates the current tangent.
One further shifted solve corrects the residual from source curvature and
temperature-dependent resistance at the predicted current. Compare fixed_K,
linear_K and balanced_K. Positive values are estimated cooling. The last
two entries use a local operating-point expansion, so sensitivity increases
near a power fold. Reject singular balance, invalid samples or a change of
conduction region. This is an advisory thermal perturbation without electrical
rerouting, area clearance, manufacturing or mechanical checks. Confirm every
physical choice by fresh refill and independent electrical and thermal solves.

## Paired screening

```sh
python tools/research/elastic/stage_cycle.py control.json first --confirm --dense
python tools/research/elastic/stage_cycle.py trial.json second --confirm --dense
python tools/research/elastic/stage_cycle_compare.py first/cycle.json second/cycle.json
```

Use each synthesis document with its work directory and the same parent.
The schema 2 contract binds the board, rules, intent facts and boundary
currents. A declaration of required levels prevents an interrupted run from
looking complete. The comparator checks operating points, device assumptions,
actual pitches, limits, package and rail identities, both power balances and
widths. The nominal copper saving and worst thermal gain are separately
positive when the challenger improves. A sign reversal, tie or last refinement
change as large as the gain prevents shortlisting. This empirical test is not
a convergence proof. A shortlist only prioritizes a further host experiment.
Every result remains unverified. Keep the incumbent on unresolved comparisons.

The optional --loads flag probes generated demands only, at fractions 0.30,
0.60 and 0.95 under both boundaries. It preserves explicit demands and the
original point. These challenges may exceed actual device capabilities.
Check data quality before interpreting a result. Run --sweep separately to
explore winding resistance, selecting one common --scale for each comparison.
The two options together evaluate the Cartesian product as sensitivities.

The cycle model also recognizes an integrated high-side buck with a discrete
catch diode. The diode carries the freewheel current and dissipates the
difference between output and input mean current times forward voltage.
The switch conducts for the high-side interval. The resolved transition time
from the operating ledger takes precedence over the generic edge estimate.
Multiple distinct power pads or ambiguous contact geometry still need an
explicit current-sharing model.

For a routed, retained and independently checked host, winding_audit compares
signed winding terminal currents. package_probe replaces only modeled package
sources with the corresponding balanced sources and recouples temperature,
keeping the original board currents. Use the same assembly, cooling, source
and package parameters. This estimates the consequence of a package-load
discrepancy. It cannot establish simultaneous board operation or certify
capacity. A missing or mismatched sink allocation needs independent evidence.

Pass the host report, exact module and expected variant index to package_probe
as keyword arguments report, module and variant. Check host_evidence first.
A picker can release a stage after assigning a chosen index. An empty placed
list or a fallback cannot validate the challenger even if the final board has
no errors. The caller must verify file identity, actual refill and matching
source rules separately. Host connectivity does not establish load coverage.
