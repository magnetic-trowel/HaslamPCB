<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# R15 results

**Keep the placement safety net and measured alternatives. Do not promote
magnetic estimates to automatic decisions.** First placements and saved
copper match R14 on every start. Differences emerge in the second
attempt. Feedback changed alongside fresh model sampling, so a difference
between revisions alone cannot identify a causal effect of a particular
hint. The [protocol](README.md), [circuit enrollment](ENROLLMENT.md)
and [runner](runner.md) give the scope.

## What changed in the skill

* Ask for oriented drive and receiver legs including shared returns.
  Explain the strongest pair from the transformed pads before routing.
* Try changes to both sides. Retain the initial drawing and offer a
  different placement using signed and cancellation-independent terms.
* After routing, offer copy-only widening, pours, parallel vias and
  alternatives that spare receiver clearances. The [copper experiment](COPPER.md)
  is a separate routed-draft check on older circuits.
* Bind a comparison to the actual saved, refilled copper, contacts and
  excitation after each change. Withhold unresolved numerical claims.
* Use the local comparison to answer a stated preference. Retain
  alternatives when the physical tradeoffs differ. A blind preference
  replay separates local measurement quality from model interpretation.

## Paired results

Two seeds on each of four held-out circuits gave eight starts. These are
four designs for estimating generalization. The unaided arm also used the
common router. Each method got two author opportunities per start, the
same two-round routing limit and at most 210 seconds per routing job.
Results include literal placement failures. Of 48 slots, 45 submitted
and passed independent native gates with no opens or errors. These
represent only 30 distinct generated drawings. All three missing
attempts were on Clock. Astra had 13/16 passing attempts and 7/8 starts
with a passing drawing. R14 and R15 each had 16/16 and 8/8. Both aided
methods rescued the same two initial placement failures.

Each cell below counts lower / higher R15 values across eight starts
using the best result per axis from the two attempts. The balance is
unresolved or unavailable. The same PCB need not achieve every minimum.
One missing Astra pair is excluded from all physical judgments.

| Quantity | Astra 6.3 | R14 | Original as saved |
|---|---:|---:|---:|
| Copper loss | 3 / 1 | 2 / 3 | 6 / 2 |
| Largest voltage drop | 3 / 1 | 2 / 3 | 6 / 2 |
| Current concentration | 1 / 1 | 2 / 0 | 0 / 6 |
| Drive inductance | 2 / 1 | 1 / 2 | 5 / 2 |
| Magnetic transfer | 1 / 0 | 1 / 3 | 4 / 3 |
| Receiver capacitance | 5 / 1 | 4 / 2 | 4 / 1 |
| Exterior capacitance | 2 / 1 | 3 / 2 | 2 / 6 |
| Absolute sense offset | 1 / 0 | 0 / 0 | 4 / 4 |
| Board rise, primary | 0 / 2 | 0 / 1 | 0 / 2 |

A single R15 layout beat all available Astra attempts on copper loss
and receiver capacitance together on just two starts, Memory 17431
and Tester 17431. Against R14 that happened once. On the other Memory
seed unaided Astra won both. Both complex boards had an R15 copper
winner on seed 17431 and an R14 copper winner on seed 49367, conditional
on available competitors. On Clock 17431 there was no eligible Astra
drawing. The human Arrays design led loss, concentration, magnetic
transfer, inductance and primary temperature on both starts.

The four originals passed as submitted but their fills changed when
recomputed. They are conditional references only. The strict comparison
to humans has zero pairs. Each original is reused across seeds. All
30 generated drawings have independent electrical intervals. Seven
also have complete primary heat on Arrays. Elsewhere the separate
thermal contact sensitivity experiment cannot decide primary wins.
The imposed loops and currents are representative tests. No measured
emissions, battery life, switching efficiency, junction temperature or
hardware certification follows. Numerical separation is a check across
the specified models and pitches, not a statistical confidence interval.
See [the scoring implementation](assess15.py) and [the independent
interval recheck](proof15.py), which reproduced 385 directional and
leader rows including repeated scopes.

## Where the model helps

Eight new Astra sessions received only their own two accepted R15
drawings' anonymous local summaries. Every answer agreed with the
published minimum or explicit hold. Of 40 questions the full solver
confirmed 16 selections and contradicted four, with four unsupported
by the primary evidence. Astra abstained 16 times, including eight
that the referee could decide. Keeping the first drawing would give
11 correct, 17 opposite and 12 undecided. Reading the same handoff
deterministically reproduced all 40 answers. Comparing just interval
endpoints ignored one explicit hold and added a wrong decision.

| Local choice | Confirmed | Opposite | Unconfirmed | Abstained |
|---|---:|---:|---:|---:|
| Copper loss | 5 | 0 | 0 | 3 |
| Drive loop | 4 | 1 | 0 | 3 |
| Magnetic pickup | 1 | 3 | 0 | 4 |
| Receiver capacitance | 4 | 0 | 0 | 4 |
| Board rise | 2 | 0 | 4 | 2 |

For a single named objective, return the answer locally and reserve
the model for engineering intent and genuine tradeoffs. A documentation
change after scoring warns against trusting magnetic ordering in the
absence of matched return-path verification. The wheel and zipapp
bytes are unchanged. The effect of the new warning has not been tested
with another model cohort.

## Cost and reproducibility

The [32 author calls](run-primary.json) used 691,501 input tokens,
including 212,992 cached, and 19,652 output tokens. The extra eight
choice calls used 96,013 input including 48,000 cached and 216 output.
These numbers include service context, exclude calibration and research
work, and count shared requests just once. The table charges each arm
for its own shared work, rounding seconds. The sums are service and
local stage time under concurrency. Independent grading is additional.

| Arm | Charged tokens | Author seconds | Local seconds | Peak local stage MiB |
|---|---:|---:|---:|---:|
| Astra | 339,757 | 328 | 1,242 | 602 |
| R14 | 353,112 | 381 | 1,610 | 594 |
| R15 | 354,650 | 364 | 1,652 | 592 |

The offline blind paired screens took 31–87 s, peaking at 695 MiB.
The suite passed 1,046 reviewer tests with 13 subtests and nine
campaign tests with five subtests. The standalone skill archive with
the final guidance has SHA-256
`a7203547cb15b0f5b844f065b2375acdda25ff2f06aa4740595d986039423bde`.

## Deterministic placement control

No revised layout exactly matched the suggested alternative. This
does not exclude partial use of a suggested move. Routing the frozen
suggestions directly used 615 summed local seconds across eight
additional attempts, without a further author request. See
[the cost ledger](run-alternate.csv) and [paired comparison](ablate15.py).

All eight proposed alternatives passed the independent gates. The
pre-route estimate predicted lower magnetic transfer in five starts.
Three confirmed and two overlapped. It withheld three directions.
Both Arrays starts used the same first and automatic copper, so
their two pickup regressions count as one distinct failure example.
This compares a proposed placement to its first route. The separate
blind test above compares a model revision to its first route and
asks a different question about local post-route analysis.

| Lower / higher | Auto vs first | Author revision vs first | Author revision vs auto |
|---|---:|---:|---:|
| Copper loss | 1 / 1 | 4 / 1 | 5 / 0 |
| Drive inductance | 0 / 4 | 3 / 4 | 4 / 1 |
| Magnetic transfer | 3 / 2 | 2 / 4 | 1 / 3 |
| Receiver capacitance | 4 / 2 | 6 / 2 | 4 / 1 |

The supplemental area-based thermal intervals overlapped R14 on
all eight starts. They were higher than the human reference on
all eight. This does not override the primary contact model.

## Next experiment

Keep the author revision and test one independent receiver-directed
alternative at matched total cost. Solve the return current on the
provisional routed copper before choosing a magnetic direction.
Recheck the same load case with clipping, refilled copper, exact vias
and return-plane detours. Carry forward competing drawings and require
a joint witness before claiming simultaneous improvements. Include
concentration and heat spreading from the beginning. Split by circuit
family, add switch-mode power boards with known excitations and compare
against the frozen R14 and R15 policies. These four graphs are now
development data.

## Reproduce the reporting

After the two native and field cohorts in [enrollment](ENROLLMENT.md)
are sealed, use the paths from [the runner](runner.md). The blind
handoff, separate model replies and file hashes must already exist.
Keep the output separate from the sealed study directories.

```sh
python assess15.py "$root/grade" "$out/analysis"
python proof15.py "$root/grade" "$out/analysis"
python selection15.py "$own" "$spool" "$root/grade" "$out/selection"
mkdir -p "$out/control"
python ablate15.py "$root" "$out/control/ablation.csv"
python views15.py "$root/grade" "$out/boards"
python index15.py "$out"
```
