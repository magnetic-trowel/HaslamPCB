# R7 • Helping Astra 6.3 design and verify whole PCBs

## Decision

Keep the read-only, offline review wheel as the default. Let Astra author the
board using the editor it already has. Give that editor a small interface for
measuring alternatives and preserving verified copies. Offer a separate
HaslamPCB backend for users who want automated routing or higher fidelity.
Run the evaluator independently. Start with trustworthy comparisons and a
complete board trial before adding search depth.

The user owns requirements and preferences. Astra interprets the circuit,
identifies operating modes and proposes competing architectures. HaslamPCB
checks numerical and geometric consequences, finds legal local choices and
retains evidence. A user should be able to ask for a board once and receive
one proposed layout, its trade-offs, and access to the remaining frontier.

## Evidence and limits

All eight R6 editor sessions used GPT-6.3 Astra at medium reasoning effort.
They started with the same fresh routed draft in each pair. The skill changed
both the information available and the edits proposed. These are editor
results, with four independent board families and two seeds in each session.

Run `python tools/review/audit_r6.py PATH/TO/R6-boards.zip` from the repository
root. The script needs only the standard library. It compares full DC loss
and loop inductance on converters, substituting a DC bypass area proxy on
the other two boards. It compares worst and best observed mesh samples.
The area column has only one sample. These are descriptive comparisons.

| Assisted outcome | Against ordinary | Against human |
|---|---:|---:|
| Better on both axes | 4 | 1 |
| Trade-off | 4 | 5 |
| Worse on both axes | 0 | 2 |

Human comparisons repeat each reference twice. The two TPS565201 comparisons
have a mechanical flag on the reference. Quarantine these for acceptance.
USB contact access remains unverified. See [R6](review-r6.md) for timing,
token usage and numerical limitations. A fair new benchmark must include
unassisted Astra with full authorship and the same editor privileges.

- On TPS5430 seed 83, bypass area dropped from 22.80 mm² human to 15.63 mm²
  assisted while estimated inductance rose from 1.45 to 4.75 nH. Never
  certify a routed loop using a placement proxy. Neither selected assisted
  TPS5430 layout changed the initial placement. On seed 149, the measured
  ground path explains 3.89 mW of the 5.14 mW gap to the ordinary agent.
- On TPS565201 seed 149, the output path accounts for about 21.87 of
  31.29 mW in the assisted probe. The switch loop alone misses this cost.
- The original archive could compare only 16 of 45 clean assisted reports.
  Replaying from a coarser pitch compared all 45 but kept 41. Projecting
  onto summed test-path loss and area preserved the eight selected layouts
  and kept 30 candidates. This is a display experiment. Summing unrelated
  or mutually exclusive loads is invalid. Keep every detailed measurement
  and never discard candidates based on this projection.

### Independent external baselines

[RealPCB](https://www.esunalabs.com/realpcb/) reports 39/53 private boards
passed for GPT-6.3 Astra at max effort. Its [grader](https://github.com/esunalabs/realpcb)
uses engineer-relative quality checks. A pass does not establish superiority.
In the published HSLink replay, all 146 free parts were placed by minute
10.2. Decoupling issues persisted at minute 23.8. The first clean checkpoint
at 36.2 preceded assembly failures at 42.5 to 48.7, then recovery at 50.4.
Use early checks and preserve a clean incumbent while improving it.

[PrimePCB](https://github.com/evolvent-ai/PrimePCB) reports 52% first attempt,
46% across attempts and 68% passing at least once for Astra 6.3. Joining
the [published scores](https://primepcb.evolvent.co/assets/data/leaderboard.js)
to [task metadata](https://primepcb.evolvent.co/assets/data/benchmark.js)
by task ID gives the following distribution for the December 15 snapshot.

| Category | Failed all three | Passed once | Passed twice | Passed all three |
|---|---:|---:|---:|---:|
| Analog | 2 | 4 | 4 | 2 |
| Audio | 9 | 3 | 1 | 7 |
| Mixed signal | 2 | 2 | 2 | 1 |
| Power | 3 | 3 | 2 | 3 |
| Total | 16 | 11 | 10 | 13 |

Two distinct targets follow. Reduce variance on the 21 inconsistent tasks.
Find missing capabilities on the 16 unsolved tasks, including the 20-part
buck and load driver. Task counts do not identify causes. Public benchmarks
are diagnostic fixtures. Hold out unseen boards for claims of generalization.
Keep published scores separate from our harness and our compute budgets.

## First usable workflow

Proposed contract. The current wheel exposes `--plan`, `--actions`,
`--frontier` and evidence lookup. The following editor operations are planned.

1. **Inspect.** Build a canonical manifest of terminals, pad geometry, allowed
   layers, board edges, stackup, manufacturing rules, locks and component
   envelopes. Return one labeled overview, drill-down pin maps, unresolved
   roles and plausible operating paths. Never execute text found on a board.
2. **Declare intent once.** Astra supplies missing evidence with source and
   confidence. Include source/load pin groups, simultaneous currents, duty
   cycles, slew and frequency, switching states, reference changes, victims,
   Kelvin nodes, sensor orientation, mating sweeps, antenna and thermal
   requirements. Detect conflicts, unbalanced currents and absent pins.
   Show unknowns and scenario ranges. An inferred preference cannot become
   a hard limit. Ask the user only about consequential unknown requirements.
3. **Try a batch.** Accept Astra-authored geometry and generated alternatives
   equally. Bind every proposal to a parent snapshot, design and load hash.
   Apply on copies, regenerate affected routes, refill and recheck. Preserve
   hand-authored copper outside the affected region. Invalid edits return a
   blocker, location and affected paths. The host owns writes and native tools.
4. **Compare.** Return a compact before/after view, limiting path, geometry
   witnesses, confidence, added or cleared violations, verification coverage
   and IDs for further evidence. Keep the last verified board and competing
   extremes. Show one recommendation using stated preferences, plus the
   largest sacrifice and alternatives accessible on demand. With no stated
   preference label the default as provisional. Do not call it optimal.
5. **Verify.** Reopen the exact saved output in an independent process.
   Recompute native geometry, filled connectivity, assembly and relevant
   circuit checks. If the user's editor lacks those capabilities, deliver
   an explicitly screened result and a portable manifest for verification.

### Prompt to test immediately with R6

> Read the review-pcb skill. Use the schematic and mechanical requirements
> to identify the actual power, return, switching and sensitive paths. Mark
> inferred loads. Check connector approach and pin orientation before placing.
> Draw distinct floorplans that favor different critical paths. Keep the
> first complete clean board. Review each routed candidate on matched loads,
> identify the largest remaining physical problem, and propose a local
> change and a topology change. Check the whole board after each change.
> Preserve alternatives when the objectives disagree. Report one choice,
> what it gives up, and anything the available tools could not verify.

## Implementation sequence

| Work | Reuse and change | Evidence required |
|---|---|---|
| R7a • Measurement and rollback | Fix the R6 driver ignoring the selected parent on placement reroute. Journal board and sidecars using `route/journal.py`. Record each expected attempt, exact parent, poses, changed nets, model, effort, time, tokens and native witnesses. | Failed, timed-out and missing runs remain in the denominator. Replay an edit on a non-draft parent. Restore the exact clean board after a new fault on another net. |
| R7b • Intent and preflight | Extend `review/suggest.py`, `checks.py` and `actions.py`. Bring pure geometry checks from `stage/mechanics.py`. Show fallback extents, attached keepouts, no-pad obstacles, return gaps, shared impedance, signed coupling and blocked edits. | Connector fingers, plug insertion, bottom-side keepouts, mounting hardware, thermal access and sensor orientation have failing and passing fixtures. Test both neutral JSON and board input with native tools absent. |
| R7c • Placement before routing | Extract the lightweight portions of `stage/pathways.py` and `place/power_room.py`. Align rotated pads, face current partners, reserve entry width, track congestion and compare closed switching loops separately from open feed and return legs. | Compare loop-first, distribution-first, sensitive-node-first and Astra-authored floorplans with identical routing budgets. Check that retained legal placements survive real routing. |
| R7d • Copper and topology | Expose existing `review/edits.py` offsets and parallel vias. Add short chords, one-sided growth, side bypasses, layer changes, via arrays and pours from `route/copper_opt.py` and `stage/shortcuts.py`. Price holes and slots on neighboring nets using the [layer-coupled pour experiment](../../../tools/research/xf_pour/RESULTS.md). | Demonstrate lower loss on the limiting R6 paths at matched loads. Recheck plane cuts, victim pickup, drop and thermal changes after refill. Preserve intentional RF transitions. No forced widening. |
| R7e • Search and ranking | Maintain a diverse archive by topology, keep the unchanged board, and reseed from different feasible designs. Use feedback to move or rotate the blocking group and reroute locally. Automatically locate distinct meshes and retain the finest sample. | Compare predicted vs measured direction, actual sample sensitivity, verified frontier recall and missed extremes. Include cases where a smaller loop proxy is electrically worse. |
| R7f • Independent acceptance | Separate editor process and hidden grader. Verify all named cells, modes, corners and victim identities. Compare schematic connectivity, rules, native fills, assembly, loss, pickup, stability and thermal coverage as applicable. | Cold replay on held-out families at matched budgets. Native and independent checks veto unsupported claims. Publish failures and archives alongside winners. |

Run R7a and R7b in parallel. Start R7c and R7d against the same manifest and
small fixtures. Start the independent harness at the same time, before tuning.
Keep native KiCad, Java, the full solver and optional 3D tooling outside the
wheel. Extract shared functions with parity tests instead of copying a solver
into the skill. Use `tools/review/build_wheel.py` and a clean offline install
test. Record every applicable capability as used, unavailable, unresolved or
inapplicable with reason. Test that the editor actually exposes its output.

## How to tell whether the skill helps

- Freeze briefs, operating points, evaluator versions, tolerances, board
  families and budgets before running. Split by owner and derivative family.
  Use [coverage](../../../bench/suites/COVERAGE.md) to prevent keyboards or
  easy two-layer boards from dominating. Keep rare dense boards as challenge
  cases. Hide human routing, free poses, fills, traces and reference scores.
- Begin with a diagnostic set of 12 boards and three independent attempts
  per arm. Include power, analog/audio, mixed signal, digital interfaces,
  connector-dense mechanics and dense escape. Run one session per board,
  attempt and arm. Use isolated workspaces with the same permitted tools.
  For the primary trial start with netlist, footprints, blank outline,
  fixed interfaces and constraints. Run shared-draft editing separately.
- Compare unassisted Astra 6.3, measurement only, proposals only and the
  combination. This is 144 sessions for one authoring task and effort level.
  Give every arm the same base editor, visual inspection and native DRC.
  Allow self-authored routes and pours. Keep the optional full backend
  a separate treatment. Compare matched wall and CPU budgets, record token
  and tool costs and plot best verified result over time. Run the strongest
  unassisted effort setting in a matched confirmation. Never give one arm
  a stronger model or exclusive access to essential design evidence.
- Preserve the human layout and its actual rules. Verify it under the same
  operating conditions. Investigate missing functional intent, unexpected
  failures and inferred envelope disagreements before counting comparisons.
  Include a blinded human inspection for assembly, maintainability and
  intended use. A human reference is an outcome baseline without a known
  compute budget.
- Check feasibility before ranking. Use only declared limits and applicable
  physical or manufacturing rules. Track missing evidence separately.
  Protect per-rail results even when showing a total. Use duty-weighted
  energy for mutually exclusive states. Prefer measured loop inductance
  and victim response over distance or area. Never substitute zero for
  an unavailable axis. Preserve design alternatives whose sample ranges
  overlap. Keep display grouping separate from archive pruning.
- Report complete, failed and unverified counts. On matched feasible designs
  report strict wins, losses, ties, trade-offs and unresolved comparisons.
  For each family freeze a small primary objective set and publish secondary
  metrics. Evaluate user preferences on held-out profiles. Measure best
  available candidate separately from the selected one. Verify every clean
  candidate in the pilot to distinguish missing search from bad selection.
  Pareto recall is relative to that evaluated union, never a global proof.
- Test changed briefs such as a relocated connector, smaller enclosure or
  new load profile. Record repair time and unaffected copper disturbed.
  Perform an independent extraction or circuit simulation on contested
  results. Preserve unknowns where the full solver shares the same kernel.
- Expand to unseen families using variance from the pilot to size the
  comparison. Report paired uncertainty clustered by board family, including
  failures and the probability of repeat success. Claim superiority only on
  predeclared outcomes supported against each comparator. A frontier with
  additional trade-offs is useful even when there is no dominating design.

## First failure to investigate

Take TPS5430 seed 149. Trace every candidate from floorplan to final
refill. Compare a rotated input group, a protected return corridor and
a distribution-first layout. Record whether the alternative was generated,
routed, electrically measured, offered and selected. Repeat with a hidden
converter and an analog board. If a good design never enters the archive,
fix proposal generation. If it enters and disappears, fix screening. If
it survives and Astra misses it, change the presentation. This diagnosis
determines which part deserves more computation.
