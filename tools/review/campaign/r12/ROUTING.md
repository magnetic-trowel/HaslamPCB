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

## Four paired budget replays

All eight routes completed the host process, preserved pose and project
identity, and reported zero native errors apart from opens. All eight
inner routing searches timed out, with zero recorded slot wait. None
of the eight submissions was electrically complete. These placements
are known failures, unsuitable for loss or efficiency comparisons.

| Circuit, seed | Inner budget s, short / long | Opens, short / long | Vias, short / long | Max stage RSS MiB, short / long | Long unresolved nets seen early | Long pad witnesses seen early |
|---|---:|---:|---:|---:|---:|---:|
| Inverter 31847 | 100.0 / 469.7 | 14 / 6 | 121 / 146 | 398 / 1475 | 3 / 6 | 3 / 9 |
| Inverter 50627 | 105.9 / 480.7 | 2 / 1 | 138 / 142 | 431 / 2154 | 0 / 1 | 0 / 1 |
| Network 31847 | 101.0 / 474.5 | 19 / 5 | 208 / 235 | 1087 / 2243 | 2 / 5 | 3 / 9 |
| Network 50627 | 82.8 / 468.9 | 53 / 9 | 142 / 211 | 699 / 2223 | 6 / 6 | 10 / 13 |

The outer comparison uses 210 and 840 s allowances. One short host run
itself took 238.5 seconds. Compare actual costs as well as allowances.
The measured route, refill and DRC stages consumed 4,221.7 summed wall
seconds and 5,372.2 CPU seconds. Max stage RSS is the largest GNU time
measurement in that trial. It does not sum simultaneous parent and child
resident sizes. These costs exclude the abandoned policy-mismatch replay
described above.

The last two columns compare distinct labels reported by native DRC
within a single pose. Despite the fall from 88 to 21 opens, only 11 of
18 remaining net names and 16 of 32 named terminals appeared in the
earlier reports. A missing-connection marker can move from a pad to a
via or track on the same partial connection. These witnesses do not
assign blame to particular parts.

### How much local history transfers?

[The diagnostic](witness12.py) examined all 258 saved attempts.
95 had opens, producing 3,886 native missing-connection markers. Of
7,772 endpoints, 7,047 were terminals and the rest were copper objects.
After collapsing identical board bytes at the same seed and pose, 91
failed observations remained. There were 200 within-circuit pairs from
different seeds with different placement files and both reports showing
opens. For each pair count distinct repeated triples of reference,
pad number and net name. Compare with uniform subsets of the same sizes
drawn from the union of the blank placement checks. The expected
intersection within a group of N labels is a × b / N.

| Reference distribution | Expected repeated pad labels | Observed |
|---|---:|---:|
| Equal chance across all preflight terminal labels | 4,893 | 7,177 |
| Preserve each component's number of failed pads | 5,667 | 7,177 |
| Preserve each net's number of failed pads | 7,066 | 7,177 |

The net-conditioned difference is 1.6%. Many two-terminal nets leave
little freedom under this conditioning. These comparisons share boards
and runs. They are descriptive and do not estimate the predictive
accuracy of a net classifier. Some failures reflect a router running
out of time. This diagnostic does not prove a physical obstruction.

**Next test.** Reserve capacity for nets that compete for the same
exit. Compare local congestion and actual path options on a pose with
the measured needs of the complete net. Retain the option to change
a nearby part, via site or route. Recompute the competing demands after
each change. Test this against exact-pad penalties, net history alone
and additional routing time on new circuits at matched elapsed cost.
Do not chain a mandatory coordinate change to a DRC marker.

```sh
python witness12.py "$work" "$diagnostic" witnesses.json
```

* Recovery report SHA-256 `838517632321040c76f7240a65b00c93c36382a3ab8fb1e61da1b5d5300a1152`
* Witness summary SHA-256 `7b75eab57c8308e9b521b88aae29fa2fc6b2298c78edeb9d4f8ab4786542247d`
