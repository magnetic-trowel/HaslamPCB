# R8 • Which PCB decisions benefit from a model?

This is a within-draft experiment and a separate placement experiment.
See [R7](review-r7.md) for the starting evidence. Hold the schematic,
design rules, draft, available actions, effort, operator and scoring
constant when testing how to give advice. Compare power distribution
separately from placement so an early collision does not hide a useful
copper improvement.

## Design principles

A uniform trace with width w, thickness t and length l has resistance
ρl/(wt). Doubling its width halves this isolated resistance at any current.
The absolute loss saved scales with the square of current at fixed resistance.
For a loaded board the local current depends on actual copper, including
pours and parallel paths. Do not assign net current to every branch. Show
what the trace costs at the specified load and how much of the net loss
it represents. Retain normalized resistance and voltage drop even for
low currents. Protect controlled impedance, Kelvin, RF and intentional
width transitions. The user owns permissible changes.

- [TI AN-1229](https://www.ti.com/lit/an/snva054c/snva054c.pdf) and
  [Analog Devices AN-136](https://www.analog.com/en/resources/app-notes/an-136.html)
  motivate tracking return continuity and high-dV/dt area alongside resistive
  loss. A larger switch node can create additional coupling.
- [Rail routing with competing space demands](https://scholars.lib.ntu.edu.tw/entities/publication/c937d895-32fb-4456-9b55-c8d739b1f76c)
  motivates allocating copper across paths jointly. Preserve low-current
  measurement paths and return capacity when enlarging supply rails.
- [Kambhampati et al.](https://proceedings.mlr.press/v235/kambhampati24a.html)
  describe combining a generative proposer and external verifiers. Test the
  reverse direction as well. A model can suggest intent or exceptions while
  software generates geometry. [Buçinca et al.](https://arxiv.org/abs/2102.09692)
  tested advice timing and overreliance in humans. This motivates an
  experiment about anchoring, without assuming the effect transfers to LLMs.

## R8a • Characterize, explain and verify local loss

Use the standalone reviewer to combine solved exclusive track dissipation,
integrated current across interior sections, via loss and unassigned shared
copper. Compute conservative available centered widths and report blockers.
Test hypothetical widening by solving again. Give the model compact choices
and access to all the evidence. Test tiny currents, thermal and noise
trade-offs, diagonal copper, branches, redundant pours and incomplete loads.
No hard board-quality cutoff or fixed width preference.

## R8b • Controlled advice

Freeze 29 eligible existing two-layer starts from 36 board/seed groups.
Require a clean R7 route with no preceding copper optimization. Prefer
the earliest eligible attempt and then a fixed arm order. Selection never
uses electrical scores. Seven groups have no such start. See
[fixtures8.py](../../../tools/review/campaign/fixtures8.py) for the full rule.
No human copper, previous agent responses or reference scores enter the
prompts. All treatments see the same geometry and declared currents. Use
Astra 6.3 medium, isolated threads, no tools, one design submission per
condition, the same choice to keep or edit and a common native editor.

Compare unassisted, generic width advice, rail measurements, localized
loss and current evidence, and measured what-if advice. Add a distinct
arm for delegating exact edits when deterministic options are available.
Report option uptake, actual changes, lost feasibility, timing and tokens.
Use two development seeds on six families. Reserve their third seeds and
the other families for confirmation once the intervention is frozen.
Families are known from R7. No claim of previously unseen board designs.
Keep any additional designs local to the deterministic tests.

## R8c • Automatic proposals

Generate simultaneous distributed width and pour alternatives on all
loaded paths. Preserve fixed nets and explicit switch-node restrictions.
Consider arcs, edge space, one-sided expansion, parallel vias and plane
interactions. Compare centered widening, geometric allocation and measured
search. Include exact same-start first-branch results and disclose the
extra cost of additional branches. No method can silently replace the
baseline or count a failed edit as an improved layout.

## R8d • Placement

Test the original agent and deterministic starting placements, R7 local
projection and joint placement including return and feed corridors. Evaluate
with fresh routing, fixed connectors, matched budgets, independent mechanical
checks and preserved originals. Test where the automatic placer should
reject impossible geometry and return actionable constraints to its caller.

## R8e • Hybrid and iteration

Compare late combination to early recommendations. Let the model propose
while a parallel deterministic engine tries its own edits, or let it direct
the engine. Keep the raw model design, unchanged baseline and every verified
branch available. Measure which unique improvements enter the archive and
which the actual selector retains. Report cost, including rejected attempts.
Test subsequent rounds only as separately labeled experiments.

## R8f • Independent evaluation

Native refill, opens, DRC, netlist fidelity, mechanical checks and preserved
constraints precede comparison. The primary electrical endpoint is the
change in summed diagnostic copper loss under identical explicit probes.
Also report per-net loss and drop, worst drop, high-dV/dt copper area,
inductance, victim pickup and full-backend coverage when available. Compare
matched endpoints on distinct meshes. Require separated samples for strict
directional wins. Missing measurements remain unresolved. Show changes
relative to each input, to ordinary editing and to human references, along
with trade-offs. Count failures separately and also score retaining the
baseline on failure. Use paired comparisons clustered by board family.
The DC paths share the sheet solver. Validate independently against exact
test circuits and a separate numerical method. Hardware and project-specific
assembly verification are outside this trial.

## R8g • Preserve the idea, delegate the arithmetic

Use matched replacements on the original parent. For each ordinary attempt
test a deterministic projection of the exact same idea with no extra
model turns. As separate alternatives, give Astra its own previous proposal
and native feedback. Compare one further unaided attempt with one including
width experiments. Every edit is a full replacement on the same original.
Do not reveal hidden scores. In a separate intervention, show choices on
nine measured branches with and without a provisional recommendation.
Record all native failures and cost. An observed drop in yield does not
justify hiding the rejected raw edits.

The first current-cut method failed rotated strips and dead stubs. Retain
the first experiment. Repeat both current-dependent advice arms on all
eligible starts using conservative weak-form flux. Never pool responses
from the two numerical versions. Reuse a deterministic result only on
an identical parent and an identical editor request. Treat development
reruns as tuning. Retain a separate external local test with new designs.

## Release check

Exercise a separately installed wheel without a CAD installation or
checkout on the import path. Have a fresh agent operate the skill on
two examples without seeing the implementation or answer keys. Refill
its staged files and compare all edited geometry, protected fills, native
results and electrical measurements. Keep advisory counts, provisional
estimates and final observations distinct. Record unsupported cases.

Periodically ask which stage prevents a feasible improvement from reaching
a user. Compare elapsed time, tokens and measured changes against unaided
and reference layouts. Prioritize the smallest interface that exposes the
choice, material downside, omitted evidence and next check. Move
investigations without a concrete decision impact to follow-up work.
