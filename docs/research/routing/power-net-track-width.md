<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Power-net track width: why haslam draws current-carrying nets at the board minimum

Scope: what the obd-solar end-to-end run (2026-11-27..28) established about track width on current-carrying nets:
the symptom, the measured causes (router, net-class sizing, placement, post-passes, gates, physics), what was changed,
what is on experiment branches, and the corpus questions still open. Board package for reproduction:
[`designs/obd-solar/handoff/`](../../../tools/research/llm-design/designs/obd-solar/handoff/README.md). Not here: the
power-copper post-pass's own design -> [haslam-power-copper](haslam-power-copper.md); the bridge ->
[haslam-freerouting-bridge](haslam-freerouting-bridge.md); the run's full friction log ->
[obd-solar FRICTION.md](../../../tools/research/llm-design/designs/obd-solar/FRICTION.md).
Keys: track width, power net width, neck, neck-down, neck_width_um, start_necked, neckedRouteNets, retryConnectionNecked, pin ties, tie_pins, class width, current-sized net class, width_check, branch current, power_copper, to_class, zones into pads, vector zones, trunk vs stubs, power_approach, power_repair, move-and-repair, obd-solar, gfix-route-width, gfix-auto-widen, physics verdict, width gate verdict, fin model, neck heat, decay length, drop allowance, fusing current density, Onderdonk, --verdict ipc, selective neck, neck selective, tombstone judge, net_current, i_max estimate, i_max_src, estimate tier, gate coverage, part rating, fuse hold current, copper tier, low-confidence warn, low_confidence_warns, drop only, placement-approach, seed portfolio, width_gate_coverage

Status at HEAD (2026-12-25): the branches named below (`obd-solar-e2e`, `width/metric-human`, `width/beyond-class-2611`, `width/selective-neck`, `width/pad-balance`, `width/physics-verdict`, `width/gate-coverage`, `width/placement-room`, `width/placement-approach`, the bridge options of `width/router-fork-neck`) are on main (#198, #200). Defaults in code: `bridge.DEFAULT_OPTS` `power_boards=True` (per net since #281: a net with a planned current never starts necked and retries at its need before the neck, [power-net-necking-2611 § 4](power-net-necking-2611.md#4-the-change)), `neck_floor="min"`, `neck_rewiden=0`, `neck_corridor_um=0`, `fat_pins=False`; `constraints.DEFAULTS` `width_current_margin=0`, `width_role_floor=0`, `power_room=0`, `power_approach=0`; `power_copper.DEFAULTS` `neck=True` (all), `to_class=False`, `optimization="auto"` (widths from the DC plan's currents, #243, #257); `haslam.route.power_repair` and finish part `balance` run only when called. The design recipe `synth/scripts/layout.sh` runs `power_copper --mode vector --vector-out zones --neck selective`; `width_check.py` defaults to `--verdict physics --margin 0.9`. The fork patch `0001-neck-rewiden-corridor.patch` is not in the pinned build ([STATE](../../STATE.md)) and was dropped ([dead ends 2612 § 3](../dead-ends-2612.md#3-neck-rewiden-and-corridor-on-the-need-width-retry-fork-patch-0001)). `circuit.structures.OUT_SW_PIN` matches PVOUT (W7's `gfix-pvout-cell` row).

## W1. Symptom (obd-solar, 2-layer, 96 x 66 mm, 25 % courtyard density, 94 footprints)

| Net | i_max (A) | Class width (mm) | IPC-2221 need at 10 C (mm) | Drawn | Source |
|---|---|---|---|---|---|
| VBAT | 3.5 | 2.05 | 1.69 | 179 of 195 mm at 0.127 mm | seed 1, `layout.sh` |
| VBUS | 2.0 | 0.8 | 0.78 | 90 of 93 mm at 0.127 mm | same |
| CHG_OUT | 0.8 | 0.3 | 0.22 | 81 of 84 mm at 0.127 mm | same |
| /USB/BB_SW2 | 3.0 | 1.4 | 1.37 | 29 of 40 mm at 0.127 mm | same |

1. Every connection routed (0 unconnected); KiCad DRC: 4 `starved_thermal`, schematic parity 0. **No existing gate failed**: a
   KiCad net-class width is the default for new tracks, not a rule, and the generated `.kicad_dru` had no `track_width` rule.
2. The physics evaluator, once given a load fact and a heat term (W6), scored the same board: hottest track 199.6 K
   (VBAT, F.Cu, 0.127 mm; limit 20 K), VBUS drop 266 mV, U301 Tj 185 C, copper loss 1.76 W at a 12 W output.
3. Board size is not the cause: an earlier 80 x 55 board (60 % fuller) showed the same collapse; at 96 x 66 the router's
   channel utilisation was 0.27.

## W2. Router mechanism (measured per restart stage; FRICTION.md #59-60)

1. The class width cannot enter small pads (0603, SOT-23, 0.40 mm TSSOP pins) without hitting neighbouring pads, so the
   Freerouting fork retries the **whole connection** at the neck width (`AutorouteConnectionRouter.retryConnectionNecked`;
   bridge `neck_width_um = min_trace_width_um` = the largest legal minimum = the board minimum, `bridge.router_settings`,
   `constraints.plan`).
2. The retry adds the net to `neckedRouteNets`; the fork's default `autorouter.start_necked=true` then routes **every later
   connection of that net at the neck** without trying the class width, including pad-to-pad runs where 2.05 mm fits.
3. `BatchAutorouter` also seeds `neckedRouteNets` from any trace narrower than its class at loop start;
   `translate.tie_pins` (default `pad_entry` "centreline") writes 0.05 mm fixed pin ties at every wire end inside a pad, so in
   every repair, incremental and finishing Freerouting run every tied net starts necked (how CHG_OUT and PV_IN lost their
   0.3 mm in the joint loop's policy 2).
4. Width by stage (mm of track by width):

| Stage | VBAT | VBUS | CHG_OUT |
|---|---|---|---|
| a0, first bridge route | 0.127: 250 | 0.127: 17, 0.8: 122 | 0.3: 94 |
| a3 (kept, policy 1 output) | 0.127: 229 | 0.127: 84, 0.8: 3.7 | 0.3: 51 |
| policy 2 output = delivered | 0.127: 179, 2.05: 15 | 0.127: 89 | 0.127: 81 |

5. Bridge-only arms on the a3 placement (seed 1, no repair/last mile): default VBAT 0.127: 222; no neck: 2.05: 46 but most
   pads unrouted (pad entry is what fails); `start_necked=false`: VBAT 2.05: 118 / 0.127: 104, VBUS 0.8: 83 / 0.127: 19 (class
   width 0 -> 53 % and 0 -> 81 % of length); `start_necked=false` + neck 0.25: VBAT 2.05: 98 / 0.25: 107.
6. Smaller sources: last mile tries opt then falls back to min (`lastmile.widths_of`); nets whose names end in N/P match
   KiCad's implicit "(diff pair)" rule, get opt = -1 nm and route at the minimum (`constraints._width_choice`).
7. A per-net KiCad `track_width (min X)` rule is honoured but does not suffice: `rules.strictest` takes the larger minimum of
   the geometric and non-geometric passes, so courtyard exemptions bind everywhere, and `plan` makes X the global neck and
   the fork's floor: fine-pitch pins become unroutable.
8. Fork patch `freerouting-patches/0001-neck-rewiden-corridor.patch` (branch `width/router-fork-neck`): after a necked
   retry, re-widen each piece of the necked trace that clears (`neck_rewiden`), optionally first searching a route with
   room for the class width beyond 2 mm of the pins (`neck_corridor_um`) and re-widening once at the end away from open
   connections (`neck_rewiden_end`). On the power-width bench it narrows less track than nd_nostart at the same
   completion and DRC (arms nd_rewiden3, nd_corridor_end); the more greedy arms cost obd_u301 completion. Tables, the
   BB_SW2 diagnosis and the corpus recommendation:
   [power_width_bench, fork neck arms](../../../tools/research/routing/power_width_bench/README.md#fork-neck-arms-branch-widthrouter-fork-neck-seeds-1-3---time-120).

## W3. Net-class sizing (haslamsynth; FRICTION.md #36)

1. Before `fb25efc`, a class's width was IPC-2221 for its **bucket's** current at 10 C: 3.3-4 A nets became `_5A` at 2.8 mm,
   with 2.54/1.12 mm vias. The bucket now only names the class; width = widest member net's own IPC width at
   `BoardSpec.trace_rise_c` (default 10 C). Rebuilt designs: liion SW*_5A 1.4 -> 0.75 mm, prius 20 A 9.4 -> 6.9 mm, error counts
   unchanged.
2. Current-sized classes are many times wider than the pads they must enter; this, not the router change history, is what
   makes W2 bite on haslamsynth designs (W8).

## W4. Placement and the joint loop (FRICTION.md #54-55)

1. The placer prices physics, but hot-loop budgets come from overshoot vs the switch rating, capped at 50 nH
   (`physics/priors.py`), and far input caps combine as parallel loop paths (`physics/build.py`): moving a 30 mm-away input cap
   to the IC pin changed the cost by 0.0009. Relations touching physics parts are demoted unless `requested`.
2. The joint loop accepts a window on equal KiCad rank by routed module physics only (`joint/scorecard.py`): one DRC window
   moved C311 from 2.2 to 15 mm off U301 and raised the placer's FB pickup estimate 23 -> 773 mV, accepted as "physics better".
   Width is in neither the rank nor the acceptance; restart ranking (`rank.board_rank`) ignores it too.
3. Consequence for width: power trunks are long and pass close to other pads and vias, where no post-pass can widen them (W5).
4. Placement passes for room (`haslam.place.power_room`, branch `width/placement-room`): on obd_u301 moving parts out of
   power pins' escape boxes, facing the inductor and input cap to their pins, reserving class-width channels or pushing
   the routed board's blockers each narrows less track with both router settings (best: all three passes -19.7 mm with
   nd_corridor_end; push_blockers -17.8 with rails_whole+rwr+z), at no completion, DRC or hot-loop cost; on the generated
   boards, which have room, the same moves cost width. BB_SW2 stays narrow: its bootstrap leg crosses the LTC3115
   package. Tables: [power_width_bench, placement arms](../../../tools/research/routing/power_width_bench/README.md#placement-arms-branch-widthplacement-room-seeds-1-3---time-120).
5. Room in haslam's own placement (bench of 2026-12-03: 4 boards, seeds 1-3, 118 of 120 runs finished;
   [placement-approach REPORT](../../../tools/haslamres/experiments/placement-approach/REPORT.md); mean mm of neck, paired by
   board and seed). Placed from scratch and routed with rails_whole+rwr+z: 5.7 mm less neck than the hand placement
   (5 better, 3 worse of 12), but one more open connection, and the LDO's decap loop is 1.25x the hand placement's (limit
   1.2x). On top of that:

   | Mechanism | Result | State |
   |---|---|---|
   | `power_approach` (pad-geometry approach cost in the anneal) | worse: +7.5 mm after the rails router (1 better, 4 worse; dense_cross 3.5 -> 22.3); after the Freerouting neck router -3.7 mm but 2 more open connections on obd_u301. A straight-segment cost does not see where the router's whole-tree routes go | off |
   | `haslam.route.power_repair` (move one part, re-route its nets, keep only a better board) | small gain after the rails router only: -0.8 mm (3 better, 1 worse of 11; obd_u301 7.7 -> 5.6), one width fail less, no open connection or DRC error added, loops <= 1.09x (limit 1.1x). After the Freerouting neck router it kept nothing in 12 runs | off, on call |
   | Seed portfolio (6 placement seeds, best routed board) | no win: obd_u301's best equals the single-seed mean (7.7 mm); dense_cross's best has 6.3 mm of neck against a mean of 3.5 and a loop 1.29x the hand placement's | not built |

   `power_repair` costs wall time: mean 302 -> 411 s on obd_u301, 608 -> 1,284 s on dense_cross (2 of 3 seeds); the two
   unfinished runs are its dense_cross seed 3, still trying after 40 min. A sprint would need a rails-first method (the
   sprint control routes with Freerouting, where it keeps nothing) and a wall-time budget for the tries (today a count,
   `tries` = 4). Earlier 2-seed probes:
   [power_width_bench, haslam-placed arms](../../../tools/research/routing/power_width_bench/README.md#haslam-placed-arms-branch-widthplacement-approach-obd_u301-probes-only-bench-not-run).

## W5. Post-route widening and pours (FRICTION.md #61, #63-64, #68)

1. **Trunk vs stubs.** Branch currents (F101.2 +3.5 A, U301.13/17 sinking) show VBAT's trunk is 98 of 194.5 mm; the rest are
   stubs to decaps, dividers and the TVS carrying ~0 A DC. Widening lands mostly on stubs (they have room).
2. The trunk is boxed in: segments within 2 mm of BB_SW1/SW2 pads, between GND vias and CMP_INP/PV_IN pads, past the SWD pads
   on the other layer. Relaxing every extra spacing rule improves trunk too-narrow length only 83 -> 71 mm.
3. Variants on seed 1 under the branch-current gate (W6), too-narrow mm and DRC errors:

| Post-pass | VBAT | VBUS | CHG_OUT | BB_SW2 | DRC |
|---|---|---|---|---|---|
| none | 69.7 | 20.9 | 41.7 | 25.8 | 4 |
| `power_copper` widen (default before zones) | 68.2 | 15.5 | 11.2 | 25.8 | 4 |
| `--mode vector --vector-out zones` (pads necked) | 66.8 | 20.9 | 7.4 | 25.8 | 4 |
| same with `--no-neck` (pours into SMD pads) | 65.2 | 11.8 | 8.3 | 25.8 | 3 |
| `to_class` prototype (branch `gfix-auto-widen`) | - | - | - | 17.1 | 4 |

4. Zones were never the default because the route-task scorer counts any zone edit as invalid (`bench/src/haslambench/score.py`;
   haslam-power-copper.md "Width cap sweep"). Pouring solid into 0402/0603 lands raises reflow tombstoning risk (not checked).
5. Teardrops widen at the pad (the wrong place) and KiCad 10.0.8 has no generator API. Pre-laid pin-entry stubs (`fr_entry`)
   need the `haslam-pad-entry` fork (absent from the pinned build) and cost completion ([routing-stages](../../topics/routing/routing-stages.md) §2).

## W6. Gates and physics (FRICTION.md #31, #56, #57, #62, #65-66)

1. `synth/scripts/width_check.py` (post-route gate, run by `layout.sh` and required by `pipeline.py`): IPC-2221 need per segment
   from the segment's **branch current** (resistive solve of the routed copper, `power_copper.branch_currents`, under the
   evaluator's DC plan plus a design's `width_injections.json`), scaled so the largest branch carries the net's `i_max`, with a
   10 % floor for stubs; segments within 1 mm of a same-net pad are exempt; segments >= 90 % under a same-net fill count as
   poured. `--basis net` judges every segment by `i_max`. Since 2026-12 this is the `--verdict ipc` information; the gate
   judges drop, hottest rise and current density -> [W11](#w11-physics-verdict-for-the-width-gate).
2. The evaluator modelled width correctly but its DC plan injected 50 mA + 30 mA (no load facts), so 0.127 mm on a 3.5 A net
   read 0 K; with `parts.J301.I_A` the track reads 120 K, and a `heat.track` term prices it. Its DC plan covers neither a charger
   into an external battery nor converter inputs, so obd-solar supplies injections by hand.
3. Cell-window solves at 0.0625 mm needed > 8.5 GB on a spread cell (OOM kill at 13.2 GB); `--cell-pitch 0.125` took 84 s, 3 GB.

## W7. Changes made

| Change | Where | Status |
|---|---|---|
| Current check by path current, not net total | `5c1ad72` | on `obd-solar-e2e` |
| Class widths from each net's current | `fb25efc` | on `obd-solar-e2e` |
| Fab profile (full JLC rules) | `304f23e` | on `obd-solar-e2e` |
| Width gate (net basis), then branch-current basis, pour credit | `a2e5ed6`, `5bdc8f8`, `6ee7923` | on `obd-solar-e2e` |
| `power_copper` post-pass in `layout.sh` | `896a21d` | on `obd-solar-e2e` (zones-into-pads default staged) |
| Hot loops as requested near relations | `af417e4` | on `obd-solar-e2e` |
| `start_necked=false` default, `neck_floor="class"`, opt <= 0 guard | `5895488` | not adopted as written; the necking policy on main is `power_boards` ([power-net-necking-2611](power-net-necking-2611.md)); `neck_floor="class"` did not work ([2611d § 18](../dead-ends-2611d.md#18-necking-no-narrower-than-the-narrowest-class-neck_floorclass)) |
| `power_copper to_class` (switch nodes, narrowed nets to class width) | branch `gfix-auto-widen` | on main, off (`to_class`); measured in W10 (`width-beyond-class`) |
| PVOUT as converter output pin | `10561d8` | on main (`circuit.structures.OUT_SW_PIN`) |

## W7a. One-seed smoke A/B of gfix-route-width (FRICTION.md #72)

Same unplaced board (`handoff/unplaced`), current intent, seed 1, `HASLAM_TIME=1200`, zones-into-pads post-pass in both arms.

| Too narrow (branch gate), mm | A: obd-solar-e2e | B: + start_necked off (+ neckdown requested) |
|---|---|---|
| VBUS | 39.0 | 0.4 |
| VBAT | 16.5 | 21.3 |
| BB_SW2 / BB_SW1 | 15.3 / pass | 19.1 / 4.4 |
| DRC errors; unconnected | 5 clearance + 1 starved_thermal; 0 | 1 clearance + 3 starved_thermal; 1 |

1. `autorouter.start_necked=false` is confirmed in B's saved bridge settings; `automatic_neckdown` reads false in both arms,
   so the neckdown part of B is unconfirmed.
2. A's 5 clearance errors come from an over-strict generated 0.6 mm rule (an interval sum over a gate-drive domain), not from
   width (FRICTION.md #71). One seed decides nothing; this is the shape of the sprint, not its verdict.

## W8. Why the corpus did not show it (FRICTION.md #67)

1. The one corpus width metric (`start_necked=false` precondition, [freerouting-settings-2611](freerouting-settings-2611.md)):
   power-net track below **class width** 13.5 % (bridge) vs 14.6 % (human), 170 merit boards: no gap, so R43 was shelved.
2. That metric is relative to human net classes, which rarely exceed the pads' widths (humans widen by hand or pour). Corpus
   route tasks keep human placement (compact power paths), many boards carry power on planes, scoring is opens/DRC/cp1, and
   without intent files the evaluator injects no real current. Not verified on the corpus (not on the host where this ran).

## W9. Corpus width against the human's routing (branch `width/metric-human`)

Metric (`haslam.route.width_human`): per power net, routed length past 1 mm from each pad, compared with the width the human
drew on the same net. Scored on the stored `control-w48` runs (seeds 0, 1; no new routing; < 1 CPU-h); the human layout
scored against itself is the floor (humans neck too). Write-up: `tools/haslamres/experiments/width-metric-human/VERDICT.md`
on that branch.

| Method (boards) | `share_x`: narrower than human | human floor | `share_neck`: narrower and below class width |
|---|---|---|---|
| bridge, human placement (145) | 0.44 | 0.06 | 0.09 (floor 0.02) |
| staged, place then route (248) | 0.64 | 0.06 | 0.13 (floor 0.02) |

1. The gap is corpus-wide and holds in the power-distribution, buck, boost and battery-charging suites (bridge 0.32-0.50).
2. About 1/5 of it is necking below the class (W2); the rest is haslam staying at class width where the human widened past
   the class by hand (1,116 of 1,705 power nets). Router neck fixes ([power-net-necking-2611](power-net-necking-2611.md)) can close at most `share_neck`
   (~0.08 bridge, ~0.11 staged); the rest needs a width source other than the class (current sizing, W3; widening, W5).
3. obd-solar (current-sized classes): all narrow length is necking: `share_neck` 0.70 routed, 0.45 widened, 0.31 zones into pads.
4. Measures: `deficit` (missing width) is the most stable (seed-to-seed rank correlation 0.97 bridge, 0.98 staged); report
   `share_neck` with it for neck experiments, `share_x` when a method adds zones (`deficit` sees tracks only). Current-weighted
   `share_i` is weak without load facts.
5. Limits: pour credit uses zone outlines (router outputs store no fills); the human's width is not a route-task input.

## W10. Widths from beyond the net class (`width/beyond-class-2611`)

Post-route passes on `control-w48`'s stored bridge outputs (147 boards, seeds 0, 1; each paired with its untouched output,
scored by the control's scorer, no routing noise); planned widths as sprints. Write-up:
`tools/haslamres/experiments/width-beyond-class/` (VERDICT.md, REPLY.md).

| Approach | Width effect [95 %] | Cost | Verdict |
|---|---|---|---|
| zones into pads, necks kept (`zones_neck`) | share_x -0.132 [-0.155, -0.110] | none; tombstone -2 | better: design recipe default |
| zones into pads, `--no-neck` (`zones_pads`) | share_x -0.139 [-0.163, -0.116] | +1,624 tombstone warnings | worse |
| power_copper widen (`--to-class` alike) | deficit -0.016 to -0.018 | none | better, small |
| current-sized classes (`width_current_margin`) | deficit +0.004 [-0.007, +0.015] | none | dead end on the corpus: currents known for 499 of 1,682 power nets |
| role floor 1.5 x class off poured layers (`rf15z`) | deficit -0.026 / -0.021 | cpk 0.787 -> 0.827, starved_thermal +3 | undecided, leaning better |
| rf15z + zones_neck | share_x 0.446 -> 0.288 (128 boards) | none | better post-pass; rf15z itself undecided |

1. Every planned-width arm raises `share_neck` (+0.02 to +0.08): a wider class meets more pads it cannot enter, and the
   fork's whole-connection neck retry (W2) keeps the net at the minimum, so the router neck fixes and wider planned widths
   are complementary.
2. obd-solar handoff (too narrow mm, VBAT / VBUS / BB_SW2): control 64 / 19 / 26; zones_neck 41 / 10 / 26; widen to class
   56 / 13 / 17; zones_pads 41 / 9 / 26 with 14 tombstone warnings. CHG_OUT (40 mm) is reached by none.
3. **Selective necks** (`power_copper --neck selective`, branch `width/selective-neck`; default still `all`): neck a
   0201-0805 part's lands only when its predicted unnecked copper fails the tombstone judge
   (`haslam/src/haslam/route/tombstone.py`, shared with `tombstone_check.py`). Bench (power_width_bench, 4 boards x 3
   seeds, same routed boards): tombstone warnings all 63 / none 55 / selective 51 (0 from pours; the rest are
   class-width router tracks into one land); land entry width 29.7 / 42.1 / 38.7 mm per board (73 % of the neck's cost
   recovered); DRC and completion unchanged. Table: [power_width_bench README](../../../tools/research/routing/power_width_bench/README.md#selective-necks-branch-widthselective-neck-seeds-1-3---time-120).
   Corpus check (corpus-combo, 147 boards, `tools/haslamres/experiments/corpus-combo/REPORT.md`; arms `power_width_bench/postpass_neck_arms.json`): selective is the design recipe's default in `layout.sh`; the module default stays `all`.
4. **Land balance** (branch `width/pad-balance`): a physics tombstone judge (reflow lag of each land, tracks as fins)
   and a post-pass that necks the heavy land's track (within the physics width verdict), widens or patches the light land,
   least copper first, at the declared reflow ramp: [tombstone-land-balance](tombstone-land-balance.md).

## W11. Physics verdict for the width gate

Code: `haslam.physics.width_check` and `haslam.physics.net_current` (the `synth/scripts` files of the same names are shims). Since the tables below were made, drop comes from one finite-width sheet solve of tracks and pours together (the resistive graph is a reported fallback), and pours and vias are judged for heat by sheet conduction.

Branch `width/physics-verdict` (from integrate/2611), 2026-12-02. `width_check.py --verdict physics` (default; `--verdict ipc` keeps W6's mm-of-narrow verdict, both in the JSON) fails a
net on what its copper does at `i_max`, in the same resistive solve (currents scaled so the sources inject `i_max`):

| Check | Model | Limit (source) |
|---|---|---|
| drop | source pad to worst load pad, `ΔV = R_s·ΔV_solve`, `R_s = ρ/t` (pads, vias, fills ideal) | ½ × intent `drop.rail` term max, else ½ × drop_share (intent, else 2 %: `excite.dc.DROP_SHARE`) × rail V (intent `V_V`, else netlist `v`); ground: smallest rail; switch nodes not judged [I] |
| heat | 1-D fin per track piece: `kA·T'' − G'·T + I²ρ/A = 0`, exact node equations; `G'` fitted so an infinite track at the IPC-2221 ampacity rises exactly the limit; pads lumped film sinks, fills sheet sinks `2πkt/ln(1.123λ/r0)`, vias half barrels; length inside pads or under wider same-net copper is not neck | `--rise`, else min(board.trace_rise_c, intent dT_max_K) |
| current_density | bare piece > 0.1 mm | 280 A/mm²: adiabatic melt in 1 s from 50 °C (Onderdonk with TCR) [C] |

1. Decay length `λ = √(kA/G')` at 10 °C, 35 µm: 4.0 mm (0.127 mm), 5.4 mm (0.4 mm), 8.4 mm (2.0 mm) [C]. A 0.4 mm neck at
   3 A (IPC-2221 infinite-track rise 59 °C) between 2 mm tracks, bare length 0.5 / 2 / 5 / 10 / 50 mm: 5.9 / 9.2 / 16.9 /
   29.8 / 58.6 °C [C]. A 0.4 mm entry 0.5 mm bare into a 0.4 × 1.0 mm pin from a 2 mm track: 6.4 °C, 214 A/mm²: passes;
   the IPC verdict fails it beyond the 1 mm pad reach [C].
2. Long tracks: both verdicts agree by construction (50 mm of 0.2 mm at 1.2 A: 25.9 °C vs IPC 26.0 °C) [C].
3. power_width_bench (routed boards of branch `width/placement-room`, 3 seeds; rail voltages assumed: buck 12 V in /
   3.3 V out, LDO 5 / 3.3 V, obd_u301 VBAT 12.6, VBUS 12 V), net-seeds failing:

| arm | board | net-seeds | ipc | physics | both | ipc only | physics only |
|---|---|---|---|---|---|---|---|
| baseline | buck_tssop | 12 | 9 | 3 | 3 | 6 | 0 |
| baseline | dense_cross | 12 | 12 | 7 | 7 | 5 | 0 |
| baseline | ldo_sot23 | 9 | 8 | 6 | 5 | 3 | 1 |
| baseline | obd_u301 | 15 | 13 | 12 | 10 | 3 | 2 |
| neckdown | buck_tssop | 12 | 6 | 0 | 0 | 6 | 0 |
| neckdown | dense_cross | 12 | 9 | 4 | 4 | 5 | 0 |
| neckdown | ldo_sot23 | 9 | 2 | 2 | 2 | 0 | 0 |
| neckdown | obd_u301 | 15 | 13 | 12 | 10 | 3 | 2 |
| rails_whole+rwr+z | buck / dense / ldo | 33 | 0 | 2 | 0 | 0 | 2 |
| rails_whole+rwr+z | obd_u301 | 15 | 12 | 12 | 9 | 3 | 3 |
| all+ndce | dense_cross | 12 | 4 | 3 | 2 | 2 | 1 |
| all+ndce | obd_u301 | 15 | 11 | 9 | 8 | 3 | 1 |

   - ipc only (39): pin entries 0.39-0.55 mm with ≤ 1 mm bare (hottest ≤ 5.2 °C); 0.127 mm stubs at the 10 % floor
     (0.3-0.4 A, ≤ 2.7 °C); ldo_sot23 VIN 0.127 mm, 3.5-7 mm at 1 A (7.2-7.6 °C, 225 A/mm², 20-26 mV of 50); buck VIN
     0.3 mm, 2.3 mm at 2.5 A (8.9 °C, 238 A/mm²) [C].
   - physics only (12): obd_u301 VBUS 0.127 mm at 2 A within 1 mm of the pads (1.5-2.1 mm, 10-18 °C, 450 A/mm²; W6's pad
     reach exempted it), ldo_sot23 GND drop 52 mV of 33, dense_cross GND with the given 3 A return: 0.127 mm
     (675 A/mm²), 0.3 mm (286 A/mm²), 1.5 mm × 23 mm dropping 38 mV of 33 [C].
   - A flow the pours carry whole leaves the tracks at the 10 % floor (before 2026-12-02's ground-return commit it fell
     back to `i_max` on every piece: obd_u301 rails_whole+rwr+z GND s1, s2 failed on that) [C].
   - The baseline long necks on obd_u301 still fail: BB_SW2 20 mm of 0.127 mm at 3 A, 285 °C; VBAT 17 mm, 318 °C,
     drop 223 mV of 126 [C].
4. Ground returns: a ground net without `--injections` whose DC plan does not cover `i_max` gets derived injections
   (`derive_ground`): each rail's loads return their current (rail scaled to its `i_max`) at their pins on that
   ground; the rail's source takes it out, traced upstream through parts with no ground pin (a fuse, a series FET);
   a converter's pins carry input minus output; total scaled up to the ground's `i_max` if less. JSON
   `ground_injections`: given / plan / derived / plan (partial) / fallback. Without it, obd-solar's plan (80 mA of
   small loads) scaled to 4 A put 1.9-2.7 A through 0.127 mm tracks at U401/U402 and failed GND [C].
5. obd-solar handoff (`width_injections.json`, no GND entry; intent beside the board): zones-into-pads fails 6 nets on
   the IPC verdict, 5 on physics. BB_SW1, BB_SW2, OBD_RAW, VBAT, VBUS fail both (0.127 mm stretches of 7.8-155 mm,
   78-390 °C, 450-787 A/mm²; VBAT drop 966 mV of 126, VBUS 129 of 75). CHG_OUT passes physics (6.4 °C, 37 mV of 135;
   on routed-s1 it fails, 57.9 mm at 21.7 °C, 140 mV). GND (derived: VBAT 3.5, VBUS 2, BB_SW2 3, +3V3 0.05 A
   returned, J101.2 the sink through F101) passes on all five boards: ≤ 4.4 °C, ≤ 5.8 mV of 33, 90 A/mm² [C].
   smoke B's VBUS (0.4 mm IPC-narrow) passes physics: 5.3 °C, 56 mV of 75 [C]. The re-run's s2 board (RERUN.md) is
   not on this host.
6. The 280 A/mm² bound is a fusing bound, not a thermal one; buck_tssop baseline s1 fails on it alone (0.3 mm SW at
   3 A, 286 A/mm², 9.4 °C) [C].

### W11.1 Corpus check and margin (corpus-combo, 2026-12-03)

147 boards, control-w48 outputs, i_max = 3 x the DC plan's typical current (1,055 of 1,911 power nets judged;
`tools/haslamres/experiments/corpus-combo/REPORT.md`): ipc fails 243 nets, physics 229; 93 ipc-only, 79 physics-only.

| Disagreement | Count | Reading |
|---|---|---|
| physics only | 79 | real: current density at necks the 1 mm pad exemption hid (GND 562-759 A/mm2), rail drop at 0.127 mm |
| ipc only, under half of every physics limit | 38 | harmless (7.3 A on 2 mm: 7 C, 104 A/mm2) |
| ipc only, within 10 % of a physics limit | 11 | marginal (VBUS 0.72 A on 0.09 mm: 9.96 / 10 C; drop 31.9 / 33 mV) |

Consequence: the physics verdict fails at `--margin` (default 0.9) x each limit, since i_max is often a prior.

### W11.2 A current for every power net (`width/gate-coverage`, 2026-12-03)

Why 45 % of power nets went unjudged. The DC plan (`haslam.excite.dc.planned_injections`, no intent) on the 127 GitHub
boards of the sprint suites (fetched at their manifest commits, 117 parse; 754 power nets; 404 (54 %) with a plan current,
as corpus-combo's 55 %), per unjudged net [C]:

| Cause | Nets | Example |
|---|---|---|
| rail has a source but no recognised load (pull-ups, caps, internal-regulator pins, exports with no ground pad) | 118 | doorman +3.3V (U3, R, C, TP) |
| net behind a series part (ferrite, inductor, fuse): the plan books its flow on the upstream net | 39 | cp-som +1V0 (L3, FPGA) |
| rail with no source part (no regulator, connector or facts) | 78 | pocketbeagle VDD_RTC |
| switch node without a recognised cell (H-bridge, class-D and motor outputs, unknown LX) | 32 | turtlepico IC1-AOUT1 |
| ground no rail returns on (isolated, analog, chassis, switched) | 31 | hbr-mk2 BPF_10_GND |
| whole-board plan error (imbalance) | 20 | acmo0 pedalboard, n1kdo bandselector |
| no tracks (pour or unrouted: width_check cannot judge it anyway) | 32 | f3-backplane SATA_12V |

Estimator ([net_current.py](../../../haslam/src/haslam/physics/net_current.py)), first tier that applies,
recorded per net as `tier`, `i_max_src`, `confidence`; `shape` is the flow it is spread with:

| Tier | i_max | Confidence |
|---|---|---|
| declared | netlist i_max, else intent facts nets.I_A | high |
| dc_plan | 3 x plan current, per net (series parts carry their current on their own pads: closes the 39) | high (stated loads), medium (class priors), low when 3 x prior exceeds what the designer's own widest copper carries |
| part_rating | fuse hold current (value or part-number code; summed over a net's fuses), USB VBUS 0.5 A | medium |
| part_rating | regulator output (headline current by part number, else package), ferrite / inductor (value, else size), connector family | low, capped at own copper |
| rail_return | ground: largest rail sharing a part with it | low, capped at own copper |
| copper | widest track width making up >= 25 % of the net's length: 0.95 x its IPC-2221 ampacity at 0.9 x rise | low |

Shape: the plan's per-net injections, else part roles (source: the brief's source part, its source path's series part,
regulator output pins, a connector with a ground pad; loads: IC supply pins, LEDs, connectors, series parts; caps and
pull-ups are stubs; a ground: connector ground pads in, IC ground pads out). A medium estimate with no shape is low
(width_check would put the whole current on every stub). Low confidence turns a fail into `warn` (JSON `warn`, exit 0).
`--copper-from HUMAN` makes the copper reads judge a router's output against the human layout, not its own copper.

Final run ([wgc REPORT](../../../tools/haslamres/experiments/wgc/REPORT.md)): 170 human layouts and 340 router outputs on the same
boards. Power nets with a current: human 748 -> 1,185 of 1,197 (62 -> 99 %), outputs 1,486 -> 2,354 of 2,378 [C]:

| Tier / confidence | Human: judged, fail or warn | Outputs: judged, fail or warn |
|---|---|---|
| dc_plan / medium | 467, 39 fail (8 %) | 950, 117 fail (12 %) |
| part_rating / medium (fuse, USB) | 34, 1 fail | 66, 12 fail (18 %) |
| dc_plan / low (3 x prior over own copper) | 251, 115 warn (46 %) | 499, 271 warn (54 %) |
| part_rating / low | 111, 14 warn (13 %) | 243, 62 warn (26 %) |
| rail_return / low | 26, 0 | 54, 0 |
| copper / low | 237, 31 warn (13 %) | 461, 135 warn (29 %) |

obd-solar routed-s1: 6 declared fails unchanged; 4 nets without netlist i_max now judged (1 warn: BB_VCC at its 0.25 mm
copper's 0.79 A, a bias pin).

**Gate rule** (`width_check.low_confidence_warns`, after the table's run): a net that fails on drop alone at an estimated
i_max (every tier but `declared`) warns; heat and current density fail on any tier. The counts behind it, from the stored
per-net results [C]: of the 40 medium-confidence fails on human layouts, which were built and work, 33 are drop only, all at
3 x a class-prior current; 31 of the 33 pass the IPC verdict and the hottest rises 8.9 °C. The other 7 involve heat. Of
the 117 `dc_plan` medium fails on router outputs 68 are drop only; the other 49 involve heat or current density and
still fail.

## Open questions (for a corpus run)

1. **Class-independent width metric.** Answered in W9. Per power net (corpus nets with a power role, or nets the human drew wider than the
   board's default), share of haslam-routed length narrower than the **human's routed width on the same net**: does haslam
   under-width power copper on corpus boards, or only with current-sized classes?
2. **How often does class width exceed pad entry?** Over the corpus: power nets whose class width exceeds the narrowest pad
   they connect to, and by how much. Predicts where W2 triggers.
3. **Experiment `gfix-route-width`.** Answered by the `sn-*` sprints: (a) + (c) helps, (b) does not → [power-net-necking-2611 § 3](power-net-necking-2611.md#3-results). Planned arms (a) `start_necked` off, (b) (a) + `neck_floor=class`, (c) (a) +
   `--set bridge.neckdown=1` (pin-local neck, already in the fork: `MazeSearchEngine`, `FoundConnectionInserter`); suites
   sprint + `bench/suites/mech/` power-distribution, buck, boost, battery-charging (width gain) and fine-pitch, usb, diffpairs
   (neck regressions). Report completion, cp1/cpk, per-type DRC and the width metric of question 1.
4. **Experiment `gfix-auto-widen`** (`to_class`) and zones into pads. Answered in W10. Since score v10 the route scorer accepts zones a method
   adds (integrity rules in `bench/src/haslambench/score.py`), so zones into pads can be benchmarked on route tasks.
5. Fork option: after a necked retry, re-insert the connection's traces beyond k x pin pitch at class width. Built twice,
   lost connections both times → [2611d § 16](../dead-ends-2611d.md#16-re-widening-necked-power-traces-inside-the-router-neck_rewiden-neck_steps), [2612 § 3](../dead-ends-2612.md#3-neck-rewiden-and-corridor-on-the-need-width-retry-fork-patch-0001).
6. Check haslamsynth designs (solar-small, leadacid, liion, prius, rpi) with `width_check.py`: solar-small "routed clean" was
   never width-checked.

## Sources

- Run log: [obd-solar FRICTION.md](../../../tools/research/llm-design/designs/obd-solar/FRICTION.md) #19, #29, #31, #36, #47,
  #54-#68; design: `tools/research/llm-design/designs/obd-solar/` (DESIGN.md, REVIEW.md).
- Board package with every input, output and evaluation: [`handoff/README.md`](../../../tools/research/llm-design/designs/obd-solar/handoff/README.md).
- Prior work: [haslam-power-copper](haslam-power-copper.md), [freerouting-settings-2611](freerouting-settings-2611.md),
  [haslam-freerouting-bridge](haslam-freerouting-bridge.md), docs/research/dead-ends-2611b.md §2, dead-ends-2611c.md §2, §11.
