# Experimental stage corridor proposals

Use this experiment on a regenerated, isolated stage. Run the usual
`tools/research/elastic/stage_synth.py` command with one additional option.

| Option | Choice within the existing feedback budget |
| --- | --- |
| omitted | Stock feedback |
| `--pose-feedback directed` | Rank legal translations and turns by local width recovery per movement cost |
| `--pose-feedback blind` | Use the same blocker selection and translation magnitudes with seeded random legal directions |
| `--pose-feedback stationary` | Rebuild the same trees and launch pair in place |

The blind control omits rotations and can skip a translation when none of
24 sampled directions passes the legalizer. Acceptance changes the next
state, so match proposal lengths at a shared seed and compare complete
trajectory costs separately. Every trial consumes a feedback step, even
when a geometry check rejects it before simulation.

## API and interpretation

Call `haslam.stage.corridor_forces.propose(board, cells, full, rows, fills=fills)`
with the isolated board, original recognized cells, original circuit,
nominal phase or output stress rows and current KiCad fills. It returns
proposals and diagnostics. Each proposal gives UUID-keyed transforms
(x, y, degrees, side), target net, layer, swept segment, touched nets,
local diameters in mm and the reason. The adapter records the additional
nets it actually regenerates. A blocker tuple contains kind, object label,
owning UUID if a pad, clearance and available diameter. Diagnostics with
a review field are for assembly or topology search. Failure to find a
straight ray does not prove that every bent or multilayer path is closed.

The search samples eight directions from a driven land, respecting the
approach half-plane. A routing-floor entrance must remain accessible.
After any fixed neck, the candidate diameter is twice the minimum
distance from the segment to other copper minus the required radial
clearance, capped at demand. Regenerable tracks, vias and fills are
recorded separately from hard obstacles. A pad boundary normal gives a
translation estimate. Try the full step, halves, quarters, neighbour
motion and quarter turns. The stage legalizer checks courtyards and pad
pairs together. Previously attempted and reverse poses are suppressed at
writer precision. The proposal predicts a local sweep. The router can
choose another path or a shorter flare, so compare the actual refill.

Use `access_report(board, fills, cells, rows, exits)` for the independent
constant-width reach test on drive and return terminals. It reports
unknown current explicitly. The single through-barrel model uses the
existing plating prior. A reach estimate cannot establish current
sharing, full fabrication permission, a taper's capacity or thermal
safety. Use `access` for the per-layer masks.

## Evaluation

The experimental adapter reroutes the entire isolated forest from a
blank pose, retaining project sidecars and refusing unidentified or
locked routing. It pairs demands sharing a movable obstacle and can
apply the highest ranked thermal request, clipped to the old and new
copper hulls. The pose trial rejects an increase in measured planar
copper hull area above 0.001 mm², a numerical tolerance. A fixed area
does not imply fixed shape, layer occupancy, footprint access or board fit.
Stock copper-only moves retain their own policies.

The existing checks judge refilled copper, external approaches, pad
identity, opens, DRC, electrical paths, loop and heat. The original seed
remains available during qualification of a partial repair. A feedback
acceptance can still fail final capacity checks. Review the final
module, unresolved currents, package assumptions and full-board audit
before drawing conclusions. Keep this experiment disabled for normal runs.

Run the synthetic tests with
`python -m pytest -q haslam/tests/test_stage_corridor_forces.py haslam/tests/test_stage_feedback.py`.

## Switch-terminal spans

The optional adapter first tries a stationary link across overloaded
two-package terminal groups with complete same-surface SMD lands. This
is a clearance-clipped pour over the terminal hull, buffered by half
the layer-specific width and clipped to the prior copper envelope.
The launch still has to reach its exit. A zone outline alone proves
neither conduction nor a usable width. Previously linked nets are
excluded from repeated stationary links.

When measured barrel utilization exceeds one, the directed planner
also rotates one or both switch packages in quarter turns. It measures
the new centroid span against transformed obstacles and requires a
positive gain without lengthening that span. These proposals have
`bridge=True`. Their segment is the proposed span and the original
diameter refers to the old span. Their priority reflects the barrel
violation. A stationary control holds poses fixed. The blind translation
control has no rotation counterpart. Unlocked switch membership uses
explicit cell roles, including indirectly driven switches, only for
isolated regeneration. Original locks and all cell anchors remain fixed.

A wire pilot supplies its routing grid and perimeter policy to the
rebuild. Other pilots use the fine isolated routing grid. The API
defaults to the measured displacement and all ranked proposals. Callers
may set `maximum` in mm or `limit` in proposals. The outer synthesis
feedback budget remains the unit for comparing search policies.

For links, the flare search computes exterior reach in board space,
then restricts the emitted centerlines and full-width goals to the old
hull. Exact segment radii include its boundary. In this mode it examines
the ordered reachable endpoints until a valid launch is found or the
set is exhausted. The usual post-refill area check still applies to all
regenerated nets. The stock flare search retains its previous behavior.

## Whole-tree retry

After a pose is rejected for increasing the measured copper hull area,
retry that same pose with the old convex hull as a copper boundary.
This consumes another normal feedback step and cannot recursively request
itself. Only this retry changes the routing domain. Track centerlines and
via centers use the hull inset by the corresponding copper radius plus
endpoint serialization tolerance. Spreading zones and landing disks are
clipped as well. The PCB edge clearances still apply independently.

A route may end on the inside of this artificial perimeter. The final
band spans the trace radius and one raster diagonal rounded up to 1.5
pitches to accommodate sloped edges. A pad or connected seed face alone
cannot become a new exit. Refill checks must still establish connection
and access from outside. The old area and actual new area remain in the
feedback history. A trial with insufficient room can still fail.

## Cooling diagnosis

Experimental feedback includes a whole-board diagnostic under
`feedback.cooling` when the shared thermal plan is available. It uses
the sustained package sources and positive temperature coefficients at
the specified ambient. It assumes two fully exposed faces, no additional
sinks and passive conduction. It deliberately omits copper loss. A
declared heat sink requires a different boundary model.

For a package with ambient loss W, heat slope s and resistance R to
the board, the junction equation at a cold board gives a minimum
dissipation W/(1-Rs). For stability, the thermal conductance matrix
minus the heat slope matrix must be positive definite. Test uniform
board rise of one kelvin and minimize the quadratic form over junction
temperatures. The remaining conductance must satisfy
`2 h A > sum(s / (1 - R s))`. A package with Rs at least one already
fails the local condition. These are necessary conditions for the
modeled sources. The diagnostic never certifies cooling or changes
loads, acceptance criteria or the coupled simulation. Review estimated
losses, unknown sources and actual cooling boundaries before applying
the numbers to hardware.

## One additional link

A pose can remove a path overload while increasing resistance or
inductance in a different switching loop. When the loop check rejects
that pose, keep it only as a construction input. Rank other overloaded
terminal pairs by the largest relative increase in resistance,
inductance or quoted power in their respective loops. Try one additional
link per sibling. Each sibling consumes a normal feedback step, uses
the incumbent's hull and is measured against the incumbent. Acceptance
replaces the queue. An extension never spawns further extensions.
An intermediate rejection can never become a qualified fallback.

## Joint return corridor experiment

Use --pose-feedback joint for the directed experiment. Use joint-blind
and joint-stationary for the matched proposal controls. Existing modes
keep their original proposal queues. All modes share the step budget,
current definitions, return paths and acceptance checks.

A provisional pose or one-link extension can resolve a stressed path
without a finite coupled estimate. Only after the incumbent comparison
has checked loads, loop metrics and path regressions, try finishing
other overloaded terminal pairs on this geometry. This is explicitly
diagnostic when the thermal boundary itself cannot support the load.
A joint child cannot propose another generation. It has to beat the
accepted parent and pass fresh evaluation to enter the search.

The first sibling permits a different hull shape under the same measured
area cap. The second reserves the original hull and makes single-pad
surface stubs negotiable during launch. Protect rails, stressed nets,
trees with vias, locked copper and non-port pours. Only actual clashes
create reroute obligations. Remove obsolete landing disks and regenerate
each displaced port at least as wide on its original surface without
adding vias. Discard the private attempt on failure. Never transfer its
geometry or thermal response into the accepted state.

Rebuild the thermal scene after every edit. The fine solve cache is
scoped to a single refinement with a fixed plan and immutable trial
paths. A new load or target requires a new refinement. Missing rail
currents still require resolution outside this experiment. A successful
local screen does not establish host escape, assembly or cooling.

### Planner interoperability

feedback.search accepts either options_for(pair) for corridor generators
or planner(pair, cells) for direct electrical proposals. Direct neck,
pose and via payloads are recorded without inferring a spread layer.
When foreign losses justify a tighter profile, retry_profile consumes
a new attempt against the same incumbent. The driver must dispatch the
chosen planner's payload type. Pending obligations reject a result before
comparison. Confirmation returns a rejection string or None and the
stage driver records fine_before and fine_after on a completed check.

## Host experiments

Keep both switches off for stock comparisons. Use a fresh destination
and source for each de novo experiment. Elastic expects an unplaced
input. On a reroutable benchmark with no protected routes, use
tools/research/elastic/stage_host_input.py SOURCE NEW_DIRECTORY to
make a separate copy without prior tracks and vias. The project, rules,
intent and zones are preserved. Inspect any placement-dependent pours.
Never use this preparation for an incremental edit.

* HASLAM_PHYSICAL_PAD_BONDS=1 requires a shared copper path before
  combining repeated pin numbers during planning. Test shared layers,
  actual module bonds and package instructions before enabling broadly.
* HASLAM_STAGE_WIDTHS=1 reuses declared output and phase scenarios on
  the original circuit even when the picker releases a module. Compute
  a hypothetical section on the thinner outer layer to size the trunk.
  Preserve a higher existing target and respect policy width ceilings.
  Shared or unidentified sources remain unresolved. Inspect design
  notes for these conflicts. DC pad flows and thermal sources do not
  change. The terminal neck may still be narrow.

Run the same fixed-outline seeds with both switches off, physical bonds
alone and both enabled. Compare fresh DRC, stage retention, pad coverage,
return cuts, independent export and return stress, loop quotes and
coupled board heat on each surviving board. A host connectivity pass
must not certify a stage interface or override an incomplete audit.

## Shared obstructions and stationary controls

The optional --pose-feedback modes paired, paired-blind and paired-stationary
share the joint feedback policy. Use identical seed geometry, loads, rules,
step count and exposure across the three modes. Also keep the joint control.
Unchanged defaults apply without these modes.

The paired proposal requires two different nets on the same layer whose
candidate trunks meet the same movable pad field. Each supporting plane
gives an outward normal and a displacement deficit. Project the origin onto
their intersection separately for each movable part. In two dimensions
the optimum is at the origin, one plane or an intersection of two planes.
Try the full step and four successive halvings. A movable neighbor can
follow a blocked translation. Never move the source of either ray. Check
courtyards, pad rules, both thin entrances, trunk spacing and actual width
recovery before ranking. This is a local linear approximation. Inconsistent
constraints may still have a solution with different rays.

Call corridor_forces.propose with paired=True and the current refill. The
Paired subtype includes companion, sweeps and return_overlap_mm2. Rank the
smaller fractional gain against travel, part count and projected overlap
with the return fill. The predicted overlap is a local area estimate. It
does not predict where the new fill will spread or how much current flows
there. A missing fill supplies no ranking information. Control arms clear
the projected sweep estimates when changing the proposed transforms.

Every trial still rebuilds the actual copper. After stamping design currents
on the refill, require both targeted paired launches to be accessible even
when other overloaded paths keep the stage provisional. Preserve every
previously accessible exit. Inspect blocked_after and return_zones in the
feedback history. Added fill elsewhere cannot offset a local removal.
Keep unresolved stages in diagnostics only. Review displaced returns
separately even when loop loss and stressed exits improve.

For independent review, supply pose_review.compare with stationary and moved
triples of (board, fills, module) from fresh, geometry-checked replays,
the unchanged thermal package plan, cell list and named signed pin drives.
Use audit=neighbor.audit from Stage 03 J103-9c83 and explicit path_limit_K
and board_limit_K. Each drive exercises one supply/return pair with matching
positive currents on both rails. Physical contacts, loads, stack and cell
identities must match. Use the same source and material data. Check duty,
pad functions and operating facts before constructing the scenarios.
Repeated logical pad numbers need an independent contact model. The
default grid pairs are (0.125, 0.175) and (0.0625, 0.125) mm for sheet
and package solves. Inspect achieved pitches. Thermal estimates use the
operating plan and exclude any additional hypothetical pulse heating.

This separate audit returns retain_control on adverse evidence. Exceptions
and missing inputs also require keeping the control for further research.
A favorable audit does not certify an isolated stage or authorize a host
change. The ordinary search never imports the peer module. Do not promote
a winning local move without the stationary comparison, return review,
complete host and assembly checks.

Inspect sheet_nodes for every state and rail on both arms. Counts record
coarse and fine nodes per requested pitch. A stalled inner refinement or
a finer request that fails to increase the fine count blocks comparison.
Increasing counts alone do not establish convergence or exact pitch.

## Keep the root and compare exit alternatives

The diagnostic adapters are opt-in. Pass the original pre-feedback root,
the stationary rebuild and any pose winners separately. Replacing a root
before attempting an exit change can erase feasible alternatives.

For a single unrotated two-land proposal, pose_contacts.offsets samples
positive motion along the displacement and signed perpendicular motion in
units of that displacement. Recheck actual obstruction relief independently.
Use pose_contacts.sweep with explicit anchors mapping each net to a fixed
(footprint UUID, pad UUID), a contact specific resistance in ohm mm², probe
current in A, distinct sheet pitches in mm and explicit assembly permissions.
The adapters accept peer callables so other branches are optional.

~~~python
from haslam.stage import contact_sheet, port_moves, port_pose, pose_contacts

shifts = pose_contacts.offsets(proposal, [.5, 1, 1.5], [-1, 0, 1])
reviews = [
    pose_contacts.sweep(
        board, fills, moving, fixed, shifts, permissions=policy,
        amps=probe_A, specific=rho, pitches=[.35, .2, .125],
        translations=port_pose.translations, sheet=contact_sheet.ContactSheet,
        bank=port_moves.SiteBank, rank=port_moves.rank_poses)
    for fixed, rho in reference_cases
]
order = pose_contacts.consensus(reviews)
~~~

Use identical foil, moving part, offsets, drive magnitude and rules in each
review. Each case is a two-terminal, single-layer probe per rail and the
sum is a loop proxy. The screen excludes parallel paths through other layers
and vias, transient impedances and additional loads. It requires intact
pours under the complete contacts. If unavailable, retain the root and use
ordinary rebuilds. Refill in KiCad. Any material change to tracks, holes
or pours invalidates that model. Always re-evaluate the full copper.

### Reopen after stamping loads

After stage_capacity.annotate, use pose_contacts.exit_options(path, exits,
fills, drivers). Supply verified powered pin names per net as sets from the
appropriate stress cases. An empty mapping enables tree options only.
For each label and option dictionary start with a **fresh disposable copy**
of the same isolated source with rule sidecars. Use
pose_contacts.reprice_exits(copy_path, cells, full, checks, exits, **options).
The returned board, fills and new exits describe a trial. Local mode uses
the normal outside-copper end condition. Perimeter mode extends routes to a
common rectangle. The source option starts at the driven pads. Discard a
failed copy, including after exceptions. No source file is rolled back.
Never pass the original board as the copy.

Recheck the contract, clearance, opens, assembly, loop, simultaneous heat
and independent path limits. Export a fresh module with its new exits,
annotate it again and retain all measured errors. With the optional Stage 07
solver, pose_review.compare accepts exact_pitch=True. Increasing nodes are
necessary evidence for mesh refinement. pose_review.refill_changes accepts
audit=copper_reserve.audit with a declared set of intended (net, layer)
pairs. Inspect every removal and off-target addition. Electrical models
must be recomputed even for allowed additions.

With tools/research/elastic on PYTHONPATH call stage_exit_trials.compare(
prepared_board, modules, index, variants, seed=seed). Prepare a de novo
Elastic input with stage_host_input.prepare only where all old routing is
replaceable. Use modules from one matched source and identical operating
facts. The caller checks file fingerprints and fixes all engine settings.
Variants maps labels to complete replacement modules for one stage. The
release arm frees just that stage. Scores include placement violations,
predicted unrouted connections, overflow and thermal proxies, alongside
deltas against the unchanged root and release. Failed imports stay visible.
These scores cannot certify a routed assembly.
