<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Can the author identify a physical win?

The [primary portfolio comparison](RESULTS.md) and the [paired
readback](OWNER.md) measure different things. After seeing the first
six author panels, we asked how often a user could identify a specific
winning PCB **without seeing the full solver**. This is a retrospective
test. Do not transfer the answer to an earlier intervention or use it as
a fresh circuit result.

1. [Freeze choices](pick14.py) using only the strict native ledger and
   each author's own isolated 0.12.7 replies. This phase must work
   without the grading directory, competitor drawings, or field
   measurements from the referee. Keep the first and second labels
   and the exact input hashes. Use the original eight circuits, three
   starts, three authors, three charge probes and nine other objectives.
   The same delivered tool reads each author's portfolio in this
   secondary comparison. Keep the entire set of choices in all cases.
2. For one declared objective at a time, pick a named, separated low
   in the short reply. Abstain on a sign reversal, uncertainty, missing
   coverage or refusal. Record **only available** when there is exactly
   one distinct eligible drawing. This is a routing opportunity, never
   evidence of selection skill. For a separate baseline use the first
   eligible route. Do not change a pick after checking measurements.
3. [Score selections](picked14.py) only after verifying the choice file
   and matching file hashes to the authenticated referee records. Include
   only comparable starts on which the reference has numerical evidence
   on **every eligible option on both sides** for this measurement.
   Use direct pair comparisons with identical numerical supports,
   including contact and electrostatic conventions. A drawing wins when
   lower than every competing drawing. A single fully supported lower
   rival establishes an opposing opportunity. Record identical geometry,
   mixed or overlapping intervals, unavailable measurements and missing
   competitors separately. A missing direction is never a loss or win.
4. Count opportunities per quantity and opponent, including strict and
   eligible as-saved humans separately. Report actually identified wins,
   selections supplied simply by having one distinct route, and wins
   left unresolved by the compact reply. Compare with always reading the
   first eligible route. For two distinct drawings this measures the
   opportunity to improve an outcome by choosing a different one.
   No model response is imputed and no tradeoff between axes is assumed.

The field and readback schedules are fixed. Derived results here must
leave every earlier hold, eligibility decision and comparison intact.

Run the two steps in order after all own-layout replies are bound.
The first job consumes the primary gates and client outputs. Only the
second accepts a directory of solver results.

```sh
python pick14.py "$DATA/primary-gates.csv" "$WORK/author127" decisions
python picked14.py "$GRADE" decisions selected
```

## Observed choices

The table uses the R14 menu. For each opponent the first number is how
often the earliest R14 layout wins. The second is how often the named
choice in the saved reply wins. The last is the number of starts on
which at least one layout had a verified win. Each comparison starts
from the same 24 opportunities, including missing and unopposed cases.

| Quantity minimized | Astra first / named / possible | R13 first / named / possible |
|---|---:|---:|
| Copper loss | 2 / 8 / 10 | 1 / 10 / 12 |
| Maximum drop | 3 / 6 / 8 | 3 / 5 / 7 |
| Current concentration | 3 / 4 / 5 | 4 / 8 / 9 |
| Drive loop area | 2 / 6 / 7 | 2 / 5 / 7 |
| Drive inductance | 1 / 1 / 4 | 0 / 1 / 5 |
| Copper magnetic transfer | 3 / 5 / 7 | 1 / 3 / 5 |
| Shared return | 2 / 3 / 5 | 1 / 1 / 2 |
| Sensing | 2 / 3 / 4 | 3 / 5 / 6 |
| Receiver coupling | 2 / 3 / 6 | 2 / 3 / 7 |
| Exterior charge | 3 / 6 / 8 | 1 / 3 / 4 |
| Board rise without a thermal request | 1 / 0 / 2 | 1 / 0 / 1 |

On copper loss against Astra, there were eight selected wins, two
lower rivals, one shared result, three abstentions, four missing and
six without two eligible sides. Against R13 the same breakdown is
10, 2, 1, 3, 6 and 1. The additional wins on this axis did not cost
an earlier one. Every named R14 win in the table came from a real
choice between two drawings.

A better area does not guarantee a better loop. For magnetic transfer
against Astra the reply gained four and gave up two earlier wins. For
loop inductance it abstained eight times and obtained no additional
wins. The initial request contained no component heating. Evaluate
[thermal requests separately](REVIEW-HEAT.md). Never add the wins
across quantities. The favorable answers can come from different PCBs.
