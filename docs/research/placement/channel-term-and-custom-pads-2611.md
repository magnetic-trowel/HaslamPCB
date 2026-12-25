<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Channel term on by default, and custom pads by their full copper (2026-11)

Scope: the experiment chain behind two placer defaults set on 2026-11-26: the gated routing-channel term
(`place_w_chan` 3, commit `b798c5b`, PR #186) and custom pads modelled by their primitives (`place_custom_pad_copper` 1,
commit `d6cface`, PR #193). Not here: the term's first, underpowered A/B -> [placement-routability-2611](placement-routability-2611.md);
the edge-header detector the header gate uses -> [crowded-headers-2611](crowded-headers-2611.md); how the placer's terms
fit together -> [haslam-place](../../topics/placement/haslam-place.md).
Keys: channel term, place_w_chan, place_chan_util_gate, place_chan_header_gate, place_chan_edge, place_chan_cap,
channel_grid, pad halos, chan-ladder, chan-gated-m6, chan-room, chan-gate-guard, chan-stack-fix, place_custom_pad_copper,
pad_lib_rect, custom pad primitives, courtyard-less antenna, dodgeclock-ble-remote

**Status:** both adopted (default on). Before this page the evidence lived only in the two commits' messages and in
comments in `haslam/src/haslam/route/constraints.py`; the plans and verdicts (`experiments/chan-ladder/`,
`experiments/chan-stack-plan/`) are on the shared host, not in the repo.

## Channel term: mechanism

1. Cost: pad halos of two parts overlapping, divided by the mean part area (`haslam.place.exact.channel_grid`), weight
   `place_w_chan` in the annealer. It was reachable only through `haslam place --anneal-args` before #186, so staged and
   joint arms could not test it.
2. Its cost is fixed per mean part area while wirelength is normalized to 1: boards of many small parts spend more wire
   on it (dvhx, 991 pads: +30 % wirelength at w 3).
3. Two gates keep it off where it causes stacking:
   - `place_chan_util_gate` 1: weight × 1 at movable-part utilization ≤ 0.65, × 0 at ≥ 0.70, linear between
     (`pipeline.util_gate`). A gated-off term leaves the placement identical to control's (unit test).
   - `place_chan_header_gate` 1: weight 0 on a board with a movable edge header that fits nowhere
     (`haslam.place.crowded`: `header_row` + `fits_nowhere`; `pipeline.header_gate`).
4. Report: every run (term on or off) records the seed and final halo overlap of pairs with a movable part
   (`stages.place.channel` in the joint report), so an A/B can check per run that the arms move what they target.

## Channel term: experiments, in order

| Experiment | Question | Result | Consequence |
|---|---|---|---|
| tinkerforge motion-detector, 3 seeds | does the term push parts onto the edge? | the router reported a pad walled in by the edge in 3 of 3 seeds (control 1 of 3); the cause was an `Edge.Cuts` shape outside the closed outline, no movable pad ends near the edge | `place_chan_edge` built (pad-to-edge channels as a zone keep-out), off; bounded offline at 2 % of the opens, [dropped](../dead-ends-2612-placer.md#3-channels-between-pads-and-the-board-edge-place_chan_edge) |
| cap calibration, 3 boards | can the weight be capped against the seed's channel cost? | seed cost is the unlegalized start's overlap (dvhx 19 × A0, fm4dd 50 × A0, metro-m7 1.2 × A0), unrelated to the final pinches; any cap switches the term off (w 3 -> 0.002) | `place_chan_cap` removed |
| chan-gated-m6 | where does the term hurt? | its extra shorts were whole-part overlaps on nearly full boards; every extra part-to-part short was a movable edge header stacked on another part (xenon HEAD1, qt-py JP1/JP3, itsybitsy-rp2040 JP4), on boards illegal in every control run | utilization gate, then header gate |
| chan-room, 7 crowded boards scaled to 0.45, 396 placements | where does utilization start to fail? | no failure below 0.65 in either arm; about a third fail from 0.70 in both; the term does not fail earlier (+1 to +3 points; the pre-registered 5-point rule does not fire) but adds 32 % more part-to-part shorts where placements already fail | gate ramp 0.65-0.70 |
| chan-gate-guard (2026-11-25) | does the utilization gate remove the header stacks? | at u ≥ 0.70, 24 boards identical to control; in the ramp itsybitsy-m0 (u 0.674) still stacked JP4 on X3 once (+7 between-part errors over 33 runs) | header gate (utilization is a proxy; the detector names the cause) |
| power plan | can a sprint decide it? | 40 CPU-h reaches a detectable effect of 13-16 % on the 18 boards where it acts | not submitted; ladder-tier test, about 245 CPU-h |
| **chan-ladder** (pre-registered), 96 fresh boards, control vs gated term on one commit, seeds 0-2 | opens, with guards on shorts, legality, DRC | opens −13.6 % [−17.7, −9.4] (per-board mean Δlog1p; 61 lower, 14 higher; summed 3,337 -> 3,001); completion 0.872 -> 0.887; between-part shorts + clearance 15 -> 25 (+10, at the +10 line); legal runs 246 -> 245; DRC errors +1.5 % (CI includes 0) | adopted: `place_w_chan` 3, both gates 1 |

Board selection for chan-ladder: screened for pinches (≥ 10 halo-overlap pairs at w 0), utilization ≤ 0.65, no stuck
edge header, so the result holds for boards the gates leave the term on; on gated boards the placement is control's.

## Custom pads by their full copper

1. Before: `problem.pad_lib_rect` took a custom pad's anchor only and assumed the courtyard covers its primitives. A
   footprint without a courtyard then had no model of that copper.
2. Case: dodgeclock-ble-remote's PCB antenna A1 (TI SWRU120B) is 25.6 × 8.6 mm of custom-pad copper modelled as two
   1-1.5 mm anchors. Both chan-ladder arms put passives on it (control: C5, C9; channel term: C21, R13, R19, R23-R26,
   the whole +10 of the shorts guard); kicad-cli reported `shorting_items`.
3. Fix: `place_custom_pad_copper` 1: the pad rectangles used for legality, channel halos and silk masks bound the
   anchor and the primitives (`Pad.outline`, as `legalize.pad_shape` draws it).

| Experiment | Arms | Result |
|---|---|---|
| chan-stack-fix (pre-registered, `experiments/chan-stack-plan/PLAN.md`), 10 chan-ladder boards with custom pads, seeds 0-2, one evaluator | #186 defaults vs plus the setting | between-part shorts + clearance 13 -> 0 (dodgeclock-ble-remote 13 -> 0, its legal runs 1 -> 3); legal runs 25 -> 27; opens −0.8 % [−6.2, +5.0]; DRC errors +0.3 % |
| stage 0, 14 boards without custom pads | same | identical placements |

chan-ladder's +10 shorts were all on dodgeclock-ble-remote's antenna, a modelling gap rather than the channel term;
chan-stack-fix removes them there (13 -> 0). The 96-board guard was not re-run with both defaults.

## Open questions

- The term's effect on boards the gates switch off is zero by construction; crowded boards need another mechanism
  ([crowded-headers-2611](crowded-headers-2611.md)).

## Sources

- Commits `b798c5b` (PR #186: setting, edge channels, cap removed, report, utilization gate, ramp, header gate, default)
  and `d6cface` (PR #193: setting, default); their messages carry the numbers above.
- Settings and their comments: `haslam/src/haslam/route/constraints.py` (`place_w_chan`, `place_chan_util_gate`,
  `place_chan_header_gate`, `place_custom_pad_copper`, `place_chan_edge`).
- Plans, screen and results of chan-gated and chan-room: tags `archive/chan-gated-m6` 41454fe41 (`tools/kaeres/experiments/chan-gated/`), `archive/chan-util-gate` a48690d46 (`tools/research/placement/chan-room/`).
- Host-only: `~/haslam-baselines/experiments/chan-ladder/` (PLAN.md, VERDICT.md), `experiments/chan-stack-plan/PLAN.md`.
