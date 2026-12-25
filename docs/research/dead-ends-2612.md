<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Dead ends 2026-12

Lines tried and dropped in December 2026: what was tried, the evidence, why each stopped, what would reopen it, and the
tag that keeps its code. Earlier: [dead-ends-2611](dead-ends-2611.md), [2611b](dead-ends-2611b.md),
[2611c](dead-ends-2611c.md), [2611d](dead-ends-2611d.md).
Keys: dead ends 2612, electrical gate, egate, HASLAM_ELECTRICAL_GATE, width_check, copper_from, sprint-egate, neck_rewiden, neck_corridor_um, patch 0001, nd_corridor_end, rcw2-broad, last mile, copper graphics, gr_poly net, lastmile.parts, net_shapes, lmgfx, strayshapes, rule fold, rule conditions, constraints.plan, kicad_dru, plane continuum, gnd-fill, fill_layers, router_costs, strip_own, plane_choice, ROOM_SIGMA, first-pass bound, connection share, ConnectionNeed, share by need, censored need, frneed, need-width retry out of time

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

## 5. Plane continuum: one plane plus a routed, ground-filled inner layer

**Lost on outcomes (not adopted)**; experiments `plane-continuum30b` (round 1) and `plane-continuum30c` (round 2),
2026-12-18..19. Base: feat/plane-choice a58fdb0, the plane choice of #296.

- **Tried:** a middle ground between a full plane and no plane on four-layer boards. Candidate `gnd-fill`: a ground
  plane on one inner layer before routing; the other inner layer routes and is filled with ground after routing
  (`fill_layers`, below rail pours). Its returns that hop to the far plane at the fill's slots were priced from physics
  (`_fill_hops`: L' difference over the slot width, Buffon crossings with the outer-only overflow, over the receivers'
  noise margin). Round 2 (745c668) added:
  - `routing_room` capacity at the router's own per-layer direction costs (`router_costs`, the fork's
    RouterSettings);
  - `gnd-fill` on either inner layer;
  - every candidate priced by the placer's physics with its pours (`_plane_physics`);
  - no plane priced with its own post-route fills on both inner layers, and taken within the estimate's
    uncertainty when its budgets rank first;
  - ROOM_SIGMA refitted to 3.088 (in-sample);
  - `strip_own`: an earlier pass's reference zones are removed before the joint loop routes again.
- **Bugs found and fixed in round 2:**
  - The estimate let one plane tie "none" on boards that need both inner layers. The router keeps each inner layer
    to its preferred direction (circuitly control: In1 4.8 m vertical, 0.1 m horizontal; In2 10.7 m horizontal,
    0.06 m vertical), and the estimate counted every layer in both directions. With per-direction costs, a plane on
    In1 is estimated 3 -> 33 open on circuitly, 5 -> 12 on open-thngs and 3 -> 5 on gab-k.
  - The joint loop's second routing saw its own first-pass plane as a taken layer, and turned gnd-fill into two
    ground planes.
- **Evidence:** 30 four-layer boards, seeds 0-1, route and joint-fixed, against stored arms. All physics is on one
  evaluator, 66583c57d3df (main 8fd72a3d). Sums over the boards, mean of the seeds, complete out of 60.

  | Kind | Arm | Complete | Unconnected | Errors | Physics | Runtime (h) |
  |---|---|---|---|---|---|---|
  | route | control | 44 | 50.0 | 3 | 1181.4 | 12.4 |
  | route | ROOM_SIGMA choose (#296) | 47 | **49.5** | 4 | 737.0 | **10.7** |
  | route | gnd-pwr | 46 | 272.0 | 4 | **683.3** | 12.1 |
  | route | continuum round 1 (ac6adb7) | 46 | 107.5 | 4 | 685.5 | 13.0 |
  | route | continuum round 2 (745c668) | 45 | 53.0 | 4 | 820.8 | 19.8 |
  | joint-fixed | control | **39** | 1078.0 | 6 | 1210.1 | 12.1 |
  | joint-fixed | ROOM_SIGMA choose (#296) | 37 | 917.0 | 6 | 696.6 | **11.5** |
  | joint-fixed | gnd-pwr | 36 | **896.5** | 6 | **647.6** | 12.1 |
  | joint-fixed | continuum round 1 | 36 | 1038.0 | 6 | 651.7 | 11.8 |
  | joint-fixed | continuum round 2 | 38 | 900.0 | 6 | 705.3 | 18.1 |

  The human layouts score 647.4. The fill added no DRC errors in either round: the only errors are the same
  diff_pair, clearance and silk_overlap entries every arm has.
- **Why it stopped:**
  - On route, round 2 is dominated by the ROOM_SIGMA choose: more open connections, equal errors, higher physics,
    1.85x the runtime.
  - On joint-fixed it opens 17 fewer connections than ROOM_SIGMA (900 against 917) and completes one more run, but
    its physics is higher than ROOM_SIGMA's and gnd-pwr's, and it takes 1.6x the runtime.
  - The fill still costs connections where it takes a layer: gab-k route 17.5 against 13, jordanaceto joint-fixed
    46.5 against 24, open-thngs joint-fixed 28.5 against 21.
  - Where it takes the place of a power plane, physics is usually worse: heypcb-whisker route 112.4 against 59.2,
    plinkysynth 106.3 against 74.1, foxcutter 3.0 against 0.8. The placer's pre-route physics did not price the power
    plane's benefit as the evaluator measures it.
  - The runtime increase was measured but not traced; most likely it is the per-candidate physics pricing, repeated
    on every routing of the joint loop.
- **What held:** filling the routed inner layers with ground after routing, on a board left without planes, at equal
  routing. On the 6 route boards round 2 left plane-free, the routing is the control's, and every board's physics is
  lower with the fill:
  - circuitly 80.8 -> 72.8;
  - eivindbohler 50.6 -> 35.4;
  - heypcb-iris 99.6 -> 86.0;
  - heypcb-whisker 125.5 -> 112.4;
  - open-thngs 5.8 -> 4.3;
  - plinkysynth 114.7 -> 106.3.

  This is evidence against rule R28's advice not to fill (docs/topics/physics, rule genealogy). It is a separate,
  single change for the boards the plane choice leaves plane-free.
- **Reopen if:** a routing estimate resolves single-layer losses at the escape scale (the opens sit at fine-pitch
  escapes and connector fields), or the pre-route physics prices a power plane's decap loops as the evaluator does.
- **Code:** tag `dead-end/plane-continuum` 745c66809264670f114da97ae738138acf05cb59 (test/plane-continuum-a58: both
  rounds on a58fdb0; the same on #296's base is feat/plane-continuum a2688ab1). Host-only:
  the `planes-dev` scratch folder (refit.py, cont30.py, r2verdict.py, est_*.py).

## 6. First-pass work shares by measured connection need (fork #21)

**Lost on outcomes, then structurally inert (closed)**; experiments `frneed`, `frneed-jf`, `frneed2`, `frneed2-jf`,
`frneed3`, `frneed3-jf`, `frneed4`, `frneed4-jf`, 2026-12-18..19. Fork PR magnetic-trowel/freerouting#21.

**Setup**

- **Why it was tried:** the fork's first-pass bound (#19, pinned 2f6c369) gives each connection an equal share of the
  work left: the work left over the connections the pass has still to try.
  - On fujinet the wide power nets (GND, VBUS, +5V, +3V3) spend their share in the class-width search. Their
    need-width and neck retries, which run under the same bound, then run "out of time": GND 0/26 with 9 out of time.
  - Fujinet route went from 1-2 to 9 unconnected with the bound.
- **Design:** 8 boards (fujinet, eledes, acubesat, latentred, bluesatunsw usb-power, emberone, kintex-pcie,
  retroverse-bigboy) x seeds 0-1, route and joint-fixed. The control is the stored frtree runs on fork 2f6c369 with
  the same haslam (methods c314802f7ab0, dba187206ede). Only the fork changed.
- **Physics:** Σu per valued module on evaluator 66583c57d3df (main 8fd72a3d).

**v1 (8898f96): proportional shares from the mean work of routed connections**

- **The rule** (`ConnectionNeed`, called from `AutoroutePassRunner` for each first-pass connection):
  - A connection's expected need was the mean work of the routed connections of its net, else of its class, else of
    all.
  - While the expected need of the connections still to try fitted the work left, no connection was bounded.
  - Otherwise the work left was shared in proportion to need.
- **Result:**
  - Fujinet route 9/9 -> 0/0.
  - Route unconnected 1,722 -> 2,216 (4 better / 12 worse pairs).
  - Joint-fixed unconnected 4,674 -> 5,504 (2 / 13 / 1 trade).
  - Physics at equal opens: route 1.59 -> 1.87 (0 of 5 pairs lower); joint-fixed 1.51 -> 1.37 (3 of 3).
- **Why it lost:** failed connections, the expensive ones, never entered the mean. The "fits" test fired early, and
  blocked connections ran unbounded and spent the others' budget. On acubesat route, 101/70 -> 279/272 unconnected,
  705 routed branches against 1,544 at the same charged work.

**v2 (6a06f9f): every searched connection counts at the work it spent; no unbounded case**

- **Result:**
  - Route unconnected 1,722 -> 1,373, completion 0.939 -> 0.956, clearance 1 -> 0 errors, 11 / 5 pairs.
    Fujinet 9/9 -> 6/6, acubesat 101/70 -> 55/42, retroverse 39/35 -> 13/11.
  - Joint-fixed unconnected 4,674 -> 5,077, completion 0.821 -> 0.806, DRC errors 12 -> 17 (clearance 6 -> 8, mask
    bridge 5 -> 7, plus 1 connection_width), 3 / 12 / 1 pairs.
  - Physics: route 1.88 -> 1.90 overall and 1.71 -> 1.85 at equal opens; joint-fixed 1.83 -> 1.85 and 1.35 -> 1.35.
- **Logs (latentred, joint-fixed):**
  - Class-width starts were unchanged: 1,919 vs 1,923 and 1,823 vs 1,831.
  - The mid-size power nets' need-width retries ran out of time more often: /2V5 34 -> 96 (neck-routed 32 -> 3),
    PHY1 A1V0_VSC 25 -> 36.
  - More connections also failed without a retry: 78 -> 152.
  - With pure proportional shares, these power nets lost room to the roughly 1,080 always-failing GND connections.

**v3 (486165d): equal share as a floor, extra only for nets above it, taken from the cheap nets' slack**

- **The rule:**
  - The extra comes from the slack of the cheap nets: the work they are expected to leave of the equal share. The
    extra never exceeds that slack, so the remaining connections' expected work stays within the work left.
  - A randomized test checks that no share falls below the equal share.
- **Result** (cancelled at 14 of 32 runs): it acted only where an above-share net already had uncensored work above
  the share.
  - Fujinet route 9/9 -> 9/9; its need-width retry line was identical to control.
  - Kintex route 7/4 -> 7/4, identical.
  - Retroverse route 39/35 -> 58/41.

**v4 (b2bf3bd): bound-hit connections treated as censored**

- **The rule:** a bound-hit failure is valued at the mean uncensored work above its share, of its net, or of its
  class when the net has none. Without such work there is no extra. Nets with only censored observations keep the
  floor and take part in neither slack nor excess.
- **Tests:** 1,000 always-failing GND connections keep the floor while mid-size power gets the slack. A bound-hit net
  with class siblings above the share gets extra.
- **Result** (cancelled at 12 of 32 runs): still a no-op on the target.
  - Fujinet route and joint-fixed retry lines and Freerouting scores were identical to control (761.19403; 678.27527
    and 810.94525).
  - Fujinet joint-fixed 57/31 -> 57/31, kintex joint-fixed 33/29 -> 33/29.
  - Only retroverse route moved: 39/35 -> 32/22.

**Root cause: a bounded pass censors the evidence the estimator needs.**

- In pass 1 every connection is bounded by its own share. An uncensored observation, one that ended without hitting
  the bound, therefore always spent at most its share.
- Uncensored work above a censored connection's share exists only when the equal share drifted up during the pass,
  which is why retroverse moved.
- The nets that hit the bound (fujinet's GND, VBUS, +5V, +3V3) also have cheap uncensored connections of their own
  from class-width routing. Their pool never holds anything above the share, so they get exactly 2f6c369's equal
  share.
- Any rule that learns a connection's need from the same bounded pass can learn only "at least the share". v1 and v2
  moved results only by taking room from other connections: blocked ones in v1, mid-size power nets in v2.

**Closure**

- **Reopen if:** need evidence from unbounded work reaches pass 1, as a cross-call need prior.
  - haslam calls Freerouting several times per board. Freerouting would report each net's uncensored spent work from
    its unbounded passes (pass 2 and later) or from a previous call.
  - haslam would pass it into the next call as a per-net need, which the floor-plus-slack rule (v3/v4) could then use.
  - Within one call, pass 2 is unbounded, but its evidence arrives after pass 1's shares are set.
- **Code:** tag `dead-end/fr-share-by-need` in the fork (b2bf3bd: v4; its parents are v3 486165d, v2 6a06f9f and v1
  8898f96, on branch haslam/first-pass-share-by-need, kept). Host-only: `~/haslam-baselines/experiments/frneed*/`
  (PLAN.md, REPORT.md).

## 7. Elastic: one state of bodies and homotopy bands (haslam.elastic)

**DRAFT, not finished: the deciding run `elastic-vs-staged-1` is queued. This text applies only if its pre-registered rule says
"retire"; [pending] marks what the read-out fills in. Do not merge before that.**

- **Tried:** place and route in one state. Bodies are rigid; a connection is a band whose homotopy is its portal order in a constrained
  triangulation per layer (`plan`, PathFinder-style, warm after every step). `relax` minimises tension, gap loads, overlap, containment and
  physics under a trust radius; `realise` draws legal copper in the corridors; `negotiate` and the staged router's bridge finish.
- **Evidence before the fixes** (each on its own boards; the rows are not a trend):

  | Experiment | Boards x seeds | Result |
  |---|---|---|
  | `stage-vs-elastic` | 43 x 3, picked from staged-clean boards (favours staged) | clean: staged 122/129, elastic 47/129 (44/129 with stage modules); where both are clean 1.42-1.50x track, 2.7-3.2x vias |
  | `elastic-h2h-auto` | 73 | cp1 0.055 against 0.356 staged; median CPU 3352 s against 747 s (code before #250) |
  | `elastic-curve` | 14, one seed, 21 of 56 runs not finished | clean 2 of 14 at each budget from 0.5x to 4x |
  | `warmfix-main-ab` | 43 x 2 | 51/86 clean; 32 runs with KiCad errors, 29 of them with nothing open |

- **Most of the errors were defects, not the idea:** all 32 errored runs trace to a placement the engine's own check had rejected (17) or could
  not see (4), or to obstacles its board model left out (14; three runs have two causes). With these fixed (branch
  `audit/elastic-model-and-legality`): of 21 stored boards with errors among placed parts the shared legaliser repairs 20. Clean on the same 43
  boards: 51/86 -> [pending: `elastic-legal-ab`].
- **The comparison:** [pending: `elastic-vs-staged-1`: 80 boards of `sprint-quality` x seeds 0-1, a list no staged result entered; clean, unconnected,
  errors, open modules, physics over modules closed in both, counted work; portfolio gain over a second staged seed, per kind].
- **Why it stopped:** [pending]. Known limits the fixes did not touch: it stops at the first feasible plan and its plan key has no physics
  term, so it is a feasibility solver; net trees are kept after the first plan, so topology changes only locally; many weights are hand set.
- **What held:** a warm plan that keeps a band's homotopy while parts move; ground schemes (`elastic/grounds`) and the bridge's
  "close" mode are usable without the engine. The board model, legaliser and DRC judge are now the staged flow's.
- **Reopen if:** the plan is optimised past feasibility with the evaluator's physics in its key, or a move class needs topology carried
  across part moves (part slides after routing, [dead-ends-2611 § 2](dead-ends-2611.md#2-part-slides-inside-the-last-mile)).
- **Code:** [pending: tag `dead-end/elastic` at the last commit that holds `haslam/src/haslam/elastic`]. Host-only: the experiment folders
  (PLAN.md, readout.py).
