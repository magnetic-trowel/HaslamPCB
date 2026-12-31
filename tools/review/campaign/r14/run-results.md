<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# R14 execution notes

The [registered comparison](runner.md) covers the three paired arms.
The R14 planner wheel in this experiment is the placement build
`ed3fb81f18f763dbc0ceaead3b2ba751e81fe3cdb961f1f1fb447e61d5d03dfa`.
Further changes to copper editing are outside that comparison.

## Isolated model sessions

Each invocation uses [sessions.ps1](../sessions.ps1) with `-Workers 4
-SingleTurn` on one prepared batch at a time. A user must authorize
transmitting the public benchmark inputs to the signed-in service.
No model sends are needed for evaluating a supplied board offline.

| Batch | Sessions | Input | Cached part of input | Output | Sum of session seconds |
| --- | ---: | ---: | ---: | ---: | ---: |
| Shared blank start | 24 | 499,557 | 129,152 | 43,746 | 1,023.26 |
| Literal revision | 24 | 513,836 | 158,976 | 22,310 | 631.53 |
| R13 revision | 24 | 541,380 | 140,928 | 31,257 | 834.66 |
| R14 revision | 24 | 547,607 | 138,624 | 30,838 | 959.05 |

No failed author sessions were reported in those four batches. The same
blank-start batch counts toward each method. Count it once when estimating
actual campaign use. Durations add across concurrent workers, so the sum
exceeds elapsed time. Author durations exclude preparation and collection.
Memory figures for native processing do not include the service.

## A separate routed edit experiment

[runedit14.py](runedit14.py) chooses one strict parent per circuit using
only independent native eligibility. It considers seeds in increasing order.
Within each seed it tries literal first and revision, R13 first and revision,
then R14 first and revision. A missing earlier referee gate blocks selection.
Where no generated board qualifies, a strict human board can serve as a
separate control. Without either, no edit study is possible for that circuit.

The first blind Astra edit is followed by another fresh session that sees
ordinary native observations. Both proposals target the same original
board. No score or software edit advice enters the session. Keep an
unmodified parent, submitted edit and independent gate for each opportunity.
A board emitted by an editor is only an offer. Invalid edits and abstentions
still consume an opportunity. A cleaned or projected model edit is a separate
treatment. Its result cannot be credited to the unaided editor.

Add the R12 copper and R13 script directories to the experiment PYTHONPATH.
Use a separate private spool for the edits. The single-turn runner reads
`$edits/$case/origin/queue` and then `$edits/$case/plain/queue` with one worker.

```sh
python runedit14.py "$work" "$grade" "$edits" ready
python runedit14.py "$work" "$grade" "$edits" prepare --case "$case" --review "$review13"
# Run the origin queue.
python runedit14.py "$work" "$grade" "$edits" origin --case "$case"
# Run the plain queue.
python runedit14.py "$work" "$grade" "$edits" plain --case "$case"
# After all eligible cases have been processed
python runedit14.py "$work" "$grade" "$edits" seal
python runstats14.py "$work" --out "$work/matched.json"
```

Paths to starting files and project sidecars remain private. [runstats14.py](runstats14.py)
checks the trial ledger against starts, author draws, requested treatment,
selection order and identical-input reuse. The independent referee determines
eligibility, field results and tradeoffs. Portable statuses alone cannot
establish a successful layout.

[Blind edit receipts](run-offers.json) cover 16 sessions on eight eligible
generated parents. Six parents came from the literal first pass, one from
the literal revision and one from R13 revision. No human parent was needed.
Both Scan sessions retained the parent. Fourteen edits produced physical
files for independent review. The editor's preliminary checks classified
nine as checked, four as DRC failures and one as a mismatch. These sessions
used 417,373 input tokens (98,432 cached), 20,404 output tokens and 519.94
summed model seconds. The paired raw trials above exclude this cost.

## Paired routing results

Each of eight boards had three seeds. The same drawing began all three
methods on a given seed. [Trial receipts](run-matched.json) and the
independent strict gates yield these counts, treating the two opportunities
as one start and keeping a qualified initial throughout.

| Arm | First strict | Cumulative strict | Charged routes | Shared | Native worker s | CPU s | Peak stage KiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Literal | 13 | 18 | 35 | 0 | 5,346 | ≥6,496 | 827,488 |
| R13 | 22 | 23 | 48 | 12 | 8,005 | 9,649 | 866,972 |
| R14 | 22 | 24 | 48 | 16 | 8,566 | 10,274 | 852,420 |

The literal arm lost 13 opportunities before routing to placement DRC.
Among its six cumulative misses, Gain 58309 failed placement twice,
Rails 58309 failed mechanical checks twice despite no opens or native
errors, and Chime 12721/38867 and Scan 38867/58309 ended with opens.
The primary aided advantage was reaching viable routing inputs. Both
aided arms routed all opportunities. R14 charged 7% more worker time
than R13. Planner time rose from about 320 to 673 seconds. Reused stages
contributed 1,471 and 2,303 charged seconds respectively. All 16 repeated
physical inputs had just one execution each. Actual native routes totaled
103. The router reported no slot waits. Machine load and shared execution
prevent interpreting these charged costs as standalone latency.

First-pass R13 and R14 staged identical physical inputs in 16 cases.
The eight other pairs also matched in open counts and strict outcomes.
Both held Chime 12721 and Scan 38867 open. R14 evaluated provisional
routes for every selection, supplied route estimates and advice to each
of 24 revision sessions, and received 24 revised drawings different
from R13's. On revision, R14 reduced opens in five starts and tied in
19. Only two became additional strict revision passes. Scan 58309
already had a strict initial. **Scan 38867 is the entire cumulative
difference.** On this start all first arms shared one open. Both assisted
revisions used the same reserved net and staged the exact model output,
with all nine requested poses changed from the first drawing. R13 left
one open and R14 cleared it. R14 copied neither of two example poses.
Estimated joins rose from 17 to 22 of 36, with projected conflicts down
from 83 to 68. R13's revision had 85 conflicts. Extra native attempts
cannot explain this difference, but fresh model sampling and extra
advice remain confounded. See the [feedback study](run-feedback.md).

### Do the estimates predict opens?

Run `python runaudit14.py "$work" "$grade"` against the private trial
tree, matched receipts and completed independent gates. Compare lower
conflict counts, lower unescaped pad fractions and lower unjoined branch
fractions to fewer opens. These are descriptive comparisons within
a board. Repeated seeds and shared poses are correlated.

* Among 48 same-round cross-seed pairs in R14, only 11 differed in
  opens. Exit conflict counts predicted 9 correctly, unjoined branch
  fractions 7, and unescaped fractions 2 with 6 tied predictions.
* Only six of 24 first-to-revision comparisons changed open counts.
  Both conflict count and unjoined fraction predicted three correctly,
  two incorrectly and tied once. Unescaped fraction tied on all six.
* For the R14 ordered alternatives, look for a different listed ID
  that another slot actually routed on that same start. Exclude
  reservations. Only 13 such contrasts were observable. Nine tied in
  opens, three favored the ordering, one contradicted it. This sample
  is selected by actual placements and cannot validate untried options.

The measurements support testing these predictors as hints. They do
not support dropping candidates on the basis of a projected blockage.

### Timing sensitivity

The native router reported time-limit stops on 5, 8 and 8 charged
opportunities. Of these, 2, 4 and 4 respectively passed strict gates.
If every such stop were excluded, cumulative counts fall to 16, 19
and 20. All four affected aided cases were the same across methods.
The one-case R14 lead survives that check. More routing time could still
change outcomes, especially for the three literal misses with a timed stop.

One separate failure occurred on the literal Register 58309 revision.
The 90-second DRC subprocess timeout left a PCB without an authenticated
submission hash. The original trial remains failed and its CPU time
incomplete. [A diagnostic](runorphan14.py) ran the same native DRC on
an isolated copy, preserving all original files. It reported
[zero opens and errors in 8.39 seconds](run-orphan.json) with 184 warnings.
This cannot qualify the missing trial. Register's first literal result
already qualified, so the failure cannot change cumulative eligibility.
It might change physical options available for comparison.
