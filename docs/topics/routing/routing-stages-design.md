<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Routing stages: design, interactions, A/B arms and history

Scope: why the [routing stages](routing-stages.md) are ordered as they are, how they interact, what the A/B arms were and which results changed the design. Not here: what runs today -> [routing stages](routing-stages.md), [finish stage](finish-stage.md).
Keys: rule D before taut, taut before power copper, shape before lock, critical_taut, tighten_tol, arm A, arm B, arm C, arm D, arm E, rf-ab-s2, route-finish-ab, route-finish-default, arc_policy, keep45

Section numbers continue those of the original single page (§ 1 principles P1 to P9 and § 2 as built → [routing stages](routing-stages.md); § 7 → [finish stage](finish-stage.md)).

## 2. The stages before and planned

Column `Today` is the state before this design (2026-11).

| Stage | What it decides | Today | Change |
|---|---|---|---|
| 0 Placement | Where parts sit; room to escape | Placement session; escape bands off by default | Ask placement to keep room for square approaches and necks (a note, not code here) |
| 1 Plan (`constraints.plan`) | Rules every stage obeys | Classes, clearances, vias, thermal corridors | **Adds** per-pad entry frame and rule (D), neck width per two-terminal land (process, package class, series current), required width per rail branch (`current_need`), arc policy |
| 2 Critical copper (`critical`) | Physics-first copper, locked | Grid routes; ends at pad centre or the edge rule | **Born right:** rule D goals, necks, overhang check. **Tightened before lock:** taut on module and rail copper; a move is kept only if the module's routed physics is no worse |
| 3 Escapes (`lastmile.plane_escapes`, `escape`) | Plane joins, ball-grid dog-bones | Stub plus via per pad the fill misses | Stubs end by rule D. Ground vias at decap and IC ground pads move here from power copper as an A/B arm: reserved before routing instead of fitted afterwards |
| 4 Freerouting | Bulk topology | Unchanged | Its centre ends are finished in stage 7; optionally the fork draws rule D tails itself ([routing stages](routing-stages.md#2-the-stages)) |
| 5 Repair rounds (`repair.loop`) | Fixes DRC errors, re-routes what is open | Unchanged | Grid joins born right. Arm: rule D tails on each import's new Freerouting copper (cheap, exact check only), so repair sees final ends |
| 6 Last mile (`lastmile.close`) | Closes the last opens | Grid router with rip-up | Born right (P2) |
| 7 **Finish** (new, `haslam.route.finish`) | Final shape and fill on the kept board | Three post-passes with three gates, power copper off by default, rule D and taut not wired in | (a) rule D tails on Freerouting copper → (b) taut and arcs on all unlocked copper → (c) power copper (widening, pours, sharing, necks, stitching), then outer ground pours and return vias → (d) one journaled DRC gate → (e) hazards |
| 8 Recheck / retweak (`critical_recheck`) | Modules that got worse | On the routed board | On the finished board; a retweak re-runs stage 7 only on the region it ripped |
| 9 Diagnose (`blocked`) and report | Why opens are open; hazards | Unchanged | Unchanged, on the finished board |

## 3. Why this order, step by step

**Rule D before taut.** Taut keeps each path's homotopy and its fixed end points. The pad entry decides the end point and the last piece, so it has to come first, and taut then tightens up to the approach anchor; its tangent arc replaces the corner D leaves. Both use `pad_entry.centreline_targets` (P3).

**Taut before power copper.** Widening grows copper into the space beside it. Tightened signals sit against their obstacles and leave the free side in one piece, so widening has more room. Widening an untightened route and then tightening it would move the signal into space the rail has just been given. Power copper already reads arcs as arcs (`_widen_arc`).

**Necks are a rule, not a pass.** A neck is where copper must be narrow at a two-terminal land (tombstoning, [DFM limits](../rules/dfm-fab-limits.md)). If only power copper knows it, the grid router, rule D and taut can each draw a wide tail into a small land and power copper has to undo it. In the plan, every producer obeys it; where the current needs more than the land, the plan records a `land_enlarged_by_track` hazard once.

**The last mile before finish.** Closing a connection is worth more than any shape. The last mile can rip unlocked copper, so finishing first would be wasted on what it rips. After finish, nothing changes topology except a retweak, which re-finishes only its region.

**Critical copper is tightened at stage 2, not 7.** It is locked for Freerouting, so later is too late (P4). Tightening it on the near-empty board is also cheaper: there is little in the way. The guard is the module's routed physics (`critical_modules.quote`), not length: shorter is not always lower loop inductance.
- *As built* (`haslam.route.critical_taut`, opt `tighten`, off until the arm-C A/B): taut runs on a copy of the session's `Space`, so moved parts and every rule are what the grid router saw. Branches that share an input track form one group. A group is kept only if every module it touches quotes no worse than `tighten_tol` (0.5 %) on hops rebuilt from the new copper, and every rail branch it touches has no more resistance (drop = I·R). A group whose hops cannot be mapped is refused, and a kept group that conflicts with refused copper is dropped. Other nets' fills come from the stitching step's KiCad refill (`tighten_pours=hold`). The joint loop has no fills, so it uses `refill`, as the grid router does. A KiCad DRC gate closes the step (`tighten_gate`), because exact checks against the rule port are not enough: on lenaschimmel the port read a pad class as 0.12 mm where KiCad requires 0.2 mm, and tightened copper used the difference. On 4 boards the final DRC was unchanged, critical copper got 0–2 % shorter with corners about halved, and crystal pulling fell by up to 8 % ([results](../../../bench/results/2026-11-05-crit-tighten-26f47f6.md)).

**Pours and fills.** Every shape stage holds other nets' refilled copper as obstacles and its own net's fill as free. KiCad refills once, in the gate; the refill can only grow into space a tightened track left.

**Why not finish every attempt.** Ranking is by (errors, unconnected). On the 12 boards finishing changed unconnected on one board (nekoink, 114 → 112) and errors on none, and it costs 30–500 s a board. Arm C (§5) measures whether finishing tails inside the repair rounds closes more; if it does, the cheap part (tails) moves into stage 5.

## 4. Interactions that iterate

| Pair | Interaction | Handling |
|---|---|---|
| Repair ↔ finished copper | A repair rip of a finished item wastes the finish | Finish runs after the last topology change; in arm C a violation on a finished tail reverts that tail to its raw shape before anything is ripped |
| Gate ↔ journal | Power copper widens a track taut moved; reverting the taut change alone leaves a widening on a shape that no longer exists | Each journal entry lists the entries it built on; a revert takes its dependants with it |
| Gate ↔ noisy DRC types | magtag's `solder_mask_bridge` count changes from run to run; power copper's gate spent its budget chasing it | The gate compares violations by identity (type, items, position bucket), not by counts; a type that differs between two runs of the same board is noise and excluded, with a note |
| Rule D ↔ mask bridges | cm4-carrier: 16 of 19 reverts were long-edge approaches into fine-pitch pads | The plan's entry frame includes the mask web: a long-edge approach that leaves less than the board's minimum web is not a candidate, so the gate never sees it |
| Retweak ↔ finish | The retweak rips a module's surroundings and re-routes them | It calls finish on the nets it re-routed, with the rest held |
| Joint loop ↔ shapes | The joint loop quotes candidates on routed copper | Candidates are quoted on grid copper. The kept copper is then tightened once under the same quotes, so what ships is never worse than what was judged. Running taut once per candidate would cost more than the search itself (`optimize_modules`) |
| Physics ↔ grid noise | dream117er and redbot heat terms doubled under taut, most likely 0.25 mm raster noise | Before the A/B, a check that rasterizes the same copper at two offsets; if the term moves, the evaluator gets a fix in its own commit |

## 5. Efficiency

- **KiCad DRC runs.** Run on their own, power copper, `pad_trim` and the taut pass each run a DRC in and out plus ddmin rounds. Finish runs one DRC of its input (reused from the final pass's judgement, which already has it) and one of its output, plus ddmin only when the output is worse.
- **Incremental.** Taut and rule D work per branch; a retweak or an in-loop arm passes the changed nets only.
- **Cache.** Stage 7's output is a deterministic function of the input board, code and options; it goes into the step cache like Freerouting's sessions. A/B arms that differ only after stage 6 share everything before it.
- **Budget.** A single attempt gives finish its own need on top of the routing's time; the portfolios reserve nothing ([finish stage](finish-stage.md#finish-runs-in-the-time-left)). Its parts cost about one DRC plus taut's measured 6–150 s plus power copper's 6–341 s on the 12 boards; a part whose estimate does not fit is skipped and reported (`finish_part_skipped`).

## 6. What the A/B measures

On the physics set (213 boards with compiled intents), restart portfolio, same budget, same seeds, step cache on:

| Arm | Contents | Shares with |
|---|---|---|
| A | Current router (passes off) | — |
| B | A plus finish on the kept board | A up to stage 6 (fork) |
| C | Plan rules, born-right grid copper, critical copper tightened, plus finish | — |
| D | C plus rule D tails on each import in the repair rounds | C up to stage 4 |
| E | C with decap ground vias in stage 3 instead of power copper | C up to stage 2 |

Reported per arm: cp1 and cpk, completion, errors by type, `clean_strict`, oblique and acute pad entries, overhanging entries, copper length, corners, physics per term against A and against the human layout, hazards raised, and run time per stage. B against A isolates finish; C against B isolates born-right copper and early tightening; D and E answer the two placement-of-work questions.
### Results that changed the design

Stage 2 of the A/B (213 boards; arm C, finish with its time reserved from the start, against A, no finish) [M: `rf-ab-s2`, s2-boards findings]:
- **Physics.** C/A: copper loss 0.65×, rail drop 0.65×, supply peak 0.94×; C is about equal to the human layouts on copper loss and rail drop.
- **Completion.** C/A −0.5 % (p = 0.0008), unconnected 3,107 → 3,653. Seed-matched first waves (no reserve yet) are no worse: best per board 10,417 (A), 10,246 (C).
- **Reserve cost.** On the 50 boards open in either arm, attempt seconds fell 297,620 → 252,593 (−45,027) for 11,695 s of finish reserve: 4 attempts run at once, so each reserved wall second costs `parallel` = 4 attempt seconds. On the 163 complete boards the reserve (146,601 s) cost nothing: a clean attempt ended the run early.
- **Overruns.** Finish was killed past its `--time` on 5 open boards (zotino, gecko5, mystorm, kestrel, z280): the taut pass ignored its timeout (about 200 s; z280 −71 s left after it).

After it, finish lost its reserve and runs in the time left ([rules](finish-stage.md#portfolio-rules-and-defaults)).

Smoke (6 boards, one seed each, not an A/B) [M]: no overrun in either arm's total; the old recipe's finish was killed past its budget on gecko5 and zotino, the new one never. On the four open boards the new default ran no finish part (2–60 s left after the last mile; taut alone needs 5 + 0.12 s per pad): open boards trade C's copper gains for routing time. Measure that trade in the next A/B.

## 8. Open choices

- **Arcs on 45/90 boards.** `rule-genealogy-routing-style-dfm` R02/R03 keeps 45° for editability. That is an editing reason, not physics or fab. Default: arcs. A plan setting (`arc_policy=keep45`) lets the commanding LLM keep the board's style. Taut has no segment-only mode, so with keep45 stage 2 does not tighten at all and says so in its report. The plan carries the setting (`plan.arc_policy`, from `constraints.arc_policy`: project text variable or env `HASLAM_ARC_POLICY`), but no stage reads it from the plan: stage 2 reads the `haslam.route.critical` option `arc_policy`, and stage 7's taut always draws arcs.
- **Via sliding** in taut is not built; vias stay where the router put them.
- **Coupled diff pairs** are tightened as a pair only when the input pair is coupled; Freerouting's are not, so a pair-aware stage 4 is a separate question ([diff pairs](diff-pair-routing.md)).
