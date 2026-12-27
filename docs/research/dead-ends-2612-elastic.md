<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Dead ends and parked work 2026-12: around the elastic engine

Scope: side lines of `haslam.elastic` and of the task preparation that were closed or left unfinished in December 2026.
Not here: whether the elastic engine itself stays (open); the plane continuum -> [dead-ends-2612 § 5](dead-ends-2612.md#5-plane-continuum-one-plane-plus-a-routed-ground-filled-inner-layer).
Keys: elastic width rule, current_need, 3x current, w251-elastic-ab, elastic-width-rule, warm start, REPAIR_CHURN, pair_moves, repair by yield, cold_work, issue 307, elastic pause resume, HASLAM_RESUME_DIR, haslamq pause, exit 75, strayshapes fold, copper graphics folded into footprint

## 1. Elastic's wide default track rule (IPC-2221 at 3 x I on 1 oz)

**Dead end.** The rule before #251, `current_need`: IPC-2221 at 3 x the current on 1 oz copper. Main uses `power.target`:
IPC-2221 external at the current itself, on the board's own copper, with a fusing-density floor.

- **Tried:** the old rule restored for nets without a power policy, because #251 had raised the bands a 1 mm move reroutes
  on obd-solar from 23 to 30 of 123.
- **Evidence:** `w251-elastic-ab`, #250 (3926f615) against #251 (1ce1fc33), elastic `--stages none`, 43 boards, seeds 0-1,
  84 of 86 pairs: clean 38 -> 41, unconnected 17 -> 9, DRC errors 1581 -> 1290, CPU 7.14 -> 6.55 h. #251 also changed
  currents and via prices; undone one at a time, only the width rule moves the reroute count. The dedicated A/B
  `elastic-width-rule` (2026-12-18) was planned and never run.
- **Why dead:** nothing got worse with the narrow rule, the factor 3 has no physical basis, and the reroute count that
  started the question exceeded its bound at 3 of 10 jitter seeds under the old rule too.
- **Reopen if:** routed boards show elastic tracks too narrow for their current (the width check names them).
- **Code:** `exp/elastic-old-width-rule` 37a16486d4, tag `archive/exp/elastic-old-width-rule`.

## 2. Warm-start repairs judged on outcomes and bounded by a cold plan's work

**Parked**, no routed verdict. Aim: issue #307, elastic's warm start ends with more same-layer crossings than a plan from scratch.

- **Tried:** in `elastic/plan.py`, the repair caps (`REPAIR_SHARE`, `REPAIR_MIN`, `REPAIR_CHURN`) replaced by a yield rule: a
  repair try runs while repair work per conflict removed stays within the last cold plan's; searched bands that cross a
  carried one are retried as a pair after the round (`pair_moves`); warm stages stop at the last cold plan's search work;
  negotiation keeps the best round, not the last (this changes cold plans too).
- **Evidence, plans only** (8 boards, 1 mm jitter, seeds 1-7, branch against main 71154c00): warm crossings fall on all 8,
  e.g. obd-solar 98 -> 64, rpi-mains-relay 483 -> 149, bme280-array 469 -> 411. Counted work rises on all 8, 1.05x to
  2.7x. On 4 of the 8 the warm plan still has more crossings than a cold one.
- **Evidence, routed** (`warmstart-ab`, seed 1, 5 of 8 boards finished in both arms): opens 0/0/0/78/0 -> 2/1/0/62/0
  (bme280-array, obd-solar, obd-solar-4l, rpi-mains-relay, solar-small). Undecided.
- **What is left:** a routed A/B; incremental conflict counts (warm CPU was 1.5-2x a cold plan's on the balancer boards);
  `legalise` can add crossings to a plan that was better before it.
- **Reopen if:** elastic is kept, in whole or for some kind of board. Measure with its placement errors fixed, which
  otherwise hide the difference.
- **Code:** `fix/warm-start-reroute` d14ff66d6a, tag `archive/fix/warm-start-reroute`. Not the same change as #317, which only checks
  the kept bands again after the searches; both edit the same part of `plan()`.

## 3. Pause and resume of an elastic run (#255)

**Parked**, closed by the maintainer 2026-12-20.

- **Built:** haslamq asks a job to give up its memory; the job saves its state at a safe point, exits 75 and resumes
  later (`elastic/resume.py`, cloudpickle; `haslamq pause`; per-attempt resume folders in haslambench and haslamres).
  A solar-small run paused at every safe point gives a byte-identical board. Saves were about 100 MB, 4-8 s.
- **Why parked:** only `haslam.elastic` has safe points, and what a requeue loses has become small: haslamq counted 22 of
  3,837 CPU-hours in the 7 days to 2026-12-25 (32 of 16,046 jobs preempted), none of it elastic; 599 of 7,586 in the 7 days to 2026-12-19.
- **Reopen if:** requeues cost several percent of the queue's CPU again. The staged flow, which most jobs run, would need the
  safe points first.
- **Code:** `feat/elastic-pause-resume` 90efeac868, tag `archive/feat/elastic-pause-resume`.

## 4. Copper graphics of one part folded into its footprint (strayshapes)

**Superseded by task spec 12** (#289, 2026-12-17), which strips every copper pour and graphic on a circuit net from the
task inputs, antenna radiators excepted.

- **Tried:** in task preparation, graphics joining moved parts stripped; graphics of one moved part turned into a custom pad
  of its footprint, so that they move with it; the rest left.
- **Evidence** (`strayshapes-broad2`, 26 boards, 78 pairs): clean 9 -> 14, unconnected 3559 -> 3473, errors 3566 -> 3750,
  almost all of the rise on one board, which the placer's courtyard cover (#277) then fixed (144 / 208 -> 8 / 12).
- **Why superseded:** with no human power copper in the inputs there is nothing left to be stranded. This also settles the
  comparison in [dead-ends-2612 § 2](dead-ends-2612.md#2-last-mile-joins-net-carrying-copper-graphics-lmgfx), which names strayshapes as the winner.
- **Reopen if:** antenna copper given at the human's spot costs connections because its part is placed elsewhere. 4 of the 1,379
  boards in the task cache on 2026-12-25 keep such copper; on the one looked at it is an antenna zone fed through a capacitor.
- **Code:** `fix/stray-copper-shapes` ac0c695254, tag `archive/fix/stray-copper-shapes`.
