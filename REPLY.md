<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# obd-solar re-run on integrate/2611 (40667b83): status

**State (2026-12-02):** build, board, preflight PASS; size FAIL (correct: not a size problem); layout run
`--provisional` (3 seeds, all finished 2026-11-30, 0 passing DRC + width); physics, warnings, review, fab next.
The layout jobs finished ~2 h after submission; the queue forecast had said 50 h, so they sat unread for a day and a
half (friction entry to follow). Full comparison table follows when the run is done.

## Layout seeds (96 x 66 mm, default budget, zones-into-pads post-pass)

| seed | DRC errors | unconnected | nets too narrow | too narrow mm (VBAT / VBUS / CHG_OUT / BB_SW1 / BB_SW2 / OBD_RAW) | wall s |
|---|---|---|---|---|---|
| s1 | 1 starved_thermal | 0 | 9 | 3.8 / 3.1 / 12.3 / 2.2 / 6.6 / pass | 3150 |
| s2 | 0 | 0 | 6 | 11.4 / 5.6 / 25.5 / pass / 15.4 / 0.3 | 2294 |
| s3 | 2 starved_thermal | 0 | 6 | 23.2 / 0.2 / 60.7 / pass / 5.6 / pass | 4458 |
| first run (routed-s1, no post-pass) | 4 starved_thermal | 0 | 6 | 64.2 / 18.9 / 40.0 / 5.0 / 25.7 / 6.6 | — |

## Test suite (haslamq)

haslam 159 files: all pass except `test_place_pipeline.py::test_severity_ladder_falls_back_to_level_c_when_strict_cannot_fit`,
which fails the same way on origin/main 8a0f51e1. bench 275 passed; synth 161 passed, 9 skipped; tools/haslamres
(separate call) 183 passed, 1 skipped.

## Next

Physics on the best provisional seed (s2), warnings, review, fab (expected to refuse: blocking Q-1, Q-4 in report.md).
