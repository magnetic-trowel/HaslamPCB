<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Parked 2026-12: the cells-first restart portfolio

Scope: the portfolio around the cells-first hot-loop stage, parked when the stage itself went back under test. Not here: the hot-loop design -> [haslam-hot-loops](routing/haslam-hot-loops.md); other lines dropped in December -> [dead-ends-2612](dead-ends-2612.md).
Keys: dead ends 2612 cells, cells-first portfolio, choose-better portfolio, P4, cells-robust2, cells-robust3, cells-robust4, alt-env, alt-guard, alt-paired, alt-final-both, cellguard, hotloop_cells_max_pads, density gate

## 1. Choosing between a default and a cells-first board per restart (portfolio P)

**Parked** (no harm, no gain shown); experiments `cells-robust2*`, `cells-robust3`, `cells-robust4*`, 2026-11-26..27.

- **Tried:** `restart.py` alternates attempts without and with `HASLAM_HOTLOOP_CELLS=1` on route tasks (human placement) and keeps one board: `--alt-guard` refuses a cells-first board with more open connections at the cells' parts (`haslam.route.cellguard`), `--alt-paired` gives the default arm as many attempts as a default run has, `--alt-final-both` runs the final pass on both arms' best boards. Counted work, `PYTHONHASHSEED=0`. A density gate for the stage (`hotloop_cells_max_pads`) was written and never run.
- **Evidence** [C, stored verdicts]:
  - Round 2 (guard): fails, nekoink keeps connections open at a cell part, one clean board fewer; cell L and R medians 1.000 against the default, because the portfolio mostly keeps the default's board.
  - Round 3 (plus paired attempts): routing gates pass on 60 regulator boards, nekoink still fails.
  - Round 4 (plus both finals): no connection lost at a cell part on the 7 loser boards. On the 60 regulator boards clean 0.550 = 0.550, CI [-0.050, +0.050], against a planned lower bound of -0.04; completion +0.0004, CI [0, 0.0010]; errors per board 13.58 -> 13.62 (p 0.75); unconnected 0.07 -> 0.03 (p 0.50). The loop physics of these boards was never evaluated.
- **Why parked:** work stopped after round 4 without a verdict. The portfolio spends attempts to hide the stage's failures; repairs to the stage itself are under test (`hk-cells-first-1`), so the stage is tested alone first.
- **What is left / reopen if:** the stage alone (setting `hotloop_cells`) lowers cell L and R but costs completion on some boards. Then a per-board choice has something to choose: rerun round 4 on more boards than 60 (its clean-rate bound cannot be met with none gained and none lost net at that size) and evaluate the loop physics.
- **Code:** tag `archive/physics/cells-robust2` 86ddc0ca55941a203902a2291ab4dd91a88a8ef3 (`tools/haslamres/restart.py`, `haslam/src/haslam/route/cellguard.py`). Host-only: `~/haslam-baselines/experiments/cells-robust*/`.
