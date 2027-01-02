<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# R15 paired authoring and native routing

The blind campaign uses four newly enrolled circuits with seeds 17431
and 49367. The scope is the eight starts pinned in enrollment digest
`9871d773e920cb5cb4932c842c64bf52eeaa18691cbe114873e3c146e5b56e24`.
The seeds control routing. The service does not promise deterministic
authorship. The [runner](run15.py) was frozen before the author requests
at LF SHA-256 `6018b12eebbe58bd3c7da954885b9f620f7e5733a2194d439eb4719203d87d5d`.

## What changes

One fresh Astra 6.3 proposal for each blank layout supplies every arm.
Each arm then gets an independent second call, with its own earlier
drawing and feedback. The first attempt always remains available.

* `raw` and `retry` use literal model poses and native observations.
* `fit` and `hybrid` plan and stage with 0.12.8, wheel SHA-256
  `e666667d647b641ed0213f2f06c3368fbc823581817260e54033e2148b153082`.
* `capacity` and `capacity2` plan and stage with 0.13.0, wheel SHA-256
  `5341f31d6f6d5d05f9d6c64f1c78836153d448c796a5d379435d25f7ef5176e0`.

Each aided arm enables exit capacity and route trials with limit five.
Take the first listed route order ID except the exact prior choice
on revision. Pass the chosen alternative's exit, route trial and
receiver-path estimates, if emitted, plus one alternate hint when
offered, to the revised author. First briefs include both driving
and receiving legs. No reference pose or referee result enters the
brief. Missing replies consume a turn. The software can attempt an
independent drawing on missing poses. Keep the literal fallback on
an unusable planner report when an author drawing exists.

The shared host performs native CAD staging, automatic routing, refill
and DRC. It can perform extra assisted reservation on actual opens.
All arms use 0.12.8 to measure the routed result. Thus this experiment
tests placement and revision, with a common measurement stage.
Use four router slots at 2 GiB Java heap, 210 nominal seconds, two
rounds, no finish. These are equal opportunities, with varying total
cost. Deduplicate identical native inputs and charge every alias the
original stage times. Count native failures, model errors, unresolved
results and skips. Only the independent grader can establish strict
eligibility. A board file alone is insufficient.

## Reproduction

Use the R14 native environment, current host checkout, Linux-only child
PATH including the Java 25 installation and KiCad tools, single-thread
BLAS and the sealed R15 enrollment linked as `$work/selection`. Include
campaign directories r15, r14, r13, r12, r12/copper, r10/layout, r10,
r9, r9/verification and the campaign root on PYTHONPATH. Install each
wheel offline into a separate `env` beside its sole wheel, with Python
3.12, NumPy 2.5.5, SciPy 1.18.1 and Shapely 2.2.0. Set base and current
to their respective env/bin/python paths, digest to the 0.13.0 hash,
and cad to the campaign's [CAD writer](../cad.py).

```sh
export HASLAM_FR_XMX=2g HASLAM_FR_SLOTS=4
python run15.py prepare "$work" "$spool/common" common
# Run isolated author sessions for common, then collect once.
python run15.py collect "$work" "$spool/common" common
python run15.py run "$work" "$cad" "$base" raw fit
python run15.py run "$work" "$cad" "$base" capacity --current "$current" --digest "$digest"
# Prepare, run sessions and collect each of retry, hybrid, capacity2
# as for common after its own first attempts are available.
python run15.py run "$work" "$cad" "$base" retry hybrid capacity2 --current "$current" --digest "$digest"
python runstats15.py "$work" --out receipts.json
```

For each prepared batch use the authorized [session runner](../sessions.ps1)
with `-Folder <batch>/queue -SingleTurn -Workers 4`. Keep prompt spools,
full model logs, physical inputs and raw outputs private. The synthetic
service availability check and prior-case Lights smoke route are excluded
from the benchmark counts.

## Separate deterministic second opportunity

[runalternate15.py](runalternate15.py) reopens the saved first R15
report after the primary slots are closed. It checks the original
choice against `exit_plan.advice.relative_to`, verifies a different
unique ID in `advice.alternative` and uses the original wheel to
stage that exact member. No new author call, alternative search or
knowledge of grader scores is used. Compare the resulting pair
(first, alternate) with (first, R15 author revision). Each pays
for the initial planning once and each gets a second route. The
alternate starts from a saved report, so it avoids the second
author call and a new planner run. A physically identical eligible
input can reuse a charged canonical native result.

```sh
python runalternate15.py "$work" "$cad" "$base" "$current"
```

The alternate cost table includes the actual revised planner ID and
the first advice ID. The model's exact pose matches refer to its
JSON request before fitting. `revision_pose_match` compares verified
placement hashes after staging against the arm identified on that
row. The change counts refer to the complete alternate, of which
the model may have seen only example moves. Even a matching decision
ID does not prove the author relied on a hint.

## Observations before the independent gates

All 32 distinct author turns produced parseable poses. The service
reported 691,501 input tokens including 212,992 cached and 19,652
output tokens. Summed author time was 698.17 seconds. The
[primary receipts](run-primary.json) charge each arm the eight shared
first responses and its own eight revisions. No scheduled revision
changed the matched opportunity count.

| Arm | Input | Cached | Output | Model s | Local s | Local CPU s | Peak KiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Literal | 329856 | 90240 | 9901 | 327.58 | 1241.86 | 1298.01 | 616536 |
| R14 | 342527 | 98688 | 10585 | 380.70 | 1610.13 | 1767.06 | 607744 |
| R15 | 344668 | 103936 | 9982 | 364.12 | 1652.45 | 1770.73 | 606120 |

Elapsed seconds are summed across jobs, including charged aliases.
Peak is the largest single stage RSS in KiB. Neither describes the
concurrent machine total. Of 48 slots, three literal Clock drawings
stopped on placement DRC, 31 routed independently and 14 reused
canonical native outputs. Seven unique Tester runs reported an inner
router budget stop. Each still yielded a measured artifact. No outer
stage timed out. Eligibility remains subject to independent checks.

R14 and R15 used identical initial placements on all eight starts,
keeping six author drawings and adjusting both Clock drawings. On the
second turn R14 kept all eight revisions and R15 kept seven. One
geometrically unchanged Memory revision has a different full-turn angle
representation and therefore fails the literal dictionary check.
All eight R15 revision prompts contained the local receiver estimate.

All eight [automatic alternatives](run-alternate.csv) reached
measurement, at 614.96 additional summed seconds, 679.57 CPU seconds
and 591384 KiB peak. Each is a different final placement from its
matched R15 revision. No revision selected the exact original advice ID
or copied the whole alternative drawing. Six of twelve changed reference
poses in the complete alternatives also appear verbatim in the authors'
requests. This descriptive count is conditional on the offers and does
not distinguish coincident choices from advice uptake.

Run `python -m unittest test_run15` to check exact advice selection,
duplicate IDs, changed parents and duplicates of the first placement.
