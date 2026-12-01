<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# width-beyond-class: verdict

Status: 2026-12-01, all four parts concluded. Plan and amendments:
PLAN.md. Code: branches `width/beyond-class-2611` (integrate/2611 + all of this line), `width/beyond-class-w48`
(baseline/2026-w48 + the planned-width settings, what the sprint arms ran), `width/beyond-class` (the first base,
superseded by -2611). Width metric: haslam.route.width_human (width-metric-human), subset `power`, option set d.

## Question

The bridge draws power nets narrower than the human did on the same net (deficit 0.249 vs a human floor 0.044 on the
stored control); ~4/5 of that is class width the human widened past by hand, not necks. Which width source closes it?

## Part 1: post-route passes on the stored control outputs (b, c): 147 boards, seeds 0-1

Each arm paired with its own untouched output, scored by the control's own scorer (score v14). REPORT-postpass.md.

| arm | Δ deficit [95 %] | Δ share_x [95 %] | Δ share_neck | cp1 / cpk | clean +/- | completion | DRC types | tombstone (arm - control) | verdict |
|---|---|---|---|---|---|---|---|---|---|
| widen (`--no-vias --no-stitch`) | -0.016 [-0.022, -0.011] | -0.031 | -0.016 | 0.503 / 0.510 = | +0/-0 | 0.975 = | all equal | 0 | **better** (small) |
| widen_class (+ `--to-class`) | -0.018 [-0.024, -0.012] | -0.035 | -0.020 | = | +0/-0 | = | all equal | 0 | **better** (small) |
| zones_pads (vector zones, `--no-neck`) | 0 (tracks only) | -0.139 [-0.163, -0.116] | -0.031 | 0.510 / 0.517 | +2/-0 | = | starved_thermal 34 -> 29 | **+1,624** | **worse** (tombstoning) |
| zones_neck (vector zones, necks at small lands) | 0 (tracks only) | -0.132 [-0.155, -0.110] | -0.029 | = | +0/-0 | = | equal | -2 | **better** |

1. Pre-registered rule: width better with the interval excluding 0, no cost (cp1, cpk, completion not lower, no DRC type
   up > 10 %, no invalid result), and for zone arms no tombstone increase.
2. `power_copper` fix found here: no vector zones on a board without a closed Edge.Cuts outline (the scorer rejects every
   added zone there; acmo0-pedalboard and 4 others, 10 runs per zone arm). Commit 5b06c39 / 4dc64a6; applied in the
   report as the untouched output, which is what the fixed pass writes.
3. Zones are the bigger lever (share_x -0.13 vs -0.03); widening reaches only room next to the routed track. deficit
   counts tracks only, so it cannot see a pour: judge zone arms by share_x.
4. obd-solar handoff (routed seed 1, `--ref class`, width_check too-narrow mm): control VBAT 64.2 / VBUS 18.9 / BB_SW2
   25.7; widen 55.9 / 13.3 / 25.7; widen_class 55.9 / 13.3 / **17.0**; zones_pads 41.0 / 8.9 / 25.7 (tombstone 14);
   zones_neck **41.0 / 10.5** / 25.7 (tombstone 1 = control). DRC unchanged, 0 unconnected, parity 0 in all.
   CHG_OUT (40 mm) is reached by none. widen_class and zones_neck help different nets (switch node vs rails).

## Part 2: widths planned before routing (a): sprint arms against control-w48

Setting `width_current_margin` (IPC-2221 of margin x DC-plan current) and `width_role_floor` (rails, grounds, switch
nodes >= k x class width), `constraints.plan`, off by default; branch width/beyond-class-w48 71daa02.

| arm | suite (boards) | Δ deficit per run [95 %] | Δ share_neck | cp1 | cpk | completion | starved_thermal | verdict |
|---|---|---|---|---|---|---|---|---|
| cm3 (margin 3) | quality (75) | +0.004 [-0.007, +0.015] | +0.035 | 0.787 -> 0.720 | 0.787 -> 0.760 | 0.991 -> 0.990 | 3 -> 6 | **no effect** (dead end on the corpus) |
| rf15 (k 1.5) | quality (75) | -0.027 [-0.040, -0.013] | +0.052 | 0.787 -> 0.720 | 0.787 -> 0.787 | 0.991 -> 0.990 | 3 -> 4 | worse (DRC type up) |
| rf15 | frontier (53) | -0.034 [-0.047, -0.020] | +0.027 | 0.245 -> 0.226 (-1) | = | 0.973 -> 0.970 | 0 -> 12 | **worse** |
| rf2 (k 2) | quality (75) | -0.039 [-0.058, -0.020] | +0.081 | 0.787 -> 0.773 | 0.787 -> 0.800 | 0.991 = | 3 -> 4 | worse |
| rf2 | frontier (53) | -0.040 [-0.056, -0.024] | +0.068 | 0.245 -> 0.207 (-2) | = | 0.973 -> 0.970 | 0 -> 20 | **worse** |

1. cm3 was predicted weak before it ran (the DC plan has a current for 499 of 1,682 corpus power nets, all class
   priors without load facts) and moved nothing. Its cp1 drop on quality (0.787 -> 0.720, n.s.) with no width change
   is a measure of this host's run-to-run noise on reused control runs (the report's 12 h warning).
2. Every clean board rf15/rf2 lost was lost to one starved_thermal: the floor widened a GND track into a pad of the GND
   pour (ja1umi gpioexpansion J11.8, ardor-io). rf2 widens hardly more than rf15 and necks more.
3. share_neck rises in every planned-width arm: a wider class meets more pads it cannot enter, the fork retries the
   whole connection at the board minimum and start_necked keeps the net there (power-net-track-width.md W2).

## Part 3: rf15z, the floor without a net's poured layers (f64aad9)

| suite (boards) | Δ deficit per run [95 %] | Δ share_x | Δ share_neck | cp1 (+/-) | cpk | completion | starved_thermal |
|---|---|---|---|---|---|---|---|
| frontier (53) | -0.026 [-0.038, -0.014] | -0.041 [-0.080, -0.005] | +0.024 [+0.000, +0.051] | 0.245 -> 0.245 (+0/-0) | = | 0.973 -> 0.969 (p 0.29) | 0 -> 3 |
| quality (75) | -0.021 [-0.033, -0.010] | -0.018 [-0.050, +0.015] | +0.048 [+0.025, +0.073] | 0.787 -> 0.787 (+1/-1) | 0.787 -> 0.827 | 0.991 = | 3 -> 3 |

**Undecided, leaning better.** Width better on both suites, cp1 and cpk not lower, but the strict rule fails on frontier
(starved_thermal 0 -> 3; no clean board lost). The remaining cases are through-hole GND pads poured on another layer
than the widened track's (ut8ifg ptt-usb-cable U1.29 both seeds, transistorfet z280 U10, snappergps U2.23). Next step:
skip the floor for any net poured on any layer (one line in `role_nets`), re-run as rf15p; or keep the floor and
rely on the power-width study's neck fixes, which target the share_neck rise this arm causes.

## What to merge (when the line concludes)

1. `power_copper`: no vector zones without a closed outline (5b06c39 / 4dc64a6). A bug fix, independent of the rest.
2. `postpass_job.py`, `postpass_report.py` (stored-run post-pass A/Bs scored by the run's own scorer; chained passes).
3. zones_neck as the power post-pass default for route methods that may add zones (`--mode vector --vector-out zones`
   with power_copper's necks), plus widen_class once (d) says how they chain. Pending part 4.
4. `width_role_floor` / `width_current_margin` settings: keep off by default. cm3 is a dead end on the corpus
   (dead-ends entry once the line concludes); rf15z waits for the any-layer pour fix.
5. Not to merge: `to_class` stays a flag (widen_class is only 0.002 better than widen on the corpus; its value is the
   switch node on obd-solar).

## Part 4: (d) combinations (128 sprint boards, seeds 0-1; REPORT-pp-d-control.md, REPORT-pp-d-rf15z.md)

Each arm paired with its own untouched output. `wc_zn` = widen_class, then zones_neck on its output.

| outputs of | arm | Δ deficit [95 %] | Δ share_x [95 %] | Δ share_neck | cp1 / cpk / completion / DRC | tombstone (arm - control) | verdict |
|---|---|---|---|---|---|---|---|
| control-w48 | wc_zn | -0.012 [-0.018, -0.008] | -0.142 [-0.170, -0.117] | -0.033 | all equal | **+22** | worse (tombstoning) |
| rf15z | widen_class | -0.013 [-0.018, -0.008] | -0.027 [-0.039, -0.017] | -0.016 | all equal | 0 | better, small |
| rf15z | zones_neck | 0 (tracks only) | -0.130 [-0.155, -0.107] | -0.035 | all equal | 0 | **better** |
| rf15z | wc_zn | -0.012 [-0.017, -0.008] | -0.139 [-0.165, -0.115] | -0.042 | all equal | **+32** | worse (tombstoning) |

1. Chaining buys ~0.01 share_x over zones_neck alone and brings tombstone warnings back (22 / 32 over 256 runs):
   copper widened first gives the zones an asymmetric start at small lands. zones_neck alone adds none.
2. Best path found: rf15z routing + zones_neck. On these 128 boards: control-w48 untouched share_x 0.446, deficit 0.250,
   cp1 0.562 -> rf15z untouched 0.418 / 0.227 / 0.562 (cpk 0.586) -> rf15z + zones_neck share_x 0.288, no further cost.
   About 40 % of the share_x gap to the human floor (0.446 vs ~0.06) closed; rf15z is still undecided (part 3).
3. No-outline guard applied after the fact on 6 runs per zone arm (5b06c39).

## Updated: what to merge

Items 1-2 and 4-5 above stand. Item 3: **zones_neck alone** (not chained with widen_class) as the power post-pass for
route methods that may add zones; widen_class stays a separate, small, cost-free option.
