<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Dead ends 2026-12

Lines tried and dropped in December 2026: what was tried, the evidence, why each stopped, what would reopen it, and the
tag that keeps its code. Earlier: [dead-ends-2611](dead-ends-2611.md), [2611b](dead-ends-2611b.md),
[2611c](dead-ends-2611c.md), [2611d](dead-ends-2611d.md).
Keys: dead ends 2612, electrical gate, egate, HASLAM_ELECTRICAL_GATE, width_check, copper_from, sprint-egate,
rule fold, rule conditions, constraints.plan, kicad_dru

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

## 2. Rule conditions folded per item, cached on the board

**Correct but too costly (replaced)**; 2026-12-17, during the fix of the bridge's 7 h stall in `constraints.plan`.

- **Tried:** `haslam.route.rules` evaluated a pair's rule conditions in full for every rule; on a board with a
  thousand net-by-net custom rules (`(A.NetName == 'x' && (B.NetName == 'y' || ...)) || ...`) the class-pair loop of
  `constraints.plan` took hours. The fold evaluated a condition's reads of item A once per item (`_fold`: properties
  other than Layer, item-local functions with constant arguments), folded the residual again per item B, cached both on
  the board keyed by a frozen copy of the item, and walked only the rules whose fold was not constant false.
- **Evidence:** liion-balancer-4l (1454 rules, 1082 with conditions), the elastic bridge's saved input. Results exact:
  0 mismatches in 1,731,200 condition checks against the whole-condition evaluation. Cost: `constraints.plan` 4664 s
  (first version, one cache entry per rule and item) and 3268 s (second, per-item list of live rules), peak 30.2 and
  29.6 GB, against main's 0.3-0.4 GB (main itself did not finish in 80 min). A profile of 3000 `pair_clearances`
  calls: 278M recursive `_fold` calls (1083 s of 1161 s), 2606 distinct items, 1.1M live entries, 2.9M B-folds.
- **Why it stopped:** items differ by width, layer and kind, which no net-by-net condition reads, so a cache keyed by
  the item re-folds all 1082 conditions for thousands of items, and the B-side cache grows with residuals x items.
  Replaced by guard-indexed rules (`rules._guard`): each condition's necessary facts (a net name or net class equal to
  a literal, `hasNetclass` / `hasExactNetclass` of one) index the rule, and a resolution walks only the unguarded rules
  and those an item's facts name (a net class's implicit rules by the class), with the whole condition as before,
  and each condition's value is memoized on what it reads (`rules._cond_memo`). Same board: 278 s, 0.43 GB, 0
  mismatches in 30k resolutions against walking and evaluating every rule.
- **Reopen if:** conditions with no such facts (layer, geometry or width tests over many rules) become the cost; a
  fold keyed by the properties a condition actually reads (not the whole item) would then be the next step.
- **Code:** tag `dead-end/rule-fold-cache` 3cb38374 (rules.py `_fold`, `_live`, the per-item caches, and the
  equivalence test). Host-only: the `bridge-diag` scratch folder (steps2.py, prof.py and their logs).
