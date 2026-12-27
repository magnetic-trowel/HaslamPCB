<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Routing stages: what each stage decides, and when each copper change belongs

Scope: the order of haslam's routing work as built, from the plan to the board handed back. Not here: the finish stage -> [finish stage](finish-stage.md); why this order, interactions, A/B arms and history -> [design](routing-stages-design.md).
Keys: pipeline, stage order, pad entry, taut arcs, power copper, necks, restart portfolio, PadRule, entry guard, arm E, haslam_pin_entries, HASLAM_FR_PIN_ENTRIES

**TL;DR**
- **Topology, then shape, then fill.** Decide which way copper goes first: connections, layers, vias. Then fix its shape on that topology: pad entries, tightening, arcs. Last, give the space that is left to fill: wider rails, pours, stitching. Shape keeps a path's homotopy, so it can neither block nor open a connection. Fill uses up space, so done any earlier it would block routing [I].
- **Born right where haslam draws copper; finished once where it does not.** haslam's grid router (critical copper, escapes, repair joins, last mile) draws rule D entries, necks and an overhang-free final piece directly. Freerouting cannot (its pin connection is the pin centre by construction), so its copper is finished in one new stage on the kept board [M: [pad-edge entry](../../research/routing/haslam-pad-edge-entry.md)].
- **Rules live in the plan, not in the passes.** The entry rule, the neck per land and the width a current needs are computed once (`constraints.plan`), and every producer and checker reads that one copy [I].
- **Shape before lock.** Copper that later stages treat as fixed gets its final shape before it is fixed. The taut pass could not touch 861 branches on 12 boards because they were locked critical copper and joins [M: [taut arcs](../../research/routing/haslam-taut-arcs.md)].
- **One gate per stage boundary.** Inside a stage every change is checked exactly (`Space`); KiCad's DRC runs once at the end of the stage, on a journal of changes tagged by stage, net and dependency, so a revert is surgical. Before `haslam.route.finish` the three post-passes ran three DRC gates on the same board [M].
- **Spend once on the kept board** what does not change which attempt wins. Finishing an attempt the portfolio throws away is wasted.

## 1. Principles

| # | Principle | Why | Consequence |
|---|---|---|---|
| P1 | Topology → shape → fill | Shape changes are homotopic, so they leave which connections can be made unchanged; fill consumes the space routing needs | Pad entries and arcs come after the last topology change; power-copper widening comes after them |
| P2 | Born right where we draw | Fixing copper after it is drawn costs a search, a gate and failures (27 "no route", 20 "release point at the pad" for rule D) | `GridRouter` takes pad_entry's targets as goals; the finish stage handles only Freerouting copper |
| P3 | One copy of each rule | Two copies drift (metro-m7: taut's own rule D copy ended tracks 0.04 mm off pad_entry's) | `pad_entry` (targets, overhang, neck width) and `power_copper.current_need` are the only implementations; the plan carries their per-pad results |
| P4 | Shape before lock | Locked copper cannot be finished later | Critical copper is tightened (physics-guarded) before it is locked for Freerouting |
| P5 | Exact check inline, KiCad at boundaries, journaled | KiCad's DRC is the slowest step on big boards; a stage-level revert throws away good changes | A shared change journal; one ddmin gate per stage |
| P6 | Per-attempt work only if it changes the winner | Attempts are ranked by (errors, unconnected); finishing changes neither on 11 of 12 boards | Finish runs in the portfolio's final pass |
| P7 | Physics on shipped shapes | Loops that iterate (joint, retweak) must optimize what will be handed back | Joint quotes use born-right grid copper; the recheck runs after finish |
| P8 | Nothing silent | The LLM must know what could not be done | Every stage emits hazards in the shared schema ([hazards](../architecture/hazards.md)) |
| P9 | Deterministic and cached | The step cache already saves 38–45 % of a warm A/B | Finish is keyed by board hash, code and options |

## 2. The stages

Built state at HEAD (2026-12-25); state before the design and planned changes → [design § 2](routing-stages-design.md#2-the-stages-before-and-planned).

| Stage | What it decides | Built |
|---|---|---|
| 0 Placement | Where parts sit; room to escape | Placement session; escape bands off by default |
| 1 Plan (`constraints.plan`) | Rules every stage obeys | Classes, clearances, vias, thermal corridors; per pad the rule-D entry, neck, current and `current_need` (`PadRule`); arc policy |
| 2 Critical copper (`critical`) | Physics-first copper, locked | Rule-D goals, necks; tightening before lock (`tighten`) and `entry_guard` built, off |
| 3 Escapes (`lastmile.plane_escapes`, `escape`) | Plane joins, ball-grid dog-bones | Stub plus via per pad the fill misses; ground vias at decap and IC pads (`escape_ground_vias`, arm E) off |
| 4 Freerouting | Bulk topology | Centre ends, finished in stage 7; native entries optional, off (below) |
| 5 Repair rounds (`repair.loop`) | Fixes DRC errors, re-routes what is open | Grid joins born right; rule D tails on each import (`import_tails`, arm D) off |
| 6 Last mile (`lastmile.close`) | Closes the last opens | Grid router with rip-up, born right |
| 7 Finish (`haslam.route.finish`) | Final shape and fill on the kept board | [Finish stage](finish-stage.md) |
| 7b Link repair (`haslam.route.link_repair`; joint loop's `final_link_repair`) | Decap and converter-cell links whose copper fell short of their placement | In the joint loop, on by default. One link at a time, worst first, on the finished board after its power copper: best path laid, displaced nets rejoined by the last mile, kept only if KiCad finds no new open or error and physics falls. On 42 stored end states the physics sum fell 7.6 % [5.0, 10.5] for 0.23 of a start's counted work (experiment link-repair-1 tests it in the flow) |
| 8 Recheck / retweak (`critical_recheck`) | Modules that got worse | In `haslam.route.critical` on the routed board, `--rounds` 0 by default; not re-finished |
| 9 Diagnose (`blocked`) and report | Why opens are open; hazards | Before finish, on the routed board |

**Order in one attempt** (`bridge.route`): hot-loop stage (`haslam.route.hotloop`, returns nothing unless a `hotloop_*` setting is on) → inner reference planes (`ref_planes.pre_route`) → stage 1 → stage 3 (after escapes the board is exported and planned again) → stage 4 → stage 5 with pour stitching (`repair.stitch_pours`, on) before and after stage 6 → hot-loop escape round → thermal vias (`haslam.route.thermal_vias`, only with operating facts naming a hot part) → stage 9 (`blocked`) → hot-loop clear (`hotloop_clear`, off) → stage 7. The CLI puts the feasibility gate (`haslam.feasibility`, stops a board that cannot be built under its own rules) before all this and the closing hazard recheck after it. Stage 2 is not part of `bridge.route`: `haslam.route.critical` runs it, then calls the bridge (`critical_cli`, unless `--no-bridge`). Stage 4's router is the bridge opt `first_router`: "freerouting" (default), "tracemaker" or "tracemaker-only" (`haslam.route.tracemaker`, an external program).

**Stage 4 with native entries (optional, off by default).** The fork can make rule D ends itself from a table haslam writes (`haslam.route.fr_entry`, `HASLAM_FR_PIN_ENTRIES`; fork setting `router.haslam_pin_entries`) [I]:
- **One copy of the rule.** For each pin and layer, the DSN scope `haslam_pin_entries` lists `pad_entry.centreline_targets`' candidates from every side of the land: approach point, end on the long centre line, width, neck. Freerouting reads them and derives nothing; stock builds skip the scope.
  - Left out: ball grids, lands holding another pad's hole, thermal-relief pads of a zone net (a tail ending in the relief gap is no spoke to KiCad), and entries whose tail would touch another net's spoke corridor or mask opening.
- **`plan` (phase 2).** Before a connection is searched, each listed end pin gets the tail of the entry facing the other end, approach → end → centre, as an ordinary trace. The pin's connection shape is then the approach point, so the search ends there.
  - The tail is routing: ripping the connection rips it, neighbours price and rip it, and pull-tight tightens up to it.
  - Close pairs keep their straight stub. A failed search drops the tails and runs once more Freerouting's way.
- **`on` (phase 1)** re-ends found traces with fixed tails instead. `HASLAM_FR_RAILS=on` adds rail classes at `current_need` with per-class width floors.
- **Measured** (12 pad-edge boards, 300 s, two seeds): `plan` cuts oblique/acute entries 472/97 → 279/79 and 498/101 → 277/75. Unconnected 253 → 234 and 223 → 220, dominated by nekoink's noise. Errors rise +18 and +33, nearly all `starved_thermal` on two boards. Rails cost completion (234 → 314) [M: [results](../../../bench/results/2026-11-05-fr-entry-phase2-167451c.md)]. Keep it off until the thermal errors are gone.
- **Still finished in stage 7:** raw ends (285 of 2,206 at listed pins), the repair rounds' grid joins and the last mile.

**Where the portfolio runs it.** Attempts run stages 1–6. The kept board gets the last mile (`--final`, time reserved from the start), then stage 7 in the time routing leaves ([budget](finish-stage.md#finish-runs-in-the-time-left)). A single attempt (`haslam.route.cli route`) runs stage 7 at its end in a budget of its own, on top of `--time` ([budget](finish-stage.md#finish-runs-in-the-time-left)).

### As built (stages 1, 2, 3, 5, 6; branch `rf-plan`)

Where the code differs from the [design](routing-stages-design.md#2-the-stages-before-and-planned), and why [I]:
- **Per pad, not per rail branch.** The plan's rule is `constraints.PadRule`, one per pad routing may end on (`plan.pad_rules`, by DSN pad index): the rule-D call, the neck (`power_copper.land_necks`, which `PowerCopper._necks` calls too), the pad's current and `current_need`. A rail branch's width stays with the critical rails.
- **Rails and grounds: the brief and the names.** The plan takes the physics brief's rails and grounds (built from the board, cached by content) together with the name rules of `pad_entry.current_net`, minus switch nodes. On the 12 pad-entry boards the brief finds 24 rails the names miss (redbot V_BATT, nekoink IPSOUT, ...) and misses 2 (secsense 3V3, VIN); grounds agree [M].
- **The land hazard is raised for two-terminal lands in series with a rail only** (where `neck_rule` drops the neck). IC pins whose current needs more than their land would flag nearly every regulator pin.
- **Mask web.** cm4-carrier's 16 reverts were drawn mask openings over solder jumpers (`Segment of JP1 on B.Mask`), not pad webs: the plan's apertures are other nets' pad openings and the drawn openings that expose this net and another (`pad_entry.mask_ok`).
- **Goals, then the old entry, never a lost connection.** `GridRouter` searches to rule-D approach anchors from release points all round the land; entering a land otherwise costs 2 mm extra. The old entry is taken where no anchor is free, or after 3 anchors fail the exact check (counter `fallback_old_entry`).
- **Module hops rank by the module's physics.** For hops of physics modules (`critical_modules._entry_by_physics`), the router's best rule-D route, the best without its approach at either end, and the old entry are each quoted (`quote`); the lowest wins, rule D on a tie. Where the module cannot be quoted before its last hop (decaps, crystals, chains), each candidate is priced by the hop's own term of that physics: microstrip inductance for loops, trace capacitance for crystals, length over width otherwise. An acute entry is kept only where nothing else routes. Each module is also routed with old entries only, kept if it quotes lower with no acute entry (`_entry_guard`). Against the old router: 12 modules no worse, 5 better, 3 worse by 2–3 % where only an acute routing is cheaper [M].
- **Other lands of the net are obstacles.** Lands of the route's net that are neither source nor target are kept out of the search and of string pulling; a route that finds no way round crosses them after all (`fallback_crossing`).
- **Necked lands stay leaves.** A necked land that already has its track is dropped from the anchors when others remain, so a second route joins its track instead of chaining through the neck (`neck_leaf`). The neck is sized for the land's own current (a decap carries no DC); routing the load current through it would need the downstream current at commit time, which the grid router does not have.
- **Space measures pads from their real copper.** The DSN pin class adds the largest excess of the pad's copper over its DSN shape on every side. Space now uses the real copper with the plain requirement (`plan.pin_exact`); the DSN keeps the padded class for Freerouting. Against KiCad on the 12 bare boards (`rule_port_audit.py`, 2,200 pad tests) too-lax stays 0 and too-strict goes from 234 to 230 (ubertooth 41 to 37). The rest was an audit artefact (KiCad reports one violation per track); with isolated test copper 4 of 1,930 are too strict [M].
- **Commit sites carry the neck** (`Route.necks`, `seg_w`): `critical_modules.commit` and its re-width, `lastmile._commit`, `em.pnr`.
- **No centre piece for Freerouting on the board.** KiCad, and so the scorer, connects any overlap; only Freerouting needs a pin's centre, and `translate.tie_pins` gives it a fixed DSN tie whenever `pad_entry` is not "centre". Critical copper's `join_at_corners` therefore adds no piece from a rule-D end to the pad centre (counter `pin_ties`); via ends keep theirs.
- **Unchanged:** `pad_reroute` (track anchors) and the escape stage's dog-bones (centre).
- **Arm E** (`escape_ground_vias`, default 0; `HASLAM_ESCAPE_GROUND_VIAS`) calls power copper's selection and placement (`ground_via_pads`, `lay_ground_vias`) in `lastmile.plane_escapes` and writes the vias and their tracks locked: fixed wiring for Freerouting, and in the bridge's `fixed_uuids`, which the repair loop never rips or unlocks.
- **Settings.** `pad_entry` "centreline" (default; "edge" reads as it) or "centre"; `arc_policy` "arcs" or "keep45" in the plan.

## 7. Finish

Stage 7 as built → [finish stage](finish-stage.md).

### 7.1 Finish runs in the time left

Budgets, portfolios and defaults → [finish stage](finish-stage.md#finish-runs-in-the-time-left).
