<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# R17 results

The largest improvement in this test came from editing the routed copper.
Retain both copper strategies. Placement changes still need a fresh route
and physics check. A second LLM call can find useful tradeoffs, particularly
on sensitive inputs. Local software search was cheaper on model tokens and
gave reliable placements, but it did not consistently win on physics.

## Enrollment and validity

[Four unseen circuit topologies](ENROLLMENT.md), two starts per circuit,
one published reference each. This is a small selected sample. All are
two-layer boards. The larger examples have 21 and 22 movable packages.
Three first-placement labels used the same author call, then all revisions
received the R16 fit as their common starting point. The unaided model
therefore has no skill advice but does have access to the shared draft
in the revision study. A literal independent blank-to-finish second
unaided attempt would answer a different question.

| Independent gate passes | Blank | Revision |
| --- | ---: | ---: |
| Astra 6.3 | 7/8 | 5/8 |
| R16 | 8/8 | 8/8 |
| R17 | 8/8 | 8/8 |

Three refusals during placement and one mechanically invalid layout
account for the four losses. Light 19531 retry put D1 outside the board
under the assembly proxy despite no reported native errors or opens.
All 44 passing labels, representing 30 distinct drawings, had independent
electrical measurements. Of these drawings, 23 had primary thermal evidence.
The seven Light layouts lacked it. The area-split sensitivity is separate.
All human references passed as submitted. Native refill changed ground
artwork, so each is explicitly conditional. No human won a strict
refill-invariant contest by default and none was treated as an open.

## Independent revision comparisons

Lower / higher counts for the R17 local revision. The denominator is
eight scheduled starts per comparison. The remainder includes missing
pairs, disagreement or overlapping ranges. The human column compares
original artwork. The results use corresponding independent grids and
all required methods, including PEEC and four finite-volume variants for
DC. Pooled best-of-two counts have a different meaning.

| Quantity | Draft | Astra revision | R16 revision | Human as saved |
| --- | ---: | ---: | ---: | ---: |
| Copper loss | 6 / 2 | 2 / 2 | 3 / 2 | 6 / 2 |
| Max drop | 3 / 2 | 0 / 2 | 1 / 2 | 6 / 2 |
| Current concentration | 2 / 4 | 2 / 3 | 2 / 2 | 4 / 4 |
| Drive inductance | 4 / 4 | 1 / 3 | 1 / 5 | 5 / 3 |
| Copper transfer magnitude | 4 / 3 | 1 / 3 | 4 / 3 | 3 / 4 |
| Receiver capacitance | 2 / 3 | 1 / 3 | 3 / 5 | 2 / 6 |
| Primary temperature rise | 0 / 1 | 0 / 3 | 2 / 1 | 2 / 4 |

Only five Astra revisions qualified. Credit for physics requires paired
evidence. All seven qualified first Astra placements had the same copper
under all three labels. A local revision changed 15/112 movable poses
over the whole panel. Its projected feed cost fell in all eight trials.
Actual copper loss increased on Valve and Buffer at seed 19531.
A lower span estimate cannot authorize dropping a route.

## Copper alternatives and winners

[Both copper edits](COPPER.md) passed on all eight drafts. R17 preserved
the 24 earlier staged alternatives and added eight new ones. Among the
common draft, five revision strategies and the published reference,
R16 combined led in loss and drop on seven starts. R17 balanced led in
both on Valve 47221. Its estimated loss was 0.844–0.851 mW against
1.219–1.221 mW for combined and 6.797–6.811 mW for the draft. R17
balanced had lower receiver capacitance than combined on five starts
and higher loss on seven. Relative to the draft it lowered loss on
all eight, while only one receiver capacitance comparison improved.
Human layouts led in receiver capacitance on three starts and in
exterior capacitance on four. Magnetic and electrostatic proxies do
not constitute an emissions or immunity test.

Light and Buffer needed two additional pooled studies to match the
support of their placement and copper experiments. The all-candidate
leaders use these studies. Original experiments remain separate.
Only validated physical alternatives can share a win. There is no
aggregate ranking across objectives.

## Reproduction and limits

See [the session ledger](runner.md) for timings, token counts and reuse.
Across 24 calls, Astra used 529,103 tokens including cached input.
The eight R17 revisions used 712.1 summed local seconds, maximum stage
RSS 456.4 MiB and zero additional author tokens. R16 revisions used
740.3 local seconds plus 147.0 model seconds and 196,341 tokens.
These costs exclude independent grading and copper-only experiment arms.

The release 0.15.2 passed 1,063 reviewer tests plus 13 subtests. CLI
replay without CAD on PATH reproduced all 16 R17 plans, decisions and
32 staged copper geometries. Thirteen files matched byte for byte. The
other nineteen differed only by new unreferenced identifiers. See
uuid17.py. The skill archive SHA-256 is
`4e3b060529440ccccbdbee88957a6e6027a77701aaf4f6fa1f6fea50d2f38e3b`.

The portable selector made seven confirmed loss calls and three confirmed
copper transfer calls in eight pairs. It withheld 20 of 32 axis decisions,
including every drive self comparison. Two other heat calls lacked
independent resolution. The matched-port replay of four earlier R16 pairs
confirmed four magnetic calls, with four held. These are directional
checks, not absolute error bounds.

An exploratory post-run test (direction17.py) looks for both ends of
an interval to move together on each available pass. It honors global
holds and checks matching drawing hashes. Among eight new placement
pairs it agreed with the independent direction on six self and six
transfer comparisons, with three holds and one unresolved. Among 24
copper comparisons it agreed on 15 self and 13 transfer, with nine
holds and eleven unresolved. These are correlated observations and
the rule was developed after seeing results. It has no effect on
winner selection. Next test it prospectively for scheduling follow-up
solves while preserving the full uncertainty intervals. Also test
the interaction of copper allocation with placement revisions, since
this experiment applied both copper edits to the same first draft.
