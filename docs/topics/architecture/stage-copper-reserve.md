# Adding copper around a routed DC path

Use `haslam.stage.copper_reserve` on disposable copies after routing. This
experimental generator has no effect on the default router. Keep the original
candidate in the search. The room and exclusion masks are in board mm.
Obtain explicit exit corridors, approach widths and any sensitive coupling
regions from the host. The module cannot infer them or interpret custom rules.

```python
from haslam.stage import copper_reserve as cr
from haslam.route.critical_recheck import fills_of
from haslam.route.critical_write import append_items

fills = fills_of(str(source))
r = cr.reserve(
    board,
    fills,
    net,
    layer,
    room=room,
    protected=exclusions,
    minimum=min_pour_width_mm,
    guard_mm=roundoff_margin_mm,
)
control = source
solve = cr.sheet_field(board, fills, r, signed_drives, cell_mm=r.minimum / 2)
for k, shape in cr.proposals(board, r, solve, pitches=(0.65, 0.24), step=r.minimum):
    # Supply a fresh destination with matching project and rule sidecars.
    trial = new_trial_path(control, k)
    append_items(control, trial, zones=r.zones(shape))
    gain, drift, detail = cr.audit(fills, fills_of(str(trial)), net, layer)
    if gain > 0 and drift <= 1e-6:
        queue_for_full_host_audit(trial, detail)
```

The two host functions above are placeholders. Reject exceptions and preserve
the control. Preserve existing priorities by default. For an additional alternative
`lowest_priority` can copy an unoccupied priority-zero control. If zero
is occupied, the function now refuses to translate priorities unless the
caller passes `editable` containing every affected generator-owned UUID.
Never include protected source zones. Even unchanged fills can fail host
integrity if a source priority changes. Recheck the original input against
the final file with the host's integrity and stage audits.
After insertion, compare unioned fill per net per layer. Charge every removed
piece, including old target copper, plus every addition outside the objective.
The example tolerance is a numerical area tolerance in square mm. Always check
connectivity independently, including small changes below that tolerance.

## How the ranking works

Roll nested disks along eligible straight tracks. Each disk overlaps its anchor
track and grows until blocked by the reserved boundary. Connect adjacent disks
only if the convex hull fits. Open the union with a manufacturing disk. This
heuristic can miss a path across a bay or around a corner. It has no area quota.

Use one balanced pin-current dictionary in A per state. The built-in screen
assumes ideal pads. For finite contacts supply a callback returning total losses
by state in W, node count (scalar for a shared mesh or one count per state),
active-layer foil centroids in mm and a samples-by-states array of local W.
Keep terminal identity and state weights fixed. Exclude interface, barrel and
lead heating from the spatial foil packets. Count each heat source once in
the eventual board solve.

Solve both the control and full expansion at each decreasing pitch. Reject
stalled node counts. Rank ribbons by uncovered foil loss in the expanded
solution relative to the observed spread in savings for each state. Stop when
uncovered power is within that spread or no ribbon captures more. Smaller
prefixes let the host recover from nonlocal refill changes. This estimate
cannot bound the loss after removing a parallel path. Re-solve each surviving
refill under every load, including unchanged rails. Compare mesh convergence,
DRC, assembly, exits, via capacity, actual wetted contacts, return path, loop
and coupled package temperatures before selection. Unknown inputs stay open.

## Finite contact diagnostics

The experimental contact solver reconstructs the boundary from triangles,
checks one-to-one hole overlap and rejects excessive symmetric difference.
If clipping fails those checks or edge conformity, it retries in micrometres
and returns to mm before assembly. This reduces the coordinate rounding
interval by 1000 at unchanged physical pitch. It supplies no independent
refinement or evidence for wetting. A disappearing hole remains a failure.
The shared DC clipper and host defaults are unchanged.

Run from a configured kit checkout with
`python -m pytest -q haslam/tests/test_stage_copper*.py haslam/tests/test_stage_contact*.py haslam/tests/test_stage_feedback.py`.

## Additional geometry alternatives

* `fronts(board, r)` yields increasing radii in mm and clipped polygons. A doubling schedule samples the available space through the complete connected reserve. Save and re-evaluate each result from the original control. Do not stop at a local plateau before testing the full extent. Offsets can reach a new path after a gap.
* `complements(board, r, anchor, gap_mm=..., step=...)` takes one previously verified polygon on the untouched control. It searches for a second zone beyond each side of its bounding box, using either tangent ribbons or connected space. Write each returned shape on a fresh control. It already includes the anchor. This avoids forcing growth through a region that disturbed a remote fill. It does not guarantee an unchanged refill.
* `reinforcements(board, r, step=..., margin=...)` returns track tuples for `critical_write.append_items`. Use when a zone perturbs a neighbor. It samples normal offsets inside each original unlocked straight trace. The widest available disk selects a center, then the entire chord's distance to the reserved boundary sets its width. Adjacent similar chords can merge after rechecking clearance. The numerical inset also sets lateral sample spacing. Check memory on wide traces with fine sampling. A first diagnostic can use the minimum width for step and the board's positive geometric error for margin. Preserve original tracks and locked geometry. Reject touched exits, unexpected acute geometry, slivers, or fabrication violations. Overlapping tracks may be expensive to edit.
* For track candidates measure actual new metal using the union of tracks, pads, vias and fills. Zone-only gain will be zero. Give each new track a stable unique UUID. `without_dangling` can remove **only** flagged generated runs joined by shared endpoints. Supply the generated tuples and parsed KiCad report. Rebuild from scratch and rerun all checks. An original flagged UUID blocks automatic pruning.

## Load sharing and physical resolution

Use two finite-contact models of the actual refills with the same ordered pad
identities, interface masks, group assignments, lead resistances, operating
conditions and barrel assumptions. Drive rows are signed balanced currents
in amperes. For a fixed total output, each row can send all current to one
possible load. Convex combinations then represent shared loads. Do not mix
physically incompatible operating conditions.

```python
from itertools import islice
from haslam.stage.contact_envelope import compare

levels = compare(
    old,
    new,
    drives_A,
    specific=interface_ohm_mm2,
    groups=package_indices,
    leads=lead_ohm,
    tolerance_W=1e-8,
    max_splits=1024,
)
for check in islice(levels, 3):
    print(check.nodes, check.saving, check.spread_W, check.resolved_gain)
```

For drive matrix D and terminal voltage rows V the symmetric response
is V Dᵀ. Reciprocity and diagonal power are checked. Let Q be the old
response minus the new response. The saving at shares x is xᵀQx. Products
of shares are nonnegative and sum to one, so the minimum entry bounds
the result below. A vertex gives a feasible upper estimate of the minimum.
Bisect the edge with the lowest mixed coefficient in the least favorable
remaining simplex. The reported interval is subject to floating-point
precision. A work limit leaves the remaining interval visible. Inspect its
width and the witness. This does not assume the least favorable mix is
an endpoint or that Q is positive semidefinite.

`refined()` subdivides each already conforming triangle into four. This keeps
the boundary approximation and increases physical resolution even if the
initial grid request hit the clipper budget. Each level roughly quadruples
triangle count. Bound iteration according to available memory. Use the
largest absolute entry change in Q as a bound on the difference between
the two discrete predictions over all mixtures. A resolved gain exceeds
this observed change. Compare **adjacent candidates** as well as the
baseline, especially near saturation. The test cannot bound error in the
continuum limit or in the boundary itself. Preserve the incumbent when
the increment is unresolved. Check local current, package and return
constraints independently.

For periodic covariance, apply each signed square-root row to D and solve
the resulting currents together. Sum the tagged powers once. Recompute
current division after changing any impedance. Convex load sharing alone
does not model frequency-dependent source or bypass behavior.

## Synthetic replay

With kit Python, KiCad 10 and a new destination directory, run
`python tools/research/elastic/stage_refine_bench.py DEST --seed 0`.
The runner exercises seven synthetic families, checks the control and
candidate with KiCad and compares a trace alternative and a full-area
alternative to the same original. The finite contact experiments use a
50 µm wetting inset, 35 µm copper and 5e-5 Ω mm² interface resistivity.
These assumptions serve the synthetic coupons only. Inspect the emitted
JSON lines for rejections, removed tracks and all three mesh comparisons.

## Signed plated heat transfer

Use `solve(..., signed=callback)` on the ordered unit-current patterns of
a fixed contact model. The callback receives `kind, layer, key, xy_mm, F`.
The factors have shape (samples, components, patterns). Foil uses two
gradient components. Film voltage drops, signed barrel currents and lead
currents each have one component. Each is scaled by its energy coefficient.
Unlike independent power columns these factors retain the cross terms.

```python
from haslam.stage.contact_envelope import heat

packets = []
z = model.solve(
    unit_drives,
    specific,
    groups=groups,
    lead_ohm=leads,
    signed=lambda *event: packets.append(event),
)
for kind, layer, key, xy_mm, factors in packets:
    watts = heat(factors, total_A2)
    assign_once(kind, layer, key, xy_mm, watts)
```

The host supplies `assign_once` and the physical evidence. Use the full
uncentered moment for this exact terminal model in the same pattern order.
The total over packets must match the contraction of the reciprocal response
with that moment. Do not superpose the earlier ideal-pad map. Keep external
port loss and local capacitor ESR separate. Foil goes to its layer. Each
barrel span supplies its two local losses (equal at uniform temperature). Attach leads to the
identified package only (no xy). Split each interface once between package
and copper using an explicit thermal hypothesis. Preserve the face and
physical UUID until the package mapping is checked. Discard the packets
on any solver failure. Rebuild all factors and network moments after
changing geometry, plating, contacts, wetting, leads or package grouping.
The diagnostic supplies no evidence for an assumed wetting mask.

### Prescribed via temperature

Barrel.half_mean_C is an optional pair of mean copper temperatures in
start-to-end order (default 20 °C each). Each half uses its own linear
copper resistivity. The two resistances add in series in the nodal solve.
Each end gets I² times its own resistance, with the same signed current
and unchanged span key. The signed callback uses I times the square root
of that local resistance. Unequal half temperatures with the same average
change deposition even when the terminal solution is unchanged.

Use actual half-length means. For a linear axial profile with boundary
temperatures a and b these are (3a+b)/4 and (a+3b)/4. Rebuild the stack
and recompute current sharing. This option does not update foil properties
or solve temperature feedback. Avoid a second resistance correction on
these same spans. Assign interface heat separately.

### Compact reinforcement experiments

Run from the kit environment with a new destination for each trial.

```sh
python tools/research/elastic/stage_refine_bench.py run-a --seed 0 --compact
python tools/research/elastic/stage_refine_bench.py run-b --seed 0 --compact --density 2
```

The original track and zone controls remain available. Compact reuses
the track samples. Dense and tips independently sample clearance at a
fraction of minimum width. The default experiment uses four samples per
minimum width. All three try removing capsules within a 0.025 mm geometric
distance budget. These are experimental variables. There is no area cap.
Use compact_tracks with inset=0 for conservative containment only.

Start with a routed, unchanged source. Assign stable UUIDs only to new
segments. For an original dangling warning, dense withdraws a connected
run and tips withdraws just the reported segments. Rebuild on the source
until clean. Removing a tip can expose another end and require many
refills. Reject unknown UUIDs. After compacting the cleaned set, restore
incident supports on new dangling warnings, requiring progress on every
retry. Check final clearance, opens, slivers, assembly and all other nets.
For a target without zones include actual routed target metal explicitly
when comparing displacement. Preserve every foreign refill.

Use vs_track to compare the same current split on both refills. Keep the
minimum over the entire mixture simplex and inspect its mesh spread.
Subtracting separately minimized scores can hide a regression. Repeat at
other densities if needed. Finer sampling can change which run is removed.
Keep the verified incumbent whenever the comparison is inconclusive or
a required host check fails. The synthetic runner only evaluates isolated
sheet loss with assumed contacts. It confers no thermal or assembly credit.
