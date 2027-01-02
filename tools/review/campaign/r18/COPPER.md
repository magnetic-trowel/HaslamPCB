<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Copper edits on the R18 routed layouts

R17 and R18 start from the same [routed draft](runner.md) for each circuit and seed. Each release revises that draft and tries two copper edits with the revised placement fixed.

| Branch | Routed parent | Combined edit | Balanced edit |
| --- | --- | --- | --- |
| R17 · 0.15.2 | `hybrid` | `r17combined` | `r17balanced` |
| R18 · 0.16.0 | `capacity2` | `r18combined` | `r18balanced` |

An edit against its own parent isolates copper changes. Comparing branches includes **both** layout revision and copper editing. Two seeds per circuit give eight related comparisons across four circuit families. These edits add no author calls or placement wins.

## Independent field results

**All 28 distinct edits reduced copper loss, maximum drop, current concentration and drive inductance against their own revised parents.** On all 14 distinct parents, balanced reduced clamped receiver capacitance relative to combined and increased copper loss. Balanced also reduced sense magnitude in 11 of the 14 comparisons. The remaining three overlapped. An edit with lower capacitance than its sibling can still increase it relative to the parent.

| Compared with own parent | Lower | Higher | Overlap | Mixed |
| --- | ---: | ---: | ---: | ---: |
| Sense magnitude | 14 | 13 | 0 | 1 |
| Copper mutual magnitude | 12 | 10 | 6 | 0 |
| Receiver capacitance | 9 | 16 | 1 | 2 |
| Temperature rise | 11 | 0 | 17 | 0 |

Across releases, each edit role gave R18 lower receiver capacitance on four starts, higher on two and identical copper on two. For copper loss each role was lower on two starts, higher on two and identical on two. The two remaining comparisons were mixed for combined. For balanced one was mixed and one overlapped.

On **Codec 62057**, the R18 combined edit cut loss by at least 43% against its own revision and raised receiver capacitance by at least 14%. Against R17 combined it gave at least 36% higher loss and 87% lower receiver capacitance. The PEEC loss ranges were 14.478–14.793 µW for R18 and 10.416–10.641 µW for R17. The displayed charge model gave 10.827–10.984 fF and 92.642–94.244 fF respectively. The large difference across releases includes the change of starting route.

| Circuit | Field pitches, mm | Finite-volume pitches, mm |
| --- | --- | --- |
| Lamps | 0.3, 0.2 | 0.14, 0.091 |
| Digit | 0.2, 0.25 | 0.187692, 0.122 |
| Preamp | 0.3, 0.2 | 0.169231, 0.11 |
| Codec | 0.175, 0.15 | 0.106154, 0.069 |

## Saved designs

All 16 revision runs produced combined and balanced edits. Direct staging and replay agreed on **63 dry variants**, including 16 quiet options and 15 width options. Only the R17 revision of Lamps 62057 lacked a separate width-only option. The 32 assigned edits kept the parent poses and matching project rules through local refill and saved-file checks. Existing library and silkscreen warnings remained. Each saved edit had the same warning counts by category as its parent. The independent native and refill checks admitted all 56 submitted labels.

The 56 labels correspond to **50 distinct physical designs** from eight original fits, 14 revised parents and 28 edited boards. On both Digit and Lamps at seed 25117, the two revisions matched. Their combined edits matched each other, and so did their balanced edits. These two menus have four distinct choices. The other six menus have seven. The assessor retains the duplicate labels for comparison, records the match as `same` and gives neither branch a win for it.

| Edited branch | Segments widened | Added traces | Vias | Pour requests |
| --- | ---: | ---: | ---: | ---: |
| R17 combined | 114 | 17 | 57 | 72 |
| R17 balanced | 93 | 7 | 114 | 43 |
| R18 combined | 98 | 18 | 59 | 67 |
| R18 balanced | 86 | 11 | 123 | 45 |

These are primitive counts from eight assigned trials per row. Physical aliases appear under both assigned branches. Clearances and connectivity determine the copper remaining after refill.

## How to read the measurements

[The assessor](copper_results18.py) joins each submitted label to its saved file, native decision, field study and heat receipts. A lower or higher verdict requires separated intervals on common grids in every required method. Copper loss, maximum drop and sense magnitude require PEEC plus four finite-volume checks. Receiver capacitance needs both charge models in both directions. Copper mutual inductance excludes ideal component closures. The secondary thermal result separately tests contact and deposition sensitivity. The label `mixed` includes one method finding overlap while another separates. Bounds describe numerical and modeling sensitivity. Percentages use the smallest gap between interval edges across required methods, relative to the corresponding starting edge and rounded down.

[The figures](copper_visual18.py) show each saved choice beside the alternatives from that seed. The four main columns compare the edits with their own revisions. The rows below them give the absolute ranges for the fit and both revisions. `copper-trials.csv` lists assigned cases, route and artifact identifiers, native decisions, warning counts and edit counts. `copper-fields.csv` includes all four own-parent contrasts, two across branches, two between siblings and four against the original fit. `copper-directions.csv` supplies the displayed comparisons.

## Registration and prospective screening

[The staging script](copper18.py) checks the original drawing, sidecars, planner version, declared loads and checks, charge sources and common ancestry. It stages the complete menu from `--assist --stage batch --pitch auto --refine` with those inputs. A second pass with a different Python hash seed stages all variants from the saved report. The script compares reports, receipts and dry files byte for byte. KiCad CLI 10.0.9 refills and saves each candidate separately. A second design-rule check reads those saved bytes. The route inventory, pose hash and project rules must survive. Missing or held roles stay in the ledger.

[The portfolio driver](portfolio18.py) runs once per starting draft before the assessment reads any independent field result. It checks the independent native decisions and refill receipts first. It merges equivalent choices only when design, placement, project rules, drilled copper and via geometry match. The original `fit` comes first when eligible. The solver can choose another descriptive baseline. The blank design, operating inputs, 0.5 mm request, thermal hypotheses and clamped charge sources are shared. R18 runs `--portfolio portfolio.json --tradeoffs --refine --charge charge.json`, followed by `--report report.json --handoff`. The verification axes are `dc_uW`, `drive_copper_nH/transient`, `copper_partial_pH/transient` and `board_K`. A held screen supplies no inspection queue. The seal binds the input files, alias map, report, handoff and run records. Portfolio selection remains separate from this copper comparison. A verification label can identify which provisional leaders disappeared when a check failed. For instance, Preamp 25117 retained the same board-temperature intervals on replay, but coupling polarity changes and missing pickup support blocked all leaders on the finer pass. Digit 25117 lost its separated pickup leader even though its heat and loss leaders stayed the same. Both handoffs omitted the inspection queue.

## Frozen handoffs

The eight **0.16.0** reviews produced four inspection queues. Three were held during verification. On Preamp 62057 the screen completed, then the handoff stopped with exit code 2. The queue code expected a pair of endpoints for a scalar value. The original failed handoff remains in this record. A later software fix cannot add a queue to this prospective test.

| Circuit | Seed | Distinct choices | Screen time, s | Peak MiB | Handoff |
| --- | ---: | ---: | ---: | ---: | --- |
| Lamps | 25117 | 4 | 105.49 | 495.6 | Held, refined pickup missing |
| Lamps | 62057 | 7 | 105.49 | 538.4 | Queue |
| Digit | 25117 | 4 | 315.36 | 599.2 | Held, pickup lead unresolved |
| Digit | 62057 | 7 | 480.63 | 581.9 | Queue |
| Preamp | 25117 | 7 | 429.64 | 706.8 | Held, refined coupling support |
| Preamp | 62057 | 7 | 449.24 | 719.1 | Handoff failed |
| Codec | 25117 | 7 | 325.87 | 727.6 | Queue |
| Codec | 62057 | 7 | 290.04 | 780.8 | Queue |

The times and peak resident sizes cover the portfolio command only. Up to four single-threaded reviews ran concurrently. A second request for the active Lamps 62057 report stopped at exclusive file creation before invoking another solver. The original process completed normally. No layouts were replaced or removed.

## Replay with the archived campaign

Use the enrolled inputs and original run directory for the evidence audit. Set `ROOT` to the R18 campaign directory, `KICAD_CLI` to the absolute CLI path, `EXPORTS` to the folder containing the exported `edit-*` studies and `OUTPUT` to a fresh output folder. The numerical environment needs the wheel dependencies and GNU time. Figure generation also uses librsvg, Cairo, DejaVu Sans and the native gallery renderer. Run from this script directory.

```sh
python test_copper18.py
for b in lamps digit preamp codec
do
  for s in 25117 62057
  do
    python copper18.py "$ROOT" stage "$b" "$s" --cad "$KICAD_CLI"
  done
  python copper18.py "$ROOT" register "$b"
done
# Use the independent referee's native packets for each registered edit study.
for b in lamps digit preamp codec
do
  for s in 25117 62057
  do
    python portfolio18.py "$ROOT" "$b" "$s"
  done
done
# Use the complete independent study packets after every portfolio has been sealed.
python copper_results18.py "$ROOT" "$OUTPUT"
python copper_visual18.py "$EXPORTS" "$OUTPUT"
```

The archived registration and prospective seal include paths and run timings. The verifier pins those original records. A new run produces its own records and needs a separate binding.

| Artifact | SHA-256 |
| --- | --- |
| 0.15.2 wheel | `f5be8d7a8b0620eb5521f0f10751e6f6400e03a8416037848a87cddb383d5ef1` |
| 0.16.0 wheel | `8c3714b5a5dc2f9310218e060a5ad2142283f51430fce04e71d10c87bfd10d98` |
| Independent plan | `352d855ff43be4309f858dd33e69c999cd9982fb4820f01dfd914b1f927b055a` |
| Four registrations | `e98aad885464027873ee9f67094c4cae790a77c3af8eaf25e8385ecca379f194` |
| Eight portfolio seals | `63d3de3498688f5e472a87614180de1dbd4cc2ba89fffb0111e08c72faf50ad3` |
