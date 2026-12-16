<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Dead ends 2026-12

Lines tried and dropped in December 2026: what was tried, the evidence, why each stopped, what would reopen it, and the
tag that keeps its code. Earlier: [dead-ends-2611](dead-ends-2611.md), [2611b](dead-ends-2611b.md),
[2611c](dead-ends-2611c.md), [2611d](dead-ends-2611d.md).
Keys: dead ends 2612, electrical gate, egate, HASLAM_ELECTRICAL_GATE, width_check, copper_from, sprint-egate

## 1. Electrical gate around finishing on every board (egate default)

**No gain (not adopted)**; experiments `sprint-egate`, `sprint-egate-fix`, 2026-12-14..16.

- **Tried:** `haslam.route.electrical.Gate` (#256) re-judges the finish transaction with the physics width checker
  (`haslam.physics.width_check`: drop, hottest rise, current density, opens per power net) and rejects it on a net that
  newly fails, opens or loses coverage (one subset retry, else the pre-finish copper is restored). It runs only with a
  power netlist or policy, so never on corpus boards. The arm `HASLAM_ELECTRICAL_GATE=1` ran it on every board, with
  width_check estimating each power net's current (net_current). Joint-fixed recipe (stored control 1a09788f, counted
  work, Freerouting fork 37b1a8b), 43 converter / power boards (`cu-impl-pour`), seeds 0-2, ON vs OFF at one commit.
- **Evidence:** 129 paired runs, completion and DRC identical (clean 123 / 123, unconnected 10 / 10, 2
  `copper_edge_clearance` errors in each arm). The gate acted on 9 runs (8 subset retries, 1 whole-finish revert); where
  it did not act, the two arms gave physically identical boards. Where it acted, physics was worse: mW_eq x1.30 on
  two runs, drop.rail up to x1.83.
- **Bug found:** net_current derives an estimated current's confidence (low only warns) and a ground's flow shape
  from the judged board's own copper. The gate judged the candidate with the candidate's copper, so finish widening a
  net turned a warn into a fail. On openvalve a1 the rejected copper on `Net-(J10-Pin_1)` (1.48 A) was better: 44 -> 26
  mOhm, sheet rise 65 -> 37 C. 4 of the 9 actions checked by hand. Each disappeared with `--copper-from` the original.
  Fix: the gate passes `--copper-from <original>` for the candidate (with the move of width_check into the package,
  PR #268).
- **With the fix** (`sprint-egate-fix`, the 6 boards holding all 9 acted runs, seeds 0-2, 18 runs): the gate accepted
  every finish it checked (16 runs; 2 had nothing to check), and the copper of all 18 runs is identical to the OFF pairs
  (tracks, arcs, vias, zones compared as multisets). No harm, no gain: not on by default.
- **Reopen if:** finish gains an edit that can create a real electrical regression (the gate then has something to
  catch), or the gate grows a repair instead of a reject.
- **Code:** tag `dead-end/egate-default` d937d4a0ca73f7d1ffda55217be34954d0a7c76d (env switch `HASLAM_ELECTRICAL_GATE`,
  gate verdict log line, the fix). Host-only: `~/haslam-baselines/experiments/sprint-egate/` (PLAN.md with amendments,
  an.py), `sprint-egate-fix/` (cmp.py).
