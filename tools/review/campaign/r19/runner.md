<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# R19 source families for copper refinement

Use the [R18 protocol](../r18/runner.md) unchanged with four fresh
boards and two new router seeds (29021 and 65413). Model sampling is
not controlled by the router seed. Each start has one fresh first
drawing and one fresh revision. Keep every scheduled attempt.

| Slot | Shared input | Action |
| --- | --- | --- |
| raw | first drawing | literal Astra 6.3 poses on the blank |
| fit | first drawing | R17, prioritize legal author poses |
| capacity | first drawing | R18, prioritize legal author poses |
| retry | fit | literal Astra 6.3 revision from native observations |
| hybrid | fit | R17 deterministic evolution |
| capacity2 | fit | R18 deterministic evolution |

Revision prompts retain the R18 common geometry and native diagnostics.
There are no human layout hints or referee grades in these messages.
An unaided revision receives a fitted starting board, even when raw
failed. Its outcome cannot stand for an unaided two-stage workflow.
R19 can subsequently compare and extend fit, retry, hybrid and capacity2.
The choice among them and downstream copper work are separate from
the source run. A locally measured attempt has no automatic credit.

Replay with [the R18 environment](../r18/runner.md), adding r19 first
on PYTHONPATH. The [launcher](run19.py) sets the seed registry and
pins both wheel digests. Use the same isolated Python interpreters
and common CAD policy. The R17 base SHA-256 is
`f5be8d7a8b0620eb5521f0f10751e6f6400e03a8416037848a87cddb383d5ef1`.
The R18 current SHA-256 is
`8c3714b5a5dc2f9310218e060a5ad2142283f51430fce04e71d10c87bfd10d98`.

```sh
export HASLAM_FR_XMX=2g HASLAM_FR_SLOTS=4
python -m unittest test_run18 test_run15
python run19.py prepare "$work" "$spool" common
# Run the authorized sessions.ps1 -SingleTurn -Workers 4 on common/queue.
python run19.py collect "$work" "$spool" common
python run19.py run "$work" "$cad" "$base" raw fit capacity --current "$current"
python run19.py prepare "$work" "$spool" paired
# Run the same isolated session driver on retry/queue.
python run19.py collect "$work" "$spool" retry
python run19.py run "$work" "$cad" "$base" retry hybrid capacity2 --current "$current"
python ../r18/runstats18.py "$work" --out "$work/primary.json"
python run19.py usage "$work"
python ../r18/runmovement18.py "$work"
python runstack19.py "$work"
```

Charge an independent method for its shared first drawing and fit
where applicable. For the actual combined cost, count each unique
author session once, and subtract only the shared portions of reused
native evaluations. Cached input tokens are included in input totals.
Summed process times may overlap. Stage RSS is not total system RAM.

## Results before copper refinement

The final enrollment SHA-256 is
`ceae49f7a8586ebd2681c02277c92e43b1c7003a2f8ae3fe00c00863a4a65740`.
Both Dimmer and Bridge used repeated references for isolated mounting
holes. Their labels were disambiguated in the paired source files
before any model sessions. The unchanged frozen engines need unique
references for pad-bearing objects.

| Slot | Locally measured | Sign held | Placement DRC | No candidate | Missing fit | Distinct new routes | Charged local seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| raw | 6 | 1 | 1 | 0 | 0 | 7 | 516.5 |
| fit | 6 | 0 | 0 | 2 | 0 | 0 | 435.2 |
| capacity | 6 | 0 | 0 | 2 | 0 | 0 | 435.3 |
| retry | 6 | 0 | 2 | 0 | 0 | 6 | 589.6 |
| hybrid | 1 | 1 | 0 | 4 | 2 | 2 | 358.8 |
| capacity2 | 6 | 0 | 0 | 0 | 2 | 6 | 919.7 |

The [primary receipts](run-primary.json) cover 48 scheduled slots,
21 distinct routes and no timeouts. The two local holds for coupling
polarity reversal, raw Dimmer 29021 and hybrid Bridge 65413, each had
zero native errors and opens. Independent grading controls eligibility.
Both assisted first planners preserved all six submitted raw drawings
they could accept. Both refused the two Dimmer drafts. Consequently
Dimmer retries used a fresh blank with missing native context and
both reached measurement. These are not shared routed comparisons.
See [draft bindings](run-drafts.json) and [pose movement](run-movement.csv).
The two missing-fit skips on each seed have identical reason bytes in
distinct slots. The [usage audit](runusage19.py) verifies each skip
path independently and excludes them from route ownership.

Sixteen author sessions consumed 350488 input tokens including 109056
cached and 15062 output tokens over 491.44 summed seconds. Across all
[local charges](run-usage.csv), 3255.05 seconds include 741.27 reused
seconds. Peak stage RSS reached 501536 KiB. Across all 33 saved slots
the [stack audit](run-stack.csv) preserved layer order, names and types.
Each of ten Sensors receipts retained four copper layers and two inner
zones. The host used no inner track segments. This checks nominal
layer preservation, not electromagnetic convergence or fill identity.

## Separate post-observation Dimmer study

After observing the two no-candidate holds, rerun only those starts
with a revised fitter, 0.17.1 SHA-256
`3de0f525594733d608a9bd6d89d29167a0daca3d9d3696d4fbf6e925e2441601`.
Keep the same original drawings and common post-route measurements.
Where a measured fit is recovered, collect one new blind Astra
revision plus one deterministic R18 revision on the same draft.
The [script](runrecover19.py) keeps a separate root and never
rewrites a primary outcome. Set new to the isolated 0.17.1 interpreter
and sha to its wheel digest. The two-worker diagnostic partly
overlapped the primary work under the same native slot cap. Timing
includes contention and is descriptive.

```sh
python runrecover19.py fit "$work" "$spool/diagnostic" "$cad" "$base" "$current" "$new" "$sha"
# Run sessions.ps1 -Workers 2 -SingleTurn on diagnostic/retry/queue.
python runrecover19.py revise "$work" "$spool/diagnostic" "$cad" "$base" "$current" "$new" "$sha"
```

Both [recovered fits](run-recovery-drafts.json), both deterministic
revisions and one of two fresh author revisions reached local
measurement. The other author revision failed placement DRC.
[Diagnostic costs](run-recovery-diagnostic.json) separately include
48137 tokens, 72.14 model seconds and 825.72 local seconds.
These outcomes have no credit in the frozen primary comparison.
