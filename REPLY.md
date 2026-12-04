<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# obd-solar re-run 2 on integrate/2611 (8542f4e1): status (interim)

**State (2026-12-04 20:40 UTC):** build, board, preflight PASS; size FAIL (`not_size`, 97 x 67, 1 attempt); layout
`--provisional`, 3 seeds done (0 DRC errors on s1/s2, 1 starved_thermal on s3; 6/6/8 nets fail the physics width
verdict); physics on s2 done (complete, 1.97 hard: U301 overshoot 46.7 V and Tj 211 C); warnings, review, fab refused.
Queued: the rails_whole+rwr+z + power_repair arm on s2 (#157601, retried after a bench fix), and physics re-scores of
re-run 1's s2 and this run's s1/s3 under this branch's evaluator (#158403-5: is s2's worse physics the board or the
evaluator?). Full report follows when those finish.

Fixes so far: 959089aa (bench scripts' bare `kicad-cli` broke every arm on a container KiCad), 7918c707 (provisional
seed ranked by the physics width verdict, not IPC mm).
