<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Parked and dropped lines of the old long-lived branches (2026-12)

What the brief-to-board, converter and solar end-to-end branches held that never reached main, and what became of it.
Same format as [dead-ends-2612](dead-ends-2612.md). Code pointers are tags `archive/<branch>`.
Keys: width sweep, patch 0002, width_sweep, cor+ws2+steps, fr_extra, HASLAM_FR_EXTRA, HASLAM_LM_WIDTH_STEPS, last mile width steps, dc_terms, heat.track default, trace_rise_c, solar-ups, obd-solar re-run 2, seed spread, provisional seed, not_size, tombstone judges, pin entry density, external FET, EXTBB

## 1. End-of-job width sweep in Freerouting (fork patch 0002)

**Parked: promising on small boards, undecided on a large one.**

- **Tried:** on fork 37b1a8b, (a) the necked retry tries 3/4 and 1/2 of the class width before the neck
  (`neck_steps`), (b) it first searches with the class width beyond 2 mm of the pins (`neck_corridor_um=2000`), and (c)
  after routing and optimisation every trace narrower than its class is widened in place, then with push-and-shove,
  and undone if a net opens or a clearance violation appears (`width_sweep=2`). Settings go through
  `HASLAM_FR_EXTRA` (bridge `fr_extra`).
- **Evidence** (measured, power-width bench, 4 boards x 3 seeds, against the production settings of early December):
  all three together shorten the too-narrow copper by 7.8 mm per board-seed on average, better on 12 of 12, with 0
  more unrouted connections and 0 more DRC errors. The corridor alone, and with the sweep, costs 1 connection.
  One full layout of a larger converter board (1 seed): too-narrow length 123.9 -> 83.8 mm, but DRC errors 8 -> 10 and
  unconnected 7 -> 10; the sweep kept 0 of 116 shoves there.
- **Why it stopped:** the bench is four small boards and the large one got worse on completion. The sibling patch 0001
  also looked good on small boards and then lost connections on 44 ([dead-ends-2612](dead-ends-2612.md) section 3). The
  measure is too-narrow length by IPC width; main now judges widths by drop, rise and current density.
- **What differs from 0001:** the sweep runs after the last connection is routed, so it cannot take room a later
  connection of the same job needs. That answers 0001's failure in Freerouting, not in the stages after it.
- **Reopen if:** power nets still fail the physics width check after the per-net need-width retry on boards that
  Freerouting completes. Run the sweep alone (`width_sweep=2`, without the corridor) on the converter suite, 3 seeds,
  and judge completion, DRC and the physics terms.
- **Code:** `archive/claude/peaceful-albattani-335h28`:
  `tools/research/routing/freerouting-patches/0002-width-sweep-and-corridor.patch`, `haslam/route/bridge.py`
  (`fr_extra`), `tools/research/routing/power_width_bench/README.md` ("Width sweep arms").

## 2. Width steps in the last mile

**Dead end: completion loss.**

- **Tried:** `HASLAM_LM_WIDTH_STEPS=0.75,0.5`: a last-mile join tries 3/4 and 1/2 of the class width before the minimum.
- **Evidence** (measured): on the larger converter board of section 1, 81 connections stayed open against 36. On the
  four bench boards, added to section 1's settings, it reduced the gain from -7.8 to -5.2 mm.
- **Why dead:** every join that fails now searches three widths, and the time comes from the joins behind it.
- **Reopen if:** the widths are tried only after all joins are closed, as a widening of finished copper (what
  `haslam.route.power_copper` does).
- **Code:** `archive/claude/peaceful-albattani-335h28`, `haslam/route/lastmile.py` and
  `haslam/tests/test_route_lastmile_width_steps.py`.

## 3. Default DC terms with hand-set rates

**Superseded.**

- **Tried:** haslamsynth added a `heat.track` limit at the board's `trace_rise_c` to every design, and
  `d.haslam.dc_terms(drop_share)` wrote drop and heat terms at fixed rates (5 mW_eq per K, 1 mW_eq per mV).
- **Why dropped:** the rates are hand-set, not physics. `width_check` judges each power net's drop, hottest rise and
  current density against its own limits (#200). `heat.track` also reads the narrowest piece whatever its length: on one
  board it read 199.6 K for both 64 mm and 11 mm of too-narrow copper, so it could not rank them (measured).
- **Reopen if:** the evaluator gets a neck-aware track heating (heat conducted into the pad and the wider copper), and
  the exchange rate comes from the circuit.
- **Code:** `archive/synth/dc-defaults`. The rest of that branch (current bands, charge paths, per-net injections) is
  on main.

## 4. Open findings of the end-to-end runs

General findings of the second converter re-run (one design, 3 seeds, early December) and of a second converter
design. Numbers are measured on those runs. The three tool bugs that were still on main have branches.

| Finding | State |
|---|---|
| The provisional seed was chosen by too-narrow length. Two seeds tied on DRC and failing nets, and the pipeline took the one 0.02 mm better, whose nets were much further past their limits; it was also the only seed with a hard overshoot violation | fix: `housekeep/provisional-seed-rank` |
| The power-width bench called a bare `kicad-cli`, absent where KiCad runs from a container | fix: `housekeep/width-bench-kicad-cli` |
| A layout scored outside its build folder skipped the width check without saying so | fix: `housekeep/provisional-seed-rank` (says why) |
| With discrete switch FETs, the DC plan sent the stage's current through the controller's pins | fix: `housekeep/external-fet-current` |
| Physics varies more between seeds than between versions: hard violations 0.66 to 1.97, overshoot 7.5 to 46.7 V over 3 seeds of one design | open: run the physics on every routed seed, then choose |
| The size stage records FAIL when it finds that board size is not the problem, which blocks layout at every outline. It also said so with a DRC error left | open: record "not a size problem" as its own outcome, and require 0 DRC errors for it |
| Two tombstone judges disagree: the ratio judge flagged 2 to 4 parts per seed, the physics judge 25 | open: decide which one gates |
| Current density fails at fine-pitch switch pins where even a pin-wide entry exceeds the limit | open: judge the entry with the pad's own cross-section and its heat path |
| A controller's junction temperature barely changed with layout (200 to 211 C over four boards) against 118 C by the datasheet's efficiency | open: compare the evaluator's part loss with the datasheet efficiency |
| A 4-switch buck-boost with external FETs is recognised only with `HASLAM_CELLS_EXTBB=1`; off by default because the flag also changes the load-switch model. It changes 2 of 247 scanned corpus boards; on both the cells get their input, output and FETs only with it | open: split the recognition from the load-switch part, then default on |
| Vendor land patterns can be tighter than the fab profile's pad-to-pad minimum; a declared `min_clearance_mm` below the profile only affects the build's checks, the board file keeps the profile's value, and DRC fails after a waived build. Annular rings of library footprints are not checked before layout | open: belongs with the fab-profile work |
| High-side gate-drive pins between voltage domains sit closer in the package than the functional clearance, so a track centred on the pad fails | open: allow the package's own spacing inside a bridging part's pin field |
| Each current-sense pair needs a hand-written voltage relation | open: infer it for two nets joined by a resistor with a stated drop |
