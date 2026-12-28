# Copper assistance after placement

Following the public recommendation raised the number of joint layouts beating the human on both DC measures from **3 to 17 of 18**. On the 11 eligible starts with fresh routes on both sides this rose from 2 to 10. Stock placement improved from 4 to 15 overall and 2 to 8 on that subset.

Raw uses the archived ordinary placement request. Stock starts at unchanged poses. Joint uses the first settled placement proposed for that same request. Each of seven circuits had three seeds and one repeated human reference. We kept every attempt in the panel.

| Layout | Lower probe loss | Lower worst drop | Both | Both with no worse rail | Eligible vs human |
|---|---:|---:|---:|---:|---:|
| Raw ordinary route | 2 | 1 | 1 | 0 | 5/21 |
| Stock | 5 | 4 | 4 | 1 | 18/21 |
| Stock plus first clean trial | 16 | 16 | 16 | 12 | 18/21 |
| Stock plus public choice | 15 | 15 | 15 | 12 | 18/21 |
| Joint | 5 | 3 | 3 | 0 | 18/21 |
| Joint plus first clean trial or public choice | 18 | 17 | 17 | 14 | 18/21 |

Lower requires disjoint sample ranges on 0.50 and 0.25 mm meshes. Loss sums the specified terminal probes. Drop takes the maximum over loaded rails. The stricter column also checks each rail for regressions in either measure. The ranges indicate sensitivity and do not bound error.

| Split | Eligible | Stock wins on both, before → after | Joint wins on both, before → after |
|---|---:|---:|---:|
| Development | 10/10 | 2 → 9 | 2 → 10 |
| New seed | 5/5 | 2 → 3 | 1 → 4 |
| New families | 3/6 | 0 → 3 | 0 → 3 |

Only MT3608 contributed eligible comparisons from new families. These data give little evidence about generalization beyond the panel.

## What the user would see

All 42 edits passed native checks and preserved terminals and staged conductors through refill. Both DC measures improved on all 41 independently resolved pairs. The [portfolio selector](../../../haslam/src/haslam/review/trade.py) accepted 41 edits, including the independently unresolved case. All 23 accepted switching edits grew compact copper area and plate-capacitance estimates. New land-balance warnings appeared on 30 of 35 edits with complete coverage.

The sole public rollback was stock LM2596 seed 569. One of 269 zones lacked saved copper after refill. Its 0.140 mm span was below its own 0.25 mm minimum thickness. The reviewer withheld the edit despite an independent probe reduction from 83.30 to 5.28 mW.

## Second option, tested after the first study

The follow-up client `51743d6a3e94` reissued every request. The [public driver](../review_trials.py) selected the same two IDs on all 42 starts. We reused the checked first board, staged the second from the original parent and compared all eligible boards. The first study remains unchanged.

The second trial passed native checks on all 42 starts. It lowered loss relative to its parent in 41/41 resolved comparisons and improved both DC measures in 34/41. The card recommended it once, recovering the LM2596 rollback. It also offered it as a trade-off 34 times. The other seven first trials had no covered penalty to remove.

All 34 offered alternatives avoided every tracked increase in switch area, plate estimate and new land warnings. None showed only partial relief. Across the same 28 eligible human comparisons, defaults won both DC measures 27 times and alternatives 13 times. The fine bypass-loop area estimate still rose from the parent in 25/34 alternatives.

For the joint TPS5430 at seed 211, the simulated human reference was 7.73 mW and 7.03 mV. The first edit achieved 3.14 mW and 3.99 mV but introduced C1 and D1 imbalance warnings. The alternative cleared both warnings and switch growth while retaining 4.87 mW and 5.43 mV. For the joint LM2596 at seed 569, the first edit lowered loss from the human's 14.07 to 11.80 mW but raised drop from 7.11 to 8.11 mV. Its alternative cost 49.03 mW and 42.89 mV.

## Coverage and limits

- Fifteen raw routes failed native checks. Two body overlaps on the TPS565201 human board also prevent human comparison across its three seeds.
- Stock TPS565201 seed 569 and both its children have unresolved GND overlap. The saved-board reader saw tangent pad/via contacts. DSN contours introduced 0.16–0.50 nm gaps at six contacts. Some gaps fell between the union and mesh labeling tolerances. Preserve the exclusions pending a consistent contact model and terminal tests.
- The [cold checker](cold8.py) uses independent KiCad refill, DRC, mechanical checks and DSN extraction. Both readers share the sheet method. Across 80 comparable first-edit samples after refill, maximum relative discrepancies were 0.170% for loss and 0.283% for drop. Provisional loss estimates missed by up to 10.13%. The selector saw no specialist field or hardware results.

## Reproduction and timing

[finish8.py](finish8.py) reproduces the first frozen ordinary panel `d56705d6619b`, seeds 211, 347 and 569. Stock used 18 new routes, two projections and one archive. Joint used 15 new routes and six archives. The installed client `79b36169dc68` ran under isolated Python without KiCad or new model calls, using fixed loads, [contact assumptions](editor8.py), compact and protected nets. Only resolved `--next` cards permitted staging.

Median first-pass client wall time was 21.34 s including portfolio comparison. Reading the saved card took 0.35 s. Independent checks took 32.36 s median. The separate follow-up used 22.85 s median client time including regeneration, staging the second edit and comparing all three boards. Measurements include shared machine load.
