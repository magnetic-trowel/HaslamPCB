<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# haslam.elastic: state and next steps (2026-12-05)

Scope: where the elastic place-and-route line stands on branch `room-plan`, what was measured, and the ranked next
steps. Line still active: no verdict. Not here: the engine's design (package docstring `haslam/src/haslam/elastic/__init__.py`).

## State

- Input: an unplaced board built from a schematic (`tools/research/elastic/make_inputs.sh`; 4-layer variants via
  `/var/tmp/$USER/elastic/designs/<slug>/variant.json`). Run: `python -m haslam.elastic IN OUT --report R.json --metrics`.
- Defaults: compact seed (density-controlled, routing room per pad) + seed untangle; placement physics from
  `haslam.physics.place_terms`; inline two-pad parts on; keep-aways off; free angles (`relax.ANGLE_GRID` opt-in);
  ground `auto` (part-owned ground vias, physics-priced plane `plane=phys` with marginal slot and EMI terms, return
  vias; skeleton on boards without a full plane; inner plane on 4 layers); finish `negotiate+bridge` (bridge only when
  opens remain; boards ranked by opens, errors, then the plane price's spend and hot loops); `--outline auto`
  (the intent's `board.outline: shrink` allows shrinking); `--stages none` (stage modules opt-in).
- Measured (KiCad, 3 seeds each): obd-solar, solar-small, bme280-array 0 signal opens on all nine runs with the
  default finish (placement round 3); obd-solar-4l 0 opens on all 3 seeds without the bridge, plane cut ~10x lower and
  physics totals 15-109 against 382-479 on 2 layers. With the physics plane price obd-solar keeps 1 open on 2 of 3
  seeds (the EMI term makes slots between cable connectors near-walls). Runs vary by seed; differences under ~5
  opens over six runs are noise.
- Results and drawings: `/var/tmp/$USER/elastic-*` (renders, compact, planephys, finish, outline, 4l, stages);
  review page published privately for the user.

## State 2026-12-08 (head-to-head running; no verdict)

- PR #229 (branch elastic/engine, off main): the engine as an opt-in method, without results. room-plan keeps the
  research line (it also carries budget/alloc's need interface and work unrelated to elastic).
- Counted work: one knob (--budget-x) over split need (__main__.ELASTIC_NEEDS, fitted on 44 censored profile runs:
  /var/tmp/$USER/elastic-h2h/runs/prof4); work rates in haslam.budget.RATES (pooled over 7 profiled runs).
- --stages auto is the default; checked (stages A/B, /var/tmp/$USER/elastic-h2h/runs/sab-*, sab_table.py,
  cell_table.py): no module held = none exactly; held cells keep their gain. Open: cells next to a held module are
  not yet equal to none (obd-solar U301), and a held module's interface pins crowd neighbours (obd-solar R203 sense
  victim, place_terms 2x; the benchmark scorer does not see it).
- Metric: #225's cell_value falls back to uncoupled 1/sum(1/L) on elastic boards (every pair loop through the IC
  terminal reads negative); reported to the M3 line.
- Interim head-to-head (none arm, partial): elastic loses on legality (KiCad clearance / shorts / hole clearance /
  keep-out errors on the engine's own copper; 2 of 3 runs illegal after the seed: relax(final) does not always
  legalise), completion (the plan phase stops on patience or the clock with ~9 mm overflow, ~19 crossings; the
  drawer leaves ~7 of 86 bands) and cost (~4x the staged CPU; the bridge ~40 % of it); more budget did not help.

### Where results land

| experiment / owner | what | results |
|---|---|---|
| elastic-h2h-auto | main arm: --stages auto x1 vs control 85993b60, 73 boards, seeds 0-1 (stage pin c1f84861) | ~/haslam-baselines/experiments/elastic-h2h-auto |
| elastic-curve-auto | auto at x0.5 / x1 / x2 / x4, 14 boards, seeds 0-1 | ~/haslam-baselines/experiments/elastic-curve-auto |
| elastic-seeds | best-of-N: elastic (none arm) and the control at 16 seeds, 20 boards | ~/haslam-baselines/experiments/elastic-seeds |
| elastic-h2h, elastic-curve | the same with --stages none (earlier code) | ~/haslam-baselines/experiments/elastic-h2h, -curve |
| elastic-repro | bme280-array, solar-small: seed 0 twice, stages auto at ddfe9b74 (identical output expected) | /var/tmp/$USER/elastic-h2h/runs/rep-a, rep-b |
| budget-alloc-n / -v | staged need split / finish-in-leftover arms (budget fork) | their experiment folders |

Analysis: `haslamres exp report NAME` for each, then /var/tmp/$USER/elastic-h2h/analyze.py (h2h | curve | seeds:
paired CIs, quality vs CPU, best-of-N own pick vs oracle vs the staged portfolio, seed spread), stages.py EXP M8
(per-stage breakdown), pterms.py (place_terms per run, pt/). New auto arms: point analyze.py's EL / method ids at
91ac5423 (x1), 8faf5cc0, bd12b2ad, ad08d844.

## Next steps, most important first

1. **One price at every stage** (2026-12-06, `price.py`; measured in "Measured: one price" below). Done: the
   planner's congestion divides by the band's worth w (was tension x3 / x0.3), vias everywhere cost the net's own
   L_via / L' (was 3 mm in plan, drawer and finish), a borrowed lane costs its owner's worth per mm (was 10), the
   finish rips up at w (was HOT_WEIGHT 3) and prices entering a zone as a hop over it, 2 via_mm (was CROSS 10), in
   the searching band's own mm; every inner ground plane on 4+ layers has the physics price with its own victims
   (was a flat plane_cost on the second); the audit's hazard is judged at the budget owner's severity (structure
   u > 1; an edge budget only where the return-path critic warns, dV/V >= DV_WARN), reported, not ranked.
   Decided, not changed: the negotiation schedule (PRES0, PRES_MULT, HIST, HIST_R, PRES_LAST/MAX, ROUNDS) and the
   planner's illegal-crossing penalty CROSS 50 are step sizes of the search, not prices of the result.
   Dead ends (code by tag): `dead-end/elastic-rudy-seed-room` (seed room from each net's spanning tree at the
   spread instead of SEED_ESCAPE_MM: about half the room, bme280 opens 0 -> 2, physics 15 -> 29; obd-solar physics
   412 -> 549); `dead-end/elastic-hazards-in-rank` (hazards counted with opens: the full bridge, blind to the plane,
   won on solar-small with 2-3x the cut). Still hand-set: SEED_ESCAPE_MM (a routing-demand estimate; needs a better
   one than a spanning tree, e.g. the plan's own measured overflow fed back), LAST_VIA 50, the drawer's OFF_LAYER,
   io's tensions in relax outside structures, the ground schemes' band tensions (grounds/local.py CELL/DECAP/CRYSTAL,
   skeleton TRUNK/SUPPLY), physics.py's MULT_K / U_LO / KEEP_*, relax's K_PUSH, K_INLINE, SEED_DENSITY.
2. **Edge priors** (`grounds/plane.py _edge_priors`, done): only nets with a switching driver get a spectrum;
   current by C_load·dV/dt on short lines, V/Z0 only on electrically long ones. Measured (3 seeds): obd-solar final
   opens 2,0,1 with 1 clearance error on one seed, bridge board kept on all 3 seeds (plane cut 360 mm, longest slot
   57 mm: mostly the bridge's copper); solar-small best physics score of all arms (43 vs flat 30's 49), but ~1.8x
   flat 30's plane cut. An earlier "plane intact" obd-solar result came from non-physical 2 ns priors on analog nets.
   Next: re-measure with the finish's plane-priced negotiate (item 3), then look at why the planner's own drawing
   leaves 2-3 opens on obd-solar under the EMI term.
3. **The bridge and the plane price** (2026-12-06). The finish runs a 'close' bridge first (the engine's whole
   drawing locked: Freerouting only closes the opens, the plane pays only for the closures) and the full bridge
   only if opens remain. On obd-solar-4l it closed the last open with the plane cut unchanged; on 2-layer boards the
   close bridge mostly could not close the opens (no room left around locked copper) and the full bridge was kept.
   Freerouting has no per-region cost, so the full bridge stays blind to the plane price.
4. **Stage modules with synthesis-time lanes** (power-stage session, `power/m3-satellites` bc4cde57; A/B in
   `/var/tmp/$USER/elastic/stages/ab7/`, 3 seeds, corrected cell_value from the stage checkout). Every cell held as a
   module has a much lower, steadier loop than free placement: bme280 U1 boost 37 -> 1.3 nH, buck 4.2 -> 2.3, U2 19 ->
   0.54; obd-solar U201 31 -> 5.7; solar-small U101 buck 4.8 -> 3.9, U301 8.9 -> 1.1. No clearance errors; opens too
   few to rank arms. Cells that fall back to free placement (obd-solar U301, solar-small U101 boost, all of
   obd-solar-4l) come out worse than without stages, and obd-solar's physics score doubles (sense term on R203 next to
   CHG_CS; suspected escape fallback, unchecked). The stage session's `critical_recheck.cell_value` coupled-network
   fix (e3c7dce6) was ported (9baff9cd) and reverted: on elastic boards it reads a parallel split far ABOVE its best
   single branch, which an energy-minimising split cannot do (obd-solar-4l seed 0, base board: U301 buck single
   loops 10.3 / 11.5 / 11.1 / 8.8 / 13.9 nH, coupled 91.4; U301 boost 12.1 / 10.0 / 11.5 / 11.5 -> 73.1; U201
   9.0 / 15.3 -> 38.0; the old 1/sum(1/L) gives 2.2 / 2.8 / 5.7). Suspect: Loop.value's mutual terms from
   0.25 (_P(Hi + Hj) + _P(Hj + Hi)) - (Li + Lj) / 2 on open branch elements. Until fixed there, metrics keep the
   old combination (which reads low: below each single loop). Remaining from that side: bulk/output caps outside modules;
   every external stage net reaching the module edge (obd-solar PV_IN, CHG_CS); obd-solar U301 buck finds no clean
   layout with lanes; solar-small U101 boost (RUN walled). The placer's own commutation term
   (`physics/build._commutation`) has the same parallel-cap error the stage session fixed in `critical_recheck`.
5. **Coupling victims.** Physics-limited keep-aways (`physics.KEEP_MODE="local"`) do not yet fix obd-solar's worst
   coupling (u ~11): its victim has more than 4 pads or needs a turn the escapes do not find. Price the victim's
   trace in the planner instead (the HF-shadow machinery of the plane price applies).
6. **Large boards.** liion-balancer-4l (1056 bands): 114 bands undrawn before the finish, negotiate ~500 s per round
   and ~35 GB. Needs: a ground scheme for a layer of islands at different potentials (its In1), faster negotiate
   (visibility between zone corners), memory.
7. **Benchmark.** Register the engine as a method (`haslamres method add --kind joint-fixed --command "{py:haslam}
   -m haslam.elastic {input} {output} --seed {attempt}"`) and run the sprint suites against `control-w48`'s staged
   arm, plus an equal-CPU restart portfolio as the control the joint-loop docs require. Move the engine to counted
   work (`haslam.budget`) first: its wall-clock budget makes results host-load dependent.
8. **Looks.** 15° angle grid is the cheapest grid (+12-26 % vias on 2 layers, none on 4; distinct angles 85 -> 22);
   opt-in until a decision. Inline parts: most candidates stay off-line because far pins are not opposite.
9. **Board shrink** works but does not improve hot loops; its size choice is noisy (score sizes on the routed result
   or with more seeds if it matters).
10. **Planner speed** (warm round ~3.3 s on obd-solar): batch carried-band commits per portal; skip `finish` for
    unchanged lanes. Mesh variants that keep pads apart or remove the cell grid were measured worse (documented in
    `mesh.py`).

## Measured: one price (2026-12-06, room-plan 9c81e480 against dc0f476a)

Defaults, 3 seeds, KiCad judge; hot loops re-measured with the base metric code for every arm; files
`/var/tmp/$USER/elastic-price/` (`agg.py`, `runs/<arm>/`). Opens summed over the 3 seeds; other columns median.

| board | opens base -> now | physics total | plane cut mm | worst hot loop nH | vias | wall s |
|---|---|---|---|---|---|---|
| obd-solar | 4 -> 1 | 466 -> 398 | 359 -> 213 | 9.8 -> 8.8 | 144 -> 168 | 1225 -> 1763 |
| obd-solar-4l | 1 -> 1 | 15.3 -> 15.6 | 7.2 -> 10.9 | 5.7 -> 3.1 | 154 -> 146 | 1420 -> 446 |
| bme280-array | 1 -> 1 | 14.8 -> 15.9 | 26 -> 35 | 7.0 -> 10.4 | 210 -> 177 | 482 -> 1295 |
| solar-small | 0 -> 0 (2 errors each) | 43.0 -> 43.5 | 308 -> 397 | 6.4 -> 7.4 | 161 -> 196 | 136 -> 237 |

obd-solar gains clearly; obd-solar-4l's loops drop (physics on In2); solar-small and bme280 spend more plane cut and
vias at equal opens (the physical via is 1.2 mm on these boards, against 3: the planner now hops more on 2 layers).
Next: check whether solar-small's extra cut is priced as cheap as the field says (the audit's hazards rose 12 ->
15) or whether the hop count needs the via's own slot in the price (a via on the routing side cuts the plane too).
rpi-mains-relay is not a usable input (auto outline, ~80 opens and ~200 errors in every arm).

## Still running at the 2026-12-05 wrap-up (finished since)

- `elastic-4l`: liion-balancer-4l seeds 0 and 1 -> `/var/tmp/$USER/elastic-4l/runs/r1/` (`compare.py`, `jobs/draw.sh`).
- `elastic-stage2`: stage modules with lanes, stages none vs auto -> `/var/tmp/$USER/elastic/stages/ab7/`.
- `elastic-planephys`: edge-prior correction re-measure -> `/var/tmp/$USER/elastic-planephys/`.
