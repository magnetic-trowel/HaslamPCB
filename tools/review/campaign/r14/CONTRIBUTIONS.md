<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# R14 opportunity and mechanism checks

These studies ask how much of the gain comes from the model, software
and another attempt. Their selection and execution are described in
the [first-drawing protocol](runner.md), [copper protocol](COPPER_PLAN.md),
[supplementary placement plan](ABLATION.md) and
[matched feedback plan](run-feedback.md). The extra experiments reuse
the test circuits. They cannot establish performance on another fresh set.

## Blanks

| First opportunity | Simple | Complex | Total | Gross tokens | Mean seconds per start |
| --- | ---: | ---: | ---: | ---: | ---: |
| Literal Astra | 6/12 | 7/12 | 13/24 | 543,303 | 120.6 |
| Same Astra response with R13 | 11/12 | 11/12 | 22/24 | 543,303 | 173.7 |
| Same Astra response with R14 | 11/12 | 11/12 | 22/24 | 543,303 | 198.9 |
| Additional instructions, fresh Astra response | 9/12 | 2/12 | 11/24 | 567,879 | 209.7 |
| Same instructed response with R14 | 10/12 | 8/12 | 18/24 | 567,879 | 302.1 |
| R14 software only | 7/12 | 8/12 | 15/24 | 0 | 225.6 |

The 96 supplemental slots have 95 native receipts and one missing
instructed answer. One charged software fallback used that missing-answer
case. The reference ledger checks all these slots and four original arms
on each start. The 192 positions in that ledger include 171 submitted
files and 138 strictly eligible labels. Those controls are repetitions,
not additional experiments.

Six supplemental native timeouts remain failures. Even assuming every
timeout would qualify gives 19/24 for the instructed hybrid and 18/24
for software alone. Excluding all four slots resumed after a host
restart gives 9/24 for instructed Astra, 17/24 for the instructed
hybrid and 15/24 for software alone. The original 144 primary results
were already sealed. See [the interruption record](LOG.md). Missing
partial wall time cannot be recovered. No orphan drawing is a candidate.

## Two attempts

| Policy | Valid starts | Model calls | Tokens | Mean seconds per start |
| --- | ---: | ---: | ---: | ---: |
| Astra, retry only native failures | 18/24 | 34 | 764,858 | 199.3 |
| R13, retry only native failures | 23/24 | 26 | 595,366 | 199.7 |
| R14, retry only native failures | 24/24 | 26 | 595,878 | 224.4 |
| R14, second deterministic option | 23/24 | 24 | 543,303 | 391.2 |
| R14, always ask for another option | 24/24 | 48 | 1,121,748 | 439.5 |

The [stop replay](policy14.py) only observes the original pilot disposition.
It can stop on a clean native DRC before it knows whether the separate
mechanical or physical checks will pass. The raw Rails placement at
58309 illustrates this hazard. It had zero native opens and errors
but failed mechanical checks. The alternate uses a new deterministic
placement without a new model response or reservation. The one-start
difference from the R14 revision policy occurs on Chime. Assigning
the alternate's two timed-out opportunities a hypothetical pass leaves
its 23/24 cumulative result unchanged. The opportunity for physical
improvement can be worth another pass even when completion is assured.

## Drafts with routed copper

There are 27 independently qualified parent boards. A blind Astra author
sees the same original as the software on one parent per circuit.
First edits pass in 3/8 cases and the unaided revisions in 7/8. Selecting
the feasible parts of those same first requests also passes in 7/8.
Extending the first edits passes in 6/8. There were 210 scheduled labels,
178 submissions and 174 changed, strictly qualified edits. Of the 205
submitted labels including controls, 154 are distinct saved geometries
within their respective studies.

Across 27 parents the default and forecast choices produced 51 qualified
changes for R13 and exactly the same 51 geometries for R14. The joint
and quiet attempts contributed 36 additional legal alternatives. More
choices do not imply better choices. The [marginal analysis](marginal14.py)
reconciles submitted hashes to the independent native gates then counts
each normalized copper, pose and rules class only once within a family.
All eligible members need matched physics before frontier credit. A
repeated geometry can have roundoff differences. If these alter dominance
the control stays unresolved. Within the eight editor cases report
model proposals, projected subsets and software extensions separately.

Only six parent groups had complete evidence for the marginal
frontier check. In those groups R13 kept 11 distinct options. R14
kept those 11 and eight options from the joint and quiet proposals.
Twenty parents lacked full support and one had no distinct option.
Among the eight model-edited starts only two groups could be fully
compared. The model contributed two survivors, the feasible subsets
four and software extensions four. These are counts per intervention.
Do not infer a higher yield from a larger menu.

## Cost accounting

There were 200 fresh author requests across all protocols. Gross use
including cached inputs totaled 4,833,672 tokens, comprising 4,548,992
input and 284,680 output tokens. The input includes 1,213,312 cached
tokens. This excludes tool development and assessment. The cost tables
charge each arm for shared work as if it ran alone. Count shared calls
only once for campaign use. Reported times sum the observed per-arm
model durations and charged native stages. Model requests, local stages
and independent assessments ran concurrently. These are unequal costs
at equal routing opportunities. Host CPU timing for aborted work and
inference service resources are unavailable.
