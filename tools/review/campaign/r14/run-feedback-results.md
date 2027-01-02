<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# R14 matched feedback execution

This [follow-up](run-feedback.md) uses the 16 starts where both planners
had the same physical input. The original rank and placement comparison
is separate. The control here is R13 feedback with the R14 planner.
The hint arm adds R14's route forecast and one proposed alternative to
that prompt, then uses the same R14 planner.

The [schedule](run-feedback-schedule.json) gives the two model draws in
each arm, prompt hashes, and worker assignments. After collection,
the 64 original response files, prompts and accepted pose hashes were
checked. All 64 replies parsed. No two model draws from the same prompt
gave identical requested poses. A successful parse alone says nothing
about routing feasibility.

| Feedback | Sessions | Input | Cached subset | Output | Summed model seconds |
| --- | ---: | ---: | ---: | ---: | ---: |
| Control | 32 | 757,380 | 182,400 | 38,623 | 1,693.3 |
| With hints | 32 | 765,087 | 237,824 | 36,395 | 1,871.8 |

See [session receipts](run-feedback-sessions.json). Model times are
concurrent and include service variation. The model requests finished
before the WSL restart. No responses were regenerated for native trials.

## Native protocol

[The native driver](runfeedback_native14.py) shuffles the four revisions
within each case using seed 615822, separately from the author order.
See the [frozen native order](run-feedback-order.json). Each case executes
serially in one of four workers. Each arm has one revision per repeat
and the same first layout. Include all four attempts, including failures.
Each authenticated reuse is charged to its recipient. Keep physical
outcomes from the previously run comparison outside this study except
for the shared first control.

Use the R14 layout build and R13 common reviewer pinned in
[the main report](run-results.md). Keep four native slots, 2 GiB Java
heap per worker and the same 210-second nominal budget. WSL child
processes exclude Windows-mounted search paths to reduce command
lookup stalls. This is a common change across all feedback draws.
Model and CAD work occur in separate phases.

```sh
export HASLAM_FR_SLOTS=4 HASLAM_FR_XMX=2g
export PATH="$(echo "$PATH" | tr : '\n' | grep -v '^/mnt/' | paste -sd: -)"
python runfeedback_native14.py "$runner" "$work" setup
python runfeedback_native14.py "$runner" "$work" run "$cad" "$r13" "$r14"
python runfeedback_native14.py "$runner" "$work" publish "$lead"
# After the separate referee has checked the authenticated submissions
python runfeedback_stats14.py "$runner" "$work" --gates "$grade/feedback-gates.csv" --out "$work/results.json"
```

[The analysis](runfeedback_stats14.py) treats a gain as fewer opens or
a strict pass replacing a failure. Compare the mean of two trials per
condition on each start. Within a start, the four cross-condition pairings
describe direction and ties. They share responses and are not independent
trials. Missing open counts stay unknown. Failed submissions cannot pass
strict gates. Each repeat's cumulative eligibility includes its own revision
and the common initial only.

## Results

The independent native audit accepted 14 of 16 common first controls.
It returned the same revision-only and retained yield for both feedback
variants. See the [paired ledger](run-feedback-results.json).

| Feedback | Strict revisions | With original kept | Opens | Native worker seconds | CPU seconds | Peak stage KiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Control | 27/32 | 29/32 | 5 | 6,393.5 | 8,789.5 | 855,908 |
| With hints | 27/32 | 29/32 | 5 | 6,031.2 | 8,412.1 | 824,848 |

All 80 physical inputs including controls were distinct. Both feedback
conditions had eight native time-limit stops and no lost stages. Each
had 15/16 starts where the repeated replies agreed on eligibility.
Case means tied on both strict rates and opens in all 16 starts.
Of 64 within-case comparisons, the hints won one, lost one and tied 62.

On Chime 12721, each condition rescued one of two attempts. All four
revisions left one open on Scan 38867, the sole case separating R13
and R14 in the primary comparison. On Scan 12721, all four lost a
previously qualified layout. Keeping the initial route mattered. This
experiment found no reproducible routing yield improvement from adding
the hints, even though the underlying placements differed. It does not
establish equal physics or a standalone speed improvement.
