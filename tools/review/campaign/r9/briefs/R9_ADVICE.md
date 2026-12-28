<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Interpreting the switching advice

## What the model needs at each stage

Keep the first response small enough to use as a work order. A program can enumerate and screen candidates more cheaply than a model can reconstruct geometry. The model can supply neglected requirements, correct uncertain role assumptions, and decide which competing objectives matter for this specific product.

1. Identify the exact snapshot, role assumptions and active corner. Call out the commutation contacts in order, the driver, the return, co-moving nets and receivers. Distinguish an unmeasured receiver from zero pickup.
2. Name one reversible experiment. Include the proposal ID, affected nets, which changes remain locked and a reason based on the dominant measured leg. Report a suggested intervention, such as rotating or moving the bypass pair together when the copper experiment leaves a high pulse term. Never infer permission to change placement, pin assignment or a locked connection.
3. Compare like quantities in one unit. Preserve the separate DC, AC pulse and capacitive charging terms, the total layout estimate and worst voltage drop. Put the parent measurement and proposal estimate side by side. Identify the screen, the nominal corner and whether the stored fill was verified. State that chip and package losses remain outside this total.
4. After host checks, return the actual selected layout ID and any rejection or retained start. Pair parent and selected values at the same resolutions. For each uncertain term show the signed coarse and fine changes. A two-grid comparison can flag a problem but cannot certify convergence. Keep sensitivity to operating assumptions separate from sensitivity to the discretization.
5. Name the largest remaining cost and one adverse change. Supply the relevant stroke or neighboring pads instead of an unlocalized warning. For a possible coupling problem report the layer, named victim, aggressor, gap and broadside changes. For a land imbalance identify which pad changed and which spreader or thermal connection should be reviewed. A ruler measurement alone cannot predict noise voltage or assembly yield.
6. When several feasible layouts remain, keep one default plus a short lookup of alternative IDs and their incremental costs. Useful keys include preserving previous switch area, reducing pulse estimates and avoiding new land warnings. Report explicitly when a goal lacks evidence. Do not set a universal cutoff on ripple, area, spacing, pickup or loss.

## Pilot observations

These are development cases from the third pilot and the `r9-02` arm. They inform interface design. They cannot estimate performance on independent schematics. The values below are from the arm's own refilled comparison table. The subsequent KiCad rerun checks feasibility and a separate geometric diagnostic localizes possible pickup. Neither provides an independent electrical loss measurement.

The proposal was matched to its saved trial by ID. All four initial proposals became the first saved trial. The host selected the second trial for AA 9031.

| Pilot | Initial pulse, mW | Estimated pulse, mW | Refilled pulse, mW | Coarse change, mW | Fine change, mW |
| --- | ---: | ---: | ---: | ---: | ---: |
| Chips 9031 | 23.954 | 19.302 | 23.950 | −3.799 | −0.004 |
| Chips 9173 | 4.919 | 1.445 | 4.051 | −0.118 | −0.868 |
| AA 9031 | 10.414 | 9.999 | 9.442 | −0.219 | −0.972 |
| AA 9173 | 3.199 | 2.318 | 3.164 | −0.126 | −0.035 |

- All four proposed layouts reduced the script's refilled DC estimate. On Chips 9031, the pulse sample ranges are disjoint by about 4 µW yet the measured change shifts by about 3.795 mW under refinement. Presenting a reliable numerical pulse improvement here would be misleading.
- Three of four host choices add land warnings. Bypass area grows on two while layout loss estimates improve. On AA 9173 the third trial preserves switch area for an additional 0.422 mW versus the primary choice at the same reported pulse and worst drop. The displayed alternative instead avoids two new land warnings. These are distinct options.
- The AA 9173 primary has a 0.405 mm minimum feedback trace gap to SW compared with 0.719 mm for the R8 choice. A single route segment accounts for about 31% of the proximity integral. On Chips 9031 the dominant segment is closest to a bootstrap net. Treat this proximity as a triage hint. A follower can matter even when vertical overlap is zero.
- Each saved R8 and R9 selection has zero new opens and zero reported KiCad errors under the pinned native rules. Three unaided proposals failed native checks. The baseline retained on a failed proposal must be distinguished from the attempted geometry. The human reference still has a courtyard at a chamfer requiring physical review.

## Reproduce and test

Run the following commands in the benchmark environment with the two saved pilot arms, the original manifests and native project rules.

```sh
python advice_audit9.py "$PILOT/r9-02" --output "$OUT/advice.json"
python pilot_parity9.py "$PILOT" --arm r8-01 --arm r9-02 --cache "$CACHE" --output "$OUT/parity.json"
python -m unittest test_advice_audit9 test_brief_roles9 test_neutral_locks9 test_render9
```

The audit checks ID and digest alignment, estimation error for each matched proposal, paired deltas and selected-versus-proposed differences. It also reports which alternatives were exposed to the model. In the geometry report, `most_exposed_stroke` identifies the contribution to the coplanar proximity integral. The nearest aggressor may differ along that stroke. Full electromagnetic validation and native outcome checks remain separate.

To test what the assistant actually learns, use blinded paired replays from common starts. Keep the available candidate set, model, seed budget, turn count and total token limit constant. Compare a list of measurements, the existing compact guidance, and a version adding one residual problem, one adverse trade-off and distinct alternatives. Keep the physical checker and acceptance policy identical. Evaluate first whether the assistant correctly identifies the actual selected ID, the largest remaining mechanism, the missing measurement and a possible adverse change. Then allow one follow-up experiment in each arm and evaluate feasible yield, independently verified movement on all axes, missed trade-offs, runtime and tokens. Include an explicit stale-ID case, a rejected proposal, a missing receiver and an overlapping-grid case. Report outcomes per schematic with repeated seeds nested under the same design. Keep the human reference and full-solver labels invisible to the assistant.
