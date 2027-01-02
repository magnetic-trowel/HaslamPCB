<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# R17 paired author and routing study

The blank and revision comparisons answer different questions. On four
unseen circuits × two native seeds (19531, 47221), collect one fresh
Astra 6.3 first drawing for each of eight starts. The service does not
guarantee reproducible model sampling. Keep every scheduled result.

| Slot | Input | Action |
| --- | --- | --- |
| raw | shared first drawing | stage literal poses |
| fit | shared first drawing | R16 first route choice |
| capacity | shared first drawing | R17 author first if legal, otherwise R17 first route choice |
| retry | same fit draft | new Astra session, native evidence only, stage literal poses |
| hybrid | same fit draft | new Astra session with R16 evidence, R16 planning |
| capacity2 | same fit draft | three rounds of R17 software evolution with one route opportunity, no model call |

Each revision gets the fit draft **even when raw or capacity produced
different boards**. Assess a revision as an opportunity beyond fit.
For a two-stage workflow report the cost of fit and the revision, with
one common author call. Do not attribute the shared fit to unaided
authorship. Do not sum raw and retry as consecutive unaided attempts.

The two revision prompts include the same pose set and, where submitted,
tracks including arc midpoints, via spans and zone outlines. Polygon
fills are omitted. Both have the same native diagnostics. Hybrid can
also use R16 review observations, exit, route and receiver estimates,
alternate advice and any applicable pre-wiring offer. No referee field
grades or historical human placements enter these prompts. Even rejected
poses can inform the author. No absent draft is treated as a clean route.

For capacity2 use exact fit poses, the saved fit PCB SHA-256, and only
positive finite R16 measured losses for declared loaded nets. No
measurement is available without a saved native-clean draft. In that
case record a skipped opportunity. If no evolved ID is offered, record
no candidate. Do not substitute another choice. Keep fit independently.

## Reproduction

Use the [predecessor environment](../r16/runner.md), adding r17 first
on PYTHONPATH. Work/selection points to the frozen enrollment. Set
base and current to isolated Python executables, each with its original
wheel in the directory above the venv. The control supplies post-route
measurements for all methods.

* R16 0.14.1 `852113352a4ce9f08fff27922d3009ef904e152e820187b6eb98474d0dc9fb0c`
* R17 0.15.0 `32850f7fe7bbb277a9541782d6cefa2a14af44b00438115a30cc64008755a205`

Both aided layout requests enable exit capacity, route trials and
a five-choice menu. R17 blank adds author_first. R17 revision uses
only exit_plan.evolved. Budget each new route for two nominal rounds
and 210 seconds with no finishing. Charge reused evaluations in each
method but count distinctly executed routes separately. Keep prompt
spools and raw receipts private. The authorized model batches use
[sessions.ps1](../sessions.ps1) with -Workers 4 -SingleTurn.

```sh
export HASLAM_FR_XMX=2g HASLAM_FR_SLOTS=4
python -m unittest test_run17 test_run15
python run17.py prepare "$work" "$spool" common
# Run sessions.ps1 on common/queue in the spool.
python run17.py collect "$work" "$spool" common
python run17.py run "$work" "$cad" "$base" raw fit capacity --current "$current" --digest "$digest"
python run17.py prepare "$work" "$spool" paired
# Run sessions.ps1 on retry/queue and hybrid/queue separately.
python run17.py collect "$work" "$spool" retry
python run17.py collect "$work" "$spool" hybrid
python run17.py run "$work" "$cad" "$base" retry hybrid capacity2 --current "$current" --digest "$digest"
python runstats17.py "$work" --out "$work/primary.json"
python runusage17.py "$work" "$digest"
python runadoption17.py "$work"
```

The common model charge appears once per blank method in the usage
table for attribution. Use unique session receipts for actual total
tokens. Cached tokens are included within input tokens. Recorded local
wall times exclude model duration and may overlap across four workers.
Stage RSS is a peak for a process, not aggregate system memory.
The independent referee decides feasibility and physics coverage.
No board without a bound receipt is a submission.

## Recorded run

Enrollment SHA-256 `c92ed51cfe1cb96c246061216a8be342ee1fb2e2281b53edb6a122233e383b42`.
The [fit bindings](run-drafts.json) cover all eight clean saved inputs.
The [trial receipts](run-primary.json) and [charges](run-usage.csv)
include every scheduled attempt. No timeout or author failure occurred.

| Slot | Reached local measurement | New route executions | Charged local seconds | Model seconds | Input tokens | Cached | Output tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| raw | 7/8 | 7 | 368.9 | 248.70 | 143831 | 66688 | 9665 |
| fit | 8/8 | 1 | 429.5 | shared first | shared | shared | shared |
| capacity | 8/8 | 1 | 393.9 | shared first | shared | shared | shared |
| retry | 6/8 | 6 | 487.7 | 163.41 | 173573 | 58240 | 5693 |
| hybrid | 8/8 | 8 | 740.3 | 147.03 | 191044 | 56192 | 5297 |
| capacity2 | 8/8 | 8 | 712.1 | 0 | 0 | 0 | 0 |

Both planners preserved the same seven accepted first drawings,
reusing identical native runs. They independently changed the eighth
(Buffer 47221), which failed literal placement DRC. Literal revision
failed placement DRC on Buffer and Valve at 19531. The other arms
used their shared parent independently. R17 proposed 32 offers over
all generations, submitted eight, and reported zero unpriced losses.
Maximum recorded stage RSS was 473620 KiB. Twenty-four fresh sessions
used 529103 tokens counting cached inputs once.

The post-run [movement audit](run-adoption.csv) compares each revision
to the same R16 examples, including proposals refused during preflight.
Only hybrid saw these examples. Across 112 movable part instances,
the native-only author changed 86, while the R16-guided author changed
72 and subsequent planning altered four requested poses. Neither author
copied an example exactly. The guided author moved closer in XY to
8 of 18 examples versus 2 of 18 without the advice. R17 changed 15
part poses and moved closer to three examples independently. This
descriptive check cannot separate advice from other R16 feedback or
sampling variability. Physical merits require the separate referee.
