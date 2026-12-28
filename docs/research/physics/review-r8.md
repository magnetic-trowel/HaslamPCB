# R8 • Where should an LLM help with a PCB?

**Have the model supply intent. Have the program fit, verify and compare
copper. Keep the model’s layout as a competing candidate.** On 29 routed
drafts, an ordinary model edit saved 46.1% of diagnostic DC copper loss on
average. Two automatic trials saved 72.3%. Including the existing model
edit alongside them saved **76.2%**. Each failed or blocked attempt kept
the input. The automatic method supplied 18 selections and the model 10.
One draft required a refill before comparison.

The hybrid reduced both diagnostic copper loss and worst loaded-net drop
on all 28 selections. It beat the human layout on both measures in 23 of
24 comparable cases. **Nine** of those 24 comparisons had a worse
individual rail measurement. Switching-node loss rose against the input
in **all 11** comparable switching cases. A DC win cannot establish
efficiency, stability, EMI performance or fitness for manufacture.

Use the [skill](../../../plugins/haslam/skills/review-pcb/SKILL.md),
[offline package](../../../tools/review/README.md) and
[worked edit loop](../../../plugins/haslam/skills/review-pcb/references/improve.md).
The [study plan](review-r8-plan.md) and
[reproduction guide](../../../tools/review/campaign/R8.md)
describe the trials. The [release audit](../../../tools/review/campaign/release8-results.md)
distinguishes the frozen experiments from the 0.5.12 release checks. Results
describe specific simulations and library boards. No hardware was built.

## How to use the result

1. Compare any independent netlist against the actual pad assignments.
   The model reads the schematic, parts and connections. It identifies
   operating states, currents at actual pins, intentional necks, sensitive
   references, locks and access requirements. Ask for missing facts together.
   A resistance measurement is still useful when the operating current is
   unknown.
2. The local program computes connectivity, loaded fields, current sharing,
   losses and return risks. Inspect one short card first. A proposed width
   reflects available space, including blockers. The cost of changing a pour
   can occur on another rail.
3. On a clean draft, try a joint edit and an alternative that limits
   switching copper or asymmetric pad entry. The model can also suggest a
   different grouping or path. Have the software fit the idea to free space.
   Keep the original and try each candidate on a separate copy. Use the
   optional host's `--candidate` with an existing same-placement board.
   Use `--count 3` to try intermediate switch copper where offered.
4. Refill, check native rules and opens, verify parts, mechanical access and
   protected geometry, then compare the saved copies under identical loads.
   Inspect the alternative and what the preferred choice sacrifices. Use the
   complete table or select a different objective when the design warrants it.
   Check the first extra candidate in `check_next` before pruning on omitted
   physics. There is no universal ripple, pickup, width or efficiency cutoff.

```sh
haslam-review board.kicad_pcb --netlist
python tools/review/review_source.py board.kicad_pcb circuit.net
haslam-review board.kicad_pcb --loads loads.json --checks checks.json --pitch 0.5 --refine --assist > run.json
haslam-review --report run.json --next
haslam-review --report run.json --variant all
```

The second command is optional. Run it from the kit or repository when
you have an independently exported XML netlist. Resolve differences first.
The reviewer can read, measure, propose and stage without KiCad or a model
connection. Python 3.11+, NumPy, SciPy 1.12+ and Shapely 2.1+ are required.
The companion host can run native KiCad 10 checks when separately installed.
Without a native editor, keep the proposal pending. Staging clears stale
fills. Even a native DRC pass cannot establish electrical intent or assembly
yield. Use the checked project's complete board, rules and settings.

When there is another verified revision, compare it using the same load
and check files. Read the saved comparison once with `--next`. Look at
`drive_mohm` for pulsed loops, `check_facing` for switching copper and
`check_neighbors` for changes across the stack. Use `--summary --limit 0`
on that report to compare `drive_area_mm2` with `drive_mohm` across all
choices. A loop can have similar copper area and different shape. If a drive
lacks a receiver, ask for the sensitive path and actual switching edges.
An unmeasured signal has no pickup result.

The [source audit](../../../tools/review/campaign/placement8-inputs.md)
matched 218 components, 581 of 585 exported terminals and all 99
explicitly tested terminals. It found four missing GND assignments on
two buck6 connectors, a 5.00 versus 5.08 mm pitch question on buck5 and
an unused trimmer land on down1. Eight generated signal labels had
changed while preserving the same connections. The separate
[source checker](../../../tools/review/review_source.py) distinguished these
cases without invoking KiCad. Confirm the parts, pad functions and actual
operating currents before treating a sample as a physical design.

## What was measured

R7 supplied 12 families and three seeds per family. Eligibility used a fixed
order over clean unpolished routes, independent of their electrical scores.
**29 of 36** starts from 11 families qualified. Seven had no eligible route.
These are the same parents for all copper treatments. Twelve starts were
development cases and 17 were reserved comparisons, including six additional
seeds of familiar families. The R7 boards themselves were familiar. This
study cannot estimate success on a random new schematic.

The primary score is the per-draft percentage reduction in the sum of
copper dissipation for the supplied terminal probes. Each probe is a
balanced current pattern on a net. Some probe patterns stand for separate
diagnostics. They do **not** establish the efficiency of a converter, true
switch RMS currents or a simultaneous board power budget. Worst drop is the
largest loaded-net drop. Report both and inspect individual rails. At fixed
current and temperature a uniform trace has R = ρℓ/(wt), drop IR and loss
I²R. Doubling the width halves its isolated resistance. At 10 mA, saving
20 mΩ is 200 µV and 2 µW. The value of either depends on the circuit.

For a real board, integrated transverse flux estimates actual branch current.
The loss attributed to one stroke excludes shared copper. The report
separates vias, unresolved or shared areas, resistance per millimetre,
and a stroke's share of net loss. A narrow stroke carrying little current
can be harmless or intentional. In six of 31 actionable drafts the stroke
with highest exclusive loss was **not** the narrowest. In seven, a GND
fill constrained a centered width. All seven could use more width after
refill. Check the displaced return on every such edit.

Each editor treatment starts from the same input. A bad submission earns
zero improvement by keeping the input. Count actual failures separately.
A human layout is evaluated once with the same probes and project
constraints and reused across seeds. Only 25 of the 29 starts have a
comparable human. The host's missing-fill case removes one further paired
comparison. Statements about multiple seeds on one human board are paired
results, not independent human designs.

## Who should do what?

The campaign used 483 separate, single-turn Astra 6.3 medium sessions
without tools. Inputs, unique sessions, final messages, tool events and
usage receipts were checked by [usage8.py](../../../tools/review/campaign/usage8.py).
These were constrained experiments with a common editor. The model saw no
human copper or independent grade. Total reported input plus output was
8,017,756 tokens, including 3,606,784 cached input tokens. Median traffic
was 16,343 tokens per turn. Summed session time was 11,971 seconds and
median session time was 23.86 seconds. Parallel sessions overlap in time.

| Task | Matched trials | Observation |
|---|---:|---|
| Recognize high-dV/dt nodes | 48 | Names alone identified 2 of 6. With parts, values and anonymous connections the model identified 6 of 6 with no false positives across 38 candidates. Adding pin names or automatic hints gave the same classifications. |
| First copper submission | 145 | Five ways to brief the model on each of 29 identical drafts. General advice and numbers alone gave no reliable edge over ordinary editing. |
| Repeat current-based advice | 58 | A corrected field integration replaced a stroke-current method that failed on rotations and dead ends. Keep the original trials visible and count the rerun separately. |
| Delegate or draw | 58 | With the choice of custom geometry or a program option, the model still drew its own edits on 20 of 29 starts. |
| Respond to native feedback | 58 | A retry reached 20 eligible drafts. Supplying more width experiments on retry reached 15. Both consumed a second model turn. |
| Pick after measurement | 58 | Showing the provisional recommendation changed mean retained savings from 78.28% to 78.34% on the nine-option comparison. |
| Explain the choice | 58 | All four requested fields were correct on all 29 pairs with both the records and the short briefing. The short briefing saved 77,242 reported tokens, about 18%. |

The original automatic role hypothesis found five of the six switched
nodes and missed the motor half bridge. The revised rule found all six on
a retrospective replay. The model still has a useful job confirming intended
operation, exceptions, and evidence that a netlist cannot supply. The
classification study had only six positives. Its anonymized arm retained
part references, values and connectivity.

## A choice the user would actually see

On TPS5430 seed 569, the optional host compared two automatic edits and
the model’s existing route. These are fine-grid values from the independent
check of the saved copper. They differ slightly from the lightweight
estimates because of via contacts. The human is a separate reference.

| Copper | Probe loss | Worst drop | New land warnings vs input |
|---|---:|---:|---|
| Human | 7.733 mW | 7.033 mV | — |
| Input | 7.159 mW | 8.541 mV | — |
| Model edit, selected | 1.705 mW | 1.906 mV | C3 |
| Automatic joint edit | 2.163 mW | 2.882 mV | None |
| Compact option | 6.306 mW | 7.668 mV | None |

The automatic edit had a lower estimated bypass resistance than the
selected one, 1.031 versus 1.185 mΩ. The model saved about 458 µW of
diagnostic loss while introducing a C3 land warning. Compare AC loss
under the actual waveform and confirm soldering before accepting either.

### Earlier placement follow-up

On the joint TPS5430 placement at seed 211, the human board measured
7.733 mW and 7.033 mV. The initial joint route measured 9.384 mW and
12.612 mV. The public review changed the decision.

| Option on the same placement | Probe loss | Worst drop | Added switch area | New land warnings |
|---|---:|---:|---:|---:|
| Lower DC loss | 3.143 mW | 3.992 mV | 1.37 mm² | 2, at C1 and D1 |
| Smaller switching and assembly impact | 4.871 mW | 5.433 mV | 0 mm² | 0 |

Both options beat that human reference on the two DC measures. The warning
is a screen for soldering imbalance. Projected overlap is a screen for
electric coupling. Inspect victim impedance, fringing, reference continuity
and actual excitation before deciding. The human comparison and the
comparison with the parent answer different questions.

## Measured trade-offs

The [public driver](../../../tools/review/campaign/driver8-results.md)
was run on saved projects with the installed wheel. These figures cover
the two automatic trials alone. Of 29 starts,
28 reached comparison, with both trials checked. The input and two edits
give 84 physical copies. All 28 selected edits reduced both DC measures on
the independent check. Mean loss reduction among those 28 was 74.91%.
Counting the blocked start at zero gives 72.32%. The selected board beat
the human on both measures in 23 of 24 comparable cases. The alternative
beat the original on both in 21 of 23 and the human in 14 of 20.

The counts below require both the same observer and a compatible excitation.
Missing measurements stay out of each denominator. Lower and higher use
separated sample ranges. The last column includes overlapping ranges.

| Measured quantity | Comparison | Lower | Higher | Overlap |
|---|---|---:|---:|---:|
| DC loss | Choice vs input | 28 | 0 | 0 |
| Worst drop | Choice vs input | 28 | 0 | 0 |
| Loop inductance | Choice vs input | 11 | 0 | 0 |
| Switching-node loss | Choice vs input | 0 | 11 | 0 |
| AC loop loss | Choice vs input | 10 | 0 | 1 |
| Peak victim pickup | Choice vs input | 8 | 3 | 3 |
| Junction temperature | Choice vs input | 21 | 0 | 1 |
| Switching-node loss | Alternative vs choice | 10 | 0 | 0 |
| AC loop loss | Alternative vs choice | 0 | 9 | 1 |
| Peak victim pickup | Alternative vs choice | 3 | 6 | 4 |
| DC loss and worst drop, each | Alternative vs choice | 0 | 23 | 0 |

A smaller switching surface can help one quantity and hurt others. A
single penalty cannot represent these preferences. Preserve the alternative,
the parent and the measurement coverage.

## What stayed on the frontier?

The editor provisionally minimizes the upper sampled loss unless the user
specifies another axis. It retains the input, unresolved cases and the
nondominated choices. It uses separate per-rail ranges to catch cancellation
between feed and return. An overlap is uncertainty. It does not justify a
claim of a strict gain.

We then rebuilt fronts from the independent observations. A fine front
uses the finer sample. The sampled front requires dominance across the
observed ranges. Extended axes include individual loaded rails and
mutually comparable switch geometry, loop, field, pickup and temperature
observations. No missing axis is treated as zero.

| 28 measured portfolios | Fine members visible | Sampled members visible |
|---|---:|---:|
| Sum of probes and worst drop | 28/28 | 28/28 |
| Individual rail losses and drops | 38/38 | 51/51 |
| Extended observations | 63/63 | 73/74 |

The omitted member was `analog2-211`, trial 02. It was the first extra
verification candidate, so including `check_next` retained 74/74. Include
the original and unresolved alternatives in the archive. A thin first
card and a complete archive serve different purposes. These are empirical
retention counts within a finite menu. No result establishes that an
unmeasured design is dominated.

The exposed face of **each opposing net** now gets its own axis. A shield
and a feedback net can trade places without changing total area. A second
reader agreed on 47 of 48 main-panel transitions and both local transitions.
One increase of 1.07 × 10⁻¹⁴ mm² was an equality in that reader. The largest
area difference was 0.00342 mm², rounded up. A separate KiCad integer
polygon test with two curve tolerances matched presence on 76 observations
and 48 of 50 paired directions. Tying the disputed changes affected the
explanation of a ground overlap, without changing the selected choices or
the fronts. Do not make a design decision on the final digits of a polygon
intersection.

## Placement and copper together

In the [fresh routing replay](../../../tools/review/campaign/placement8-results.md),
joint placement produced 30 clean requested edits on 36 starts. Raw model
poses produced six, stock poses 29 and local adjustment 30. Ten of the
local successes were rollbacks to stock. Joint placement alone beat the
human on both DC measures in six of 24 comparable pairs.

We then rerouted and finished a seven-family panel, three seeds per family.
The complete [switch trial](../../../tools/review/campaign/switch_corners8-results.md)
covered 21 inputs and 78 edits. All passed the native copy checks. Five
starting files also occurred in the main sample. The choices improved
both DC measures against the input 21/21 and against comparable human
boards 18/18. Four comparisons with human boards had a worse rail.
The two dropped-current cases and other missing observers limit the field
comparison. All ten comparable switching cases gained loop AC performance
and lost switching-node performance.

On twelve switch cases the intermediate proposal retained a median
96.5% of the full edit's DC savings for a median 34.68% of its added switch
surface. All twelve intermediate edits reached the exposed frontier. Both
native polygon checks preserved all 92 sampled and 85 fine members across
the 21 menus. On the ten cases with comparable fields, the
intermediate edit reduced charging loss on eight, with two overlaps. Its
five-term subtotal including DC was higher at 61 of 70 operating points
and overlapped at nine. These are sensitivity studies of specific effects.
The archived electrostatic traces lack residual histories. Convergence of
that calculation remains unverified.
The [width pilot](../../../tools/review/campaign/placement8-feedback-results.md)
shows why a reviewer also needs the receiver and the surrounding return.

### Earlier placement and copper study

The [placement follow-up](../../../tools/review/campaign/finish8-results.md)
used seven families and three seeds. The same 21 jobs were tried with
starting poses and with joint placement. A human reference had component
body overlaps, excluding three human comparisons. Including the original
where a trial failed, the following are strict wins on both DC measures.

| Placement | Before copper review | After | After on the 11 paired fresh routes |
|---|---:|---:|---:|
| Starting poses | 4/18 | 15/18 | 8/11 |
| Joint placement | 3/18 | 17/18 | 10/11 |

The 21-job panel included reused routes and projections. Only the final
column restricts both methods to newly routed copies. Some of the apparent
advantage in a completed design came from copper work after placement. In
the joint arm 14/18 beat the human on both measures without worsening any
observed rail. Against the same humans, pickup was lower in 11, higher in
one and unavailable in six. AC loop loss was lower in four and higher in
five out of nine matched comparisons. The two-option follow-up exposed
34 alternatives that avoided all tracked increases in land warnings, total
switch area and plate estimate. The bypass-loop area still grew on 25 of
those 34.

The post-placement audit covered 41 portfolios with independent measurements.
The visible set contained 109 of 110 extended sampled members. Keeping the
input and unresolved layouts retained 110/110. A stock TPS565201 pair
lacked trustworthy contact evidence. Four buck field observations had
dropped injection and were excluded from like-for-like field comparisons.
A fixed connector-pad conflict on a different family can make a request
infeasible before any routing work. The reviewer now reports the fixed
geometry and board rule, leaving the decision to change a lock or a
requirement with the owner.

## Numerical checks and blind spots

* **Independent extraction.** The cold checker reloaded projects, refilled,
  ran native checks and extracted geometry separately. The 84 main copies
  matched on solids, filled edges, settings, locks and checks. Three motor
  copies needed separate grading after native teardrop generation. In
  the earlier same-contact comparison, median absolute differences from
  the public reader were 0.0354% for probe loss
  and 0.0299% for drop, with maxima of 0.200% and 0.219% rounded up.
  All 112 trial-to-input direction classifications agreed. This checks
  integration and extraction. The two paths share a sheet solver.
  With spreading through via lands enabled in the released reader and
  the original independent backend held fixed, median absolute differences
  on 84 layouts were 1.423% and 0.0375%. The largest were 7.88% and
  9.55% rounded up. All directions still agreed.
* **Independent discretization.** A [Cartesian finite-volume study](../../../tools/review/campaign/fv8-results.md)
  on 21 rail geometries and 14 changes confirmed 13 reductions and one
  unresolved change in both loss and drop. At requested pitches of 0.50,
  0.25 and 0.125 mm, median absolute loss discrepancies for the saved-board
  reader were 3.33%, 1.84% and 0.94%. Corresponding maxima were 10.27%,
  4.95% and 2.89%. Mesh spreads provide no general error bound.
* **Refinement.** On all 28 measured host portfolios the third-grid check
  reproduced 2,028 prior and 984 finer observations. It retained all 77
  members of the editor's initial front. One of 768 measured directions,
  the trial 02 bypass area on `up3-211`, changed from lower to overlap.
  No choices reversed. Ten portfolios hit a mesh limit for at least one
  rail or loop. The program marks repeated grids explicitly. Two local
  portfolios added 218 observations, four retained members and 46 unchanged
  directions.
* **Contacts.** Point-only conduction cannot prove connectivity. The
  reviewer distinguishes a physical bridge from a point or sub-grid
  contact. On 223 real snapshots the 692 suspect contacts had another
  finite path. A separate [annular-ring calculation](../../../tools/review/campaign/annulus8-results.md)
  tested 91 via-bearing loaded net cases at two pitches. Letting current
  spread through the via land changed a rail by up to 28.85%, the total
  by 8.69% and worst drop by 14.85%. All 176 aggregate and 568 rail-level
  interval classifications held under both contact models and their
  combined envelope. Real package contacts and current sharing remain
  uncertain.
* **Sense offsets.** Lower loss can move a reference farther from its
  intended potential. On a 10 mA analog return, one ordinary edit lowered
  return loss but raised the U1.3 minus R4.2 offset from 0.06659 to
  0.09712 µV. An explicit `checks.sense` pair measures the signed difference
  between two pads on the same loaded net. Its magnitude becomes a
  separate objective. No current is injected by the check. On five sets
  of three native layouts, the isolated client matched 45 terminal-voltage
  samples to within 3.1 × 10⁻¹⁵ V and retained all 543 prior measurements.
  Across the five portfolios the median CPU times without and with the
  check were 9.79 and 9.87 seconds. The independent discretizations agreed
  on all 15 pair directions when evaluated separately. Combining their
  ranges left one USB sibling comparison unresolved.
* **Native preservation.** [Staging](../../../tools/review/campaign/staging8-results.md)
  matched the direct edits across 29 automatic and 29 projected trials.
  In a separate local case a protected ground fill moved by 1.108 × 10⁻⁶
  mm² even though its region counts held. The host rejected that change.
  The main no-fill case had 48 absent zone layers and received a refill
  request. A missing fill cannot supply a zero-loss return.

## Keep the model's context small

Across 53 measured invocations on 48 distinct input combinations, the
0.5.11 offline analysis plus saved card took 3.31 s median and 6.06 s p95.
The standalone process peaked at 143 MiB. A new invocation to read the
card alone took 0.097 s median. The median initial card was 2,224 bytes
versus 103,107 bytes for the report. With the optional native host,
52 completed sessions took 23.58 s median and 40.64 s p95. These are
[serial measurements on a shared machine](../../../tools/review/campaign/driver8-results.md)
excluding model calls and the separate verification campaign.

The compact handoff saved 77,195 input tokens and 47 output tokens
across 29 paired sessions. Median session time was 13.04 s on raw records
and 13.48 s on the short briefing. Token savings did not establish a
latency advantage. In a separate blind usability test, a fresh agent used
the kit to identify four provisional choices, three measured alternatives,
one unresolved improvement and a fifth board requiring refill. These
interpretations survived replay against the contact-aware release.

Timing the native host on 24 matched cases plus four pilot cases gave a
1.39× median paired speedup using `--jobs 2`. It was faster on 26/28. Wall
medians fell from 55.99 to 41.35 s, with 24.90 and 24.77 CPU seconds.
Median sampled summed process-tree RSS rose from 266 to 471 MiB. Both
execution orders showed a similar ratio. Geometry, decisions, native
results and common directions matched. These are observations on a shared
WSL machine. The RSS sum can double-count shared pages. The portable
reviewer uses no native subprocesses.

## Limits and next engineering work

* Keep signed loop order, individual pickup victims, declared constraints,
  protected geometry and actual terminal currents in the comparison.
  On the automatic host panel two of 28 edits increased an individual rail
  measure vs the input. Eight of 24 did so vs the human, rising to nine
  when the model's board was included as a candidate. The exception to
  both aggregate human wins was `linear-569`.
* Retain the native and numerical failure records. Drilled contacts,
  laterally spreading lands, thermal relief, stackup, solder and package
  parasitics merit confirmation on close decisions. The via and temperature
  assumptions are visible in the reports. A mesh change cannot validate
  those assumptions.
* Evaluate independent new schematics with real declared operating states,
  multiple duty factors, protected high-speed routes and measured hardware.
  Test selection under user-provided constraints. Extend the reference
  checks before treating plate geometry, land balance or junction estimates
  as sign-off.
