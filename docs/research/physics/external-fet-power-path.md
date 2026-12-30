<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# External-FET converters: the power path in the brief, the DC plan, the heat model and the copper widths (2026-12)

**Status:** §§ 1-5 merged (#354). The follow-ups in § 7 are on branch `fix/power-path-followups`; routing and copper results are in § 7. The router's per-pad widths need a fork change that is not in the pinned build.
**First published:** 2026-12-25 on that branch.
Scope: four faults found on a 15 A solar charger (a buck charger controller with four external FETs, a blocking FET, a charge shunt and an output fuse), and their general fixes. Not here: the plan's earlier bugs -> [evaluator-dc-heat-fixes](evaluator-dc-heat-fixes.md); the converter equations -> [converter-currents](../../topics/physics/converter-currents.md#1-equations-ccm-steady-state); the width post-pass itself -> [haslam-power-copper](../routing/haslam-power-copper.md#idea-and-how-it-works).
Keys: external FET, discrete FET, controller, high-side FET drain, blocking FET, charge shunt, sense pin, R_on_ohm, switch_fets, fet_on_resistance, pass_transistor, far_rail, stated_net_currents, nets I_A, switch node width, thermal runaway, FUSE_V, charger, MPPT, power path, light pad, autorouter.pad_current_shares, rail behind a fuse, controller own draw, gate charge, FOM_RQ, assumed stage load, loop inductance mesh

## 1. The four faults

| # | Fault | Effect on the charger |
|---|---|---|
| 1 | The cell's input was the controller's supply-named pin before the high-side FET's drain. A charger senses its adapter (VAC) ahead of the blocking FET | wrong rail and wrong hot-loop capacitors |
| 2 | Switch loss used the priors of integrated switches (on-resistance by the controller's package, 30–300 mΩ; edge time; C_sw) for discrete FETs | tens of watts in the controller: a thermal runaway that is not there |
| 3 | The DC plan stopped the converter's current at the controller's SW and sense pins, and lost it at the shunt, the blocking FET and the output fuse | 15 A nets carried 0.03 A or nothing; `heat.track` met on a 0.25 mm trace |
| 4 | The router's width need came from that plan and left switch nodes out | the 15 A path routed 0.20–0.25 mm wide |

## 2. The brief: where the input is

- Input of a buck with an external high side: that FET's drain net. A pin name decides only when no high-side FET is found, or when its far side is the switch node itself (`haslam/src/haslam/circuit/structures.py`).
- A commutation cell's input, output and bus nets are rails whatever their names (`circuit/brief.py`): the net between a blocking FET and the bridge has only FETs and capacitors on it, and read as a signal it got no voltage, feed or copper.
- A rail joined by a shunt, fuse or bead to a converter's inductor output takes its current through that part, not from the controller pin that senses it (`circuit/roles.py`).

## 3. The evaluator

- **Current path** (`excite/dc.py`). Injections go to the elements that carry the current: the external FETs' drain and source pads, the inductor, the shunt, the fuse, the terminal. A transistor channel between two rails is a linear feed when only one side has a source; `nets.<rail>.kind: "external"` keeps a rail the board's own input.
- **Stated beats prior.** A class-prior converter rating no longer scales down a load the facts state. A stated `parts.<ref>.I_A` that finds no place in the plan is named in the plan's notes.
- **On-resistance** (`excite/params.py` `fet_on_resistance`), first that exists: `parts.<ref>.R_on_ohm`; the library record; the part and package class, ×0.5 to ×2, marked as a prior. Each switch heats by its own value and its own share of the duty (`excite/heat.py`); C_sw is the sum of the FETs' C_oss.
- **Fuse resistance**: 0.1 V at the rated current (`excite/models.py` `FUSE_V`), so a 20 A fuse is 5 mΩ and not 0.1 Ω.
- **Stated ports**: a one-terminal part (a battery stud) or a capacitor with a stated current passes its power off the board; none of V I is its loss (`off_board`).

## 4. The router's widths

- Width need (`route/constraints.py` `drop_targets`) includes switch nodes at their IPC-2221 heating width, and a net's stated `nets.<net>.I_A`; it is capped at the 3 mm of `current_cap`.
- `route/power_copper.py` widens a switch node to the width its current needs and no further, since its area is an E-field source. A switch node that needs more than 3 mm is poured like a stranded rail.

Two limits of this version, a net behind a fuse without a supply name and one width for a whole net, are removed in § 7.

## 5. Results

Measured before the merge with #356 and #362, which also moved the switched current to the external FETs; where both did the same, theirs is kept. On the merged code the charger's plan and width needs match the ones below; layouts and scores were not rerun.

DC plan of the charger at its stated 14.9 A (typical point), before (main 83377eb8) and after:

| net | before | after |
|---|---|---|
| switch node, inductor output, battery rail, fused output, ground | ≤ 0.032 A | 14.9 A |
| panel input, bridge input | ≤ 0.032 A | 2.99 A |

Router width need: before, 0.07 mm on the battery rail and nothing on the rest; after, 3.0 mm (the cap) on the five 14.9 A nets and 1.14 mm on the two input nets.

Layouts of the charger (4 layers, 64 footprints, default recipe, 3 seeds per tree), every board scored by the fixed evaluator at 14.9 A (`--no-cells --scope losses`).

| | before s1 / s2 / s3 | after s1 / s2 / s3 |
|---|---|---|
| copper loss (budget 0.50 W) | 20.7 / 7.6 (a) / 12.2 W | 1.74 / 2.48 / **0.48 W** |
| `heat.track`, median over corners | 1651 / 148 (a) / 569 K | 39 / 69 / 5.9 K |
| unconnected items | 2 / 2 / 3 | 4 / 2 / 2 |
| DRC errors | 0 / 0 / 0 | 0 / 0 / 0 |

(a) Thermal runaway at several corners: no steady state, so its loss is without the copper's heating. The rises above some hundred K only say that the trace fails.

The old evaluator read `heat.track` under 1 K on the same kind of board (15 A in 0.25 mm). On a board without FET facts it reported a thermal runaway and withheld the heat terms; the fixed one completes.

Corpus, plan only (1500 boards drawn at random, 35 with an external-FET cell): 171 boards' plan or width need changed, 0 new errors. The cell's input rail changed on 6 boards, each to the high-side FET's drain. Planned current fell on 9; of the two traced, one now takes a rail's current through its converter's shunt (so the cell's assumed load caps it), the other lost a load that had been on the wrong input rail.

Test suite on both trees: one new failure, fixed. 14 tests fail on both.

Not settled: three seeds per arm on one board show the width gain, not whether completion changes. The part temperatures rest on prior inductor and fuse resistances and junction-to-pad resistances.

## 6. Code and tests (§§ 1-5)

`haslam/tests/test_external_fet_power_path.py` (the charger topology end to end), `test_excite_dc.py`, `test_excite_heat_switch_parts.py`, `test_route_power_copper.py`.

## 7. Follow-ups

- **Rails behind a fuse or shunt** (`circuit/roles.py` `_rails_behind`). The far side of a rail's fuse, or of its current-sense shunt (≤ 1 Ω), is a rail whatever its name. A "shunt" into nothing but resistors, capacitors and an amplifier's inputs carries no current and makes none (a damping resistor; a value written `3.3m` for 3.3 MΩ).
- **Light pads** (`physics/distribution.py` `pad_shares`). A sense pin, a divider or a small chip's ground pin on a 15 A net gets the net's class width; the parts on the path keep the width of the whole current. Light are the pads of least current in the DC plan, over all corners, as many as one track of class width carries together: however their tracks are chained or overlap, none is overloaded. Never light: a converter's switches (their current is pulsed, and its rms value is above the plan's average), its capacitors, clamps, connectors, and a power part the plan has no current for.
  - The bridge sends the list to the router fork as `autorouter.pad_current_shares`; the bridge's own repair and thermal passes use it too. In the fork a heavy connection may not end where it would send its current through a light trace, and a loop of a wide and a narrow trace loses the narrow one. A fork build without that setting logs it as unknown and routes the whole net at one width, as before.
- **The controller's own heat** (`excite/heat.py` `own_draw`): quiescent current plus gate charge × f_sw of the external FETs, times the drive supply's voltage. A gate charge that is not stated comes from the FET's on-resistance by the median R_on × Q_g of the library's MOSFETs (`excite/params.py` `FOM_RQ`), marked as a prior. An integrated converter without a stated draw still gets none.
- **An assumed load is no limit** (`excite/dc.py`, `excite/loads.py`). A converter's guessed load no longer scales down known loads it feeds: only the high end of its rating range does. A supply current from a data sheet counts as given. Loads that are guesses themselves still share the converter's guessed load.
- **A stage's rating holds at the duty it runs at** (`excite/loads.py` `at_duty`). A switch or inductor limit was turned into output current at duty 0.5 where the cell did not know one of its rails' voltages, though the plan did. On a corpus board with a 12 V to 62 V boost, the assumed loads below it then drew 5.9 A through a 3.25 A switch, and the router was asked for 3 mm of ground and switch node; now 3.3 A, 0.2 and 1.5 mm. A duty nobody knows (a rail without a voltage, or two that contradict) restates nothing.
- **Near dropout** a buck's input current is held to its output current. The balance check of #354 refused two corpus boards whose rail voltages gave a duty above one.
- **A lone transistor on an inductor**, half of a class-D output, is not planned as a converter; its freewheel current had no pad to return by, and the check refused the board's plan.

- **Vias for the current** (`route/copper_opt.py` `_arrays`, `barrels_for`, `_bearers`). On two of three layouts of the reference charger the 15 A rail changed layer through one 0.3 mm via. Rows of parallel vias were tried only where exactly two track ends met, at most four, not at all on a net with two vias close together, and no site was allowed through another net's plane when that net could not be solved. Now the sites come from the copper that both layers share around a loaded via, the count from its current (`critical_physics.vias_needed`), and the sheet solve prices each row with the holes it cuts. A rejected via takes along only the widened tracks its land needs.
- **Repeated pad numbers** (`physics/copper_sheet.py`). The lands of one driven terminal (a fuse clip, a battery terminal, a transistor's tab) share a node; they left the net unsolved, so the heaviest nets got no copper search.
- **Widening in runs of least resistance** (`route/power_copper.py` `runs`). A track's free room varies along it. The widths are now the split into runs with the least total resistance, found exactly. Before, a corridor that opens gradually kept the width of its narrowest point.
- **Ground needs no extra gap from a switch node** (`power_copper.py` `_extra`). The gap protects a victim. A ground net is none, so it widens up to the clearance rule there. Clocks, high-speed, analog and antenna nets keep their gap.
- **Sheet meshes of any size** (`physics/copper_sheet.py`). A net above 80,000 triangles or 100,000 nodes was refused, and all its widening was dropped with it. Both limits are gone. Cells are clipped against tiles of the copper, not the whole plane: the same mesh, 175 s to 16 s on a plane with 8,100 holes. Open: a polygon still gets about 12,000 cells however wide it is, so the loss of a large perforated plane reads low (6 % on a 60 mm plane with 2,025 holes).
- **Not kept: solder mask apertures ignored by the converter stage.** The stage then finds layouts for external-FET cells, but the finished boards have more open connections: [dead ends § 8](../dead-ends-2612.md).

- **A burnt track is an open connection** (`physics/burnt.py`, `rank.py`; user decision, 2026-12-28). The ranked judge counted unconnected items and errors, so a 15 A connection closed with a 0.25 mm track counted as done. Copper that its planned current heats past the laminate's 130 °C now counts as open in the joint loop, its starts and the restart wrapper: the typical plan without margin, the warmest stated ambient (else 50 °C), each point cooled as a track of its own width. KiCad's unconnected count is reported unchanged, the burnt connections beside it. On 1,181 finished human boards with a plan, one has a burnt net (at an assumed 5 A load); on 344 finished boards of the control and second-router runs, one.
- **Heavy copper first** (`route/heavy_first.py`, joint loop's `final_heavy_first`). Where a track still burns after power copper, the light wiring is lifted, the burnt nets are laid in order of current at the widest step that fits, and the signals are routed around them; then power copper again. Two tries, the new copper protected from the last mile's rip-up, then free; kept only when the board ranks better. On the one reference layout with burnt tracks: 3 open and 2 burnt before, 3 open and none burnt after the protected try, 3 open and 1 burnt after the free one, no errors in any. The router's seed changed nothing. Order matters: with the nearest pin first, or one layer at any width before two, the 15 A path was laid over a 1 A pin's 0.3 mm track, and 4-9 connections stayed open.
- **Route at class width first** (`route/constraints.py` `width_drop`, now 0). The first route asked for each rail at the width of its whole current. On boards with heavy nets the router failed whole nets at that width until its work budget ended. Now power copper widens after routing, and heavy copper first lays again what still burns.
  - 37 boards with a net planned at 5 A or more, 2 seeds, against main 4bf1b577, before the clearance fix below. 24 pairs that no wall limit touched: open connections 163 → 126 (5 pairs better, 1 worse), errors 199 → 201, clean boards 17 → 16. 44 pairs where either run was cut short by the host's load: open 2993 → 2297, errors 4040 → 4111. With `width_drop=1` on the same branch the uncut pairs gained nothing (159 → 165 open, 29 pairs).
  - Cost, 59 pairs, one judge: nets over their heat limit 300 with `width_drop=1`, 326 with 0 (main 307, on 561 of the same nets); over their drop limit 100 and 105 (main 109); copper loss 338 and 388 W (main 388). These sums use the width gate's currents, three times the planned ones.
  - Burnt connections left: main 73, `width_drop=1` 15, 0 22. Without the one board whose schematic pin names contradict its layout (2 pairs; its planned currents are not real, see the sense pins below): 64, 2 and 9.
  - Part of the gain is work: heavy copper first routes a board once more, and main does not.
  - Worse with it: one board at seed 1, 2 → 14 open. Not the widths: see the plane choice below.
- **Heavy copper first keeps the net classes' clearance.** It lifted only the wiring nearer than the board's own minimum, so signals between that and the class clearance stayed and failed the check (2 and 11 errors on two of the boards above). It now asks the routers' pair rule, holes and custom rules included.
- **A power plane is chosen by budgets where the congestion estimate cannot tell** (`route/ref_planes.py` `plane_choice`). On a board with 13 motor drivers the second plane went to the 12 V rail (6 pads) and not to 1.8 V (62 pads), because an estimate said 0 connections would stay open instead of 1 or 2, while 1.8 V as tracks exceeded its drop budget six times. The first route then left 21-28 connections open; on the start where 1.8 V got the plane, none. The estimate's measured uncertainty, already used against "no plane", now holds between planes too, but only to avoid an exceeded budget.
- **A net tied to ground by 1 Ω or less is no supply** (`circuit/roles.py` `_rails`), even if its symbol types the pin as a power output. A stepper driver's sense pin was read as a 5 V rail: 50 A in each of five 0.1 Ω resistors, 250 A in the ground net, and burnt tracks that are none.

**All follow-ups together, routed:** 146 boards × 2 seeds, 8348994f against main 4bf1b577. Main ran again at the branch's load on the 103 pairs where a first run was cut short.

- 228 pairs with neither run cut short: open connections 973 → 756 (19 pairs better, 5 worse), errors 1155 → 1155, clean boards 199 → 201.
- All 292 pairs: 49 better, 16 worse, clean boards 201 → 204, errors 4959 → 4977. Open 5555 → 6302 in sum, and 3408 → 2806 without one board of 1,006 nets.
- **Open: that board.** Neither arm finishes it. The router's work budget ends inside its first pass, and at class width more is unrouted by then on every start (2147 → 3496 open over two seeds).
- Burnt connections 58 → 19. Nets over their heat limit 742 → 791, over their drop limit 294 → 312, of 2,123; copper loss 400 → 409 W (at the width gate's currents).
- The branch takes 13 % longer for the same number of starts, and so was cut short more often (52 pairs against 36).
- One board at seed 0 got 3 errors, copper of the second router too near the edge; one at seed 1 got 10, vias left too close when the last mile ran out of time.

The width gate and the copper search still cool every track like a 5 mm strip, so the rise they give for a 0.25 mm track is about five times too high. The burnt check does not use that film.

Corpus, plan only (1500 boards, 32 with an external-FET cell), main 8ecb35f0 against this branch at 1acc5c09: 123 boards changed (rails on 96, planned currents on 98, width need on 87); boards without a plan 5 → 1, none new.

Corpus, copper search on finished boards (49 boards, the same routed input; 1acc5c09 with the two crash fixes against 7c269fb7): 10 nets with less loss, none with more, 321 unchanged; copper loss 13.7 → 12.8 W; DRC unchanged on every board; nets over a limit 46 → 46. On the charger the 15 A rail falls from 837 to 279 mW on one layout, which now meets its limits, and from 1023 to 744 mW on another, which does not yet.

Copper search on the 8 of 60 finished boards where a net had met the old mesh limit, or that varied between runs: loss unchanged in sum (3.58 W), layout errors 939 → 938. On one, a ground net reached the limit only with the new widths and lost all its widening (269 → 894 mW); without the limit it falls to 245 mW.

Routing, 33 boards × 2 seeds, all finished (main / this branch with the pinned router / with the fork's per-pad widths): connections left open 195 / 171 / 169, errors 398 on each, clean boards 33 on each. Connections that must neck down at a pad: 313 / 314 / 191. The per-pad widths need the fork change, which is not in the pinned build.

**Cost of the realistic converter load.** On stack-light (6 seeds) main leaves nothing open and this branch leaves one connection open on three seeds. Main took the 3.3 V converter's unstated load as 0.05 A; it is now 0.4 A, so the rail is routed at 0.25 mm instead of 0.03 mm and crowds one chip pin. The load is marked as assumed; stating the real one settles it.

**Tried and dropped:** choosing all pin launches of a fine-pitch chip jointly ([dead ends 2612 § 7](../dead-ends-2612.md)).

### Loop inductance: two solvers, one value

A first comparison read the bridge loop of one layout as 3.48 nH in the evaluator and 8.9 nH in the converter research's field solver. Neither was right:

- The evaluator of that day (main fce4f372) closed the loop through the controller, as if the switches were inside it. Since #356 and #362 it closes through the two FETs and the bus capacitors: 5.9 nH.
- The field solver ran with one bus capacitor and a 3 mm mesh, too coarse for 0.25 mm tracks: 22.5 mΩ on a track that a plain sheet solve puts at 9.4 mΩ. At 0.25 mm it reads 9.45 mΩ.

With the same single capacitor at 10 MHz, the field solver falls from 8.8 (3 mm) to 7.45 (1 mm) and 7.2 nH (0.7 mm, the finest that fits its memory limit); the evaluator's raster reads 6.6 nH at 0.0625 mm and its strips engine 7.4 nH. Check a field-solver mesh by its DC resistance first.
