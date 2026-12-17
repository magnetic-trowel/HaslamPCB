<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Dead ends 2026-12

Lines tried and dropped in December 2026: what was tried, the evidence, why each stopped, what would reopen it, and the
tag that keeps its code. Earlier: [dead-ends-2611](dead-ends-2611.md), [2611b](dead-ends-2611b.md),
[2611c](dead-ends-2611c.md), [2611d](dead-ends-2611d.md).
Keys: dead ends 2612, electrical gate, egate, HASLAM_ELECTRICAL_GATE, width_check, copper_from, sprint-egate,
neck_rewiden, neck_corridor_um, patch 0001, nd_corridor_end, rcw2-broad, last mile, copper graphics, gr_poly net, lastmile.parts, net_shapes, lmgfx, strayshapes, rule fold, rule conditions, constraints.plan, kicad_dru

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

## 2. Last mile joins net-carrying copper graphics (lmgfx)

**Dropped in favour of strayshapes**; experiments `lmgfx-broad` (2026-12-14..15) and `strayshapes-broad2`
(2026-12-15..17).

- **Tried:** KiCad 10 counts a board graphic on copper that carries a net (`gr_poly (net ...)`) as a connectivity item
  of that net, so a graphic left apart from the net's other copper is an open. `lastmile.parts` left such graphics
  out, so the last mile and the blocked diagnosis saw the net as whole while KiCad named it open (rheoboard-v1: the
  switch-node polygons of U2 and U3 stay where the human's converters were, 2 unconnected). The change
  (`Space.net_shapes`, `lastmile.parts`) makes each net graphic a node of its net, except a critical pour's outline,
  whose copper is the zone's fill. The last mile, which runs in the default flow, then joins a stray graphic with
  tracks.
- **Evidence alone** (`lmgfx-broad`, base main 79217cf5 against 1e3507ce, the 39 boards whose task has net-carrying
  copper graphics, seeds 0-2, 117 pairs):
  - clean runs 13 / 13;
  - unconnected 4029 -> 4011;
  - KiCad opens on graphics 76 -> 60;
  - DRC errors 6531 -> 6535, scorer noise.
  - Physics on 96 pairs is slightly worse: mW_eq x1.003 [1.00004, 1.0067] and temp.rise x1.005 [1.00003, 1.016],
    both CIs above 1.
  - The cost comes from long joins onto graphics the human drew for another placement: openwch +245 mm of track and
    rail+return x2.34; connectm +311 mm; hologram +269 mm.
- **Against strayshapes** (`strayshapes-broad2`, 26 boards whose task the strayshapes rule changes, 78 pairs, base
  main 79217cf5):

  | arm | clean | unconnected | errors | rail+return | heat.track |
  |---|---|---|---|---|---|
  | base | 9 | 3559 | 3566 | 1 | 1 |
  | lmgfx | 9 | 3541 | 3565 | 1.022 [0.890, 1.148] | 1.034 [1.000, 1.118] |
  | strayshapes | 14 | 3473 | 3750 | 0.782 [0.537, 1.102] | 0.742 [0.532, 0.958] |
  | strayshapes with the placer courtyard cover | 14 | 3337 | 3554 | | |

  - The strayshapes rule acts in task preparation: it strips copper joining moved parts and folds copper of one part
    into that part's footprint.
  - Its error increase was one board, lionv3. The placer's courtyard cover fixes it: 144 / 208 -> 8 / 12 over 3 seeds.
  - The last row takes lionv3's numbers from the cover runs (main a6d5d149) and keeps strayshapes' numbers on the
    other 25 boards.
  - Physics: geometric-mean ratio against base with the board-bootstrap 95 % CI, on pairs whose copper differs.
  - Pareto per board against base:
    - lmgfx: 5 better, 10 equal, 6 trade, 5 worse;
    - strayshapes: 7 better, 1 equal, 17 trade, 1 worse.
- **Why dropped:**
  - strayshapes removes the cause. The graphics the last mile would join are stripped or move with their part, and
    no copper is added.
  - What strayshapes leaves for lmgfx is 71 kept graphics: 28 on an anchored part, 43 touching no pad. There
    lmgfx's effect was neutral.
  - lmgfx alone buys a few opens with long tracks and a small physics cost. Combining the two is untested and not
    supported by these numbers.
  - The connectivity count itself (a net graphic is a node of its net, as in KiCad) is correct. It is dropped only
    because, without a way to close such opens that costs no physics, it makes the last mile add long tracks.
- **Reopen if:** tasks still carry net graphics apart from their net after strayshapes (for example graphics on
  anchored parts), or a closing step appears that joins a graphic without long tracks (rerouting through the
  router's placement-aware stage rather than the last mile).
- **Code:** tag `dead-end/lastmile-copper-graphics` 1e3507ce52b1f2de10c197ed23862f74733a8ac9 (`Space.net_shapes`,
  `lastmile.parts`, test in `tests/test_route_lastmile.py`). Host-only: `~/haslam-baselines/experiments/lmgfx-broad/`
  (PLAN.md, VERDICT.md, an.py), `strayshapes-broad2/` (VERDICT.md, verdict/an.py, verdict/an2.py).

## 3. Neck rewiden and corridor on the need-width retry (fork patch 0001)

**Completion loss (dropped)**; experiments `rcw2-broad`, `rcw2-thk`, 2026-12-16..17, as the second fix arm of the
router current-width change (supply and return current laid at the neck width).

- **Tried:** fork patch 0001 (`tools/research/routing/freerouting-patches/0001-neck-rewiden-corridor.patch`, rebased
  onto the need-width retry): after a necked or need-width retry, re-widen the retried traces where the class width
  clears (`autorouter.neck_rewiden`, `neck_rewiden_end`, `neck_rewiden_keepout_um`), optionally first searching a route
  with room for the class width beyond `neck_corridor_um` of the pins. Bridge settings of the power-width bench's
  `nd_corridor_end` arm: neck_rewiden=3, neck_rewiden_end, neck_corridor_um=2000.
- **Evidence** (rcw2-broad, 44 boards x 3 seeds, joint-fixed, against main; deco025 and feastorg from rcw2-thk):
  clean 124/132 vs base 128/132 and the fix without the patch 127/132; unconnected 9 vs 3. Losses: codesqueak a0
  (0 -> 1 unconnected) and a1 (0 -> 5, +1 clearance), ampcd-ddi a2 (0 -> 1), bandselector a0 (0 -> 1, +1
  starved_thermal); lionv3 a0/a2 gained one connection each. It changed the copper of 67 of 132 runs (the fix alone:
  25), including boards whose plan the fix leaves alone. Physics on the pairs evaluated when it was dropped (25 of 67,
  rails closed in both arms): copper loss worse on 45 of 90 rail observations, better on 29 (geomean +3.6%), drop
  -3.8%, hottest track -3.4%; no physics gain that pays for the lost connections.
- **Why it stopped:** the re-widened traces take room later connections need, on boards where nothing is necked by
  current; the need-width retry and the per-net start at class width (same PR) put power copper at its need without it.
- **Reopen if:** a necked power net remains whose need lies above the neck after the per-net retry, and the re-widening
  can be priced against the connections it blocks (a rip-up of the re-widened piece when a later connection fails).
- **Code:** tag `dead-end/router-rewiden-0001` in this repo (164a1aff: the bridge settings on the fix; the rcw2-broad
  arm ran its earlier rebase d77ccb39) and in the fork (a95dbb331: patch 0001 on the need-width retry). Host-only:
  `~/haslam-baselines/experiments/rcw2-broad/` (PLAN.md, pairs.py, an_rail.py), `rcw2-thk/`.

## 4. Rule conditions folded per item, cached on the board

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
