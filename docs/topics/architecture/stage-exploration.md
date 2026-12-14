# Exploring measured regressions

The research CLI keeps greedy refinement by default. Use the stage environment
and project sidecars described in [stage connectivity](stage-connectivity.md).
Make a new destination for each run. Use identical seeds, budgets, project files
and operating facts. This option is local to the research CLI.

```sh
E=tools/research/elastic
python "$E/stage_synth.py" "$BOARD" "$NEW/stage.json" --jobs 1 --trials 1 \
  --variants 1 --seed 0 --feedback-steps 6 --exploration "$E/exploration.json"
find "$NEW" -name trajectory.json
python "$E/stage_trajectory.py" "$TRACE" "$NEW/history.png"
```

Omit --exploration for the six-attempt control. Copy the JSON and set policy
to repair to prioritize rip-up and reconnection. Both experimental policies
use the stock proposals, including simultaneous output growth and spreading.
The repair policy uses the existing launch transaction, which detects tracks
and vias hit by the proposed copper and reconnects their trees. An edit that
cannot restore connectivity is discarded. Its blockers constrain retries on
the same parent. Beam alternates incumbent and speculative proposals. It
prefers nondominated states at matching coverage, thermal pitch and violation
set, keeping different operator and net combinations. The parent id is the
step number, with zero for the original input.

The search API takes a private (module, path) pair. The evaluator must read
the parent without modifying its files, create a unique trial path and enforce
refill, DRC, assembly, identity and exit checks. It either raises or returns
a complete measured pair. The confirmation callback must independently solve
both geometries and return a rejection reason or None with fine_before and
fine_after records. The original input remains the caller's fallback, even
when it still needs the downstream capacity gate. Exploratory snapshots are
never selected on score alone. The admission test checks both the original
and last promoted geometry, including per-terminal regression and finer heat.
Existing unknown DC boundary currents stay unknown and must match. Neither
independent stress losses nor switching estimates are added to the board heat.

Width caps live speculative parents. Depth limits speculative ancestry from
the root. Patience caps attempts without promotion. Solves counts returned
evaluations including duplicates. Seconds and memory_mib are cooperative
limits on search time and process peak RSS (Unix). They exclude initial
screening and do not interrupt an active solver. A late result cannot win.
The CLI attempt limit also applies. Use the common completed prefix for
equal-solve or elapsed-time comparisons. Skip an arm with no common solve.

Keep trajectories private. Replay from the same immutable input and config
in a fresh work tree. Compare root and context hashes, then each parent,
edit, geometry hash and incumbent. This is a deterministic restart from
the root, not a checkpoint of a running KiCad process. Wall or memory limits
can shorten a replay. Times and RSS are diagnostic. The optional matplotlib
plot separates DC and loop losses. An excluded attempt has no inferred loss.
Final capacity, whole-board routing and manufacturing checks remain necessary.

Pass `--verify-against ORIGINAL_TRACE` to the plotting command to check the
replay before rendering. This compares configuration, hashes, edits, rejection
reasons, frontier and incumbent decisions. Compare the actual measurements
separately. Blocked-port infill retries and measured partial repairs have
priority over the regular beam alternation.

## Coordinated exit fanout

Use tools/research/elastic/fanout.json with --exploration for the experimental
beam. Set extension_mm to zero to test the isolated landing. Set fanout to
false too for an operator ablation. The monotone policy uses the same proposal
set but never expands a rejected geometry. Omit --exploration for stock greedy.

The fanout proposal groups straight movable stubs by component, copper layer
and outward direction. It moves siblings together and tapers driven traces
to fit obstacle distances. The proposal requires one land and one straight
segment per exit and excludes locked traces and nets with vias. Every target
must be covered. A nonzero extension requests actual continuation copper for
these new fanouts. Trials start with rated width and retry from the same parent
with additional width on paths above 85 percent of the rise limit. A successful
short continuation cannot establish the capacity of the remaining route.

Opt-in promotion includes a fresh pair of sheet solves per independent terminal
excitation. The recorded pitch is requested. The solver can cap grid density.
Require an increase in active nodes, matching inputs, no overload, margin
beyond the observed rise delta and no resolved regression. Mesh differences
are a sensitivity check, not rigorous error bounds. A partial entry describes
a checked electrical recovery on a still-hot branch. It cannot enter the
archive. Keep these traces private because they include port and load data.

The cooling field is a conditional lower bound for the full board without
external sinks. Short all board nodes together, keep one package and remove
other nonnegative sources. For source W + sT at junction rise T, let theta
be package resistance plus 1/(2 h A), with one-face area A in square metres.
Then T >= W theta / (1 - s theta) when s theta < 1. A positive source with
gain at least one has no finite steady solution in this linear model. Area
and convection minima vary one input at a time. Neither establishes the
connected copper required on a particular layer. These diagnostics depend
on the loss and resistance estimates and never alter search limits.

## Residual policy and integration hooks

Pass --exploration tools/research/elastic/residual.json and --feedback-steps 8
to compare the short search. Keep the same JSON and change policy to monotone
for the matched acceptance control. Compare against the incumbent beam with
residual set to false and against stock with --exploration omitted. Record
elapsed time and completed solves independently. A specialist retry that
fails clearance consumes an attempt but does not return a solve.

The residual switch prioritizes crossing for competing overloaded exits,
reserving a specialist's first pose, link, neck or via when present. A
movable planar bank can still propose fanout first. After crossing, try
infill before expanding the perimeter. After infill, reconsider coupled
growth on the rebuilt copper. Do not repeat a blocked spread's identical
infill on the same parent. Keep a full return spread available after planar
fanout. The fanout continuation is now named fanout_extend. The conditional
cooling estimate now lives in junction_bound.py. Existing control traces
use the older edit names and should be replayed on their original revision.

exploration.search accepts options_for(pair) to generate moves from a
private parent including its board path. The evaluator must support those
move types and own all trial files. Give pose failures retry_inside_hull
for a bounded rebuild. A neck planner can return retry_profile containing
one revised move. Keep gap learning local to a parent. Set obligations on
unresolved trees. Raise on failure and remeasure all affected paths on
success. A planner exception cannot supersede a verified snapshot.

For a thermal planner returning exclusive_group requests, wrap options_for
with exploration.with_reference_infill(options_for, stock_heat, cells).
stock_heat is a fresh stock Screen for the same design and facts. This
adds a separate bounded alternative after electrical recovery without
inheriting another proposal's loss or temperature data. For a claimed
peak reduction above 0.05 K, the residual policy requires a fine gain
above both 0.05 K and the change in measured gain between grids. It
also vetoes any remaining hot package on the fine grid. This test cannot
prove convergence and does not replace checks across operating points.

For a single rigid stage, supply host_check to stage_feedback.refine or
exploration.search. For example, use functools.partial(host_probe.probe,
unplaced_board_path, seed=seed). Use the matching project, stack and
intent. The callback receives (trial_pair, record) and must either return
a nonempty rejection string or set retained to True and return None.
A candidate that passes the isolated tests but leaves placement violations
or unrouted connections cannot displace the fallback in this mode. A
returned fallback may itself require release. Ask the host to validate
the chosen set again before committing geometry. The optional probe has
no CLI default, can cost more than the isolated search, and covers one
candidate with all other components free. Routing probes do not establish
final connectivity, manufacturing readiness or thermal compliance.

## Matched host diagnostics

An isolated capacity repair can widen an exit enough to make its host
placement impossible. Preserve the entire earlier stage before feedback.
A narrow pose is a construction experiment only. Never transfer its port
widths to another layout or credit it with the repaired stage's capacity.

Use tools/research/elastic/stage_host_menu.py on one stage. Supply the
individual module objects, before and after feedback, from the same design
and operating case. Keep the actual placements, all copper and contacts.
The context should identify the frozen host, rules and loads.

    python tools/research/elastic/stage_host_menu.py prepare early.json late.json board.haslam_intent.json menu --context RUN_ID

Use an unrouted copy and place the emitted intent next to its board and
project. It activates stage pad permissions even on release. Existing
permissions are preserved. Without a stage knob Elastic may automatically
place a ground via in a large pad which fails the final assembly policy.
Keep this policy fixed for all arms. For each seed and ground scheme make
a new results directory with subdirectories release, early and late. Run
each from scratch using the corresponding menu file or none for release.

    python -m haslam.elastic INPUT/board.kicad_pcb RESULTS/early/board.kicad_pcb --outline fixed --no-stage-pick --stages menu/early.json --seed 0 --ground auto --finish negotiate --report RESULTS/early/report.json

A failed placement probe can save routing work. Record it separately and
omit that candidate's directory. Always include release. Each report must
come from its paired board in that same run. A variant tag checks the
intended snapshot against the placement record. It cannot authenticate
substituted files. Maintain independent run provenance.

Provide a load file such as
`{"net":"OUT","amps":2,"contacts":{"L1.2":2,"J1.1":-2}}`
using actual board references and signed pad currents. Use declared loads
and measured or explicitly justified splits. Ambiguous lands, mismatched
nets and imbalanced injections cannot stand in for an evaluated path.

    python tools/research/elastic/stage_host_menu.py audit INPUT/board.kicad_pcb menu RESULTS load.json

The isolated diagnostic requires no other research branches. Compare like
with like when enabling peer options such as physical pad bonds or sizing
the host trunk from declared current. The audit recomputes assembly on
both release and retained copper. Its shortlist keeps paths that pass
connectivity, assembly, DC and barrel screens and are nondominated on
drop and rise plus mesh drift. It is only a queue for further checks.
Unknown terminal currents remain visible. All arms stay unqualified.
Retain the original fallback until final checks include all operating
points, package and return losses, host thermal limits and manufacturing.

### Independent input and output checks

Use the same prepared arm directories with the opt-in dual audit.

    python tools/research/elastic/stage_host_menu.py audit --dual INPUT/board.kicad_pcb menu RESULTS paths.json

Example paths.json for an illustrative converter, with caller-approved drill choices in mm.

    {
      "paths": {
        "feed": {"net":"VIN","amps":1,"contacts":{"IN.1":1,"IC.5":-1}},
        "output": {"net":"VOUT","amps":2,"contacts":{"L1.2":2,"OUT.1":-2}}
      },
      "drills_mm": [0.3, 0.5]
    }

Use actual signed currents into copper. Keep declarations and connector
reference planes fixed across all arms. An optional return path on its
own net can use the same format. These independent stresses cannot
represent simultaneous heat. Run coupled thermal analysis separately.

host_dual.audit runs every path at two requested settings. Each call
compares the fine rise plus drift with the path limit and vetoes an
overloaded barrel. Equal solver node counts can indicate a grid floor.
Do not infer convergence from a small delta alone. Blocked placement,
integrity, assembly and final checks preclude shortlisting. Early
terminal unknowns remain explicit and qualified stays false.

dc_screen.screen and host_menu.export_path now accept detail_barrels=True.
Each record contains a position, layer, drill diameter, absolute DC section
current and utilization from the fine solve. An empty list can mean
front-only routing. Through-hole pads are ideal contacts here. The field
does not measure RMS, load sharing through leads or AC crowding.

host_dual.propose distinguishes unmeasured paths, overloaded transitions
and copper repairs. drill_offer uses a single transition carrying the
declared current. Supply a fabrication-approved menu and check annulus,
stack, clearance, return and all paths again after routing. Multiple
series transitions each carry the through current. No drill option means
seek a route avoiding that transition. A parallel solution needs explicit
current sharing. This heuristic may be conservative on branched networks.

For one failed planar output, use host_dual.refine_fill(parent, evaluate,
scales). Rebuild each candidate independently, for example via Stage 04's
optional thermal_export.overlay. The callback must return a fresh audit
of the same host, variant, loads and ground policy after actual refill,
integrity and assembly checks. The smallest passing sampled scale earns
further checks only. All changed returns, loop loss, affected neighbors,
package limits and operating points still require independent evaluation.
The API cannot authenticate the supplied reports. Retain the fallback.
If cooling_floor already rules out the target under validated assumptions,
report the cooling requirement before spending further routing effort.

## Comparing repair order and terminal grids

The following optional experiment preserves the greedy CLI default. Copy
the object to a JSON file and pass it to the research CLI as described above.

```json
{
  "policy": "throat", "exact_terminals": true, "residual": true,
  "fanout": true, "depth": 3, "width": 3, "solves": 3,
  "seconds": 420, "patience": 8
}
```

Use eight attempts and an identical geometry, demand, work budget and seed.
Change only depth to 1 to forbid descent from rejected trials. For an order
ablation use conflict, then beam. Compare exact_terminals on and off separately.
The time limit is cooperative. Report attempts as well as completed solves.
Do not compare wall times across machines or different CPU contention.

* Conflict gives underexplored alternatives a turn during speculative slots.
  Two wall reports on the same exit of one parent favor a different remedy.
  Explicit retries retain priority. No move is discarded on that evidence.
* Throat adds one rule. When every overloaded path shows a width deficit,
  rise including mesh uncertainty is below the limit and barrels have
  headroom or meet their limit, move a matching flare ahead of coupled edits.
  This can temporarily make a hot package worse. Specialized first moves and
  available root fanout still take precedence.
* Exact terminal confirmation requests uniform pitch on both geometries.
  The normal sheet budget may coarsen requested grids to the same mesh.
  Exact mode starts at the smaller of the two input fine pitches (at most
  0.125 mm), then halves it. Its fine node count must exceed both its own
  coarse count and the original solve count for the corresponding geometry.
  The legacy check requests 0.03125 mm or smaller with automatic capping.
  This option allows up to 120,000 bounding cells per layer before clipping,
  while preserving the 80,000 triangle limit and the node growth check.
  Unsupported size or adaptive meshing fails closed. Both caches separate
  the modes. Inspect actual nodes, residuals and per-terminal deltas.
  The option costs memory and CPU and does not certify mesh convergence.

## Composing independent host vetoes

Pass a fresh stage.host_portfolio.Portfolio(costs, checks) as host_check.
Declare the entire mandatory set in costs, with positive relative costs.
Each independent check receives a copy of the candidate pair and its own
empty record. Success requires returning None and explicitly setting both
retained and qualified to True. A nonempty reason vetoes. Preserve immutable
files and scenario inputs separately. The search only deep-copies Python
objects. Never infer missing evidence from another check.

The portfolio orders by smoothed past veto rate divided by declared cost.
A veto stops work on that candidate. Skipped checks remain unknown.
Use full evaluation for diagnosis. No scores or passes transfer across trials.
Host guards run only on proposed promotions. Validate the root separately.

Use host_portfolio.neighbors(refills, displaced, verify) as one such check
for single-net pours. refills returns matched original and edited fills_of
maps and the target net. Inject Stage 03 neck_profile.displaced to measure
foreign area removed per layer. verify receives the pair, affected net,
all its loss rows and a new record. Require fresh routing, return and physical
evidence before setting qualified. Keep independent whole-host checks even
when no fill is displaced. Neither isolated terminal passes nor connector
pulse endpoints bound the assembled system under reactive source impedances.

## Paired host placement experiments

Use the optional research driver from tools/research/elastic. Keep the
annotated seed module and its original board file together. Supply the
same full board, facts, cells, interface checks, heat screen and fixed aim
as stage_feedback.refine. Use a fresh directory and a context digest covering
the input, project, operating point, permissions, solver and stack.

```python
from stage_frontier import run
from haslam.stage.exploration import Config

arms, report = run(
    pair, full, facts, cells, checks, heat, directory,
    board=host_input, context=context, aim=aim, seeds=[0, 1, 2],
    config=Config(policy="throat", exact_terminals=True, residual=True,
                  fanout=True, solves=5),
    required=2, limit=5, seconds=600, first_only=True,
)
```

The built-in probe requires Stage 01 joint placement with project margins
and assembly permissions active. Run the worker with HASLAM_STAGE_ASSEMBLY=1
and HASLAM_STAGE_MARGIN=project on that revision. An older host without
those fields returns errors and no matched seeds. For independent engines,
inject probe(module_or_none, seed) and require the same policies in that
engine and the final router. Return JSON scores with held, held_names,
violations, stage_violations, unrouted and overflow_mm. A released control
must hold zero stages. A forced arm must hold exactly its requested stage.
Use one stage at a time. Never substitute a released result for a held one.

The search copies confirmed promotions, including superseded steps. It
tries independent exit directions for stressed paths without fixed aims.
On electrically clear roots it also separates local infill, spreading and
growth. Branches share attempt and solve limits. The outer time limit is
cooperative. Use a worker timeout for hard isolation. frontier.json records
attempts, geometry aliases and placement rows. The file contains no winner.

A clean witness has zero violations, missing routes and predicted overflow.
Both controls must have valid observations on the same seed. first_only
stops generation after the first sibling reaches quorum. Use exhaustive=True
with first_only=False for the complete matrix within budget. Early stopping
preserves the quorum decision for each evaluated arm, but can hide overflow
alternatives. reserve offers one observed overflow-only miss when a sibling
is one clean seed short. Re-run its whole matched set before comparing.
This optional diagnostic never contributes to the quorum.

For every finalist use host_menu.menu and inspect on fresh forced runs and
matched release controls. Check input integrity, actual refill, clearances,
assembly, planes, displaced neighbors, terminal currents and capacity.
For the same operating scenario, compare_heat accepts two lists of routed
thermal estimates ordered by decreasing pitch and the Stage 04
operating_limits.point callback. Match the board outline, mesh origin,
stack, source model and boundary conditions before calling it. A reversal
across meshes is unresolved. Agreement does not establish convergence.
Recompute heat after electrical redistribution. No helper here authorizes
an export or changes the standard synthesis path.

## Unknown DC sharing after routing

Use host_cuts.screen on the final refilled geometry with Stage 03
barrel_audit._inputs and port_cuts.bundle_flows. Supply balanced maps of
physical contacts in amperes. For example, for a known total delivered
from a single terminal to several possible sinks, put the full current on
each sink in turn. Include all admissible contacts or label the result as
conditional on that subset. Rebuild the basis after any topology change.

Testing each corner separately can reject all corners while an interior
split works. Instead minimize worst forced cut utilization over their convex
hull. The solver returns signed weights with unit or smaller L1 norm.
Multiply those weights by the oriented cut currents divided by capacities
in each corner. If even the smallest projection exceeds unity beyond the
numerical tolerance, every mix overloads some cut. Inspect nonzero weights
to choose which via groups to reroute. Recheck on the new copper.

This is a one-way rejection for the stated DC envelope. A missing cut or
low bound leaves actual sharing unresolved. The result cannot certify
RMS current, return geometry, loss, thermal margin or manufacture.

## Coordinated through-via repair

Use host_repair only on a disposable, already routed and refilled host.
Start with a fresh host_cuts.screen including the signed currents from Stage
03. Keep the source digest, project, actual contact identities, occupancy,
load maps, rise budget and fabrication policy fixed. Do not assume a split
between repeated lands. Reject unknown contact assignments upstream.

    from haslam.stage import host_cuts, host_repair

    def observe(board, fills):
        return host_cuts.screen(board, fills, net, corners,
            inputs=barrel_audit._inputs, bundle_flows=port_cuts.bundle_flows)

    before = observe(board, fills)
    options = host_repair.catalog(board, net, editable, drills, annulus=ring)
    for edit in host_repair.plans(before, options, mode="all", limit=1):
        text = host_repair.trial_text(original, before, edit, editable,
                                      drills, annulus=ring)
        candidate, copper = write_and_refill_separate_copy(text)
        reason = host_repair.recheck(before, observe(candidate, copper), edit)
        if reason is None:
            run_independent_host_checks(candidate, copper)

The last two application callbacks belong to the caller. Supply an explicit
allowlist of generator-owned UUIDs, approved drill diameters in mm and the
required radial annulus. The experimental catalog prices added hole area
up to a constant. Only standard scalar through drills with named nets are
supported by the text editor. Locks and outside copper stay unchanged.
The editor does not establish minimum hole spacing or assembly approval.

In all mode every signed corner must fit. Since current is linear on this
fixed cut basis, every convex combination then fits the same group limits.
For single-via cuts, take the largest required increase across all spans
of each physical via. Otherwise a mixed-integer program selects at most
one upgrade per via. A larger limit requests alternative plans excluding
supersets of previous choices. Some mode solves for one common sharing
vector and is diagnostic only. Neither mode predicts physical sharing.
An empty iterator can mean no forced cut, no repair needed or no feasible
catalog choice. Always keep the parent and release control.

Reject changed topology, any remaining corner overload and failed bands.
Confirm fresh KiCad checks, unchanged pads and foreign fills, assembly,
voltage drop, individual signed barrel currents, AC and RMS ratings, return
paths, package limits and electrothermal closure. Rebuild temperature and
source scenarios after every edit. Group capacity cannot certify parallel
current sharing, planar necks or lead heat ownership.

## Coordinating electrical alternatives

Keep the normal greedy result and the original root. Use impedance_search
on an explicit finite menu of legal transactions after refill. A transaction
can change several launches or components together. Never publish an
intermediate placement. Keep component substitutions out of the menu
unless the design permits them. See also Stage 01 cut_routes and Stage 03
share_moves.bridge_trial for proposal generation and fixed-land estimates.

    from haslam.stage import impedance_search as search

    def measure(key, case):
        rail, ground, branches = matching_extraction(key, case)
        frequencies = search.with_modes(case.grid, branches)
        return search.tones(port_moves, rail, ground, branches, frequencies,
                            rms_A=case.probe_A, dc_A=case.dc_A)

    result = search.challenge(root, legal_edits, cases, measure,
                              budget=max_evaluations, neighbors=single_moves,
                              confirm=independent_replay, expired=stop)

Supply the callbacks. Keep immutable case IDs, terminal and return ordering,
operating conditions, stack, source, permissions and frequency interval.
Use Stage 03 refill_ports.extract on rail and return with exact_pitch=True
and explicit physical pad UUIDs. Positive rail flow and reverse return
flow refer to the same branch. Match each transfer column to the same
source or bypass on both nets. Do not infer sharing on repeated lands.
Use port_moves from the same revision. Branches are external R, L, C in
ohms, henries and farads. The DC source has C=None. Include only external
losses here, since both sheet resistance matrices are already present.
Require independent evidence for effective biased C, ESR, source inductance
and mounting ESL. The solver does not extract these from a layout.

The sweep applies one sinusoid at a time over a DC load. Compare peak
driving-point impedance, maximum total real loss and individual signed
section RMS. Adding lossless LC modes can catch missed peaks, but damping
can shift them. Verify on denser frequencies and independently refined
copper grids. The model omits mutual L, distributed C and skin effects.
For switching spectra also use Stage 12 cycle_energy and the appropriate
hot RMS and source scenarios. Never sum independent tone maxima as power.

Every candidate must lower the worst peak ratio against the same root,
avoid increasing worst loss within each case and pass the section limit.
Try a previous failing case first. A partial maximum cannot decrease when
more cases are added. Therefore short-circuiting a losing transaction
preserves the result for deterministic independent measurements. Keep
measurement data isolated. Do not mutate or reuse candidates across runs.
A failed check does not close off a distinct compound transaction.
Optional neighbors visits complete local neighborhoods first, then all
remaining alternatives in supplied order. Use deterministic finite menus.
The budget counts measure calls, excluding independent confirmation.
complete=False means the menu was not exhausted. The candidate field is
diagnostic even after a successful confirmation. verified stays false.

Pass a confirm(key, record) callback returning True only after matched
physical replay, including independent voltage and current limits, source
and return paths, switching loops, assembly, heat and all host vetoes.
Require a margin above mesh and model uncertainty. Keep missing or
unverified evidence out of export. For a downstream veto after a cheap
cut repair use host_repair.plans(..., escalate=True) to enumerate more
expensive supersets too. This mode excludes exact selections only and can
offer edits even if DC alone is clear. It never infers drilling permission.
