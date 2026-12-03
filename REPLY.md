<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Reply: placement-approach bench and width-gate coverage

Status: 2026-12-03, both jobs done.

## Job 2: width-gate coverage (W11.2), 170 boards, control-w48 bridge outputs (288a499c)

Run: `width_gate_coverage.py --out ... --methods 288a499c` (haslamq, 1 CPU), report
`tools/haslamres/experiments/wgc/REPORT.md`. Breakage fixed: the board scan read every corpus board's run.json
(~14,700 boards over NFS) and stalled before measuring; now one glob over the run folders (4610ed97).

Coverage (power nets with a current), before (plan only, corpus-combo) -> after (all tiers):
- human layouts (170): 748 / 1,197 (62 %) -> 1,185 (99 %)
- router outputs (340 runs): 1,486 / 2,378 (62 %) -> 2,354 (99 %)

| tier | confidence | human: judged, fail, warn (rate) | outputs: judged, fail, warn (rate) |
|---|---|---|---|
| copper | low | 237, 0, 31 (13 %) | 461, 0, 135 (29 %) |
| dc_plan | low | 251, 0, 115 (46 %) | 499, 0, 271 (54 %) |
| dc_plan | medium | 467, 39, 0 (8 %) | 950, 117, 0 (12 %) |
| part_rating | low | 111, 0, 14 (13 %) | 243, 0, 62 (26 %) |
| part_rating | medium | 34, 1, 0 (3 %) | 66, 12, 0 (18 %) |
| rail_return | low | 26, 0, 0 (0 %) | 54, 0, 0 (0 %) |

**Medium-confidence fails by cause.** Human layouts: 40 fails; **33 drop only** (all dc_plan, currents "dc plan x 3
(class priors)", none declared), 5 drop + heat, 1 heat (dc_plan), 1 heat (part_rating). Router outputs: 129 fails; 68
drop only, 28 drop + heat, 6 drop + heat + current density, 8 heat, 3 current density, 4 density + heat (dc_plan);
part_rating 6 density + heat, 3 density, 2 heat, 1 drop + heat.

Human drop-only examples (all pass ipc except one, rises small): euro-rack-synth +3.3V 0.63 A est., 89 / 33 mV
(0.2 mm, 8.5 C, ipc fail); guitarpedal +5V 0.77 A est., 103 / 50 mV (0.375 mm, 1.1 C); patchouli +3V3 1.19 A est.,
91 / 33 mV (0.15 mm, 2.5 C); photogatev2 +3V3 1.22 A est., 33.6 / 33 mV (0.8 mm) and +5V 65 / 50 mV (0.8 mm, 4.4 C);
heatbedmag01 GNDPWR 0.3 A est., 340 / 50 mV (0.5 mm).

**Recommendation: yes, drop-only fails on estimated (non-declared) currents should be warnings.** On human layouts,
which are mostly sound boards, drop is 33 of 39 medium dc_plan fails (85 %), all on class-prior currents x 3, mostly on
copper that runs cool and passes ipc; the 0.9 x half-of-2 % allowance (33 mV on 3.3 V) is the binding term, and the
current behind it is a guess. Keep drop a fail when the current is declared (intent / netlist i_max), and keep heat and
current-density fails as fails on any tier (they are what fails a router's 0.1-0.2 mm necks). On human layouts this
change turns 33 of 40 medium fails into warnings; on router outputs 68 of 129. The GNDPWR heatbed case (340 / 50 mV)
shows why a warning is still worth showing: a heater's real current is far above its class prior.

## Job 1: placement bench (haslam's placer, power_approach, power_repair, seed portfolio)

Run here through haslamq (owner exp-placement-approach, priority 5), one job per arm x board x seed, `--time 120`,
seeds 1-3 (hp+rwrz 1-6), all four boards, controls re-run on this host. Full tables:
`tools/haslamres/experiments/placement-approach/REPORT.md` (`placement_report.py --results ...`); plan: `PLAN.md`.
Setup: the neck3 fork build was made from `tools/research/routing/freerouting-patches` (NeckRewidener in the jar); the
bench expects a native kicad-cli, so a shim on PATH ran haslambench's KiCad container (no bench code changed);
`run_arm.py` got `PWB_RUN_TIMEOUT` (916e133d) because placed + repaired runs passed the 660 s wall limit on a loaded
host (routing budget unchanged). 120 runs, 118 finished; 2 did not: power_repair on dense_cross s3 (both rwrz +rep
arms) still trying after 40 min.

Per arm x board, mean over seeds 1-3 (neck mm / physics width fails; unrouted and DRC errors summed):

| arm | buck_tssop | dense_cross | ldo_sot23 | obd_u301 | unrouted | DRC errors | hot loop max / hand placement |
|---|---|---|---|---|---|---|---|
| rails_whole+rwr+z (hand placement) | 0.0 / 0 | 3.6 / 1.3 | 0.0 / 0 | 31.2 / 4.0 | 0 | 0 | - |
| nd_corridor_end (hand placement) | 3.9 / 0 | 13.4 / 0 | 0.3 / 0 | 29.0 / 3.3 | 2 | 0 | - |
| hp+rwrz | 0.3 / 0 | 3.5 / 1.3 | 0.7 / 0 | 7.7 / 3.3 | 1 | 0 | 1.25 (ldo), 1.06 (obd) |
| hp+ndce | 8.5 / 0 | 10.3 / 0.7 | 1.4 / 0 | 27.7 / 3.3 | 1 | 0 | same placements |
| hpa+rwrz | 0.4 / 0.3 | 22.3 / 1.3 | 0.6 / 0 | 18.9 / 3.7 | 0 | 0 | same |
| hpa+ndce | 4.3 / 0 | 8.9 / 0.3 | 4.9 / 0 | 15.2 / 3.0 | 3 | 0 | same |
| hp+rwrz+rep | 0.0 / 0 | 0.9 / 1.0 (2/3) | 0.0 / 0 | 5.6 / 3.0 | 1 | 0 | repair keeps <= 1.09 x |
| hp+ndce+rep | 8.5 / 0 | 10.3 / 0.7 | 1.4 / 0 | 27.7 / 3.3 | 1 | 0 | nothing kept |
| hpa+rwrz+rep | 0.1 / 0.3 | 0.9 / 0.5 (2/3) | 0.6 / 0 | 19.2 / 3.3 | 0 | 0 | <= 1.09 x |

Paired (same board and seed), with the rule (loses completion, adds DRC errors or a hot loop > 1.2 x: worse):

| arm | vs | pairs | Δ neck mm | better / worse | Δ phys fails | Δ unrouted | verdict |
|---|---|---|---|---|---|---|---|
| hp+rwrz | hand placement, same router | 12 | -5.7 | 5 / 3 | -2 | +1 | worse by the rule (1 open on obd_u301; ldo decap loop 1.25 x), though narrower |
| hp+ndce | hand placement | 12 | +0.4 | 4 / 7 | +2 | -1 | worse by the rule (loop) |
| hpa+rwrz | hp+rwrz | 12 | +7.5 | 1 / 4 | +2 | -1 | **worse** |
| hpa+ndce | hp+ndce | 12 | -3.7 | 6 / 2 | -2 | +2 | **worse by the rule** (2 more opens on obd_u301) |
| hp+rwrz+rep | hp+rwrz | 11 | -0.8 | 3 / 1 | -1 | 0 | better, small |
| hp+ndce+rep | hp+ndce | 12 | 0.0 | 0 / 0 | 0 | 0 | no effect (no try kept) |
| hpa+rwrz+rep | hpa+rwrz | 11 | -0.3 | 2 / 1 | -2 | 0 | better, small |

Hot loops: haslam's placer shortens obd_u301's buck cell to ~0.27 x the hand placement (boost ~1.06 x); on ldo_sot23 and
one dense_cross seed a decap loop comes out 1.25-1.29 x the hand placement's, which is what trips the rule for every hp
arm. power_repair never lengthened a loop past 1.09 x (its gate is 1.1 x).

**Verdict, power_approach: worse; keep it off.** With rwrz it adds 7.5 mm of neck on average (dense_cross 3.5 -> 22.3),
with ndce it trims neck but costs completion (obd_u301 +2 opens). As in the obd_u301 probes, a straight-segment approach
cost does not see where the router's whole-tree routes go.

**Verdict, power_repair: a small, safe win after haslam's rails router only; no sprint.** With rwrz: -0.8 mm (obd_u301
7.7 -> 5.6, dense_cross 3.5 -> 0.9 on the seeds that finished), one fewer width fail, no open, DRC or loop cost. After
the Freerouting neck router (ndce) it kept nothing on any of 12 runs. Cost: 1.3-3.5 x the wall time, and on dense_cross
s3 still undoing tries after 40 min (each try 1-3 min: rip, grid rails, Freerouting, last mile, DRC, judge). The
sprint's control (control-w48) is the bridge, a Freerouting route, where repair did nothing here, so a sprint vs
control-w48 would measure mostly its cost. Worth a sprint only inside a rails-first method; a try budget (wall time) is
needed first.

**Seed portfolio (hp+rwrz, seeds 1-6, best by unrouted, DRC, physics fails, neck): no win.** obd_u301: best seed 3 =
7.7 mm, 3 fails, the single-seed mean (worst single seed 13.0 mm); buck_tssop and ldo_sot23 reach 0.0 mm but their
single seeds average 0.3 / 0.7; dense_cross: the best by fails (seed 4, 0 fails) has 6.3 mm and its decap loop 1.29 x
the hand placement's. Six placements and routes per board for that is not a sprint candidate.

No sprint submitted: neither power_repair nor the portfolio wins against what control-w48 routes with.
