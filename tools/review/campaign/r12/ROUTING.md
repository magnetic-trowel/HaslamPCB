<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# R12 large-board failure audit

The two largest placement circuits were **ties at zero submissions**. The clearest common failure was incomplete routing. There were also lost placement opportunities. Changing the ballot or the field grade alone could recover none of these starts.

## First attempts and replay inputs

The public seeds below designate repetitions of each circuit. All four fitted first poses cleared placement DRC. Where raw failed, it had only courtyard overlaps. Both successful raw placements were also the exact fitted placements, with one shared route each.

| Movable / total parts | Seed | Raw preflight | Fit | Wait (s) | Inner limit (s) | Opens before → after routing |
|---|---:|---|---|---:|---:|---:|
| 81 / 102 | 31847 | Pass | Same | 97.1 | 5.0 | 219 → 85 |
| 81 / 102 | 50627 | 2 overlaps | Adjusted | 19.0 | 68.4 | 219 → 7 |
| 88 / 103 | 31847 | 3 overlaps | Adjusted | 12.0 | 79.6 | 289 → 30 |
| 88 / 103 | 50627 | Pass | Same | 87.0 | 5.0 | 289 → 117 |

In the private archive, use `lead/runs/<panel circuit>-<seed>/{raw,fit}/`. Use `raw` once for each “Same” row and `fit` for each adjusted row. I checked the `placed.kicad_pcb` and `placed.kicad_pro` bytes against the recorded route input and its project. No separate placed rules files were present. All four are usable for within-pose budget comparisons. No start provides two distinct legal first poses for a raw-versus-fit routing comparison. Keep the two failed raw preflights as failures.

## Where the 32 scheduled slots went

- Four of eight literal first and retry slots failed placement DRC. All four R12 second attempts and all four satellite constructions timed out in layout before routing. One earlier construction lacked a reservation.
- The other 19 slots saved 17 distinct boards. Every inner autorouter reported `TIMED_OUT`, although each process returned zero with `router.timed_out=false`. Nine distinct jobs had a 5 s limit. Median slot wait was 61 s. Both 5 s first attempts exhausted the slot wait. Even the best two routes timed out, with 10 and 45 incomplete connections before repair.
- Independent checks found 7–144 opens on the 81-movable circuit and 30–229 on the 88-movable circuit, unchanged on refill. One seated attempt also had a hole spacing error. All ten saved slots on the former circuit shared a 0.157 mm² body overlap between two fixed parts. Closing every open would still leave that mechanical hold for review.

Read `route.json` under each attempt. The 210 s outer allowance included preparation and repair. The recorded `budget.mode=time`, `opts.router_share=0.6`, `opts.rounds=2` and `opts.passes=0` are distinct settings. Inside `router.report`, check `slot_wait_s`, `slot_gave_up`, `job_timeout_s`, `final_state` and `autorouter_stop`. Archived `haslam/src/haslam/route/bridge.py` lines 901–911 allocate the first route a share of remaining time. In `freerouting.py` lines 553 and 565–578, time mode sets the job limit to the greater of 5 s and the allocation minus margin and queue wait.

## Freehand loss on the 51-movable circuit

At seed 8087 the shared first drawing was invalid. The assisted second drawing had coincident consecutive points. On turns three and four the editor rejected the exact route and found no full-width alternative at the supplied waypoints. Both fallback drawings compiled with zero opens but had 18 then 5 errors. The final five were two track-to-track and two via-to-track clearance violations plus one hole clearance violation. The native-only retries had 20, 5 and then zero errors. The last passed strict review. No common autorouter or ballot caused this loss. The two retry histories differ, so this does not isolate the effect of the editor.

## Follow-up registered at 11:51 UTC

After inspecting primary failures, compare the four distinct eligible
first placements serially at 210 and 840 s of outer budget. This is a
within-pose timing diagnostic on known failures. Retain the original two
invalid raw first placements and all the independent primary holds.
A queue delay can consume routing time. Changing the outer allowance
also changes the time left for repair. No claim about a change of
placement policy follows from this intervention.

* Bind placement and project bytes, seeds and full option dictionaries.
  Start with the short budget on the first and third work items.
  Reverse order on the second and fourth items. One routing slot
  and 2 GiB maximum Java heap for both conditions, to coexist with the
  separate field grade. Original runs used the machine defaults.
  Compare observed wait and actual allotted pass time separately.
* Use the same router, two repair rounds, no finish and no automatic
  recheck. Apply native refill and all-track DRC to each result. Report
  remaining opens, errors, time, child memory, inner state and any lost
  trials. Check saved footprints, coordinates and pad-net assignments.
  A native pass still needs independent physical review and physics.
* No new author calls, ballot or board-specific intervention.
  Keep all results out of the competition. Neither the changed heap
  allowance nor concurrent solver load allows an isolated estimate
  of the causal effect of waiting.

First replay lock SHA-256
`34ce521e7268f1fac89e9e42588e00cad5a8dfe504ea440a4133274a762201b9`.
The input checks detected a project-file rewrite during the first recovery
attempt. Native save updated the project defaults on the intermediate
copy. I omitted the original launcher's policy restore between stages.
No result from that attempt entered the comparison. It consumed an extra
322 CPU seconds including refill and DRC. I restored the original policy
before each new stage, kept the rewritten project for inspection, and
restarted the complete set serially under lock SHA-256
`5d788863d0265c0c7352b7e93e2cab757e111d365e2234e4d8d08d528d8ed43c`.
The old and new registrations are identical apart from the runner digest.

Use [dequeue12.py](dequeue12.py) with the frozen R12 native runner
environment and the same CAD helper.

```sh
export HASLAM_FR_SLOTS=1 HASLAM_FR_XMX=2g
lock=$(python dequeue12.py "$work" "$diagnostic" "$cad")
python dequeue12.py "$work" "$diagnostic" "$cad" --lock "$lock"
```

## Can a lightweight reader tell the stages apart?

Host routing reported a saved route for all 258 placement jobs with a
drawing. The internal search timed out on 182. Later processing closed
the connections with zero reported errors on 88 of those. Of 76 reported
completions, one had a remaining open and one had a DRC error. Neither
process exit nor inner completion implies acceptance or rejection. Inspect
the final CAD report, check the rule set, and independently verify the
submitted drawing.

The [offline attempt reader](../../../../plugins/haslam/skills/review-pcb/references/attempt.md)
separates initial routing, repair evidence, rule violations and open
connections. It interleaves locations from different failure types. It
does not forward report descriptions, local paths, UUIDs or external links.
The locations identify the objects involved. Only the editor can show
the exact clearance witness. A readback can never attest a native pass.
The original trace on 23 routes used an infinite cost for an unused
plane choice. The reader counts nonfinite numbers outside the extracted
telemetry and rejects them in the reported fields. The rest of the
reviewer keeps strict JSON input.

A check using [the archived program](checkattempt12.py) matched **all
445 available** local reports to the separately executed native
findings for counts of opens and the complete error histogram.
The remaining 18 shared parents had no separate local editor DRC in
their folders. Their independent receipts still count in the main study.
Count one record per saved path, including identical draws in multiple
slots. Distinct native jobs are shown within each set.

| Set | Local records | Distinct jobs | Open findings | Error findings | Other independent holds after no local hold |
|---|---:|---:|---:|---:|---:|
| Placement | 258 | 234 | 95 | 3 | 16 |
| Direct traces | 105 | 97 | 0 | 30 | 25 |
| Shared edits | 82 | 82 | 0 | 0 | 7 |

Findings in this table count drawings. Some have both errors and opens.
The last column includes further physical and refill requirements. It
shows why a reported clean route is insufficient for taking a winner.
The screen is retrospective and does not change the frozen nominations.
The check compares supplied KiCad reports with independent native reruns
on the same saved files. It does not constitute an independent geometric
implementation of KiCad's rules.

```sh
python -I -S checkattempt12.py "$skill/scripts/haslam-review.pyz" "$referee/sealed12" native-feedback.json
```

The isolated Python reader examined the available reports with a
median of 3.34 ms per placement, 1.63 ms per direct drawing and
1.95 ms per recorded shared edit. These include report I/O and exclude
interpreter startup and the independent rerun. Peak RSS for the
whole reader process including the harness was 27.2 MiB. The saved
record set shrank from 31,994,035 bytes to 599,737 bytes in the
default JSON summaries. Byte counts cannot establish a model-token saving.
The private result digest is
`7811d92fc846206c9be4306369bb7c8d84c415f98acaddfae4c7459f87e87680`.
