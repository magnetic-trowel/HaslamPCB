# Electrical screening for linked moves

Use this optional experiment to order a set of already eligible poses on a
common conductor. The default search is unchanged. Results are conditional
on the stated current paths, contact film and impedance assumptions.

## When to redirect the search

Run `port_cuts.screen(board, fills, net, patterns, cases)` on each affected
conductor. Patterns are ordered dictionaries of balanced ref.pin currents
for one unit drive per column. Use unique physical terminals. Cases follow
`port_moves.solve` with DC, the demanded RMS pulse spectrum, parallel source
impedances and fixed RMS phasors. Include every required load. A repeated
pad number with unspecified sharing is unsupported.

With perfect in-plane spreading, collapse parallel spans between two
islands. A bridge in this graph has a forced total signed current in each
unit pattern. If its coefficients for all free source branches agree, the
cut carries that coefficient times the pulse plus the fixed contributions.
Otherwise the calculation allows free redistribution and retains only DC
for that cut. By the triangle inequality the RMS of the sum cannot exceed
the sum of individual RMS capacities in a feasible solution. A positive
excess identifies a necessary capacity change under the model. Use the
span IDs to request a connection change. A zero excess gives no clearance.
Cycles, unresolved layers and unmodeled paths need separate review.

Reuse a rejection only for poses with identical island membership, barrel
geometry, drives and constraints. Changes to routing, layer, source, package
ties or refill can remove the bottleneck. Rebuild before deciding.

## Projecting simultaneous moves

Make one `joint_ports.JointBank(model, fixed, drives, specific=rho)` for
each independent Stage 08 ContactStack or ContactSheet. Each row is a
balanced unit excitation. Columns start with all fixed electrodes, then one
per mobile physical terminal. Model tags after the fixed prefix represent
alternative sites. Supply one active tag per mobile column, in order. Keep
source and return polarity consistent. Positive specific resistance uses
ohm mm². All fixed films are bonded, even if their specified current is zero.

For a single sheet, `masks={tag: polygon, ...}` replaces the entire alternative
set, including the incumbent. This permits overlapping alternatives across
different poses. A single pose cannot activate overlapping masks. Multiple
layers require premeshed disjoint alternatives. Check legality and contact
identity outside this solver. Do not use it for holes or changing foil.

The solver grounds one fixed contact. It stores the inverse restricted to
candidate vertices and the signed response at both ends of every barrel.
For each active film eliminate its terminal, add its distributed drive and
sum its zero-net shunt into D. With G the local inverse and V the potentials
before the shunts, solve (I + DG)J = DV. Subtract VᵀJ from the resistance
matrix and propagate the corrected injections to every monitored span.
This retains cross terms on common mesh vertices. Storage for G is quadratic
in the union of candidate vertices. The default cap is 2048 vertices. Split
large families or solve directly.

`prioritize(banks, poses, incumbent, cases, limits)` expects one site tuple
per bank per pose. Limits are positive RMS amperes by (bank ID, span key).
Review overloads before ordering on worst modeled sheet plus film watts.
External dissipation stays separate. Check both mesh sensitivity and omitted
harmonics near every ceiling. The first row may still be overloaded.

Wrap Stage 01's options callback with `ranked_options(experiments.options,
prepare, record)` and pass the result to `feedback.search(options_for=...)`.
The callback prepare receives the current pair and a map from option index
to proposal. Return banks, poses, cases and limits. Reserve None for the
incumbent. Include only comparable, eligible proposals with matched metal,
terminal mapping and load cases. Omit unmatched indices. Nonparticipating
slots and the original objects stay intact. If every alternative overloads
or the basis is unsupported, retain the original order. Record receives
in-memory diagnostics, including tuple keys. Rebuild on acceptance. Keep
the normal budget, reroute, exit access, fill loss, full assembly, KiCad,
neighbor, thermal and independent fine-grid checks.

## Reproduction

With Stage 08 contact_sheet and contact_stack available, run

```sh
python -m pytest -q haslam/tests/test_stage_joint_ports.py
python tools/research/elastic/stage_joint_probe.py --count 64 --ceiling .67
python tools/research/elastic/stage_joint_probe.py --count 64 --ceiling .67 --pitch .16
```

The probe compares nine assignments on each two-layer synthetic fixture
with independently reassembled meshes. The ceiling is illustrative.
Compare the best unconstrained pose with the additive estimate from two
single moves. A blocked row means all nine exceed at least one ceiling.
The second pitch checks sensitivity to spatial resolution.

With Stage 12 cycle_energy and cycle_supply installed, add `--films` to
compare three interface assumptions using exact periodic moments. This
mode reports the unconstrained sheet plus film optimum and peak current.
It uses opposing drives on independent copies of the stack. The pulse-only
experiment omits winding copper. `periodic` accepts either this explicit
convention or a full winding, remote, local basis. It applies states_A
once and verifies terminal energy. Keep external port and local ESR terms
separate. Replace corresponding sources before coupling heat to Stage 04.

Use Stage 01's combined feedback hooks for the paired test. With the
Stage 12 copper solver keep terminal_model and its signed DC sections.
Preserve the electrical-only via path in the empty mesh guard when
terminal_model is active and barrels exist. Keep the size cap and reject
empty thermal meshes. The standalone branch uses signed_dc. The
barrel_audit adapter selects the available interface.
