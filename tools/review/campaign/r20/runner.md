<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# R20 matched placement and route sources

The final [shared-draft protocol](../r19/runner.md) has four fresh
four-layer boards and one two-layer control. Each gets two starts,
at router seeds 37217 and 81533. Seeds do not fix model sampling.
The frozen enrollment SHA-256 is
`354741846c09fc290865a010bfbea33fd40f59fc7f25319bbb2bbd627c742187`.

| Slot | Shared input | Policy |
| --- | --- | --- |
| raw | fresh blank response | literal Astra 6.3 poses |
| fit | same blank response | R19 preserve legal author poses |
| capacity | same blank response | R20 preserve legal author poses |
| retry | actual fit geometry and native diagnostics | independent Astra revision |
| hybrid | saved fit and measured loaded nets | R19 deterministic evolution |
| capacity2 | saved fit and measured loaded nets | R20 deterministic evolution |

Both planners receive the same drive, load, heat and receiver
declarations. Both revisions use the same fit hash, loss measurements,
current density and three-generation ceiling. Without measured fit
losses, neither deterministic branch has a revision. Retain all skips.
The model reviser sees routed geometry, even in the five cases where
fit left opens. It sees no physics grades. There are no public-layout
hints or historical design answers. A fit revision and the raw attempt
are not a continuous unaided workflow.

The R20 plane forecast uses the **existing** inner zone outlines.
Board-level pour exclusions and contested areas are removed before
splitting the sheet into islands. Edge pressure compares distance to
the plane boundary with equivalent land radius. Reverse terminal pairs
on the same components suggest a possible return without naming a net
by convention. The estimator uses only unique matches. Temporary trial
routing considers either bank of an intervening split and counts
unsupported length relative to one projected island on the adjacent
layer. Its return-gap rank only compares identical branch sets. These
are screen estimates, with no credit for actual fill continuity, via
access or shielding. The native host reroutes from the selected poses.
Independent fields use saved copper. Adding any new supply zone is a
separate experiment.

## Replay

Use the [R18 offline environment](../r18/runner.md), adding r20 and
r19 first on PYTHONPATH. Base 0.17.3 SHA-256 is
`e41e5e70f340e168388e292bc1d7a077fec3657e00d9961788e2e626a19b494c`. Challenger 0.18.0 SHA-256 is
`01db8ae60a8bc4ded8adceebc2c746b645476137d5cb002ccd4da01a602fc300`. Use a separate model spool and
preserve original inputs, project sidecars, receipts and failures.

```sh
export HASLAM_FR_XMX=2g HASLAM_FR_SLOTS=4
python run20.py prepare "$work" "$spool" common
# Run sessions.ps1 -SingleTurn -Workers 4 on common/queue.
python run20.py collect "$work" "$spool" common
python run20.py run "$work" "$cad" "$base" raw fit
python run20.py prepare "$work" "$spool" paired
python run20.py run "$work" "$cad" "$base" capacity --current "$current" --digest "$digest" --workers 1
# Run sessions.ps1 -SingleTurn -Workers 4 on retry/queue.
python run20.py collect "$work" "$spool" retry
python run20.py run "$work" "$cad" "$base" retry hybrid capacity2 --current "$current" --digest "$digest" --workers 2
python run20.py stats "$work"
python run20.py usage "$work" "$digest"
python runplanes20.py "$work" "$digest"
python ../r18/runmovement18.py "$work"
python ../r19/runstack19.py "$work"
```

The primary charges full time to every arm even on reused physical
routes. Count the model once per session. Cached tokens are included
in input. Compare cost with successful submissions, since refusals
save downstream work. Summed stage times can overlap. Process peaks do
not measure host RAM. The native router retained its two nominal rounds
and 210 second budget throughout.

## Supplemental infrastructure check

Severe shared-filesystem delays led to three 120-second timeouts
creating literal placements. Keep all three in the primary. Copy the
same Python sources to local Linux storage and reduce worker counts
for subsequent batches. The [isolated replay](runreplay20.py) only
reruns these three cases using the original model answers. Verify
the same board, pose bytes, wheel, seed and policy. Recheck the
independent gates. Neither a new prompt nor another solver choice
is allowed. Two replays now report placement courtyard errors.
The third submitted Modem 37217. The original parts gate held it for
a changed layer declaration. Retain that hold in the primary.

## Supplemental open repair

Use the [one-open diagnostic](runbridge20.py) only on fit drafts with
exactly one native open and no other native errors. Look for a same-net
land-to-track path using a visibility graph in the locally buffered
free space, keeping the existing width. One of three starts, Atten
81533, closed with six new straight track segments on the surface.
The first native writer modified the project settings on save.
The independent submission preserved the exact PCB bytes, restored
the enrolled sidecars in a new directory and passed a fresh native DRC.
The reproduction script restores sidecars before validating the
candidate. Atten 37217 and Radio 37217 remained held, with isolated
pad exits. No evidence from this study changes the primary outcomes.

The later opt-in portable command `--open-bridge` matches native DRC
object IDs and returns a read-only proposal. A second diagnostic
allowing a redundant unlocked track to be released produced no extra
native candidate. Do not assume any reported path is approved. Use
the original project, refill, verify all connections, rule files and
DRC, then compare physical performance and protected nets.

## Frozen trial results

The [native ledger](run-summary.csv) binds submissions to the independent
checks using saved board digests. There are 43 submissions and 19 strict
passes among 60 opportunities. Shared outcomes are counted once per arm.
For placement novelty, compare absolute movable poses with rotation modulo
360 degrees within each board and seed. Count fit, then retry, hybrid,
capacity2 in sequence. The 19 passes represent **11 distinct strict poses**
on seven starts. This is a gate count, independent of electrical ranking.

| Slot | Submitted | Strict | Distinct strict poses beyond fit within branch | Charged local seconds |
| --- | ---: | ---: | ---: | ---: |
| raw | 5 | 3 | 0 | 1376.3 |
| fit | 10 | 3 | — | 2601.1 |
| capacity | 10 | 3 | 0 | 2709.2 |
| retry | 8 | 6 | 6 | 1537.3 |
| hybrid | 5 | 2 | 2 | 1155.1 |
| capacity2 | 5 | 2 | 2 | 1368.5 |

The deterministic revisions share both strict poses. Each changed one
movable component on each Indicators board. The model revision was most
useful with an open parent, rescuing both Atten starts, Balancer 81533
and Radio 37217. Both assisted versions skipped all five such drafts.
The raw, fit and capacity passes were the same poses on both Indicators
starts and Radio 81533. Across submissions, 14 failed continuity and
10 Modem entries failed the parts gate. The remaining 17 opportunities
were three infrastructure timeouts, four placement DRC failures and ten
missing-loss skips. The [three replays](run-replay-public.json) cost
194.7 additional seconds and zero model tokens with no strict pass.

The [usage table](run-usage.csv) charges shared calls to each branch.
The [aggregate receipts](run-primary.json) count actual model sessions.
Common first responses took 405.82 summed seconds, 221832 input tokens
(53376 cached) and 12553 output. Fresh revision responses took 504.29
summed seconds, 301591 input tokens (54016 cached) and 7173 output.
No session failed. Cached counts are subsets of input. In the native
ledger additional tokens are assigned once to raw and retry respectively.

## Did plane awareness affect search?

Run the [shadow ablation](runablate20.py) with the frozen challenger
interpreter and [binding check](runsummary20.py) after independent gating.
The planner environment must have the single wheel alongside its env.

```sh
"$work/current/env/bin/python" -I -B runablate20.py "$work"
python runsummary20.py "$work" "$clean"
```

All five [eligible revisions](run-ablate.csv) exactly reproduced the
saved evolution, candidate estimates and trial paths. Of 69 offers,
10 were [proposed by plane pressure](run-planes.csv). No selected
winner was proposed by this driver. Removing plane terms from ranking
on the same candidate pools changed the leading choice twice in 20
calls. Neither change was at the last ranking call. Recomputing trial
routes on the same poses without inner-plane guidance changed 16 of 74
path sets, all on Indicators 37217. These were forecast paths. The
native router only received poses, so the change earned no copper credit.

Disabling plane attachment throughout search reproduced all five R19
selected IDs. The full R20 search chose one different placement,
Modem 81533. Both versions failed the strict parts gate there. Thus
the new plane information influenced intermediate proposals, ranking
and temporary paths, but yielded no additional strict design on this
small panel. The [movement](run-movement.csv), [stack](run-stack.csv),
[shared draft](run-drafts.json) and [bridge](run-bridge.json) tables
retain the other checks separately.
