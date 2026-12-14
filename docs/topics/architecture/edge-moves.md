# Switching-loop move review

Stage 03 opt-in experiments. No production ranking or acceptance changes.

## Two different questions

Use `haslam.stage.edge_moves.EdgeScreen(window, analysis)` with one fresh
`adjoint.analyse(window, adjoint.OBJECTIVES)` snapshot. For a small raster
change call `screen.score(edits, cost, changed=...)`. Report all changed
contacts, vias, sources and exits in `changed`. Unresolved or unsupported
changes require direct evaluation. Keep a no-edit control. In the research
adapter `stage_electrical.loop_order`, pass `scales=None, edge_cost=cost`
to order neck proposals using this estimate. Omit edge_cost for the original
calibrated loss ordering. R and L here are uncalibrated first variations.
Large pours, components and transitions need a new solve.

On two physical candidates, verify membership, locked items, DRC, opens,
native refill, port access, ordered sinks and manufacturing permissions.
Freeze intent, winding current and terminal identities. Rebuild both windows
independently. The caller owns the external source and sink contracts.
The comparison checks electrical loads at each frequency, stack, mesh,
terminal names and switch excitation. An open window invalidates the pair.
When a clipped return is suspected, enlarge both margins equally and
repeat. Confirm containment and stability against a further expansion.

```python
from haslam.stage import adjoint
from haslam.stage.edge_moves import EdgeCost, compare_refills, across_meshes

def review(paths, cell, facts, swing_V, fractions, pitches, floor_W):
    corners = [EdgeCost(swing_V, cap, loop) for cap, loop in fractions]
    rows = []
    for pitch in pitches:
        windows = [adjoint.window(str(p), cell, intent=facts, pitch=pitch,
                                  margin_scale=1, nsub=1) for p in paths]
        rows.append(compare_refills(*windows, corners=corners, floor_W=floor_W))
    return rows, across_meshes(rows, floor_W=floor_W)
```

Pass control then candidate. Use strictly decreasing actual pitch and a
fixed pair. The last drift is a resolution diagnostic, without an error
guarantee. Preserve alternatives for unresolved comparisons. Recheck nsub,
stack, simultaneous thermal loads and electrical constraints independently.
A tiny apparent gain cannot excuse a connectivity or voltage violation.

## Accounting

Each signed term is candidate minus control. The resistive term uses
I² D(1−D) ΔR at switching frequency. The inductive term uses
½ Ipk² f ΔL at the edge band times the declared unrecovered fraction.
The capacitive term uses f V² ΔC times a separate unrecovered fraction,
assuming one complete hard charge and discharge per period with all other
conductors AC quiet. C is the window Maxwell self capacitance of the switch
node. It excludes device capacitance and any moving common-mode drive.
Specify actual swing and energy recovery assumptions. Test the endpoints
of every admissible interval. Correlated L and C energy exchange can make
the full sum pessimistic. Never add these terms to an existing DC, periodic
supply, package or thermal ledger. Stage 12's supply partition separately
treats current sharing, capacitor ESR and mutual inductance.

For a stress diagnostic, `edge_peak` solves a single damped mode driven by a
linear current fall. The normalized step response rises to its first peak or
the end of the ramp. The first stationary point of the free decay suffices
thereafter. Supply total effective R, L and C including package inductance,
voltage-dependent device capacitance at the relevant bias and edge damping.
R at the switching frequency alone is insufficient. Check frequency validity,
nonlinear clamps and additional modes separately. No inferred device ratings.

## Finite capacitance change

The layered electrostatic operator P is translation invariant and even in
each lateral coordinate. Origin impulses give the layer kernels. At unit
switch voltage the maximum of 2vᵀq − qᵀPq equals C. Freeze distant charges,
eliminate the unchanged nearby metal S and use the Schur complement
K = P_EE − P_ES inv(P_SS) P_SE for all toggled cells E together.
For removed R with original charges q and added A with voltage residual d,
the change is

    −qᵀ K_RR q + (d + K_AR q)ᵀ inv(K_AA) (d + K_AR q).

All inverses are positive definite solves. The frozen-charge optimum is a
lower estimate of the signed change in exact arithmetic on the same mesh.
Increasing the nested relaxation region raises this estimate. This gives
no upper bound on error. Default radius two cells includes all layers,
with a 256-site limit. Use a larger radius for a second check or solve
directly. Setup requires one impulse per layer and stores a dense table
per layer pair. A patch with n sites uses O(n³) time and O(n²) memory.

Run `python -m pytest -q haslam/tests/test_stage_edge_moves.py` under the
kit environment. For empirical calibration compare to `adjoint.toggle`
on disjoint projects, including simultaneous additions and removals.
Report sum of absolute errors divided by sum of absolute solved changes,
sign errors, setup and query time separately. Perturbed pixels are numerical
experiments. Only refilled alternatives can support physical decisions.

## Paired supply and return inductance

For each physical refill, use Stage 08's `copper_shield.port_rl` once on the
independent drive columns. `loop_matrix` accepts the implementation as an
argument. It does not require a peer at import time. The exact ordered UUID
pairs come from `refill_ports.supply_table`. Register all relevant pad
terminals on a fresh unloaded BoardMesh before extraction. Refuse missing
contacts, topology discrepancies, shortcut bridges, and mesh coarsening.

```python
from haslam.stage import copper_shield, loop_matrix, loop_pose

def board_terms(bm, model, names, frequency_Hz):
    # names maps each physical pad UUID to a unique REF.NUM on this refill.
    if not bm.topology or any(bm.topology[k] for k in ("splits", "joins", "unresolved")):
        raise ValueError("unresolved board topology")
    columns = [pair for pair in model["patterns"] if pair is not None]
    drives = [tuple(tuple(bm.pad(names[t]) for t in p) for p in pair)
              for pair in columns]
    result = loop_matrix.extract(bm.m, drives, frequency_Hz,
                                 port_rl=copper_shield.port_rl,
                                 drive_basis=loop_pose.drive_basis)
    return result, loop_matrix.supply_H(result, model, names)
```

One column injects +1 A at the feed source, −1 A at its sink, +1 A
at the return sink end and −1 A at the return source end. All columns
require the same two separate conductor islands. Check polarity against
the actual winding and bypass paths. A pulse-only table explicitly omits
the winding. The adapter inserts a zero row and column for that convention
only. No physical claim about the omitted path follows.

With signed terminal drive matrix D, factor D = B T using a pivoted QR
subset of original drives and a checked reconstruction. Solve the small
basis on the original mesh, then form Tᵀ R T and Tᵀ L T. This preserves
mutual impedance even for redundant paths. Stage 01 supplies drive_basis. Omit this argument to compare
all drives on the same geometry. Do not invert the possibly singular
copper matrix as if it were a set of independent series elements.

The field result includes in-plane paths and modeled vias. Use the board
matrix once alongside separately specified external inductance. Remove
any vertical-only approximation. Never add field R to existing sheet R.
Recheck frequency variation before adopting a constant L in a periodic
model. Supply inductance, package, effective biased capacitance, return
paths, switching waveform and damping need independent evidence. Each
frequency sample alone is insufficient to establish broadband passivity
or bound a transient. Keep Stage 07 impedance peaks, Stage 12 finite-edge
ripple, Stage 04 hot checks and DC feasibility as independent tests.

## Simultaneous switching on a shared bank

Call `loop_matrix.simultaneous(field, series, load_A)` on the entire
cross-coupled field matrix. Order columns by sink and then source.
Repeat each source and its return in the same order for every sink.
Each source has one external series (R, L, C) entry in SI units with
None for absent C. Give each sink a complex RMS phasor at the extraction
frequency. Both the phase and the physical return path matter.

For N sources and M sinks, solve the N source currents with their total
fixed to the sum of the sink loads. Carry each additional sink current
on a difference of paths from the first source. This eliminates redundant
paths without splitting a shared component into independent copies. Check
every remaining path voltage and complex power. Report branch RMS phasors,
sink voltages, copper loss and external dissipation separately. Retain
cross terms for coherent drives. Independent quadrature addition assumes
uncorrelated phases. With two loads of fixed amplitude the largest possible
current in one branch is the sum of the two individual response magnitudes.
Different branches can attain this bound at different phases.

This is a single-tone diagnostic. Use independently extracted operators
at each frequency, specified drive spectra and actual component ratings
for a design review. A single-tone phase maximum is not a time-domain
peak or a complete switching waveform.
