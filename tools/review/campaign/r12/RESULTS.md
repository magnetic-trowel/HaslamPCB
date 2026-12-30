<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Does an electrical layout assistant beat the same designer working unaided?

Use the [portable skill](../../../../plugins/haslam/skills/review-pcb/SKILL.md)
for a second option and a measured comparison. **Do not assume the assisted
board wins.** The most repeatable advantage in the direct drawing test was
lower copper loss. The most important caution was increased coupling to
receivers. The largest obstacle on dense boards was still getting a safe,
fully connected candidate to compare.

## What the designer gets

[R11 and layout-kit](COMPARE.md) share an R9 ancestor. R11 can preserve a
designer's geometry, fit components, compare constructed alternatives and
examine saved copper locally. Layout-kit asks for functional intent, builds
eight arrangements and routes and expands copper with its own editor. It
also explored a separate reviewer. The useful combination keeps the
designer's proposal alive even when a second approach exists.

1. Give the model the schematic, mechanical constraints and design intent.
   Have it identify current paths, switched nodes, returns and receivers.
   Keep operating points and uncertainty explicit. The model still owns
   the first layout and its own independent ideas for changes.
2. Use software to check geometry and pin access, try an alternative on a
   copy and measure the real saved copper. On a routed input keep the
   original, a model edit and an independent software edit where available.
3. Resolve opens, physical violations and native errors before accepting a
   change. Compare heating, voltage drop, constrictions, loops and exposure
   on matching inputs. Ask about a tradeoff only if it changes the choice.
   Preserve conflicting options and specify which evidence is missing.

See [offline distribution and clean installation tests](PACKAGE.md).
The reviewer runs without KiCad on a machine with Python 3.11+, NumPy,
SciPy 1.12+ and Shapely 2.1+. A saved report can be read with Python
alone. Native CAD is still needed for independent refill and signoff.
The shareable package does not include the research router, the independent
solver farm or a hosted model.

## The controlled comparison

The [registration](REGISTRY.md), [protocol](PROTOCOL.md) and
[chronological decisions](LOG.md) distinguish trials from later diagnostics.
The two fresh panels contain 27 distinct circuits. Two starts per circuit
give paired observations, not 54 independent boards. Each model comparison
shares the initial response and opportunity count. The model was Astra 6.3.
Unaided means ordinary geometry and native feedback. Tools cost extra time.

| Blank input | Strict unaided | Strict assisted | Small | Intermediate | Large |
|---|---:|---:|---:|---:|---:|
| Placement, same downstream router | 22/40 | 23/40 | 11 → 12 of 12 | 5 → 4 of 12 | 6 → 7 of 16 |
| Author draws all copper | 9/14 | 10/14 | 4 → 6 of 6 | 2 → 2 of 4 | 3 → 2 of 4 |

A missing result counts against the method. [Independent checks](NATIVE.md)
cover opens, physical geometry, identity and rules, native DRC before and
after refill, and reproducibility of saved copper. All 27 human originals
passed native error and open checks on saved copper. Refill changed 25.
Only one in each panel met every strict requirement. Use electrically
qualified as-saved comparisons for historical context. A change in zone
refill by itself proves no electrical defect in the human layout.

### Starting from placement

Fitting improved first-pass yield from 15 to 24 of 40. Retaining all options exposed 27 strict
starts, compared with 23 actually submitted, 22 for R11 and 12 submitted
by construction alone. Fitting and pin seating alone delivered 22 with
57% fewer model tokens than full placement assistance. A selector that
can detect a clean route is valuable even if it never changes a trace.

[Placement results](PLACEMENT.md) showed the clearest failure. On
primary grids R12 reduced copper loss in three distinct comparisons
with the plain author and increased it in five. One overlapped. On
the additional matched nominee grids 13 distinct pairs had electrical
evidence. Loop inductance rose in ten and fell in one. Receiver
capacitance fell in nine individual probes and rose in four. All five
complete distinct comparisons traded objectives. The broader symmetric
contact and heat checks covered all 19 strict matched starts, including
five identical copies. Loss was lower on five, higher on eight and
overlapping on one. Preserve the original until a revision demonstrates
why it is worth the cost.

### Drawing from scratch

[Direct drawing results](DIRECT.md) include every start. Eight submissions
were strict on both sides. Six had matched electrical evidence. All six
had lower assisted loss, drop and RMS current density, with median loss
reductions around one third in both field models. Five reduced inductance.
Receiver coupling rose in six of eight paired probes and the other two
overlapped. Only two pairs had the complete primary comparison. Both had
tradeoffs. A separate contact sweep extended the loss result to eight
starts on **four** circuits. In that sensitivity, nine of fourteen
receiver probes increased and five overlapped. No universal improvement
in heating or noise follows from the loss result.

### Starting from shared routed drafts

[The editor study](SHARED.md) reuses 18 placement inputs, including two
holds. On the supplemental contact sweep, software alone reduced loss
relative to a plain second author in five cases, lost three, overlapped
once, and matched seven unchanged. Extra guidance to a second author won
zero, lost four and overlapped twice, with ten identical. A staged author
and software edit won one and lost four. Each comparison includes two
holds. The observed benefit is complementary proposals. A more detailed
instruction sheet by itself performed poorly.

On six complete shared inputs 24 of 27 alternatives survived the primary
Pareto test. Adding electrical exposure retained all 27. An exploratory
menu with the first independent offer of each kind recovered all five
unique loss leaders and all three inductance leaders. It missed some
thermal and concentration leaders. The new menu and the portable release
were tested by replay after the freeze. They still require a new blind
authoring test.

## What the evidence costs

The [full ledger](NATIVE.md) counts 342 unique model sessions, 9,287,051
gross tokens including 2,537,472 cached input tokens, 672,830 generated
tokens and 16,969 summed model seconds. Per-arm time below includes shared
initial work and local processing but excludes independent research grading.
Do not sum the arms or interpret serial work as elapsed wall time.

| Task | Gross tokens, unaided → assisted | Median serial seconds/start | Largest measured process MiB |
|---|---:|---:|---:|
| Placement | 2.27M → 2.29M | 360 → 634 | 665 → 1,082 |
| Drawing | 2.02M → 2.20M | 498 → 705 | 264 → 770 |
| Routed revision, plain → guided | 926k → 949k | 148 → 188 | unavailable |

Aggregate host peaks, hosted memory, complete campaign elapsed time and
human labor are unknown. Recorded independent work took about 38 CPU-hours
including supplemental solves. The largest successful worker peaked at
about 2.37 GiB. One historical reference needed more than the available
memory at 10.38 GiB. Its separate check cannot repair the primary hold. See [routing failures](ROUTING.md), [portable
charge sensitivity](CHARGE.md), [contact and heat controls](referee/SUPPLEMENTS.md)
and [sparse memory investigation](referee/SPARSE12.md). These comparisons
measure declared loads and selected fields on saved geometry. A unit
voltage, loop area, mutual inductance or capacitance to the surroundings
is a proxy. It cannot establish radiated emissions, immunity, actual
leakage current, complete converter efficiency or hardware temperature.
Missing evidence never breaks a tie.

## What changed after the experiment

The [independent calibration](CALIBRATION.md) found a gap between loop
area and drive inductance. The portable review now measures both and
keeps the raw mesh results alongside a projected value. A replay found
five of the ten assisted placement regressions in drive inductance.
The other five were unresolved. A second correction removed 48 false
plane contacts on through-hole pads without suppressing legal-join
warnings. See the [offline package](PACKAGE.md) for installation and
costs. Authors in this study never saw those changes. Only a fresh
paired campaign can measure their effect on decisions.

## Next blind test

* Before fixing placement, estimate how many nets must share each escape,
  including the width needed for current, return continuity and sensitive
  neighbors. Compare this with actual free paths between obstacles. Let
  the model offer another arrangement or let software reproject a small
  group of parts. Route both. [Four longer runs](ROUTING.md) reduced the
  total remaining opens from 88 to 21 and closed none.
* On a shared draft, request the model's own edit before showing advice.
  Generate a separate electrical option at the same time. Include an
  alternative that moves or offsets copper away from exposed receivers
  while preserving a return. Test the actual saved copper at the same
  excitation and keep all tradeoffs.
* Freeze the next implementation on these development cases. Draw a fresh
  family-disjoint sample across sizes. Pair starts and compare ordinary
  feedback, model alone, automation alone, the independent pair and the
  pair with early capacity planning. Report both equal opportunity and
  matched elapsed and token budgets. Preserve failures, unchanged inputs,
  discarded legal candidates and missing reference coverage. Run the
  independent examiner only after submission. Compare per circuit and
  publish each physical axis before making a claim of consistency.
