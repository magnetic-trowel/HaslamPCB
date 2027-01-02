<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# R19 copper choices on the saved routes

**All 40 edits lowered simulated copper loss and peak current density against their own routes.** For the 20 combined edits, the median loss reduction spanned 86.6–87.2%. For the 20 balanced edits it spanned 29.7–36.8%. These are medians of the two interval endpoints over related routes on four circuits. They do not predict results on a new board.

**Lower loss did not guarantee a better sensing path.** All 14 Bridge edits reduced loss. Twelve increased the magnitude across U1.6 and J4.1, one reduced it and the methods disagreed on the last. For seed 29021 the shared fit measured 111.95–112.36 µV in PEEC. Combined raised that to 120.51–120.68 µV and balanced to 116.28–116.59 µV. All four finite-volume checks agreed on both increases.

### What each edit changed

Each row below compares all 40 edits with their own unedited routes. The denominator includes any missing support. Seven PFET layouts lacked primary thermal coverage because the 0.300 mm mesh located heat outside the laminate. The separate heat check never replaces the primary result.

| Metric | Lower | Higher | Overlap | Mixed | Missing |
| --- | ---: | ---: | ---: | ---: | ---: |
| Copper loss | 40 | 0 | 0 | 0 | 0 |
| Maximum drop | 38 | 0 | 2 | 0 | 0 |
| Sense magnitude | 25 | 12 | 0 | 3 | 0 |
| Peak current density | 40 | 0 | 0 | 0 | 0 |
| Drive inductance | 39 | 0 | 1 | 0 | 0 |
| Copper mutual magnitude | 21 | 5 | 14 | 0 | 0 |
| Clamped receiver capacitance | 2 | 28 | 8 | 2 | 0 |
| Board temperature rise | 29 | 0 | 4 | 0 | 7 |
| Heat sensitivity | 28 | 0 | 12 | 0 | 0 |

Comparing siblings on the same route, balanced had higher loss on all 20 but lower receiver capacitance on 18. The ranges overlapped on Dimmer 29021. On the R17 revision of Bridge 65413, combined reduced the displayed charge-model estimate from 0.7317–0.7319 fF to 0.6973–0.6976 fF. Balanced raised it to 0.8358–0.8437 fF. This was the only combined edit to lower receiver capacitance against its parent.

## Does the starting route still matter?

Four starts supplied both a literal Astra retry and an R18 revision from the same fit. They were PFET 65413, both Sensors starts and Bridge 65413. Below, each direction compares **R18 with Astra** under the same editing opportunity. The editor can choose different tracks, pours and vias on different routes.

| Copper loss | R18 lower | R18 higher | Overlap | Mixed |
| --- | ---: | ---: | ---: | ---: |
| Original vs original | 2 | 1 | 1 | 0 |
| Combined vs combined | 1 | 1 | 1 | 1 |
| Balanced vs balanced | 0 | 0 | 2 | 2 |

On Sensors 29021 the R18 route had lower loss before edits. Applying combined to both routes gave Astra the lower loss. Across the four combined comparisons R18 had lower clamped receiver capacitance three times, with one mixed result. R18 also had higher sense magnitude three times, with one overlap. These observations do not establish a general preference for either parent family.

## What an expanded menu changes

R19 had a single separated loss leader on three of eight starts. On both primary Dimmer starts this was the Astra retry with combined edits. On Bridge 29021 it was the R18 revision with combined edits. No single generated drawing separated from all its rivals on the other five starts. On Sensors 65413 the original human board had lower loss than every eligible generated choice.

Expanding the R18 menu reduced the best loss intervals across all five methods on Sensors 29021. The other shared starts had three overlaps and two mixed decisions. On Dimmer the R18 menu was empty. The larger R19 set contains the whole R18 menu, so a comparison of their best available ranges measures the added opportunity. The portable inspection order is a separate test.

The best generated ranges had lower loss than the published original for both PFET starts and Sensors 29021. On Sensors 65413 they had higher loss. These are four paired starts on two circuits. The other two published designs failed the mechanical check. Compared with the literal retry alone, R19 had lower loss on all six available starts. With the two matched edits included on the retry side, the R19 menu was lower twice, mixed once, overlapping once and identical twice.

## Which boards enter the comparison?

Each [source run](runner.md) supplies four possible parents. We apply the same frozen 0.16.0 editor to every eligible parent, including the literal Astra retry. Only the registered combined and balanced edits advance. Each edit uses a separate copy and keeps its parent's component poses, project and rule files. Copper generation itself makes no model calls.

| Family | Original route | Combined | Balanced |
| --- | --- | --- | --- |
| Shared fit | `fit` | `fitcombined` | `fitbalanced` |
| Literal Astra retry | `retry` | `retrycombined` | `retrybalanced` |
| R17 revision | `hybrid` | `hybridcombined` | `hybridbalanced` |
| R18 revision | `capacity2` | `capacity2combined` | `capacity2balanced` |

Each of four circuits has two starts. Six literal Astra retries received the shared fitted drawing and diagnostics. They measure an assisted revision. Each group uses the circuit's declared terminals. On Dimmer the frozen fitter returned no candidate for either seed. The two literal retries began from a blank board, and the deterministic revisions had no routed parent. Any later recovery test is separate. The human reference repeats across the two seeds of its circuit. Each start compares 12 related alternatives. An unavailable or held parent retains its three assignment rows. We never substitute a candidate from another family.

Twenty of 32 parent slots supplied strict saved routes. The fit, Astra retry and R18 revision each supplied six. The R17 revision supplied two on Bridge. Of the 12 unavailable parent slots, six lacked a candidate, four lacked a measured fit and two literal retries failed placement DRC. All 20 eligible parents produced both assigned edits. The 60 saved layouts are physically distinct. Each edit retained its parent's native warning counts and categories. The saved edits had 5–125 warnings each. A clean connectivity check can coexist with silkscreen or library warnings.

| Role across 20 routes | Width changes | Added tracks | Added vias | Pours | Width only |
| --- | ---: | ---: | ---: | ---: | ---: |
| Combined | 248 | 42 | 65 | 246 | 0 |
| Balanced | 242 | 7 | 5 | 19 | 12 |

The counts describe the operations in the edit receipts. Refilling determines the effective copper. All seven Bridge and both primary Dimmer balanced edits changed widths only.

All four published originals passed the native submitted and refill DRC. Refilling changed small areas of copper, so the comparison uses the original fill. The mechanical check left PFET and Sensors eligible. On Dimmer it flagged the projected U1/C4 bodies. On Bridge it flagged C6/R7, U2/C13 and R1/C5. The latter two circuits have no paired human result. The images keep those originals visible for context.

## What the measurements cover

The [terminal declarations](terminals19.json) specify the current paths, drive loops, slew rates, sense terminals and heat sources. The [charge declarations](sources19.json) give the source, clamped receiver and reference. The rows use different operating cases. Compare layouts on the same circuit and seed.

| Circuit | Imposed currents | Sense pair | Charge probe | Device heat |
| --- | --- | --- | --- | --- |
| PFET | 0.8 A | J1.1 to Q1.2 | D1 anode to J1 pin 2 | Q1 36 mW |
| Sensors | 8 and 13 mA | J3.5 to J1.6 | VCC to J1 pin 1 | R1 and R2 2 mW each |
| Dimmer | 1.15 A and 8 mA | U1.1 to J1.2 | LED_PWM to TIMING | Q1 45 mW, U1 90 mW |
| Bridge | 0.37 and 0.06 A | U1.6 to J4.1 | LOUT1 to LIN | U1 440 mW, U2 150 mW |

## Reading the gallery

Open `r19/copper/index.html` in the exports. The first figure identifies leaders on each objective and compares the expanded menu with the human reference. The second compares both edits against their own parent and against each other. Each start has two sheets. The four-column loss sheet shows the human original, literal Astra retry, R18 menu and R19 menu. R18 admits the shared fit plus the R18 revision and its two edits. R19 expands this to all four families. The full matrix shows every assignment. C and B denote combined and balanced. The leader list compares generated boards only. Human comparisons use the original saved fill. The board views emphasize the outer faces. Use the underlying measurements for the four-layer Sensors board.

**One drawing.** A loss leader must separate from every distinct rival in the partial element equivalent circuit (PEEC) model and the four finite-volume checks. When unresolved, the loss sheet labels an example using the first eligible combined role in fixed menu order, or the first eligible option. A sole drawing gets no win. Identical physical alternatives share credit once.

**A whole menu.** The comparison takes each method's minimum lower and minimum upper bound over all eligible choices. Different drawings can supply those bounds. A lower or higher decision requires strict separation across all required methods on matched grids. Overlap, method disagreement, incomplete support and no eligible pair remain distinct. Since R19 includes R18, a lower opportunity bound measures the value of additional choices. It gives no credit for predicting which one to inspect.

The displayed ranges use the named model in `copper-fields.csv`. A direction requires all specified models. “Mixed” includes method disagreements such as separation on one method with overlap on another. For the relative loss change, each method pairs its own after and before intervals. The low end uses the smallest after loss divided by the largest before loss. The high end uses the largest after loss divided by the smallest before loss. Subtract one and multiply by 100, then take the span across all five methods. Negative percentages mean reduced loss. The calculation omits missing pairs and nonpositive baseline bounds.

Sense voltage and mutual inductance use magnitudes. Copper mutual excludes ideal component closures. The clamped receiver comparison requires two charge models and both directions. A separate heat sensitivity tests contact and deposition assumptions. All results describe simulations under these loads. The ranges reflect grid and model sensitivity.

## Recheck the exported results

[The CSV checker](copper_readback19.py) needs only Python and the four base tables. It reconstructs every reported individual leader, pair and menu decision from the published intervals. It verifies the repeated identities, coverage, units, eligibility and relative loss bounds. The archive is needed to authenticate those intervals against the solver packets.

```sh
# OUTPUT contains the exported copper tables.
python copper_readback19.py "$OUTPUT"
python copper_readback19.py "$OUTPUT/recovery" --recovery
# Write a fresh copy for byte comparison with copper-matched.csv.
python copper_readback19.py "$OUTPUT" --matched "$OUTPUT/recomputed.csv"
```

The fifth table `copper-matched.csv` compares the same edit role across all six pairings of parent families. Each comparison requires the same fit file and the same seed. An eligible side can remain visible when the other side is missing. Without both sides the row records no pair. The 2,160 same-role decisions agreed with direct comparisons on the original solver receipts. Recomputing this table from the exported CSVs yielded the same bytes.

## Evidence and replay

[The primary gate](copper_gates19.py) verifies ordinary submitted and refilled drawings before [the copper editor](copper19.py) runs. Direct staging uses `--assist --stage batch --pitch auto --refine` with each parent's checks, loads and common charge probes. A second pass uses `--report batch/report.json --variant all --stage repeat`. The Python hash seed changes from 7 to 41. The dry receipts, routes, files and reports must agree. All 80 dry proposals matched on replay, including the width and quiet alternatives that did not advance.

The recorded editor wall times per primary parent had medians of 46.9 seconds to generate the menu and 5.5 seconds to replay it. The corresponding ranges were 10.54–110.45 and 2.04–15.52 seconds. These observations include shared host contention. The timing excludes KiCad and the referee. KiCad CLI 10.0.9 refills and saves the assigned edits. Another native check then reads those files. The independent referee verifies and scores the submitted copper.

[The menu builder](portfolio19.py) uses the signed native gates for eligibility. It checks project rules, design, placement, vias and drilled copper for equivalent choices. Preference goes to eligible parents, starting with the fit, before any duplicate edit. All labels remain registered. The separate selector receives only eligible unique saved designs with the shared blank, loads, heat, checks and charge sources. Its inputs are bound by hash before these independent results are read.

[The assessor](copper_results19.py) verifies the complete registrations, prepared menus and independent study receipts. The four base CSVs list assignment outcomes, pairwise ranges, individual leaders and menu comparisons. The fields table reads “after compared with before”. Both the menus and same-role tables read “left compared with right”. In the menus table, `Astra` means the literal retry alone and `retry` includes the retry’s two copper alternatives. [The renderer](copper_visual19.py) verifies the corresponding native gallery artifacts.

Use the registered campaign archive and original paths. Set `ROOT` to its R19 folder, `KICAD_CLI` to the absolute CLI path, `EXPORTS` to the R19 export folder containing `edit-*`, and `OUTPUT` to a new folder. Use the verifier environment for the primary-gate step and the release dependencies for the other scripts. Store the pinned wheel under `$ROOT/copper/wheels`. The renderer needs librsvg, Cairo and DejaVu Sans.

```sh
python test_copper19.py
python copper_gates19.py "$ROOT"
for b in pfet sensors dimmer bridge
do
  for s in 29021 65413
  do
    for p in fit retry hybrid capacity2
    do
      python copper19.py "$ROOT" stage "$b" "$s" "$p" --cad "$KICAD_CLI"
    done
  done
  python copper19.py "$ROOT" register "$b"
done
# Use the independent edit studies' native packets before preparing menus.
for b in pfet sensors dimmer bridge
do
  for s in 29021 65413
  do
    python portfolio19.py "$ROOT" "$b" "$s"
  done
done
# Use the complete referee evidence for readback.
python copper_results19.py "$ROOT" "$OUTPUT"
python copper_readback19.py "$OUTPUT" --matched "$OUTPUT/copper-matched.csv"
python copper_visual19.py "$EXPORTS" "$OUTPUT"
```

The audit pins the original registration and prepared inputs. New runs need their own hashes.

| Artifact | SHA-256 |
| --- | --- |
| Edit wheel | `8c3714b5a5dc2f9310218e060a5ad2142283f51430fce04e71d10c87bfd10d98` |
| Joint field plan | `7c3835d237acc9101bd21d33a1b6c3ed1253f2ec2360f7b2b32aeed27482f92b` |
| Registrations | `9035a926e5d2fdb99c30177c330f11bf08472fb6ed2832c297a72112f15dbabe` |
| Menu bindings | `122f1b9b890b6355878930abd22e0187b0581d630b9873e3c6bb7633608174e1` |

## Separate Dimmer recovery

The diagnostic starts from a new fit produced by 0.17.1 on the two archived first drawings. The recovery runner generated new literal retries and reran the R18 revision from each recovered fit. The R17 revision was unassigned. The recovered 29021 retry failed placement checks. The five saved parents generated ten edits using the same 0.16.0 editor as the primary study. All primary timings and counts exclude this diagnostic. Its results stay under `r19/copper/recovery`.

All ten edits reduced loss, maximum drop, current concentration, drive inductance and both measures of board temperature rise against their own parent. All ten raised clamped receiver capacitance. Balanced reduced that increase relative to combined on each of the five routes, at higher loss. Seed 29021 had no separated loss leader. On 65413 the R18 revision with the combined edit led at 4.367–4.404 mW in PEEC. Its copper mutual magnitude was 6,862–6,869 pH, versus 0.59–4.47 pH for the recovered literal retry. These comparisons do not change the primary results. The original remains mechanically held. All five balanced recovery edits changed widths only.

After the independent recovery parent study, use [the recovery wrapper](recovery_copper19.py) to record the separate assignments. Use the native receipts from `independent-recovery-edit-dimmer` for menu preparation and its complete numerical receipts for [the separate readback](recovery_results19.py).

```sh
for s in 29021 65413
do
  for p in fit retry hybrid capacity2
  do
    python recovery_copper19.py "$ROOT" stage "$s" "$p" --cad "$KICAD_CLI"
  done
done
python recovery_copper19.py "$ROOT" register
# After the independent joint native pass.
for s in 29021 65413
do
  python recovery_copper19.py "$ROOT" prepare "$s"
done
# After the separate study completes.
python recovery_results19.py "$ROOT" "$EXPORTS" "$OUTPUT/recovery"
```

| Supplemental artifact | SHA-256 |
| --- | --- |
| Recovery registration | `b989e2ad2f18e16ff436fc34ac6b16b9b4a340e3e6f239ad176e7dc34c3db58d` |
| Recovery bindings | `0b1a7fa79ce2c6492ee3e691875be01063156288c9778c387891ef78e1081f21` |
