# Where physics is missing, stage by stage (2026-12-04)

Scope: every step of the design pipeline, placer, router, joint loop and candidate selection at HEAD (`b668bdf`), with the physical quantity each step consults and the steps where physics should decide and does not, or only partly. Not here: research the code lacks, by area -> [unbuilt-2612](unbuilt-2612.md); the placer's terms -> [place-terms](../topics/physics/place-terms.md); the router's stages -> [routing-stages](../topics/routing/routing-stages.md).
Keys: physics coverage, physics neglected, physics-blind stage, stage audit, what decides, displacement-only repair, class width, net order, return pour cut, first passing seed, hard tier gate, evaluator blind spots, report-only physics, tie-break only

Status (2026-12-25): a dated audit of `b668bdf`. The tables below are left as found; [what changed since](#changed-since-to-ff8ae7808) lists the rows later merges close, with the commit. A row marked † has a newer state there. A row not listed there was not re-checked, except the ranked list, whose state is given item by item.

## Changed since (to `ff8ae7808`)

| Row below | Now | Commit |
|---|---|---|
| Pattern 1; plane policy (outer ground pour); plane continuity | Reference planes are chosen per board by routing room (none, two grounds, or ground and one rail), outer pours and stitching added: `route/ref_planes.py`, default. Signal nets still do not pay for cutting an outer pour while Freerouting routes | #296 `937c4a340`, `be0340776`, `10801929b`; plane-free inner fill `62efd0b6b` |
| Freerouting: no return via at a layer change | finish part `return_vias`, default | `6645c0314` |
| Plan: width, via, clearance per net | rails sized for the drop budget (`width_drop` 1) with the evaluator's DC-plan currents; grounds get the heat width of the current returning through them; failed connections are retried at the current's need before the board minimum. `width_current_margin` and `width_role_floor` are still 0 | #219 `f420fa2c7`, `f5c7dc45a`, #281 `5af907c9a` |
| Room for copper; no IR-drop term in the objective | distribution term (drop budget) and feed loss of every rail (`power_pull` `i2r`), both on; `power_room` and `power_approach` still 0 | #219 `f420fa2c7`, #324 `bccc0bdae` |
| Pour stitching; finish: power copper | per-track currents from a resistive solve under the DC plan, tracks grown in order of watts saved per mm², pours on every loaded rail, stitching and via rows priced with their holes, a budget of its own; also runs on the kept board of the joint flow | #257 `d4d557bc1`, #260 `add96b15b`, #270 `f49c88c12`, #302 `e1a250291` |
| `--physics-fidelity` | `multi` accepts a PEEC choice by PEEC values; default still `fast` | `e01dcaf52` |
| Hot-loop stage | unchanged (`hotloop_*` 0); synthesized power stages exist as an option (`stages.stage_modules`) | #228 |
| Converter classes; missing prior currents | the brief resolves each circuit value once and stages keep no fallback constants; part records with full datasheet data | #226 `cc0e663da`, #327 `ff3edf1fe` |
| Exact repair | rigid physics macros in the repair were built (`place_repair_rigid`) and stay off: the replay found no mechanism on three boards | `7fb526055`, `528255280` |
| board (`sch_to_board.py`) | the layer count comes from `d.board(layers=)` through `board.json` (default 2); it is still not chosen from physics | `synth/scripts/sch_to_board.py` |

Evidence for the feed-loss default (#324), `rail-place-1`, 104 boards × 2 seeds: rail loss −16.9 % [−25.7, −9.5] summed over the 78 boards connected in both arms (one board holds 161 of the 309 mW; −17 % without it). Its gain in clean boards is **undecided**: +6.8 points on seed 0, 0.0 on seed 1 (9 runs gained, 2 lost, sign test p 0.065), and +0.000 [−0.029, +0.032] over three further seeds on 103 boards (`starts-rail-1`, 2026-12-24 audit).

Tried since for a row below, **not adopted** (experiments of the same name):

| Row | Tried | Result |
|---|---|---|
| Joint window acceptance | `plx-accept-guard`: refuse a window that breaks a met relation or pushes a victim further over budget (branch `plx/accept-guard`, not on main) | **undecided**: reverts the one window that motivated it, but obd-solar ends with 112 → 112 relations met and 16 → 16 errors over 4 seeds; on 80 boards × 2 seeds it never fires. Windows kept for a better KiCad rank, where most relations are lost, are outside it |
| Room for copper: bulk capacitors | `plx-bulk-physics`: price bulk caps by loop inductance, rail share of loop AC resistance, or regulator stability instead of a distance pull (branch `plx/bulk-physics`; 130 converter boards, 260 pairs) | **worse**: four of five arms raise the worst rail by 8.8–11.6 mΩ (the plain pull: +3.2) and none beats the plain pull, which itself buys hot-loop AC loss ×0.80 [0.69, 0.93] (`plx-bulk-pull`) and stays off |
| Finish: power copper | `rail-clear-5`: clear other nets out of a rail's way (branch `feat/rail-clear`; 104 boards × 2 seeds) | **not a default**: 15 of 207 runs lost their power-copper pass to a timing bug; where the pass ran, rail loss −2.3 % [−9.2, −0.1] on connected boards for 2.2× the CPU. A second independent start buys more for that CPU |
| Hot-loop stage | `j101-default-stages`: synthesized stages on by default, 19 boards × 3 seeds, against no stages | clean 53 → 55 of 57, physics ×0.912 [0.843, 0.979], worst rail ×0.90 [0.74, 1.05], CPU ×7.4 [6.1, 9.1]. The boards were picked because stages had been refused there, so this is no estimate for all boards. Stages stay opt-in on main (`stages.stage_modules`) |

Method: code read on 2026-12-04, call order taken from `place/pipeline.py`, `route/bridge.py`, `joint/loop.py`, `tools/haslamres/restart.py`, `synth/scripts/pipeline.py`; paths are under `haslam/src/haslam/` unless they start with `tools/` or `bench/`. Verdict: **none** = no physical quantity consulted; **partial** = proxy, prior, tie-break, report after the fact, or opt-in; **yes** = decides on a computed physical quantity.

## Pattern

1. Physics decides in two places only: the annealer's objective (`place/engine.py`) and the finish pass's power copper (`route/power_copper.py`). Everything between them is geometry, DRC counts and connectivity.
2. Every step that makes a board legal or complete (exact repair, Freerouting, DRC repair, last mile) is free to undo what a physics step bought, and no step checks afterwards.
3. Every choice among candidates (ladder rung, repair round, attempt, phase, seed) ranks by errors and open connections; physics is a tie-break at most.
4. The full evaluator (`excite.evaluate`) runs once, on one seed, after the board is final, as a gate that fails only on `hard` terms. Nothing feeds its result back to placement, routing or board size.
5. Effects no evaluator computes (signal crosstalk, impedance, plane continuity, loop and slot radiation, via ampacity) cannot be priced by any stage.

## Design pipeline (`tools/research/llm-design/synth/scripts/pipeline.py`)

| Stage | Decides | Physics | Missing |
|---|---|---|---|
| build (`haslamsynth`) | net classes, `.kicad_dru`, intent | partial: IPC-2221B clearance by voltage; IPC-2221 width for nets ≥ 0.5 A as a class default, not a rule | no impedance width, pair gap, length or skew rule; creepage only for declared barriers (no pollution degree, CTI or slot path); the `diff` net kind has no consumer |
| board (`sch_to_board.py`) | stackup, pours | **none**: `SetCopperLayerCount(2)`, one fab profile, pours copied from `board.json` | layer count, copper weight and dielectric height are never chosen from edge rates, impedance targets or current; every board gets a 1.5 mm reference distance |
| preflight | tools, rules, 3-minute probe | **none** | no check that the copper can carry the stated currents or shed the stated watts at this outline; class-prior use only warns |
| size (`size_search.py`) | smallest outline | partial: DRC + `width_check`, one seed, evaluator off | no junction-temperature, heat-density or loop criterion; the physics stage cannot send the size back |
| layout: seed choice | which seed continues | yes since 2026-12-04: the physics stage evaluates every passing seed and keeps the best rank (failing last, hard, limit + cost); was `best = passing[0]` | a gate that fails on every seed still needs another `layout` call |
| physics gate | pass/fail | partial: fails on `hard` terms, on open copper and (since 2026-12-04) on a `hard` term that matched no observation | `limit` and `cost` tiers are numbers nobody thresholds; a design with no hard terms passes on anything |
| warnings, review, fab | reasons, Gerbers | **none** beyond DRC 0/0 | no thermal-relief check on high-current pads, no copper balance; tombstone risk needs only a written reason |

## Placement (`place/pipeline.py`)

| Step | Decides | Physics | Missing |
|---|---|---|---|
| Barrier split, severity ladder | region per part, strict or relaxed rung | **none** (error counts) | — |
| Edge-connector and tight-part pins | connectors frozen at the nearest edge spot of their seed position | **none** | cabled connectors are not grouped on one edge for common-mode current; rotation "facing out" by geometry |
| Net weights | HPWL weight by role (ground ×0.1, power ×0.2, clock ×1.5) | partial: role proxy | power nets at ×0.2 loosen high-current parts |
| Seed and floorplan (`seed.quadratic`, CP-SAT, `spread`) | global positions | **none**: connectivity only | aggressor-victim separation, heat spreading and power-stage adjacency are left to local annealer moves that also pay displacement from the seed |
| Macros (`clusters`) | rigid layouts of decap, crystal, cell, power path, protected chain | yes: `Terms.breakdown` picks | `nearest_load` caps, victims, thermal parts and ESD parts are in no macro |
| Anneal, quench | all poses | yes, with limits | priced linearly (`barrier=0`, `u` saturating at 3) and divided by the structure count: an over-budget hot loop costs no more per unit than slack; coupling terms sampled less often; a brief with no structures gives `terms=None`, pure HPWL |
| Side | top or bottom | **none**: the input side is kept, never flipped | a decap or loop part on the far side costs a via the term prices but cannot remove |
| Grid legalizer | overlap removal | partial: macros rigid, physics as tie-break | objective is displacement; the greedy fallback is blind (pi-w: commutation 1.3 -> 7.7 u) |
| Exact repair, KiCad repair loop † (`exact.repair`, `kicad_feedback`) | nearest exactly clean spot | **none**: no physics argument, no rigid macros | 14 boards Σu 59.5 -> 67.8 (+14 %), all in decap loops, ~90 % of it from the KiCad loop ([haslam-exact-legality](placement/haslam-exact-legality.md)); a physics tie-break was tried and dropped ([dead-ends-2611d § 5](dead-ends-2611d.md)), rigid macros here were not |
| Room for copper † (`power_room`, `power_approach`, `power_pull`) | free space in front of power pins | off | parts sit in front of power pins and force necks; no IR-drop or width term in the objective |
| Report (`final_physics`, `pdn_report`) | nothing | report only | PDN Z(f) changes no pose |

Quantities with no placement term at all: voltage spacing between parts (only net-class pad clearance, although `V_V` is known), pair and bus pin order or skew, plane splits and voids under a part pair, inductor stray field, bootstrap/snubber/charge-pump loops, switch-node copper area, crystals and antennas as coupling victims, tombstone thermal balance. Thermal is priced with prior watts and a uniform fin, with no local copper, side or via model ("the one term where shuffles beat the human", [placement README](placement/README.md)). Operating facts reach the placer for V, I, f_sw, edge time and `pickup.peak` only; `supply.peak`, `temp.rise`, `temp.junction`, `cable_cm.v`, `overshoot.peak` are evaluator-only (`intent/uses.py`).

## Routing, default path (`route/bridge.py`)

| Step | Decides | Physics | Missing |
|---|---|---|---|
| Hot-loop stage (`hotloop.stage`) | cell copper, return keep-outs | off: every `hotloop_*` = 0 | hot loops, decaps and crystals are ordinary Freerouting copper: per-cell L 1.25–1.31×, `loss.loop_ac` 1.84–1.95× the human layout; 872 mm of foreign inner-layer track around critical copper against 282 ([haslam-hot-loops](routing/haslam-hot-loops.md)) |
| Plan (`constraints.plan`) † | width, via, clearance per net | **none**: KiCad classes and `.kicad_dru`; `width_current_margin` 0, `width_role_floor` 0 | a rail without a wide class is planned at signal width; HV clearance by net voltage is a hazard warning, never a plan value |
| Plane policy † | inner single-net layers cost 4× | partial: proxy, inner layers only (`cu[1:-1]`) | an outer-layer ground pour (every 2-layer board) has no cost and no protection |
| Plane and ball escapes | one stub and via per plane pad, in net-name order | **none** | decap order pin -> cap -> via is not enforced; no parallel vias by current |
| DSN and net order (`translate.permute`) | what Freerouting sees, in which order | **none**: order shuffled by seed | no role, current or criticality priority; pairs get a gap clearance only |
| Freerouting † | topology, layers, vias | **none** | no return via at a signal layer change, no via cost by current, no crosstalk spacing, no coupled pairs (0 of 710 coupled), failed connections retried at the board minimum width |
| Repair rounds | rip, re-route, spokes | **none**: DRC counts | spokes drawn at class width with no current check |
| Last mile (`lastmile.close`) | grid joins with rip-up | **none**: cells + rip cost + via cost | rips any unlocked net; can lay a rail at the rule minimum or detour a loop net unnoticed |
| Pour stitching | vias joining fill pieces | **none**: connectivity | no inductance or current criterion |
| Thermal vias | via grid under hot parts | partial: only with operating facts, part ≥ 0.25 W | count is a 1 mm grid up to 16, not derived from P or θ |
| Finish: power copper † | widening, zones, ground vias | yes, with limits | widens to "what fits", not "what is needed": no under-width verdict; current per net, not per branch; skipped when under 60 s remains; ground vias only where room is left (715 against 2,651 human) |
| Finish: taut, tails | shorter shapes, pad entries | partial: victim gap for brief victims on moved copper | no return-path term |
| Attempt ranking (`portfolio`) | kept attempt | **none**: (unconnected, errors) | — |
| After finish | — | report only (`board_hazards`) | no loop L, drop or width-against-current verdict inside the route step |

Measured consequences: 88 % of the opens Freerouting does not see are pours cut by routing ([freerouting-pour-truth](routing/freerouting-pour-truth.md)); 44 % of power-net length is narrower than the human layout, copper loss 1.69×; obd-solar VBAT (3.5 A) had 179 of 195 mm at 0.127 mm ([power-net-track-width](routing/power-net-track-width.md)); one via carries a whole rail on 102 of 335 rails.

## Physics route path, joint loop, selection

| Step | Decides | Physics | Missing |
|---|---|---|---|
| Module stage (`critical_joint.optimize_modules`) | cell, power-path, decap, crystal, chain copper | yes, where it runs: only as phase 2 on a board that is already clean | boards with opens never get it (`--open-alt` runs `--no-modules`); path search is geometric, physics picks among discrete options; cells priced on L only (`cell_price="L"`: +4.5 % L bought +44 % R on one board); closed forms over an ideal plane, so cut planes are unseen |
| Structures with no priced routing | — | **none** | feedback, sense, divider and analog victims, antennas, oscillators, unprotected chains, heat sources, converters without a recognised cell, pairs, buses; `rail_group` is routed but not quoted |
| Guard zones | return area under loops | partial | dropped from every output, so resumed attempts and the final last mile route under locked loops; guards cover cell, path and crystal, not decaps or chains |
| Joint window acceptance (`scorecard.accept`) | keep or roll back a window | partial: rank first, physics tie-break (> 0.5 %) on Σ min(u, 5) | one fewer open wins at any physics cost; worst rail, thermal and coupling are reported, not weighed |
| Physics windows | where to re-place for physics | off in the default: `retweak=[]` with `--no-modules` | a board that is clean but physically poor stops as clean; with modules, only a rise over 15 % is flagged, so a loop bad from the start never is |
| Phase choice (`restart.py`) | staged board or module-stage board | **none**: `p2.rank <= p1.rank` | — |
| Attempt winner (`restart.py`, `rank.py`) | kept attempt | benchmark: **none**; `layout.sh`: tie-break by `excite.rankscore` | 80 boards: worst rail −10.3 mΩ for +12 % CPU, tie-break only |
| Field-priced routing (`em/pnr.py`, `em/route.py`) | A* with coupling and loss prices | yes | called by nothing: CLI only |
| `--physics-fidelity` | PEEC for quotes | default `fast` | A/B on 33 boards: no decision changed ([unbuilt](unbuilt-2612.md#built-but-off)) |
| Hazards (`hazards.py`, `board_hazards.py`) | nothing by default | report only; `--fail-on block\|warn` (2026-12-04) turns them into exit 4 | change no ranking or acceptance |
| Budget | time per stage | — | on the clock the module stage silently skips lower-priority modules, then rails, then tighten |
| Benchmark score (`bench/src/haslambench/score.py`) | experiment verdicts | **none**: validity, connectivity, DRC; since 2026-12-04 `haslamres exp report` adds a report-only physics guard (valued Σu, paired, flagged when physics is worse while cp1/cpk/completion is better) | the guard is read, not enforced; the stored control runs without operating facts |

## What no evaluator computes

A stage cannot price what nothing computes. Checked by search of `excite/`, `em/`, `sim/`, `physics/`:

| Effect | State |
|---|---|
| Crosstalk between signal nets, characteristic impedance, reflections, stubs | not computed; `haslam.sim` (neighbour mutual L and C, pair delay) is called by no pipeline stage |
| Pair skew, mode conversion | skew in `bus/scorecard.py`, report-only; mode conversion nowhere |
| Return-path continuity: split crossing, plane perforation, layer change without a return via | hazards since 2026-12-04 (`haslam.physics.return_path`, [physics-critics §7](../topics/physics/physics-critics.md#7-package-critic-haslamphysicsreturn_path)): voids, missing return vias, reference changes at each net's edge rate; fix by finish part `return_vias` (opt-in at `b668bdf`, default since `6645c0314`), rank part (`rankscore` `refplane`) and design-pipeline gate (`--return-gate`); plane perforation still only in the prototype `tools/research/physics/pc_refplane.py`; `sim/extract.py` assumes an ideal plane |
| Radiation from loops, slots, plane edges | not computed; cable common mode only (`cable_cm.v`, `emission.cable_E`), and only with declared cables or two connectors |
| Capacitive pickup into victims (switch node to feedback) | only in `excite/wideband.py`, which emits no observations for the gate |
| PDN impedance per rail | lumped, ideal copper, prior current, report-only; no plane resonance |
| Via ampacity, electromigration, ground bounce, ESD path, HV field, copper balance, transient thermal | not computed |
| Thermal | steady state, uniform h = 10 W/m²K, no orientation, enclosure or component-body convection; R_jp falls back to a pin-count prior |
| Creepage | KiCad's rule for declared barriers only |
| Converter classes | hot loop and overshoot for buck, boost, inverting, half bridge, module buck; none for flyback, forward, SEPIC/Ćuk, LLC, charge pump; no LDO noise, crystal drive level, RF impedance, ADC reference settling |

## Ranked: where a fix moves the most

1. Legality repair that keeps physics: rigid macros and a physics bound in `exact.repair` and `kicad_feedback` (+14 % decap loss in the 2026-12-04 measurement). **Built, off** (`place_repair_rigid`).
2. Protect the return pour on outer layers and measure plane cuts inside the route step. **Partly**: planes chosen and outer pours laid by default (#296); cuts are repaired by stitching, not priced.
3. Plan widths and vias from current (`width_current_margin`, `width_role_floor`, per-branch current, an under-width verdict) instead of class width plus widening into leftover room. **Partly**: drop-budget and need widths (#219, #281); vias not.
4. Run the module or hot-loop stage on boards with opens, and keep its guard zones through resumes and the last mile. **Open.**
5. Rank attempts and phases on physics at equal completion (the design pipeline's seeds: done 2026-12-04). **Open** for the router's attempts.
6. Net order by role: decaps, crystals, feedback and loop nets first. **Open.**
7. Feed the evaluator back: board size and stackup chosen with thermal, current and impedance criteria; a failing gate names the stage to redo. **Open.**
8. Put a physics guard in the benchmark verdict so an experiment cannot buy completion with worse loops unnoticed (report-only guard in `haslamres exp report`: 2026-12-04). **Report only.**
9. Price what exists but is unused: `em/pnr` coupling prices for victims, `excite.pdn` in placement, watts pricing for cells, side choice for decaps. **Open.**
10. Compute the missing effects (plane continuity first; then crosstalk, impedance, via ampacity) so later stages have something to price. **Partly**: plane continuity (hazard, return vias, planes); the others are not computed.
