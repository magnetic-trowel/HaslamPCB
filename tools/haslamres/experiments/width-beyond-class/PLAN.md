<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# width-beyond-class: power-net widths from somewhere other than the net class

Status: planned 2026-11-29, before any result. Branch `width/beyond-class` (base: width/metric-human + gfix-auto-widen's
`to_class` with a `--to-class` flag + physics/dc-plan-cells, standing in for `integrate/2611` until it is pushed).

## Question

width-metric-human found the bridge draws 44 % of power-net length (beyond pad entry) narrower than the human drew it,
and only ~1/5 of that is necks below the class width (`share_neck`); the rest is haslam at a class width the human
widened past. Router neck fixes (the power-width study's arms: start_necked, neck_floor, pin-local neck, neck-rewiden
fork, zones into pads on obd-solar) can close only the neck part. Which width source closes the rest without costing
completion or DRC?

## Arms, part 1: post-route passes on the stored control outputs (b, c)

The control's stored outputs (control-w48 bridge 288a499c, seeds 0 and 1) are passed through
`python -m haslam.route.power_copper IN OUT ...` and scored by the control's own harness (dfbd333 scorer, score v14,
same prepared task), each paired with its untouched output re-scored the same way (`tools/research/routing/postpass_job.py`).
This measures exactly "bridge + post-pass" vs "bridge" with no routing noise; the stored control is not re-routed.
- `widen`: widen mode, rails and grounds into free space up to 3 mm (`--no-vias --no-stitch`: widening only)
- `widen_class`: + `--to-class` (switch nodes and other nets drawn below their class, up to the class width)
- `zones_pads`: `--mode vector --vector-out zones --no-neck` (zones poured into SMD pads), no vias/stitch
- `zones_neck`: same with power_copper's necks at small two-terminal lands (tombstoning-safe variant)

Boards: the 147 of width-metric-human's 293 with stored bridge runs (control-w48's 140 plus mech power-distribution,
buck, boost, battery-charging). obd-solar's handoff board separately (its widen / zones variants exist; not repeated).

## Arms, part 2 (a, d): written into this file before they are queued

(a) current-sized classes for corpus boards (per-net current from the brief / DC plan -> IPC-2221 width written as the
task's class widths before routing) needs re-routing: a sprint arm against control-w48. (d) (a) + the best post-pass.

## Endpoints (decided now)

Paired per board and seed, arm vs its own control output; board bootstrap 95 % intervals:
1. Width: `deficit` (headline, most stable), `share_neck`, and `share_x` (the only one that credits zones) on subset
   `power`.
2. Cost: cp1 (clean, seed 0), cpk (clean on either seed), completion, DRC errors by type (scorer's errors_by_type),
   validity (integrity: added zones legal), fallbacks (post-pass failed or timed out).
3. Zones arms: tombstone warnings (synth/scripts/tombstone_check.py after a refill) minus the control's on the same board.
Better: deficit (or share_x for zone arms) lower with the interval excluding 0, and cp1, cpk, completion not lower
(no board losing clean status that the arm did not also gain elsewhere: net change >= 0), no DRC type up by > 10 %,
no invalid results; zone arms also no net tombstone increase. Worse: any cost criterion fails. Else undecided.

## Cost

Smoke (omgs3-carrier, 2 runs x 5 arms): 2.4 min wall, 1 CPU, all scored, tombstone ran. One haslamq job per board
(2 CPUs, 8 GB, 3 h timeout), priority 5, owner exp-width-beyond-class. Expected well under 40 CPU-h per arm (DRC
scoring dominates; control-w48's scoring of the same outputs is the guide).

## Arms, part 2: widths planned before routing (a), added 2026-11-29 before any result of part 1 or 2

Prediction from the human boards (147 boards, 1,682 power nets; `/var/tmp` script, no routing): the DC plan gives a
current to only 499 of 1,682 power nets (class priors, no load facts), so current sizing at margin 3 would close ~11 %
of the beyond-class gap (width-weighted) and size 11 % of power length > 1.5x the human. Humans draw power nets at a
median 1.5x their class width (quartiles 1.0, 2.5); 86 % of the gap is on brief-role nets (rail, ground, switch node).
A floor of k x class width on those nets would close (upper bound) 38 % at k 1.5 (1 % oversized), 64 % at k 2 (22 %).

Change: `constraints.plan` settings `width_current_margin` (IPC-2221 of margin x the DC-plan current) and
`width_role_floor` (rails, grounds, switch nodes >= k x class width), both off by default; on branch
`width/beyond-class-w48` = baseline/2026-w48 + that one change (71daa025), so the arms pair with control-w48.
Arms (`haslamres sprint`, --base bridge, sprint suites, seeds 0-1, priority 5):
- `cm3`: width_current_margin=3 ((a) as asked; predicted weak)
- `rf15`: width_role_floor=1.5
- `rf2`: width_role_floor=2
Endpoints as part 1: deficit / share_neck / share_x from width_human_corpus.py on the arm's runs vs control-w48's,
paired per board and seed; cp1, cpk, completion, DRC by type from `haslamres exp report`. Better / worse / undecided
by the same rule. (d): the best (a) arm + the best post-pass, measured by postpass_job.py on the arm's stored outputs.
- Sprint limits (before any result): all three arms on both suites priced 146 CPU-h after `--skip-over-cap` (12 boards
  over 0.5 CPU-h left out), over 120. Split: `width-beyond-class-a` = sprint-quality, cm3 + rf15 + rf2 (75 boards,
  78 CPU-h); `width-beyond-class-af` = sprint-frontier, rf15 + rf2 (53 boards, 45 CPU-h). cm3 skips frontier: predicted
  weak, and frontier is where completion is at risk.

## Part 3 (added 2026-11-29 after width-beyond-class-af finished; before its width numbers were read in full)

af result (53 boards): rf15 cp1 0.245 -> 0.226 (-1 board), rf2 -> 0.207 (-2), completion 0.973 -> 0.970, both n.s.;
starved_thermal 0 -> 12 / 20. Every lost clean board lost it to one starved_thermal: the floor widened a GND track into
a pad of the GND pour (ja1umi gpioexpansion J11.8). Fix f64aad9e (branch width/beyond-class-w48): the floor leaves a
net's poured layers alone (`width_role_floor_poured=1` restores 71daa02). Arm `rf15z` = width_role_floor=1.5 at
f64aad9e on both sprint suites (campaigns width-beyond-class-z: sprint-quality, width-beyond-class-zf: sprint-frontier),
same endpoints. rf2 is not followed up (no more width than rf15 on frontier, more necks and starved thermals).

## Part 4: (d) combinations, added 2026-11-29 after the post-pass campaign finished (rf15z still running)

Post-pass result (147 boards): widen and widen_class better (deficit -0.016 / -0.018, no cost); zones_neck better
(share_x -0.132, no cost, tombstone -2); zones_pads worse (tombstone +1,624). widen_class and zones_neck are separate
power_copper modes and help different nets (obd-solar: BB_SW2 vs VBAT/VBUS), so (d) chains them.
Arms, by postpass_job.py on the stored outputs of control-w48 bridge (288a499c) and of rf15z (73c54d5c), on the sprint
boards both ran: `widen_class`, `zones_neck`, `wc_zn` (widen_class, then zones_neck on its output). Endpoints as
part 1, each arm paired with its own untouched output; rf15z + post-pass vs control-w48 untouched is the full (d).
