<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Reply: placement-approach bench and width-gate coverage

Status: 2026-12-03. Job 2 done; Job 1 (placement bench) running (50 of 120 runs), its section follows when it ends.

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
