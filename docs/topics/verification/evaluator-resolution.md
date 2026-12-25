<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Evaluator resolution

Scope: how much haslam's physics numbers change when only the description of a layout changes, the smallest difference an experiment can read per quantity, and which past verdicts that touches. Not here: how accurate the numbers are against finer solves -> [field-solver accuracy](../../research/physics/field-solver-accuracy.md); how many boards and seeds -> [experiment tiers](experiment-tiers.md).
Keys: evaluator resolution, numerical noise, noise floor, smallest difference, raster origin, rotation invariance, mirror, split tracks, paired noise, common bias, kept, evaluator_noise.py, IN14, IN17, unsolved net, rail loss 0 mW, typical board

Measured 2026-12-25 on `fce4f3725`, before the evaluator fixes of #337 (score 18), unless a row says otherwise. Noise = |ln(value / value of the untouched layout)| in %, over layouts and transformations.

## Rules of thumb

A difference on **one board** below the "one board" column says nothing. A **mean over N boards** resolves about 2·rms/√N (pair rms of the tables below): under 1 % for the fast physics sum at 80 boards. There the spread between boards and seeds decides, not the evaluator.

| Quantity | One board: ignore below | Condition |
|---|---|---|
| Fast physics sum, worst rail | 2 %, 1 %; **8 %** if one arm cuts tracks into more pieces or uses the other side of the board more | |
| Fast u of a capacitor, cell or path | 4–7 %; **25 %** under the same two conditions | single values jump up to ×2.4: never argue from one module |
| Rail loss (mW) of one net | 2 %; 8 % if tracks are cut differently | only nets solved in both arms ([below](#nets-without-a-rail-loss)) |
| Field: L, R, overshoot of one switching cell | 15 % | 5 % (L) with aligned windows ([below](#where-the-noise-comes-from)) |
| Field: loop loss, AC copper loss | 15–20 %, 10 % | |
| Field: DC drop, copper loss, layout loss in total | 5 % | |
| Field: supply ripple, victims, pickup | 20 %, 15 %, 10 % | |
| Field: common mode, cable | 40 %, 90 % | read as an order of magnitude |
| Junction temperature, temperature rise | 1 %, 3 % | `heat.track` up to ×2.6 at 45°: do not use |
| Cell quote (`cellquote`) | 5 % between two layouts of one placement | not comparable between placements ([below](#where-the-noise-comes-from)) |

1. A pair does **not** cancel raster noise. In the field evaluator the difference of two arms keeps 0.8–1.1 of what independent errors would give; it cancels only where the copper is the same.
2. An arm that changes track **directions** (45° against 90°, arcs) or cuts tracks differently gets a bias, not only noise. Turn both arms by 45° and evaluate again: a verdict that depends on the direction moves.
3. Quote a number per board only from quantities present in both arms. A value that is missing is not 0.
4. Same script, new experiment: [`evaluator_noise.py`](../../../tools/research/physics/evaluator_noise.py) with both arms as `--board`, read by [`evaluator_noise_read.py`](../../../tools/research/physics/evaluator_noise_read.py).

## Method

- Transformations, made by KiCad on the whole board, zones refilled each time: shift by (0.1037, 0.0613) mm; turn by 90°, 45°, 10°; mirror with layer swap (symmetric stackups only); new uuids, automatic net names and item order; each track cut into collinear pieces; for the field raster three other origins.
- Fast evaluator (`critical_recheck.board_physics`): 213 boards × 2 arms of `plx-rank-physics`, `plane-choice30` and `rail-place-1`, seed 0. Rail loss (`copper_opt`): 103 boards × 2 arms. Field evaluator (`excite.evaluate`): 31 layouts of 21 `stage-vs-elastic` boards with a converter, losses only; 12 small boards in full.
- "Kept" = rms of the pair's difference / (√2 · rms of one layout): 1 for independent errors, 0 when both arms share the error.

## Fast evaluator and rail loss

The median change is 0 for every module: most values are exactly invariant. The noise is a tail, made by two of the seven transformations.

| Quantity | One layout: p90, rms | Worst transformation, p90 | Pair: p90, rms | Kept |
|---|---|---|---|---|
| physics sum | 1.5, 3.0 | mirror 5.9, split 5.2 | 2.2, 3.3 | 0.82 |
| worst rail mΩ | 0.2, 3.0 | split 7.1 | 0.6, 2.3 | 0.72 |
| u of capacitors | 1.8, 6.0 | split 8.8, mirror 7.8 | 3.9, 8.0 | 0.86 |
| u of cells | 1.8, 6.4 | mirror 14, split 9.5 | 3.5, 10 | 0.93 |
| u of paths | 1.5, 5.1 | mirror 11, split 9.3 | 7.3, 11 | 0.98 |
| u of chains, crystals | 0.1, 2.5; 0, 1.0 | split 7.3, 3.1 | 0.8, 3.2; 0, 1.7 | 1.0 |
| rail loss per net | 0.8, 5.2 | split 3.4 | 1.4, 2.3 | 0.98 |

## Field evaluator

Same layouts and the transformations 90°, 45°, 10° and one other raster origin, on main before #337 ("before") and on `audit/em-raster-invariance` (`45b3eb394`, thin tracks get their true width at every angle; "after"). #337 brought that field mesh to main unchanged, so the "after" columns describe the mesh main has now; its other evaluator changes were not measured here.

| Quantity | n | before: median, p90 | after: median, p90 |
|---|---|---|---|
| L of a cell | 112 | 2.6, 12.7 | 2.4, 10.1 |
| of it: fine window | 109 | 1.4, 4.6 | 1.0, 3.9 |
| of it: board raster | 109 | 1.8, 11.8 | 1.8, 8.4 |
| R of a cell at f_sw | 112 | 2.9, 9.7 | 2.2, 8.6 |
| loop loss | 108 | 1.9, 11.8 | 2.0, 9.7 |
| AC copper loss | 103 | 2.1, 8.4 | 1.7, 7.5 |
| DC copper loss | 104 | 1.2, 4.5 | 0.7, 3.4 |
| switch-node loss | 108 | 2.0, 7.2 | 1.0, 2.3 |
| layout loss, total | 112 | 1.2, 4.4 | 0.8, 3.7 |
| rail drop | 80 | 1.4, 4.7 | 0.9, 4.0 |
| temperature rise | 104 | 0.5, 1.9 | 0.4, 1.9 |
| junction temperature | 104 | 0.1, 0.5 | 0.1, 0.6 |
| u of supply ripple (12 boards) | 184 | 4.9, 18.2 | 4.0, 11.8 |
| u of victims (12 boards) | 124 | 4.8, 12.9 | 4.4, 9.3 |
| pickup, V (12 boards) | 40 | 5.0, 11.3 | 3.3, 7.8 |
| u of common mode (12 boards) | 352 | 5.0, 43.1 | 4.8, 39.0 |
| cable common mode, V (12 boards) | 28 | 6.2, 87.5 | 9.2, 43.2 |

At 45° alone the board-raster L falls by 6 % on average before and 4 % after. The new mesh removes about a third to a half of the direction error of the board raster and of what is built on it. It does not make a cell's L repeatable, whose noise has another source.

## Where the noise comes from

1. **Truncation correction of the cell window** (field, cell L and R). A cell's L is its fine window (0.0625 mm) plus the board solve minus the same window at 0.25 mm. The window's edges do not lie on the board's 0.25 mm raster, so the two coarse solves see different pixels. Moving the raster origin changes the correction by 9–14 % of L (rms), the fine window itself by 0.5–2.5 %. Snapping the window's edges to the board raster gave, on the same 85 values: median 3.6 → 0.6 %, p90 13.6 → 5.4 %. Tried in an experiment only; not built.
2. **Window that cuts the loop** (`cellquote`). It has no board solve, so nothing shows that the loop closes outside. Its window is a box along the axes: turned by 10° or 45°, 4 of 16 cells, on 2 of 11 boards, changed by a factor 1.5 to 6, at 90° by 1 %. Expected cause, not tested: a turned loop gets a larger box, so the return the smaller box cut off is inside. Two layouts of one placement share the window; two placements do not.
3. **Side of the board** (fast evaluator). `NetGraph.path` prices a via the same to every layer, so with ground on both inner layers the lower layer index wins the tie: the return of a capacitor on the back is measured on the far plane. Mirroring moved 218 of 746 capacitor values by over 1 % on 4-layer boards, 13 of 494 on 2-layer ones.
4. **Cut tracks** (fast evaluator, rails). A path through a pour uses the contacts there are, and the height of the plane is the median of five samples per straight piece; more pieces give other samples.
5. **Order in the file** (fast evaluator). Which pin a capacitor serves depends on the order of the footprints on one board (13 % on one value). Both arms start from one file, so it cancels.

## Nets without a rail loss

The rail loss of the power pass sums the nets its optimizer solves. A net it refuses has no loss and used to count as 0 mW. On the 148 layouts of `rail-place-1`, seed 1: 386 nets solved, 152 not, on 49 of 74 boards; reasons: one pad number used twice (114), overlapping contacts (20), overlapping terminal pads (16), mesh size (2). The overlap test sits on the rounding of coordinates: a shift alone made a 5.4 mW net disappear. In 11 of 145 board pairs a net was missing in one arm only.

## Past verdicts

*Safe*: under every transformation the estimate keeps its sign, moves by less than half its distance to "no effect", and its interval excludes no effect wherever it did before. *Inside the noise*: one transformation breaks this. The rule was fixed before the runs.

| Verdict | Untouched | Range over the transformations | Status |
|---|---|---|---|
| Choice on physics at equal KiCad rank: physics sum (`plx-rank-physics`, seed 0, 80 boards) | −0.239 [−0.50, −0.01] | −0.222 to −0.251, interval below 0 each time | safe |
| Same: worst rail | −11.4 mΩ [−19.8, −5.0] | −11.2 to −11.4 | safe |
| Same: u of capacitors, of cells | −0.063, −0.031 | | undecided before any noise |
| Plane choice (`plane-choice30`, seed 0): physics sum, joint-fixed; route | ×0.448 [0.37, 0.54]; ×0.479 [0.41, 0.55] | 0.443–0.476; 0.474–0.510 | safe; the stored ×0.74 is from an evaluator that scored missing modules differently |
| Feed loss (`rail-place-1`): **total** rail loss, 2 seeds | −16.9 % [−25.7, −9.5] | −17.4 to −16.9 (seed 0's noise carried into both seeds) | safe |
| Feed loss: **typical board**, 2 seeds | −15.0 % [−27.7, −2.3] | −9.5 % [−17.8, −0.7] on nets solved in both arms; seed 0 +1.7 % [−13, +19], seed 1 −19 % [−29, −8] | **inside the noise**: a third of it was missing nets, and the seeds disagree |
| Stage modules against elastic (`stage-vs-elastic`, 10 boards): loop loss, AC copper loss, layout loss | ×0.15 [0.09, 0.29], ×0.35 [0.24, 0.51], ×0.59 [0.41, 0.84] | 0–5 % of the ratio; no board changes order, before or after | safe |
| Same: DC copper loss; switch node | ×0.82 [0.67, 1.07]; ×1.46 [0.93, 2.3] | | undecided before any noise |

Do the arms' track directions differ? By 0.02–0.14 of the track length (share of axis, 45° and other directions) in the pairs measured. Pair noise showed no consistent relation to that difference, but the range is small; with the average bias at 45° it would allow about 1 % on a loop (expected).

## Open questions

- An arm that changes directions on purpose (arcs, 45° against 90°) has not been measured as a pair.
- Feed loss on the typical board needs further seeds, counted on nets solved in both arms.
