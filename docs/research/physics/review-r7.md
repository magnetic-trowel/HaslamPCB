# R7 • Reviewing and editing PCB layouts with Astra 6.3

Read the [offline skill](../../../plugins/haslam/skills/review-pcb/SKILL.md),
[implementation plan](review-r7-plan.md) and [campaign guide](../../../tools/review/campaign/README.md).

## What changed

| Work | Implemented | Boundary |
|---|---|---|
| R7a | Immutable SQLite checkpoints with content hashes, parent links, requests, verification evidence, failures and restoration of project sidecars | The caller supplies evidence. The editor must verify the restored files. |
| R7b | Pin and geometry inventory, mechanical and access conflicts, keepouts, declared scenarios and explicit uncertainty on neutral and native inputs | Planar. Supply real connector and hardware envelopes. An inventory cannot infer mating access from the netlist. |
| R7c | Placement alternatives, rotated pad relationships, separate distribution and loop objectives, local projection of proposed poses with rollback | The diagnostic replay tests translations at fixed requested angles within 3 mm on a 0.25 mm grid. No guarantee of a globally legal solution. |
| R7d | One-sided copper, chords, slot bypasses, parallel vias and pours with neighboring plane effects, native writer in the harness | Only the native editor can confirm a refill. Protected nets and intentional width changes need explicit intent. |
| R7e | Retain the parent and alternatives, replay matched loads and endpoint identities, preserve fine results and retry repeated meshes, return extremes and unresolved alternatives | Two editor branches in the campaign. No unrestricted multi-generation search. Numerical sample ranges are sensitivity checks. |
| R7f | Separate cold checker, hashes, paired measurements and named observation scopes, CAD files, DRC, CSV and renders | Native checks and physical models still have blind spots. This pilot does not establish assembly, stability, functionality or hardware performance. |

The release wheel is 293,918 bytes with SHA-256
`cec25bca8c99e166e53bff74e22d80c1a0904ebbe7a12925a83614b5a6d932da`.
An isolated offline installation exercised planning on 12 boards, replay
on four R6 groups and copper proposals on a new routed layout. The trial
used the earlier frozen build
`6b153bea641c559f8c5d3e6fe4a48e90c732a201b8e1eb001109e4163d324fd6`.
Later legal projection changes were evaluated separately.
The release and trial are development builds of 0.4.0. Identify by hash.

## Protocol

Twelve real two-layer fixtures, three routing seeds (211, 347, 569),
four feedback conditions. Four boards appeared in R6. The sample is heavy
on power circuits and does not represent dense BGA escape or RF.
Each session started from the same schematic connectivity, locked interfaces,
pin coordinates, bounding boxes, outline, test probes and optional seeded
unrouted poses as its matched peers. Free original placements and copper
were removed. The common placer had 25 seconds. The editor supplied a
ground plane and default project rules. Source-specific fabrication rules
were unavailable. Human references retained their copper and were refilled
and checked under the common rules.

One read-only Astra 6.3 medium-effort thread per job. It chose poses, saw
the routed result, requested another placement or a copper edit, then chose
A or B. All groups received native feedback. Measurements, proposals or
both were inserted by the host according to treatment. This tests delivered
information, without testing voluntary discovery of the installed skill.
All arms had the same limits of two boards, 95 seconds and two rounds per
reroute. Editing widths on an existing route may finish much earlier.
These are matched opportunities. Actual elapsed times and tokens differ.
Model time includes service latency. Concurrent workers share resources.
Setup and grading are excluded from editor calls. No human time
budget is known.

Preflight exposed an anchor mismatch, generated project metadata differing
by file name and an unsafe native deletion path. The adapter was corrected
and affected edits replayed from the same decisions before final choice.
Aborted adapter trials are excluded. The independent grader reopens the
saved output, refills, runs native DRC, compares geometry and connectivity
to the source, and extracts diagnostic losses and drops at requested 0.5
and 0.25 mm pitch. It uses independent pad extraction and the same underlying
sheet kernel as the skill. For layouts without native errors or opens,
the full backend also evaluates inferred operating conditions at 0.42 and
0.32 mm with half-pitch switching cells. It retains all returned corners,
cells and observer scopes. Review cell, victim and assumption matches before
drawing conclusions from those values. Through-hole layer ambiguity can
prevent loop estimates. MC34063 lacks complete excitation coverage.

The first ranking test is feasibility. Compare diagnostic copper sums only
within one board, on distinct probe meshes. Count a directional difference
only for disjoint sampled ranges. The render chooses the lowest fine-mesh
probe sum among eligible final selections for display. These sums combine
the declared test currents. They are distinct from full-backend copper
estimates and from actual converter efficiency. Preserve per-net loss and
drop alternatives in frontiers.csv.

## Results

All 144 threads returned all three decisions. The independent process
verified 288 edits and 12 human layouts. Six campaign tests and 323
reviewer, geometry and solver regression tests passed.

| Feedback | Clean / 36 | Eligible | Lower / higher vs ordinary | Lower / higher vs human | Median model + editor s | Total tokens |
|---|---:|---:|---:|---:|---:|---:|
| Ordinary | 22 | 22 | — | 9 / 10 | 125.1 | 1,838,763 |
| Measurements | 24 | 23 | 10 / 7 | 12 / 9 | 136.9 | 1,871,042 |
| Proposals | 24 | 23 | 6 / 11 | 8 / 12 | 128.9 | 1,851,656 |
| Both | 23 | 22 | 6 / 11 | 9 / 10 | 132.3 | 1,909,928 |

Counts compare paired diagnostic loss. The remaining rows include matching
samples, overlap and unavailable comparisons. For full nominal copper versus
the human layout, lower / higher counts were 8 / 9, 10 / 8, 7 / 12 and 7 / 8
in table order. Multiple seeds reuse one human reference. The small number
of independent families and low paired eligibility preclude a reliable
superiority claim. Measurements alone were the most promising treatment.

First attempts passed 28/144, revisions 88/144 and final selections 93/144.
All 93 sessions with at least one clean board selected one. Among selections,
10 had unconnected items, 39 had native errors and 25 had planar failures.
These overlap. No failed layout was eligible. The editor and cold verifier
agreed on feasibility on all 288. Of the 93 clean selections, 90 supported
distinct measured probe comparisons.

Across 54 eligible layouts with editor measurements, median absolute
relative difference from fine independent probe sums was 0.58%. All nine
comparable clean revision pairs with disjoint sample ranges agreed in
direction. Both paths use the same sheet kernel. This checks extraction
consistency, with limited evidence about physical accuracy.

The per-net loss and drop archive comprised 120 eligible layouts including
references. The range frontier retained 36 entries including all 33
fine-mesh nondominated entries. All 33 were human references or selected
boards. This measures preservation within the observed set on those axes
only. It says nothing about missed designs or other objectives such as EMI.
The total elapsed call times for the four groups were respectively
1,706 / 3,395, 1,710 / 3,538, 1,685 / 3,501 and 1,618 / 3,712 seconds
for model / editor. These sums overlap across concurrent sessions.

### What Astra actually used

Of 144 first requests, 142 supplied coordinates, one selected a proposed
floorplan directly and one accepted the start. Revisions comprised 108
placement requests, 16 custom copper geometries, 11 track or net width
edits, five resets and four explicit copper options. A session may borrow
parts of a suggestion without selecting its ID. An option on a menu is
weak evidence that the model will use it.

### Layouts worth inspecting

The table gives fine probe loss and maximum modeled cell inductance for
three boards. The same direction versus the human holds on both meshes.
Absolute values depend on the excitation and inferred stackup.

| Board and source | Probe mW | Full nominal copper mW | Loop nH |
|---|---:|---:|---:|
| TPS5430 human | 7.733 | 9.521 | 1.416 |
| TPS5430 measurements 347 B | 3.445 | 3.122 | 1.233 |
| TPS5430 proposals 347 B | 3.542 | 3.167 | 0.796 |
| MT3608 human | 3.534 | 16.456 | 8.352 |
| MT3608 proposals 569 B | 0.605 | 2.614 | 1.267 |
| LM2596 human | 14.071 | 2.723 | 9.863 |
| LM2596 ordinary 347 B | 46.419 | 11.936 | 6.952 |

On TPS5430 a small increase in the displayed diagnostic sum buys substantially
less modeled inductance. The two full copper ranges overlap. On LM2596
even the best AI diagnostic loss is over three times the human value.
The AI improved loop inductance while giving up distribution performance.
The human CH340C reference failed default clearance checks. No CH340C
selection was eligible. IR2101 and TPS565201 human references failed
planar checks. These three comparisons do not count as wins.

### Separate placement intervention

We replayed the first 12 archived requests while improving the placement
check. Requiring a gap between bodies at exact tangency disturbed an
already clean buck, increasing its loop inductance. We preserved tangency
when no clearance was required, retained explicit edge checks, then tested
the next 24 requests separately. These are disjoint requests on overlapping
families. No extra model calls. All reroutes were independently checked.

| Replay | Clean before | Clean after | Unchanged passes | Adjusted passes | Passes after rollback |
|---|---:|---:|---:|---:|---:|
| Development | 5/12 | 11/12 | 5/5 | 3/4 | 3/3 |
| Next 24 | 3/24 | 19/24 | 3/3 | 10/14 | 6/7 |

All 36 ended mechanically clear. Fixed USB edge contacts caused four
clearance errors on each of five layouts. One TP4056 reroute had 54
unconnected items after congestion. Reject it. The original attempts had
no opens. Retain existing clean copper until the new branch passes.

### Remaining work

Use projection in the live editor before committing each placement. Report
any adjustment to the agent. Reserve power distribution room while placing,
and offer a branch that changes copper without disturbing a clean topology.
Retest on new boards, especially dense and connector-constrained cases.
Match original fabrication rules, review mating and assembly independently,
compare higher model effort at equal time, and test visual feedback and
longer searches separately. Hardware correlation, independent physical
solvers and controlled intent changes remain open.
