# Shared DC copper corridor

Use haslam.stage.copper_pair.Corridor for two parallel same-layer rails with
outer edge contacts, in a caller-reserved obstacle-free rectangle. Supply
sorted x knots starting at zero, height, common land depth, two lists of
non-touching x intervals, and two matrices of balanced amperes. Rows are
simultaneous states, columns follow pad order. Use mm throughout and
specify actual copper thickness. Include idle contacts explicitly.

The upper zone spans zero to w(x). The lower spans w(x) + gap to height.
A slope cap ensures Euclidean separation of at least clearance, even
between different x coordinates. Reserve rounding margin above the actual
fabrication rule and verify emitted geometry. The outer band plus minimum
width remains available to each rail. No total copper budget is used.

Each shape maps two conforming triangular meshes to the moving boundary.
Ideal land nodes are contracted. One grounded sparse factorization per
rail serves all states. For fixed injected currents, differentiating
K v = i gives dP = −vᵀ dK v. Differentiating a terminal voltage difference
uses a unit-current solution between its terminals in place of one v.
The implementation applies these identities to triangle area and gradient
changes. SLSQP minimizes an upper bound on all simultaneous sums of losses.
This is a local solution on the specified mesh. optimize(straight=True)
binds the knots together. optimize(preserve_drop=True) also bounds every
active source-to-sink voltage by the equal-split model's worst drop.

Use zones to translate polygons into KiCad writer arguments only after
checking pad identities, orientation, space ownership and zone priority.
Refill, run DRC, check contact overlap and measure the final geometry.
Apply design-specific limits for every rail and state before select.
The comparative review checks global peaks across rails and states, so
an individual branch can regress. It vetoes hotter boards, worse peak
drop or path rise, path-limit violations and optional board-limit violations.
Minimum loss savings must exceed the spread of paired savings across meshes.
This heuristic cannot detect shared model bias. A None decision retains
the verified incumbent. A solver failure must also leave it untouched.

Run tools/research/elastic/stage_pair_bench.py with a fresh directory,
--spacing 10 --seeds 40 41 --methods equal straight strip shape guarded
for a synthetic comparison. No routing defaults change. Keep switching
nets, vias, thermal pads and nonrectangular windows outside this model.

## State and terminal protection

The optional reference is a feasible width vector on this mesh. In its
absence the reference is an equal split. The objectives use dimensionless
ratios to the reference. The default loss mode is unchanged.

* drop minimizes worst port drop subject to the original worst loss ceiling.
* balanced minimizes the greater of normalized peak drop and normalized
  worst simultaneous loss. rails uses each rail's own peak voltage denominator.
* pareto minimizes the worst ratio over individual state and rail losses and
  all positive active port drops. The reference is feasible, so a converged
  solution cannot worsen those terms beyond numerical tolerance on the model.
  This is a local optimization. Zero baseline terms do not supply a scale.

For opposite-end distribution try two or four knots before a complex
boundary. Where both nets need width at the same end, retaining the straight
divider can be preferable. Let measured results decide. A simpler boundary
can also avoid tiny features arising in refill.

Use copper_exchange.exchange on before and after fills_of results with an
explicit authorized region, both net names, required same-layer polygons,
physical clearance and minimum feature diameter. Include landing necks,
spreading paths and reservoir connections in those masks. Every other zone
union including same-net inner and back layers must stay fixed. Delta fields
before, after, added and removed are keyed by (layer, net). The simple-pour
screen rejects islands, holes, split eroded cores and thin spurs, including
some near-tangent facets after writer rounding. It may overreject. Preserve
fixed tracks and via lands outside this function. Verify plated connections,
access, DRC, package temperatures, switching and rated capacity separately.

For additive windows use accessible_addition on the original exit_window.
If a first refill removes target foil, pass its fills as failed_refill.
The retry excludes one minimum feature (the full minimum
width) around that loss and projects attached regions in order of decreasing
modeled resistance improvement. It rejects pieces walling any original exit.
Use a free lowest priority, check the real refill with refill_delta and
_verify_ports, then run the host evaluation. Never score the projected fill.

### Reproduction

Run from the repository with the kit dependencies, KiCad and research
tools on the path. Use previously unused directories.

```sh
python tools/research/elastic/stage_pair_bench.py demo --spacing 12 --topology opposed --seeds 120 121 --methods straight equal shape pareto taper trapezoid
python tools/research/elastic/stage_pair_verify.py demo/120-straight demo/120-taper check
```

The taper and trapezoid arms use two and four knots with the pareto
objective, respectively. Use center for the alternative injection topology.
Both rails use all available width except the inter-net gap. Match contacts,
rules and signed loads in every comparison. The verifier re-solves synthetic
fixtures, refining both the board mesh and DC heat source and requiring more
electrical nodes. The sheet solver has a cell budget, so distinguish requested
pitch from node count. matched_rows returns the original review map keyed
by (requested electrical pitch, state) with [mW, mV, path K] for each net
and simultaneous board K. compare_records additionally requires identical
terminal injections and thermal pitches, then checks every state and rail.
A density_review flag calls for investigation of a local increase even on
an electrically promising candidate. Ideal-contact peak density is strongly
mesh dependent. No design is certified or automatically substituted.

### Finite contact diagnostic

Run on the above untouched bench folders after successful refill and DRC.
The script trusts their matching metrics and board, and supports only the
two-net, six-unique-pad zone fixture. Repeat with --inset 0.1 to shrink
each wetting perimeter by 0.1 mm while keeping all underlying copper.

```sh
python tools/research/elastic/stage_contacts.py demo/120-straight demo/120-taper --pitch .25 .125 .1 --resistance 1e-5 5e-5 2e-4
python -m pytest -q haslam/tests/test_stage_contact_sheet.py
```

The resistances in this example are hypothetical specific interface
resistances in ohm mm². Rows contain requested pitch, node count, state
loss in mW, group voltage span in mV, maximum triangle current density
and per-contact spatial RMS density in A/mm², and interface mW. Preserve
the JSON terminal order in metrics. Compare each contact and state on
multiple meshes with increased node counts. A smaller combined loss can
coexist with increased local heating. Mesh agreement does not establish a
safe contact rating.

Use haslam.stage.contact_sheet.ContactSheet on one connected polygon
of uniform thickness with an ordered list of physical wetted polygons.
The existing sheet mesher requires Shapely 2.1 and GEOS 3.10 or newer.
For each clipped triangle the solver integrates (Vfoil − Vland)² divided
by specific resistance using three midpoint samples per subtriangle.
This resolves lateral spreading under a contact. Check convergence against
the transfer length sqrt(specific resistance / sheet resistance).
The spatial RMS follows from interface watts divided by area and specific
resistance, then square rooted. It differs from the temporal RMS of a
switching waveform.

For two source lands tied to one package node and a separate return, use
model.solve([[3, -3]], 5e-5, groups=[0, 0, 1], lead_ohm=[.001, .001, 0]).
The star leads are optional and ideal by default. Each physical land
retains its own contact_A, interface_W and lead_W. An explicit tie requires
package evidence. Never infer one from a repeated number. The contact
current signs are positive into the sheet. The total_W includes lead
loss and board_W includes foil plus the entire interface. An optional
deposit(xy_mm, watts) callback receives triangle centroids and interface
quadrature locations in successive batches with one column per state.
Accumulate repeated cells and check each map sum against board_W. Assign
lead heat separately. Avoid counting the original electrical heat again.

This diagnostic uses fixed resistivity and DC. Confirm interface area,
package connections, resistance, via and assembly permissions, host heat
paths and waveform loading before applying it to hardware. Retain the
existing verified layout if data are missing or any check is unresolved.

### Drilled copper and layer changes

Use haslam.stage.contact_stack.ContactStack for a connected net of sheets.
A sheet is one connected, undrilled copper polygon including lands. Give
separate islands on a layer separate IDs. The constructor takes a mapping
from sheet ID to (polygon, thickness_mm), a mapping from physical pad ID to
(sheet ID, wetted polygon), a list of Barrel objects and keyword pitch_mm.
The contact mapping's insertion order determines the physical current,
RMS, lead and interface columns. The solve arguments match ContactSheet.

Barrel(key, xy, drill_mm, plating_mm, span_mm, start, end) uses a physical
via UUID, center, finished diameter, plating thickness, center-plane
distance and ordered sheet IDs. Repeat a UUID only for consecutive spans
of the same drilled hole in traversal order. Explicitly supply all affected
sheets. The solver cuts each hole once, ties the nodes of each foil rim
and connects rims with resistance ρL / [π(d+t)t]. No solder or package
resistance is added to the rim. The model omits circumferential voltage
variation, end effects and AC coupling. Validate the real stackup first.

Result.spans[(key,start,end)] on the stack returns two arrays in operating
state order, signed amperes toward end and nonnegative watts. barrel_A and
barrel_W follow input span order. The solver checks charge balance on
each island, terminal work and total dissipation. Screen every span against
the actual fabrication and thermal rules. A series of vias carries the
full current through each transition. Equal division in parallel is unsafe
to assume.

Call solve with tagged=callback instead of deposit for thermal replay.
The signature is callback(kind, sheet_id, key, xy_mm, watts). Each row
is a location, each column a state in the input order. The solver applies
no temporal weights. Keep the excitation's normalized weights alongside
the callback. For linear heating deposit watts @ weights once per packet,
and use sqrt(weights @ (barrel_A**2)) for temporal RMS. Preserve signed
states separately for peaks. The foil key is None, interface key is the
physical pad ID, and barrel key is the full span tuple. Each end receives
half of span heat. The default sum is board_W, including the entire
interface and excluding lead_W. If assigning some interface heat to a
package, subtract the same fraction from the board. Never double count
an existing package or host heat estimate. For single sheets supply
layer and contact_ids to ContactSheet to label tags.

stack_refill.from_refill(board, fills, net, pitch_mm=..., plating_mm=...,
inset_mm=...) reconstructs a two-layer net from actual KiCad fills,
tracks, SMD lands with UUIDs and through vias. Sheet IDs use layer:index.
Island indices are local to a refill. Match physical UUIDs across solves.
Review model.tags before prescribing loads. Unsupported through-hole
terminals, missing identities, drilled or overlapping wetting masks and
floating islands require further modeling. Preserve the incumbent on
any unresolved geometry or physics. Check assembly, DRC and returns
independently. Do not manufacture from the screen alone.

The diagnostic mesh splits unmatched edges at collinear hanging nodes
and checks perimeter and area. If necessary the charge check recomputes
edge currents using extended precision and refines through the original
sparse factorization until balance or stagnation. Requested mesh pitch
can still be enlarged. Check node growth, convergence and worst contacts.

With the kit and KiCad on the path, run in a fresh directory as above.

```sh
python tools/research/elastic/stage_stack_bench.py via-demo --offsets 0 .4 -.75 .23 -.51 .68 --jobs 3
python -m pytest -q haslam/tests/test_stage_contact*.py
```

The synthetic trial holds the copper envelope, four drills, layer stack,
contacts and 3 A fixed for each comparison. It varies the separation of
two via pairs and the spacing within each pair. It uses the example
specific resistance 5e-5 ohm mm². The JSON rows at requested 0.125 and
0.0625 mm are loss in mW, two contact densities in A/mm² and maximum via
utilization at 10 K. The screen requires a resolved saving without higher
individual contact RMS or maximum via utilization. The chosen trial also
needs actual refill, assembly and connectivity checks. No automatic board
replacement or thermal qualification follows.
