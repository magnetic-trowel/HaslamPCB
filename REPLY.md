<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Reply: width beyond the net class (item 2)

Status: 2026-12-01. Verdicts for (a), (b), (c); (d) at 16 of 128 boards, all 128 queued. This file is updated in
place when (d) finishes. Full write-up: `tools/haslamres/experiments/width-beyond-class/VERDICT.md` on this branch.
Results and per-run data: `$HASLAM_RESULTS/experiments/width-beyond-class*/`.

## Branches

| branch | what | state |
|---|---|---|
| `width/beyond-class-2611` (this one) | integrate/2611 (18861844, merged in) + this line: to_class flag, planned-width settings, power_copper no-outline guard, postpass tools, write-up | pushed; tests: 170 passed (plan, bridge, constraints, width, power_copper) |
| `width/beyond-class-w48` | baseline/2026-w48 + the planned-width settings (71daa02, then f64aad9 for rf15z): what the sprint arms ran | pushed; pinned by the stored runs, keep |
| `width/beyond-class` | first base (metric branch + dc-plan-cells), superseded by -2611 | pushed; can go once this concludes |
| `width/metric-human` | the width metric (item 1), already in integrate/2611 | pushed |

## How it was measured

- Post-route passes (b, c, d) run on control-w48's **stored** bridge outputs (seeds 0 and 1), each paired with its own
  untouched output and scored by the control's own scorer (score v14) on the same prepared task: no routing noise
  (`tools/research/routing/postpass_job.py`, `postpass_report.py`).
- Planned widths (a) run as sprints against control-w48 (`haslamres exp`, priority 5).
- Judged by `deficit` (track width shortfall vs the human on the same net), `share_x` (narrow length outside pad
  entries and pours; the only one that credits zones), `share_neck`, plus cp1, cpk, completion, DRC by type, validity
  and, for zones, a tombstone check (refill + `synth/scripts/tombstone_check.py`).

## Verdicts

| approach | width effect [95 %] | cost | verdict |
|---|---|---|---|
| (b) power_copper widen | deficit -0.016 [-0.022, -0.011] (147 boards) | none: cp1, completion, every DRC type identical | better, small |
| (b) widen + `--to-class` | deficit -0.018 [-0.024, -0.012] | none | better, small |
| (c) zones into pads, power_copper's necks (`zones_neck`) | share_x -0.132 [-0.155, -0.110] | none; tombstone -2 | **better** |
| (c) zones into pads, `--no-neck` (`zones_pads`) | share_x -0.139 [-0.163, -0.116] | +1,624 tombstone warnings | worse |
| (a) current-sized widths (`width_current_margin=3`) | deficit +0.004 [-0.007, +0.015] (quality) | none | no effect: dead end on the corpus (DC-plan currents for 499 of 1,682 power nets, all class priors) |
| (a') role floor 1.5x / 2x class (`rf15`, `rf2`) | deficit -0.027 to -0.040 | starved_thermal 0 -> 12 / 20, 1-2 frontier boards lose clean | worse as run |
| (a') `rf15z`: floor, not on a net's poured layers | deficit -0.026 [-0.038, -0.014] frontier, -0.021 [-0.033, -0.010] quality | cp1 +0/-0 and +1/-1, cpk 0.787 -> 0.827 (quality), completion level; starved_thermal +3 on frontier (no clean board lost) | undecided, leaning better |
| (d) widen_class -> zones_neck, chained (`wc_zn`) | control outputs: share_x -0.168 [-0.237, -0.103]; on rf15z: -0.129 | none so far (tombstone +1) | **pending** (16/128 boards) |

obd-solar handoff (routed seed 1, width_check too-narrow mm, VBAT / VBUS / BB_SW2): control 64 / 19 / 26;
zones_neck 41 / 10 / 26; widen_class 56 / 13 / 17; zones_pads 41 / 9 / 26 but 14 tombstone warnings. CHG_OUT (40 mm)
is reached by none. DRC unchanged, 0 unconnected, parity 0 in every variant.

## Findings that matter beyond this line

1. Every planned-width arm raises `share_neck` (+0.02 to +0.08): a wider class meets more pads it cannot enter, the fork
   retries the whole connection at the board minimum and start_necked keeps the net there. The power-width study's neck
   fixes (start_necked off, pin-local neck) target exactly that, so the two lines are complementary. Its session has
   not been told (no haslamq note sent).
2. `power_copper` wrote vector zones on boards without a closed outline; the scorer rejects every added zone there (5 of
   147 boards, 10 runs per zone arm). Fixed (4dc64a6 on this branch).
3. `rf15z`'s 3 remaining starved_thermal are through-hole GND pads poured on another layer than the widened track
   (ut8ifg ptt-usb-cable U1.29, transistorfet z280 U10, snappergps U2.23). Next: skip the floor for any net poured on
   any layer, re-run as one sprint arm.
4. `haslamres sprint` wrote its job lists without queueing them (twice); `haslamres exp submit` then worked.

## What to merge (when the line concludes; no PR opened, nothing on main)

1. power_copper no-outline zone guard (4dc64a6): an independent bug fix.
2. `postpass_job.py`, `postpass_report.py`: stored-run post-pass A/Bs scored by the run's own scorer, chained passes.
3. `zones_neck` (or `wc_zn` if (d) holds) as the power post-pass for route methods that may add zones.
4. `width_role_floor` / `width_current_margin`: keep, off by default. cm3 goes into a dead-end entry; rf15z waits for
   the any-layer pour fix.
5. Not: `zones_pads` (tombstoning).

## Open items

- (d): 112 of 128 jobs queued (memory request lowered from 8 GB to 1.5 GB after they sat ~30 h; peaks are ~0.6 GB).
- rf15z with the any-layer pour skip (one sprint arm, ~49 CPU-h on both suites).
- Dead-end write-up for current-sized classes on corpus boards, with the code pointer (width/beyond-class-w48 71daa02).
