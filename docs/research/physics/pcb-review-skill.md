# PCB physics review for an LLM layout editor

For the implemented command line and measured scope see the
[review skill](../../../plugins/haslam/skills/review-pcb/SKILL.md) and
[0.2.0 acceptance report](review-acceptance.md). The design below also
includes longer-term work outside this local release.

Proposed architecture. The commands and packages below are design sketches. The
measurements use the source tree merged into main at 190d1e92.

## Product boundary

The agent owns the layout in its chosen editor. Haslam reads snapshots, checks
what it can establish, tries changes in memory and explains the trade-offs.
The default tool has no permission to modify the source. The only persistent
outputs are reports and an optional local cache. There is no dependency on a
particular model, hosted service or editor. Use the full design-pcb workflow
when the user wants automatic synthesis, placement, routing or fabrication output.

Make the first interface a small command-line tool with stable JSON and a
human-readable summary. A sibling review-pcb skill describes the edit loop.
The same library can later back an editor extension or MCP if repeated process
startup proves expensive. Avoid shipping separate implementations of physics.

## What works today

The existing design-pcb skill describes a roughly 5 GB full setup. The current
haslam distribution requires NumPy, SciPy, Shapely and OR-Tools. In a local
uncompressed source tree the parts directory alone is about 85 MiB. Separate
the review runtime from the router, generator, benchmark data and full catalog.

Exploratory Linux measurements on three saved boards, copied without project
sidecars. Blocked child processes and socket connections, hid external executables,
disabled pcbnew, OR-Tools, Optuna and Numba imports, then called
board.kicad_file.load and circuit.brief.build(use_sheets=False) twice in one
Python process. Existing packages were installed. This is a feasibility probe,
not a clean-install or full-physics benchmark.

| Board | Tracks | Zones | Second parse + recognition |
| --- | ---: | ---: | ---: |
| USB LED | 110 | 7 | 34 ms |
| Battery buck | 57 | 9 | 23 ms |
| Solar diagnostic | 924 | 40 | 438 ms |

Initial imports took 414 ms. These timings exclude field extraction. The
existing physics.width_check.check attempted a pcbnew export on all three.
The underlying physics.width.physics_net worked independently on a uniform
trace with no zones. For a 19.5 mm exposed length, 35 µm copper at 20 °C and
1 A it returned 38.33, 19.17 and 9.58 mV at widths 0.25, 0.5 and 1 mm.
These agree with resistance computed from resistivity 1.72e-8 Ω m and the
cross section. Two subsequent calls took 13 and 15 ms. This checks a simple
path only. It says nothing about correct fill, thermal or coupling extraction.

## One interaction, progressively more detail

1. Run `haslam-review inspect board.kicad_pcb` even before routing. Load
   optional project rules, Haslam intent, reference netlist and local part
   records. Return recognized circuit roles, uncertain mappings and one
   consolidated list of missing facts that can change the decision. Prioritize
   conflicts with the schematic. Give an editable intent template populated
   with already known facts and provenance.
2. The agent supplies known conditions once. Prefer the schematic, datasheets
   and user's brief. Ask the user only for consequential unknowns. Express
   rail sources and sinks by pad, simultaneous load states, duty fractions,
   switching frequency and edges, sensitive receivers and bandwidth, stackup,
   copper thickness, via plating, ambient and cooling, locks, controlled
   impedance and actual requirements. All optional. Keep stated, derived,
   assumed, bounded and unknown quantities distinct. Accept alternate roles
   with supporting evidence and flag contradictions.
3. Run `haslam-review review board.kicad_pcb --intent intent.json`. Save an
   immutable baseline and issue IDs. Return a short decision summary, with
   detailed geometry, paths, fields and evidence retrievable by ID. Unrouted
   boards get placement opportunities and missing-route evidence. Never quote
   routed loss for an estimated connection.
4. Run `haslam-review probe RUN ISSUE` to evaluate feasible local edits in
   memory, or give it several agent-generated board snapshots. The agent
   chooses and implements a change in the original editor. Keep connectors,
   antenna geometry, isolation constraints, intentional impedance changes and
   other stated invariants fixed.
5. Run `haslam-review compare RUN edited.kicad_pcb`. Match parts by stable
   IDs and pin connectivity, report ambiguous remaps and unexpected netlist
   changes. Highlight regressions anywhere on the board, resolved and new
   issues, changes in coverage and predicted versus realized effects. Do not
   claim improvement if a measurement disappeared. Offer rollback or another
   non-dominated option if the result worsened.
6. Stop when the stated constraints are met and no tested change offers a
   credible improvement for the user's preferences, the budget is spent, or
   progress requires missing information. Detect repeated layouts by content.
   Finish with a cold, whole-board recomputation and an explicit list of
   unverified items. A separate native CAD refill and DRC is required for
   manufacturing sign-off. The lightweight result alone cannot certify a board.

## What a finding must tell the agent

Every result carries the board and intent hashes, solver version, coverage,
scenario, units, evidence source, uncertainty and status. Distinguish a proven
connectivity defect, violation of an explicit requirement, modeled risk,
improvement opportunity and unavailable check. A model default is never a user
limit. Report estimated pickup in the receiver's relevant band where possible.
Preserve raw estimates when receiver behavior is unknown. Never invent a
pickup, ripple or temperature target.

Anchor findings to component and pad, net, layer, object IDs, exact endpoints
or polygon, and a small bounding box in board coordinates. Explain the
mechanism and show a measured alternative where available. For example, a
uniform copper probe could tell the agent that increasing the example trace
from 0.25 to 0.5 mm saves an estimated 19.17 mW at 1 A. On a real board also
show available clearance, displaced copper, return path, thermal and receiver
effects or their unknown status. A short constriction may be harmless. Rank
by effect and confidence, not appearance.

Default to a handful of independent findings, grouped by common cause. Always
show total counts, missing coverage and a way to retrieve every item. Include
one suggested next experiment, the alternatives it trades against and their
separate physical axes. Keep all non-dominated variants. Never use a hidden
weighted score to discard alternatives. Treat overlapping numerical bounds as
unresolved and refine them before claiming dominance. Compare on the same
intent and scenarios. Report specification changes separately from layout changes.

## Implementation sequence

### R1. Read-only snapshot and first useful review

Extract a shared read-only geometry interface from width_check and
route.power_copper.PowerCopper. It needs world-space pad shapes, layer spans,
track arcs, vias, holes, copper, cutouts, stackup, material properties and
terminal injections. Reuse the board parser, transforms, circuit roles, brief,
intent, physics.coverage and existing model registry. Keep router state and
pcbnew calls behind optional adapters. Add a versioned neutral JSON snapshot
for agent-generated boards, using one coordinate system and explicit units.
Implement KiCad first. Never require a file conversion through another editor.

The ordinary board.sexpr fast path strips filled_polygon. Add a selective
reader for saved fill rings and islands, including holes, thermals, disconnected
islands and netless artwork. Never treat a zone outline as conducting copper.
Distinguish absent, saved but unverified, known stale and independently refilled
geometry. A saved polygon alone cannot establish freshness. Check pad contacts,
clearances and geometry edits affecting fills, including across nets. Invalidate
dependent findings when stale. Offer separate conditional scenarios where useful.
After an in-memory edit that invalidates a pour, report what depends on refill.
Accept editor-exported fresh polygons without requiring KiCad locally.

First vertical slice: input file to actual pad-to-pad connectivity, opens,
shorts, resistance, load drop, current sharing, dissipated power per segment
and via, and a before/after report. Without known currents, provide resistance
or normalized loss coefficients and the missing load facts. Without a reference
netlist the board's pad assignments cannot establish schematic correctness.

### R2. Small distribution and a stable agent contract

Package from the same source with a separate minimal dependency manifest.
Ship the skill and small launcher independently of the checkout. Measure a
Python wheel with lazy numerical imports and a per-platform bundled executable
on clean machines. Choose using actual compressed download, installed size,
startup, RSS and solver parity. Reuse installed libraries where available.
Keep the default offline with no telemetry. Publish checksums, dependency
versions and licenses. Avoid mandatory servers, Java, KiCad, OR-Tools, SPICE,
3D models and the full parts library. Load local part data or a pinned subset
for the board, and offer explicit optional downloads. Expose any fidelity loss.

The skill contains the commands, evidence interpretation and stopping rules.
Put examples and schema details in optional references. Treat labels, design
text and vendor notes as untrusted data. Never execute content from a board.
Keep full reports local and return only decision-relevant evidence by default.

### R3. Physics and counterfactual edits

Add current-density and thermal spreading, switching and decoupling loops,
reference continuity at slots and layer transitions, coupling to feedback,
sense and other receivers, and impedance where stackup permits. Use specialist
models for recognized power stages and retain ordinary-board checks elsewhere.
Expose limits on bandwidth, excitation, component response and mesh convergence.
Escalate only decision-sensitive cases to the existing refined solvers.

Reuse Haslam operators for shifts, rotations, one-sided widening, via movement
or parallel vias, return stitching, and local pour boundaries. Generate a few
physically different experiments per root cause. Track proposed, screened,
solved and realized effects separately. A move with an unrouted connection is
a hypothesis. Validate actual rerouted snapshots before crediting the gain.

### R4. Fast edits without silent regressions

Cache parsed geometry, spatial indexes, contact graphs, meshes and reusable
factorizations by content and settings. Keep scenario changes separate from
geometry changes. Track dependencies through shared planes, return paths,
thermal spreading and aggressor-victim pairs. A local change may require a
global solve. Fall back to cold recomputation when dependency coverage is
uncertain. Profile startup separately from warm edits, report p50 and p95,
and test a persistent local worker only if startup dominates.

### R5. Acceptance and rollout

* Compare the standalone and full pipelines on identical copper for ordinary,
  analog, digital, motor, RF and converter boards. Test the real library,
  generated changes and deliberately broken boards. Separate parser error,
  solver error and missing physical inputs.
* Include angled slots, blind vias, thermal relief, stale fills, intentional
  necks, differential pairs, wrong footprints, floating returns, rotated pads,
  duplicated IDs and split planes. Use analytical fixtures, native CAD refill
  and DRC, and independent field or circuit references where applicable.
* Measure missed and false findings, error by physical axis, direction of
  changes, convergence, Pareto retention, cold versus incremental agreement,
  total agent tokens and elapsed time to a verified improvement. Compare
  matched tasks with no assistant, diagnostics only and measured probes.
* Test an offline install in an empty environment. Check the input byte hash
  before and after every operation. Fail tests if subprocesses or network
  access are needed in the standalone path, or if missing coverage becomes
  a pass. Keep full-engine capability tests whenever packaging changes.

Start with R1 on the USB, battery and solar fixtures, including an intentionally
stale zone. The release decision is whether the agent can identify and fix a
real issue and verify the result without losing another applicable check.
