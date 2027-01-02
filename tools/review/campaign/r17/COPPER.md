<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# R17 copper edits on shared routed drafts

The question is whether another copper option helps **after** placement and routing. This is a supplementary comparison on the eight R16 `fit` boards in the [paired study](runner.md). It contributes no additional Astra calls, starts or primary placement wins. Both editors see the same saved copper, poses, project rules, declared loads, heat and clamped-charge probes. Each edits its own copy. Neither changes the placement.

## What changed

R17 reproduced each of the 24 earlier width, combined and quiet route inventories on its original parent. Balanced added **eight distinct routes**. This expands the staged menu from 24 to 32. Only the two assigned roles per parent entered the saved-copper comparison. Five balanced edits widened traces alone. Both Logic edits added traces, vias and four pours. Valve 47221 added three traces, ten vias and twenty pours alongside 36 widenings.

The eight parents and sixteen saved edits were all distinct. All 24 passed the independent submission and refill checks. The two seeds per circuit are matched trials on closely related designs. They do not provide eight independent samples of circuit families.

Across eight drafts, the R16 combined copies widened 142 segments and added 18 traces, 21 vias and 103 pours. The R17 balanced copies widened 139 segments and added 7 traces, 13 vias and 28 pours. These are requested primitive counts from staged receipts. The area that remains conductive after refill depends on clearances and connectivity.

## Independent field results

Directions compare each row's edited board against its named baseline. Each cell counts **lower / higher / overlapping / mixed / unavailable** ranges in that order, across eight matched pairs.

| Comparison | Copper loss | Max. drop | Sense magnitude | Copper mutual magnitude | Receiver capacitance |
| --- | --- | --- | --- | --- | --- |
| R16 combined vs fit | 8 / 0 / 0 / 0 / 0 | 8 / 0 / 0 / 0 / 0 | 6 / 1 / 1 / 0 / 0 | 5 / 2 / 1 / 0 / 0 | 1 / 5 / 1 / 1 / 0 |
| R17 balanced vs fit | 8 / 0 / 0 / 0 / 0 | 7 / 0 / 0 / 1 / 0 | 4 / 0 / 1 / 3 / 0 | 1 / 2 / 5 / 0 / 0 | 1 / 3 / 3 / 1 / 0 |
| R17 balanced vs R16 combined | 1 / 7 / 0 / 0 / 0 | 1 / 7 / 0 / 0 / 0 | 2 / 4 / 1 / 1 / 0 | 2 / 3 / 3 / 0 / 0 | 5 / 0 / 2 / 1 / 0 |

Balanced trades away some loss reduction on seven drafts. On five drafts it reduces clamped receiver capacitance relative to combined. Two examples show why comparing each option directly with the parent matters.

* **Light 47221.** Combined reduces copper loss by at least 70% but increases receiver capacitance by at least 257%. Balanced reduces loss by at least 33% and leaves receiver capacitance unresolved against the parent. Against combined, balanced has at least 71% lower receiver capacitance and at least 122% higher loss.
* **Valve 47221.** Balanced reduces loss, maximum drop and sense magnitude against both the parent and combined. PEEC loss spans 6.797–6.811 mW on the parent, 1.219–1.221 mW on combined and 0.844–0.851 mW on balanced. Against combined, all required methods separate by at least 30% on loss and 62% on maximum drop. Receiver capacitance and copper mutual magnitude overlap. Primary rise is at least 10% lower and the separate thermal sensitivity at least 7.4% lower.

A percentage uses the closest interval edges in each required method, then takes the smallest separation across methods, rounded toward zero. A small baseline can yield a large relative change. Review absolute magnitudes and both signed and unsigned transfer quantities. Numerical spread across modeled hypotheses is not a statistical confidence interval.

Light's primary thermal comparison is unavailable on both seeds. Both grids reported heat outside the laminate for all six Light boards. On the other six drafts, combined reduces primary board rise five times with one overlap. Balanced reduces it four times with two overlaps. In the separate area-based contact and deposition sensitivity, balanced gives lower rise than combined on Valve 47221 and higher rise on the other seven drafts. This separate sensitivity cannot remove Light's primary hold.

All edit comparisons use same-study grids. The electrical field pair is 0.2 and 0.15 mm on Light, and 0.3 and 0.2 mm elsewhere. Finite-volume checks use their own shared pairs in mm, 0.1 and 0.065 on Light, 0.132308 and 0.086 on Logic, 0.146154 and 0.095 on Valve, and 0.101538 and 0.066 on Buffer. An identical fit file may have different support in the placement study.

## Portable checks against the independent fields

Twenty-two of the 24 saved comparisons completed locally. On Valve 47221, the two comparisons against fit held because the portable charge solver could not resolve the signs for the reference, receiver and exterior. The direct sibling screen has its own common discretization. It completed on those two saved edits and found overlapping receiver capacitance, consistent with the independent result. Neither parent comparison receives local agreement credit.

* All **eight direct sibling comparisons** agree on the loss and maximum-drop directions across the portable and independent models. The portable and independent copper-only mutual-inductance checks also agree on five separated and three overlapping results.
* The portable receiver check agrees with the independent result on five decreases and one overlap. On Valve 19531 the portable result is higher and the independent ranges overlap. On Buffer 47221 the local ranges overlap and the independent panel methods disagree.
* With ideal component closures included, portable pickup magnitude on balanced decreases relative to combined on three drafts, increases on three and overlaps on two. This voltage estimate addresses a different question from copper-only mutual inductance.
* Six parent drafts had two-land warning coverage. Balanced preserves the existing flagged references on all six. Combined adds warnings on both Light seeds, Valve 47221 and Buffer 19531. Balanced has fewer warnings than combined on these four and the same count on the other two. Both Logic seeds lack coverage. These are geometry-based assembly checks, without measured soldering outcomes.
* The local thermal checks retained the first two numerical samples when further refinement could not produce a denser grid. No comparison assumes three distinct thermal grids.

The export folder contains an offline `index.html`, a comparison matrix and eight vector and raster plates. `copper-trials.csv` records 16 assignments and timings. `copper-local.csv` preserves 24 direct paired screens including holds, local pickup and land flags. `copper-fields.csv` records all 360 comparisons, including the matched method ranges, sign-sensitive columns and file identities. `copper-directions.csv` contains the 216 displayed cells with the percentage separation used on the plates. The three comparisons per seed reuse the same physical files.

## Assignments

Use all four circuits and both seeds, 19531 and 47221. Require the fit board to be measured, intact and free of reported errors and opens. Select exactly the named role for each release. Keep any missing option, failed check or alias visible. Do not substitute the most favorable surviving variant.

| Release | Trial | Wheel SHA-256 |
| --- | --- | --- |
| R16, 0.14.1 | `combined` | `852113352a4ce9f08fff27922d3009ef904e152e820187b6eb98474d0dc9fb0c` |
| R17, 0.15.0 | `balanced` | `32850f7fe7bbb277a9541782d6cefa2a14af44b00438115a30cc64008755a205` |

Combined widens traces and adds copper features. Balanced ranks candidate widenings using measured segment loss per copper area and distance to a declared receiver. It tests up to three edits, evaluates the joint copper overlay and checks loaded nets again. The forecast must reduce total loss without increasing maximum drop. Covered two-land checks and fewer new assembly warnings take precedence over the projected loss and drop ratios. This is a candidate generator. It does not optimize the independent field grades or certify a board.

Run [copper17.py](copper17.py) from an environment with both frozen wheels under `ROOT/copper/wheels`, the shared routed run archive under `ROOT/runner` and the frozen independent plan under `ROOT/grade/plan`. The Python environment must have the wheel dependencies available. Use a new output tree and one local worker. The explicit selection occurs before the saved-board screens and independent scores.

```sh
for board in light logic valve buffer
do
    for seed in 19531 47221
    do
        python copper17.py "$ROOT" stage "$board" "$seed" --cad "$KICAD_CLI"
    done
    python copper17.py "$ROOT" register "$board"
done
```

The helper runs `--assist --stage batch --pitch auto --refine` with the routed board, loads, checks and [matching sources](sources17.json). A replay of the saved report under another Python hash seed reproduced all 56 dry copies, rule files, receipts and manifests byte for byte. This tests serialization and staging from the same report. KiCad CLI 10.0.9 refills and saves only the selected copy and runs DRC again. The helper checks the saved route inventory and placement. KiCad reported a missing API schema on startup. Both DRC commands returned success and produced JSON. Native library and artwork warnings still need human review.

The private slate covers one fit parent and at most two distinct edits per seed. Route receipts compare tracks, vias and zone definitions independent of UUID and serialization order on the same parent. An identical proposal has no additional vote. The original rollup for all four slates has SHA-256 `f45baa2dbcf8776edbb1f14367f1226a0eaf6142e21ce65bfaf6503f6f8f732c`. Its absolute paths are private. A relocated replay can recreate the physical checks but has a different manifest digest.

## Checks on saved copper

```sh
for board in light logic valve buffer
do
    for seed in 19531 47221
    do
        python copper17.py "$ROOT" screen "$board" "$seed"
        python copper17.py "$ROOT" sibling "$board" "$seed"
    done
done
```

Each release uses `--tradeoffs --before` on the actual saved child against its parent with a bound route receipt, an editor refill record, the original inputs and pitch refinement. The sibling comparison runs directly on both saved children with 0.15.0 and a common pitch plan. No child is described as the source of its sibling. A local screen is conditional and distinct from the independent field decision.

KiCad's full warning log included one excluded back-layer text item in each saved Valve copy. The original board, dry copy and refilled child have identical text blocks. After excluding that pre-existing item, every saved copy has the same warning count as its draft. This native count is separate from the portable land-balance warnings.

The independent grader consumes the registered slates as separate `edit-BOARD` studies. A positive direction requires full separated ranges on matching support for every required method. Loss, drop and sense need PEEC and four finite-volume checks. The clamped-charge comparison requires two panel treatments, with both directions for receiver capacitance. Copper mutual inductance excludes ideal component closures. The portable pickup estimate includes closures and has different units. The separate thermal sensitivity retains its own contact and deposition assumptions. It cannot convert an unsupported primary rise into an award.

After both sets of checks, use the campaign scripts with the original path-bound archive. The analysis reads signed packets and checks artifacts and supports. The renderer uses the existing native gallery, librsvg and Cairo. `OUTPUT` must be a fresh directory, and `EXPORTS` is the parent of the `edit-BOARD` gallery directories.

```sh
python test_copper17.py
python copper_results17.py "$ROOT" "$OUTPUT"
python copper_visual17.py "$EXPORTS" "$OUTPUT"
```
