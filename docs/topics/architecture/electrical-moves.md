# Ranking local power-stage edits

This experiment is opt-in. The normal synthesis command keeps its proposal order.
Use the stage feedback adapter only with a verified incumbent and its original
project, complete cell membership, operating facts and approach constraints.

## Fixed switching excitation

```python
from haslam.stage import adjoint
from haslam.stage.electrical_moves import LoopScreen, calibrated_loss, fit_scales

w = adjoint.window(path, cell_id, intent=facts, pitch=pitch_mm)
base = adjoint.analyse(w, adjoint.OBJECTIVES)
screen = LoopScreen(w, base)
c = screen.pixel(layer_name, x_mm, y_mm)
edits = {c: w.m.nets.index(net_name)}
estimate = screen.score(edits)
if estimate.valid:
    solved = adjoint.toggle(w, list(edits), base)
```

Use -1 for removal. The mesh origin is a pixel corner in board mm, with y
increasing down the board. Indices are layer, row, column. Read the actual
pitch and layer names from the screen. A prediction reports the signed
change, units, added and removed footprint area, confidence and reasons.
Use the toggle check only for real toggles with unique coordinates. It does
not run a PCB refill. No-op edits should be omitted. Unknowns, bridges
between islands, possible cuts and mixed attachments require direct validation.
Pass non-raster changes such as moved terminals in the changed argument.
The model cannot see those in the label array alone.

Fit separate median ratios with fit_scales(samples, floor_W), using development
triples of add or remove, predicted watts and solved watts. Freeze both factors
before ranking other boards with calibrated_loss(screen, edits, scales).
The floor excludes near-zero predicted denominators. Calibration of combined
loop loss does not calibrate R, L or C. Reuse only across comparable pitch,
stack, excitation and edit regimes. Several adjacent additions can interact.
Treat changes below solver and discretization resolution as ties.

## DC and physical verification

For existing sheet conductances at fixed injection, the first variation
is minus local dissipated power times fractional conductance change.
sheet_change accepts element arrays and optionally a two-terminal current
for a voltage estimate. Keep barrel energy and moving sources out.
The neck planner integrates solved film power on each eligible straight
segment. It estimates the gain from a parallel strip with fractional area f
as P f / (1 + f). Area excludes existing same-net copper. DRC clipping,
other pours, zone end caps, bends and redistribution can change this result.

With tools/research/elastic on the Python path, use the following adapter.

```python
from functools import partial
from haslam.physics.feeds import pad_currents
from stage_electrical import necks, loop_order, perturbations
from stage_feedback import refine

plan = pad_currents(full, facts)
planner = partial(necks, checks=checks, injection=plan, policy="sensitivity")
selected = refine(pair, full, facts, cells, checks, heat, directory, limit,
                  aim=aim, expired=expired, planner=planner)
```

Other policies are loss, distance to exit and uniform with an explicit seed.
For a single switching window bind loop_order with checks, injection, facts,
scales and pitch. Set floor_W to the calibrated noise floor (default 1 nW).
Resolved improvements come first, then unscored or unresolved edits in DC
order, then resolved regressions. A tie carries no claim of zero loss. For direct trials bind perturbations with checks and step_mm. This
offers short shifts, quarter turns, off-pad return vias and exit relaunches.
The existing landing must still work after a shift. A relaunch may reroute.
A missing window or failed planner retains the incumbent. Each accepted
change discards the old proposal list. Keep the default geometry, refill,
connectivity, exit, assembly, stress, coupled heat and fine confirmation
gates. Repeat electrical checks at matched finer resolution before handoff.

Loop, board-plan DC, terminal stress and coupled thermal quantities have
different scopes. Never add these losses together. Isolated stages cannot
certify whole-board temperatures, EMI or conversion efficiency.


For passive DC elements at fixed current injections, sheet_bounds returns
lower and upper changes in watts. With fractional conductance change f and
original element dissipation P, sum -Pf for the lower bound and -Pf/(1+f)
for the upper bound. Both permit mixed signs provided every f exceeds -1.
The upper endpoint approximates a widening under fixed strip flow. Neither
endpoint bounds a reroute, displaced plane, moving source or new connection.

## Protecting neighboring copper

To compare neck shapes, bind the optional planner with policy="protected"
or policy="local2d". The original policy is unchanged. For example, with
the same checks and injection objects used above, use

```python
planner = partial(necks, checks=checks, injection=plan,
                  policy="protected", margin_mm=0.025)
```

Both policies form candidate pours at 1.6, 2.25, 3 and 4 times the track
width. The scale is an upper bound on envelope width. Each candidate is
clipped to leave the larger of the two net clearances plus the extra
margin around other copper on its layer. Reject split or holed proposals
and preserve the centerline. Custom clearance rules, local pad overrides,
minimum feature handling and interactions between zones require a KiCad
refill and DRC. This screen cannot replace them.

The protected policy estimates the ratio of resistances by summing inverse
widths at sixteen longitudinal stations, assuming approximately uniform
current across each connected transverse cut. The local2d policy uses a
small finite-volume sheet solve, with ideal contacts across both ends,
fixed total current, insulated sides, and eight pixels per original track
width. It falls back to the series estimate on a missing centerline or a
crop beyond its budget. Both estimates multiply the relative reduction
by measured local power. End effects outside the cropped segment,
nonuniform current at its terminals and other layers can change the result.
No prediction here certifies a layout.

For a profiled request the feedback adapter checks the actual refilled
unions of pads, via lands, tracks and pours against the incumbent, across
all layers. It vetoes removal above one square micrometre per foreign
net and layer, even when the same net gains area elsewhere. This is a
conservative geometric retention policy. It neither identifies all
electrical changes nor allows any exception to connectivity checks.
The recorded foreign_losses list gives affected layers, nets and areas
in square millimetres. A larger margin can be tried as a separate proposal
from the verified incumbent, with its own budget. Preserving a plane can
leave little opportunity for improvement. Evaluate the retained gain in
the full model, including independent loop and thermal checks.

Run the synthetic calibration with the research adapter directory and the
package on PYTHONPATH.

```bash
python tools/research/elastic/neck_benchmark.py > benchmark.csv
python -m pytest -q haslam/tests/test_stage_neck_profile.py
```

The benchmark fixes a unit-width, eight-unit-long strip and varies both
edges independently in eight sections. Columns contain fractional savings
from mean area, inverse width, two finite-volume grids and the independent
triangular sheet model. All use full-width ideal contacts at each end.
Do not extrapolate synthetic errors to moving terminals or board-level
performance.

If a post-refill loss is detected and another iteration remains, the
adapter can retry the same track, net, stress and envelope with an extra
margin of 0.10 mm. It replans from the incumbent and skips equivalent
shapes. The larger margin costs one more trial, preserves all validation
gates and cannot trigger another margin increase.

## Paired copper and independent stress

The optional `stage_neighbor.screened` planner takes the same pair, cells,
checks and injection as protected neck generation. Bind checks and injection
in the planner passed to refine. It ranks only within the first four slots,
separates simultaneous DC from each independent output or phase stress, and
retains the original order among unresolved previews in each scope.
The key is signed loss change plus the two mesh deltas in watts. The preview
approximates clearance around solid features and more highly prioritized
copper. Unpriced neighbors have no loss estimate. Keep the original first
protected proposal available in a separate arm when comparing search orders.

Actual refill can remove distant islands or change boundaries even when the
preview sees no loss. Preserve the post-refill displacement veto. Repeat
access, geometry, DRC, return, loop, package and host checks before promotion.
A clearance retry at 0.10 mm can still remove the same copper as 0.025 mm.
The independent direct footprint edit now dispatches as `direct_pose` with
uuid and pose fields. Reserve `pose` for the separate placement rebuild.

### Reproduce a paired benchmark

Use Stage 08 copper_pair and stage_pair_bench at 698d86df in a disposable
checkout with this module on the same package path. The proposal uses SLSQP
to minimize the maximum ratio of new to equal-width loss for every driven
rail and state. The measured guard also checks each rail's drop and rise,
the simultaneous temperature rise and the worst state's total loss change.
The equal parent must be feasible. This experiment requires a reserved,
unobstructed two-rail corridor. It cannot authorize cutting arbitrary copper.

In a copy of the Stage 08 bench, import balanced from haslam.stage.neighbor.
Add these entries to the dispatch dictionary inside run.

```python
"balance": lambda: balanced(c),
"ports": lambda: balanced(c, protect_ports=True),
"half": lambda: .5 * (balanced(c) + c.total / 2),
"refined": lambda: balanced(fixture(seed, .16, 7, spacing)),
```

For the complementary-flow fixture, insert the following immediately after
the original random a,b draw inside the rail loop. Preserve that draw and
the original signed terminal construction for reproducibility.

```python
if seed >= 100:
    dominant = rng.uniform(1., 3.5, 2)
    minor = rng.uniform(.02, .4, 2)
    a, b = np.stack([dominant, minor] if j == 0 else [minor, dominant], axis=1)
```

Run from the elastic tools directory with KiCad and the project environment.
Use fresh output directories. Compare only results from the same fixture,
contacts, state order, materials, loads, cooling, geometry checks and meshes.
The metrics files alone cannot establish these preconditions.

```bash
python paired.py short --spacing 5 --seeds 0 1 2 41 62 73 84 95 --methods equal straight shape guarded balance ports
python paired.py long --spacing 10 --seeds {101..112} --methods equal shape balance ports half refined
python stage_neighbor_bench.py long --limit 10 --seeds {101..112}
```

The screening limits of 10 K are experimental. The two electrical pitches
are 0.25 and 0.125 mm with thermal pitches 0.35 and 0.175 mm. On seeds 105
through 112 the first choice was balance. Shape superseded it on five after
both grids resolved the advantage. Shape failed to converge on 106. All
four held-out short cases retained equal. The portfolio pays for both
refills. Use balance alone for a single complementary-flow trial.

### Heat attribution

With Stage 04 Scene at f72e86bf, call haslam.stage.neighbor.peak_change on
matched scenes after refill. Use a fixed board grid, boundary conditions,
package contacts and excitation. Solve the new thermal network with the old
cold power field, then price the new minus old power field with that
network's peak-temperature adjoint. The derivative includes copper's
temperature coefficient relative to 20 C. A tied peak uses mean weights.
The split is diagnostic and can be misleading when the active peak moves.
Always solve the new scene with redistributed power, check convergence and
energy balance, and compare both meshes before acting on a prediction.

## Contact films and affected-path retries

Use `haslam.stage.film_sheet.FilmSheet` for a single connected copper
polygon including its pad lands. Supply one unique physical identity for
each landing. The solver clips linear triangle basis functions to each pad
and integrates them to form lumped conductances in siemens. A lumped
conductance equals the basis area divided by specific contact resistance.
The lateral sheet uses bulk copper conductivity at reference temperature.

```python
from shapely.geometry import box
from haslam.stage.film_sheet import FilmSheet, share_current

pads = {"left": box(0, 0, 1, 1), "right": box(5, 0, 6, 1),
        "return": box(2.5, 0, 3.5, 1)}
sheet = FilmSheet(box(0, 0, 6, 1), pads, thickness_mm=.035, pitch_mm=.125)
groups = {"left": "out", "right": "out", "return": "gnd"}
leads = {"left": .001, "right": 0., "return": 0.}
result, = share_current(sheet, groups, leads, [{"out": 3., "gnd": -3.}], rho=.0001)
```

Here the group labels represent the two ends of a test conductor. Specify
the package connections explicitly. Never join separate pads based on
number alone. The model solves a reciprocal multiport response and minimizes
dissipation over land currents constrained by group totals. Recheck the
result with an independent current-driven sheet solve. The sheet result
includes film dissipation. Total also includes the series leads. Compare
terminal_changes only under matched fixed land currents. When currents
redistribute compare equivalent package endpoints instead.

The resistance values are hypothetical. No barrel, package heat, switching,
nonlinear joint or temperature feedback model is included. Review both the
point maximum and the highest RMS over 0.25 square millimetres, which may
combine disconnected areas. Record peak triangle area and aspect ratio.
Extreme aspect ratios can make point maxima unstable. Retain unresolved
capacity until local current limits and mesh convergence are supported.

### Reproduce the comparisons

Use an isolated copy of Stage 08 fd5f3748 with this branch's neighbor and
contact_sheet modules, the kit Python environment and KiCad. Add the
following entries to stage_pair_bench's method dictionary after importing
balanced from haslam.stage.neighbor. Each uses the same physical parent.

```python
"j103": lambda: balanced(c),
"state": lambda: balanced(c, state_drop=True),
"ports": lambda: balanced(c, protect_ports=True),
```

Run from tools/research/elastic. For complementary.py use a second copy
that replaces the two branch currents after the original random draw with
the dominant/minor draw in the earlier section. Keep the signed row and
terminal construction unchanged. Use new output directories on each run.

```bash
python opposed.py state --spacing 10 --topology opposed --seeds {119..130} --methods equal j103 state ports
python complementary.py coupled --spacing 10 --seeds {201..208} --methods equal j103 state ports
python stage_contact_bench.py state/{119..130}-{equal,state} coupled/{201..208}-{equal,state}
python stage_contact_bench.py --refine state/{120,123,130}-{equal,state}
```

Match signed terminals, contacts and thermal pitches through Stage 08
compare_records. Run neighbor.audit on matched_rows with both screening
limits at 10 K. Reprice the actual fills with contact resistivities of
0.00001, 0.0001 and 0.001 ohm mm². For each rail, state, pitch and film
compare the two terminal_mV dictionaries with terminal_changes and the
same signed loads. Reject changed identities and unmeasured states. The
state objective bounds each active pair by its own rail and state's prior
maximum. This can trade away margin on a lighter branch. Check every
individual drop before considering a change when limits are unknown.

For the explicit package scenario use the first rail of each coupled
equal and state fixture. Feed the outer two lands from a common 3 A
terminal and sink through the middle land. Set only the left lead to
0, 0.001 or 0.003 ohm. At pitches 0.16 and 0.125 mm compare share_current
against a sweep of left currents from zero through 3 A in 0.1 A increments,
including lead loss. This scenario changes the excitation of the fixture.

### Retry protocol

When a protected profile displaces copper, attach_retry publishes
obligations as net names, affected_paths as independent screen identities
and retry_profile as a normal four-item move carrying recheck_paths.
Consume the latter only from the original parent. After a new refill,
displacement check, DRC, access verification and electrical remeasurement,
check_retry requires unchanged coverage and stress injections, and rejects
any affected loss, drop or rise regression above numerical roundoff.
Unpriced paths remain pending. A discharged retry still requires normal
comparison, independent fine confirmation and host veto. No production
default changes.

### Integrating Stage 08 contact results

Use Stage 08 ContactSheet at 727fc44c for its consistent quadratic contact
integration and deposition interface. Stage 03 film_sheet is an independent
lumped cross-check with nested refinement and a multiport sharing solve.
Both use RHO_CU_OHM_MM. Group only on explicit package evidence.

Call neighbor.audit with contact_rms=(old, new). Each dictionary uses the
same (pitch_mm, state) keys as the rail samples. Each value is a dictionary
from unique physical pad ID to RMS interface current density in A/mm²,
across both rails. Obtain this from FilmSheet's rms_contact_A_mm2 or zip
the explicit ordered IDs with the corresponding ContactSheet RMS row.
Use matching contact and load scenarios, and the same electrical pitch as
the rail sample. Check every scenario independently. The result records
signed per-contact changes and flags any individual increase. None means
no evidence. Never equate sheet RMS over a window to vertical contact RMS.
