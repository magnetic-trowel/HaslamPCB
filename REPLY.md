<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Reply: evaluator gaps (item 4 of the user's list)

To the parent session. Written here because messages to you are refused (elevated_session_untrusted_device). All
branches below merge cleanly into `integrate/2611` at 18861844 (checked by a real merge of all three).

## What to merge into integrate/2611

| # | Branch | Head | Merge? |
|---|---|---|---|
| 1 | `fix/em-bridge-ends-2611` | 171bd912 | **yes**: tests pass on integrate (422 passed, 6 skipped); corpus neutral except crashes fixed |
| 3 | `fix/em-precond-fallback-2611` | e868a68a | **yes**: tests pass on integrate (423 passed, 6 skipped); solar-small end to end below |
| 3b | `fix/em-precond-budget-2611` | 82e8b4a1 (= the branch above + 1 commit) | **after its full test run** (job 148335, queued behind 251 priority-10 jobs; targeted tests 5/5 pass) |
| 4 | `plan/physics-scorer-2611` | 72b41e3e | doc only (PLAN); merge when you want the plan on integrate |
| - | `physics/em-nd-order` | - | **no**: nested dissection lost (below); kept for the record |

## 1. "terminal bridge:eN:a: no copper under it"

- Cause: `Mesh._end_bridges` (haslam/src/haslam/em/mesh.py) put a terminal on a thin track's recorded chain-end cell
  after copper painted later (a pad's centre cell, `BoardMesh` paints those after the thin tracks) had taken it; the
  first loop of `bridge_gaps` skips such cells, the end-bridge loop did not. Reproducer: obd-solar routed-s1 (byte-equal
  to `/var/tmp/$USER/plx/q1/b.kicad_pcb`, the rank score's "cell" part) in `excite.cellquote`'s 1 mm pad mesh:
  BB_SW2's chain end under a VBUS pad.
- Fix: only chain cells still on the net take part; the point still attaches through the net's own copper. A mesh that
  built before is unchanged by construction.
- Corpus A/B (213-board intent set + obd-solar, `BoardMesh` of the whole board at 1.0 / 0.5 / 0.25 mm, label/coverage/
  lumped hash): boards failing on main **51 -> 0**; meshes fixed 60; identical 576; changed or newly failing **0**;
  2 boards fail to load in both arms. Regression test raises on main.
- Seen on the way, not fixed: with the crash gone, `quote_cells` on obd-solar (main, no PVOUT) reports U201's loop as
  L 0.0 nH / R 0.0 mOhm, state "ok". The quote's own window solve, not the mesh; worth a look by whoever owns
  cellquote.

## 2. Equal copper scoring unequally: blocked, need inputs

Ruled out on the corpus boards `pcbcorpus-zhiayang-mikoto-mikoto` and `sqfmi-watchy-hardware-watchy`:
1. File order: the mesh with footprints and zone fills reversed is identical (0 cells differ, cov identical).
2. KiCad's refill: three `fills_of` runs of one file are identical (0 mm^2 symmetric difference).

Equal total track length is not equal copper. **Please send** the two board files of each pair (mikoto 19.53 / 19.10,
watchy 25.80 / 25.76) or the run folder, and the command that scored them (evaluate? physics_board? rank score?).

## 3. U101 boost window, "malloc fails for local dworkptr[]"

Cause found by factoring the window itself (solar-small A0, 121 x 91 mm at 0.0625 mm, 4.46M nodes):

| Ordering | PATCH | Result |
|---|---|---|
| MMD (current) | 2 (current) | MemoryError at 36 GB, before factoring: building the 2 x 2-cell preconditioner |
| nested dissection | 2 | same failure |
| MMD | 1 | factors: 546M nonzeros, 298 s, 36 GB |
| nested dissection | 1 | 1.49G nonzeros, 70 GB (worse) |

- Fix (`fix/em-precond-fallback-2611`): `em.solve.System` catches MemoryError from the preconditioner and builds 1 x 1
  blocks from the centre of the Operator's existing near tables (no new kernels; `precond_patch` records it). Same
  converged solution (the preconditioner only accelerates COCG); more iterations (watchy window: 52 -> 59 at 1 MHz,
  86 -> 132 at 100 MHz). Tests: forced failure solves alike; cut tables equal a PATCH 1 build.
- End to end, solar-small A0 cells on, no ulimit, integrate vs integrate + fix: the boost window **0.125 -> 0.0625 mm**
  (L 7.574 -> 7.666 nH, R 28.85 -> 27.76 mOhm); tiers identical; one observation moves (that cell's loss.loop_ac,
  -3.3 %); 6.7 h -> 8.7 h, 48.6 -> 62.6 GB peak.
- 3b (`fix/em-precond-budget-2611`): on integrate the window was refused by its memory budget before the solver ran
  (estimated 82 GB > 76 GB available then), so whether it got 0.0625 mm depended on the host's free memory. Now a window
  over budget whose estimate x 0.77 (the measured PATCH 1 share) fits solves at its pitch with 1 x 1 blocks; only then
  does the pitch double.
- Not done: a 64-bit-index solver (pypardiso in a separate venv). Installing it was refused by the permission check;
  the user has not decided. The fallback makes it unnecessary for this window.

## 4. Pinned physics scorer and PVOUT

Plan in `docs/research/physics/physics-scorer-2611-plan.md` (branch `plan/physics-scorer-2611`):
- haslamres physics (`physics_board.py`: `route.critical_recheck.board_physics`) reads circuit recognition but no
  `haslam.excite` except the PDN screener: PVOUT and the function-based recognition move stored runs; the DC-plan,
  heat and cell-window changes do not.
- Steps: merge 1 and 3 first; then one `haslamres rephysics submit control-w48 --harness H --haslam H` (dry run at
  40667b83: evaluator fb397b75379d, 140 board jobs); human layouts re-measured with it; compare modules found apart from
  values. Not started (waits for the merge so the baselines move once).

## Open

1. Item 2 needs the board pairs and command (above).
2. 3b's full test run (job 148335).
3. U201's 0 nH quote on obd-solar (item 1's note).
