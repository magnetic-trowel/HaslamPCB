<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# R21 paired layout and routing trial

Four previously unenrolled circuits, two router seeds (41843, 79357)
each. Model sampling is independent. Model prompts contain anonymous
netlists, problem geometry and public operating assumptions only. There
is no human reference, other solution, independent grade or field score
in a prompt.

| Slot | Input and intervention |
| --- | --- |
| raw | Literal initial Astra 6.3 poses |
| fit | Same initial poses, R20 author-first legalization |
| capacity | Same poses, R21 author-first legalization and contact-checked forecast traces before native routing |
| retry | Independent Astra revision of fit with its native diagnostics and geometry |
| capacity2 | Same revision problem plus R21 coach hypotheses, independent Astra |
| hybrid | R20 deterministic three-round evolution of measured fit |

Both human-independent revisions use the same literal pose writer and
native router settings. The model comparison is **retry versus capacity2**
on a common fit. Neither sees the result of the other. A board missing
from fit yields no coach exposure, recorded separately. A routed open
can still produce location and escape advice. Deterministic evolution
requires a measured loaded rail. A missing rail consumes the slot.
The prompts ask for poses, so these runs do not establish model skill
at freehand copper routing.

## Reproduction

Reuse the isolated Linux environment of [R20](../r20/runner.md), adding
r21 first on PYTHONPATH. Hold the original Kicad project rules fixed.
The [launcher](run21.py) takes an enrollment symlink at work/selection.
Use [the signed-in single-turn launcher](../sessions.ps1) only on
authorized briefs. Each queue is used once. [The paired queue](runpair21.py)
blindly aliases the two matched prompts, reversing pair order on each
board's second seed. Equal source prompts retain identical bytes except
the injected physics_review property. Alias responses are bound back to
their exact SHA-256 before any interpretation. Use the same Astra model,
effort and four-worker policy in both queues.

* Enrollment `9a627046e4022e32a46119e69e18cca5c9e365ef024c4de64dcfd8ddaf56d849`.
* R20 0.18.5 `cf5e48d434718fb70b4603561d2205a70db3f6e833ef455627e1dda4d4c3077c`.
* R21 0.19.0 `39fec84030fd4ff0b99d69a9f4171c092941846249c6a088b97fc63033ad0ab4`.

```sh
export HASLAM_FR_SLOTS=4 HASLAM_FR_XMX=2g
python run21.py prepare "$work" "$spool" common
# sessions.ps1 -Folder "$spool/common/queue" -Workers 4 -SingleTurn
python run21.py collect "$work" "$spool" common
python run21.py run "$work" "$cad" "$base" raw fit --workers 2
# Can run concurrently with raw + fit. No sharing of prewired inputs.
python run21.py run "$work" "$cad" "$base" capacity --workers 1 --current "$current" --digest "$digest"
python run21.py prepare "$work" "$spool" retry
python run21.py prepare "$work" "$spool" capacity2 --current "$current" --digest "$digest"
python runpair21.py "$spool"
# sessions.ps1 -Folder "$spool/paired/queue" -Workers 4 -SingleTurn
python runpair21.py "$spool" --collect
python run21.py collect "$work" "$spool" retry
python run21.py collect "$work" "$spool" capacity2
python run21.py run "$work" "$cad" "$base" retry capacity2 hybrid --workers 2 --current "$current" --digest "$digest"
python runstats21.py "$work" "$gates" "$digest"
```

The [treatment](treatment21.py) checks byte identity of the board before
computing the coach report in the frozen interpreter. It rebinds only
the selected layout's trial paths on the staged geometry. Projected
one-ended escapes, protected and pour nets, ambiguous contacts, stale
endpoints, nonlocal chords and clearance failures do not become fixed
tracks. Empty eligible sets use the original placement. The host routes
remaining nets using two nominal rounds and 210 s with a 2 GiB JVM ceiling
on every slot. Summed local charges can exceed the nominal budget through
setup, staged copy checks, model and router process overhead, independent
native verification and measurement. The [audit](runstats21.py) reports
model time separately, counts cached tokens inside input and assigns
the same first response to all three starts. Count actual initial tokens
once. Shared physical results retain full charges. Process peaks do not
measure host RAM.

## Host sensitivity controls

The original Linux working copy omitted non-Python data under
haslam/src/haslam. The host reported a missing converter_supplements.json
on Video and skipped its additional ground plane. Camera, Edge and Socket
did not show this failure. No primary job was changed. Camera also
allowed four MP references to move, although they act as mechanical
anchors. This makes the original checks conditional on the benchmark
constraints, not sufficient proof of assembly compatibility.

The [supplemental host control](runhost21.py) verifies all 5787 packaged
JSON inputs and the separate Camera fixed-anchor enrollment. Video uses
the exact original placed board and, where applicable, the identical
prewired route input. Camera projects the selected poses onto the
remaining movable parts after freezing the anchors. These are placement
transfers, with no new authors, planner selection, or coach consultation.
They measure sensitivity to host assumptions. They cannot show how the
model would have revised the corrected draft. The native gate still
checks each new submission independently. Supply the complete data
directory on future runs, including all part records and rule vocabularies.

## Primary outcomes

The [receipt ledger](run-summary.csv) binds every slot to its saved
result or skip and the independent native gate by board hash. All
[eight shared drafts](run-drafts.json) existed. Coach availability
was 8/8 and six had measured physics. Two open drafts carried only
partial evidence. The grade is provisional on the original fixture
assumptions described above.

| Slot | Submitted | Strict | Charged local seconds | Charged CPU seconds | Peak stage KiB |
| --- | ---: | ---: | ---: | ---: | ---: |
| raw | 7/8 | 4/8 | 1037 | 1412 | 2168696 |
| fit | 8/8 | 6/8 | 1371 | 1791 | 1532712 |
| capacity | 8/8 | 6/8 | 1393 | 1914 | 1646464 |
| retry | 7/8 | 4/8 | 1306 | 1836 | 1027212 |
| capacity2 | 5/8 | 3/8 | 1019 | 1443 | 1089268 |
| hybrid | 6/8 | 6/8 | 1312 | 1825 | 1214396 |

The same three starts passed both model revisions. Only unaided passed
Video 79357. Neither passed four others. The extra cost was 5712 input
and 111 output tokens across eight matched responses, plus 10.90 s
summed for the coach process. The lower local charge for capacity2
includes **three preflight refusals** versus one for retry. No basis
for a speedup claim. All 24 model sessions returned a valid drawing.

| Session | Summed seconds | Input | Of which cached | Output |
| --- | ---: | ---: | ---: | ---: |
| Initial | 232.860 | 196270 | 50816 | 9018 |
| Native revision | 194.114 | 301505 | 58240 | 6412 |
| Coached revision | 190.791 | 307217 | 58240 | 6523 |

Five fits reused the exact raw physical input and result at full
charge. Among the 36 independently executed route jobs, 27 reached
the internal Java time budget. The router retained usable partial
results for the rest of the host, and 17 of those 27 passed strict
checks. No launcher timeout or process kill was recorded. This is a
matched-policy comparison under varying system load. It does not
establish converged routing or equal CPU usage. The host uses a
nonfinite score sentinel in some rejected no-plane options. The
ledger counts these values and omits the unused score vector, never
using the sentinel as evidence of quality.

### Forecast path ablation

All eight R21 first placements matched the R20 control poses.
134 accepted connections became 136 segments. 117 were present as
identical segments in the final files. Collinear merging preserves
centerline length without preserving object boundaries. Of 246.408 mm
staged, 238.535 mm exactly coincided with the final centerlines.
All 246.408 mm lay in same-net, same-layer track copper of at least
the requested width. These latter two tests are geometric and do not
establish path provenance by themselves. The host took the staged
file as its actual routing input, verified separately by SHA-256.

The intervention did not increase strict yield. Edge had 13 and
16 opens on fit versus 13 and 17 on capacity. Eight Edge submissions
failed on disconnects and another four submissions across Camera and
Video failed mechanical checks. Neither native feature should be
credited with good electrical performance on a held board.

### Replaying the supplemental studies

Use [runhost21.py](runhost21.py) in a separate complete environment.
The payload manifest hashes all package-relative JSON filenames to
SHA-256 values in a sorted JSON dictionary. Its digest was
`fb5eb065712a26f23d9996d049ecb12e2121fd0efcec364cd41d6199b0c7b89b`.
The revised Camera enrollment digest was
`00f3b000c4f93e05fb08d3c05114f842a59189936b78b33a71118ed297ceeecf`.

```sh
for board in camera video
do
  python runhost21.py "$work" "$mount" "$cad" "$base" "$current" "$digest" "$board" raw fit capacity retry capacity2 hybrid --report
done
python repair21.py "$work" "$repair" "$pyz" "$out/refit.csv"
python runrefit21.py "$work" "$repair" "$cad"
```

The [last diagnostic](runrefit21.py) tests the placement repairs of
failed non-Camera model revisions under the complete host with the
original seed and policy. Refitted outcomes are excluded from primary
scores and winner eligibility. A clean native check alone would not
establish mechanical fidelity or pass the independent field gates.

The [fixed Camera transfers](run-camera.csv) produced 12 locally
connected boards using GND on In1, with one portable physics hold.
The [Video transfers](run-video.csv) recovered GND on In2 on all
nine routed submissions. Three literal revisions failed placement
preflight exactly as before. The [post-fit route diagnostic](run-refit.csv)
used the later 0.19.2 fitter on each non-Camera preflight refusal.
All four cleared placement. Edge still had 15 opens. All three Video
revisions routed cleanly. Restore project files following the native
writer and before checking. The [independent Video gate](run-refit-gates.csv)
matched all three saved digests and accepted all three physically
and mechanically, including native DRC before and after refilling.
Use [runrefitgate21.py](runrefitgate21.py) with the private refit
directory and the independent native run directory to reproduce this
join. This establishes routing feasibility only. Three successful
rescues across two seeds of one circuit do not establish general
electrical superiority or a gain from coaching.
