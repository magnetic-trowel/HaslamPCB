<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Experiment width-beyond-class-af

sprint on sprint-frontier.txt: 'control bridge single dfbd333 fr37b1a8b' against itself at 71daa02 (rf15:width_role_floor=1.5; rf2:width_role_floor=2); control runs of control-w48 reused

Generated 2026-11-30T04:00:09+00:00. Boards with results: 53 / 53; prepare failed: 0. Harness dfbd333 (prepare, human scoring), haslam dfbd333 (physics), KiCad 10.0.7. Evaluators: DRC `7577aea9d70e`, physics `3814c9157282`.

Methods:

- **control bridge single dfbd333 fr37b1a8b** `288a499c28d9` : command, {"timeout_s": "3600", "timeout_scale": "sqrt-fp40", "timeout_cap_s": "57600"}; haslam [dfbd333](https://github.com/magnetic-trowel/HaslamPCB/commit/dfbd333e1d8ec648936555ef3c40ffce5656a0f2); harness [dfbd333](https://github.com/magnetic-trowel/HaslamPCB/commit/dfbd333e1d8ec648936555ef3c40ffce5656a0f2)
- **width-beyond-class-a-rf15 bridge 71daa02 --set width_role_floor=1.5** `a98dfe69a6d8` : command, {"timeout_s": "3600", "timeout_scale": "sqrt-fp40", "timeout_cap_s": "57600"}; haslam [71daa02](https://github.com/magnetic-trowel/HaslamPCB/commit/71daa025eb05d4ede9a90896d166dbfaf543a35d); harness [dfbd333](https://github.com/magnetic-trowel/HaslamPCB/commit/dfbd333e1d8ec648936555ef3c40ffce5656a0f2)
- **width-beyond-class-a-rf2 bridge 71daa02 --set width_role_floor=2** `30bbb267259c` : command, {"timeout_s": "3600", "timeout_scale": "sqrt-fp40", "timeout_cap_s": "57600"}; haslam [71daa02](https://github.com/magnetic-trowel/HaslamPCB/commit/71daa025eb05d4ede9a90896d166dbfaf543a35d); harness [dfbd333](https://github.com/magnetic-trowel/HaslamPCB/commit/dfbd333e1d8ec648936555ef3c40ffce5656a0f2)

**Note:** 19 runs were scored by a different DRC evaluator than this experiment's (reused runs from an older scorer). Rescore them before comparing numbers.

**Warning:** on 53 boards the methods' runs were made more than 12 h apart (runs reused from other experiments). Host load moves results by ~14 % on this host (zone-keepout-ab2), so differences on those boards are not reliable; register replicates and run the arms side by side.

Columns: cp1 = share of boards routed clean (valid, 0 unconnected, 0 DRC errors) on attempt 0; k = the most attempts a board has; cpk = share of boards with any clean attempt among k (equal to cp1 when k = 1). xc (clean net of the input) = valid, 0 unconnected, and no DRC error type above its count in the route task's input DRC (the human placement, copper stripped): the same test restart.py stops on, report-only, `clean` unchanged. It is meant for route-only methods; a placing method (marked †) moves parts, so the input's errors are not its to inherit and its xc is not comparable. A method named *restarts* is wrapped by restart.py, so one of its runs is already the best of its internal restarts (restarts column): its cp1 is a best-of-N over seeds within one wall budget; completion = share of initially unconnected items routed (0 for no output); not closed = boards with unconnected items left; timeouts = stopped at the deadline (partial); CPU s = the method's own processes (router, DSN export, SES import), not scoring; physics Σu = haslam module physics total (lower is better; modules without a value count 3); Σu vs human = per-board ratio to the human board's; module ratio = per-board median of method / human module value over modules routed in both (lower is better). The human method is the original copper scored the same way.

### All boards

| method | boards | ok | cp1 (clean) | xc (clean net of input; † placing method, not comparable) | k | cpk (any clean) | completion | not closed | DRC errors / board (boards) | DRC errors / board, 21 common boards | timeouts | no output | errors | CPU s median / p90 / total h | restarts median / p90 | wall s median | physics Σu (boards) | physics Σu, 21 common boards | Σu vs human (median) | module ratio (median) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| human | 21 | 21 | 0.143 | 0.429 | 1 | 0.143 | 0.996 | 3 | 64.14 (21) | 64.14 | 0 | 0 | 0 | 0.0 / 0.0 / 0.0 | — / — | 0 | 8.951 (21) | 8.951 | 1.000 | 1.000 |
| control bridge single dfbd333 fr37b1a8b | 53 | 53 | 0.245 | 0.679 | 2 | 0.245 | 0.973 | 17 | 28.64 (53) | 20.05 | 0 | 0 | 0 | 630.8 / 1587.1 / 11.5 | — / — | 516 | 17.181 (53) | 8.572 | — | — |
| width-beyond-class-a-rf15 bridge 71daa02 --set width_role_floor=1.5 | 53 | 53 | 0.226 | 0.642 | 2 | 0.226 | 0.970 | 19 | 28.68 (53) | 19.90 | 0 | 0 | 0 | 605.9 / 1886.0 / 13.3 | — / — | 515 | 16.887 (53) | 8.527 | — | — |
| width-beyond-class-a-rf2 bridge 71daa02 --set width_role_floor=2 | 53 | 53 | 0.208 | 0.566 | 2 | 0.208 | 0.970 | 22 | 28.83 (53) | 20.19 | 0 | 0 | 0 | 644.0 / 1997.7 / 14.1 | — / — | 432 | 17.126 (53) | 8.604 | — | — |

### Winnable boards

Winnable: 28 of 53 boards. 25 have a placement-type DRC error in the fixed input of their task (`place-fixed.input_drc`), so no method can be `clean` on them (`clean` needs a legal placement); 0 have no such task at this experiment's task spec (11), so are left out of the winnable set. The set depends on the task spec (95 boards at spec 8, 100 at specs 9-10, of the 213 merit boards). Report-only, not a score or a task change.

| method | boards | cp1 (all) | winnable boards | cp1 (winnable) | clean on non-winnable |
|---|---|---|---|---|---|
| human | 21 | 0.143 | 9 | 0.333 | 0 of 12 |
| control bridge single dfbd333 fr37b1a8b | 53 | 0.245 | 28 | 0.464 | 0 of 25 |
| width-beyond-class-a-rf15 bridge 71daa02 --set width_role_floor=1.5 | 53 | 0.226 | 28 | 0.429 | 0 of 25 |
| width-beyond-class-a-rf2 bridge 71daa02 --set width_role_floor=2 | 53 | 0.208 | 28 | 0.393 | 0 of 25 |

### Legal, and not worse than the human layout

legal_h (user decision 2026-11-22): for every placement-type DRC error kind, no more errors than the board's human layout has (the route task's input DRC). On boards whose human layout breaks the board's own rules, `legal` asks more than the human met. Report-only: `legal` and `clean` are unchanged, and the column is new, so baselines show it once their reports are regenerated.

| method | boards | legal | legal_h | boards without a human DRC |
|---|---|---|---|---|
| human | 21 | 0.000 | 0.619 | 0 |
| control bridge single dfbd333 fr37b1a8b | 53 | 0.000 | 1.000 | 0 |
| width-beyond-class-a-rf15 bridge 71daa02 --set width_role_floor=1.5 | 53 | 0.000 | 1.000 | 0 |
| width-beyond-class-a-rf2 bridge 71daa02 --set width_role_floor=2 | 53 | 0.000 | 1.000 | 0 |

### Paired against control bridge single dfbd333 fr37b1a8b

Boards both methods ran (a failed run counts as not clean; boards one has not run yet are left out and counted). p: exact McNemar for cp1/cpk, sign-flip for completion and cp1_mean; Holm over cp1, cpk, completion; CI: 95 % bootstrap of B − A resampling repositories. Significant at p < 0.05.

| B | boards | not run by one | k | cp1_mean A → B (p) | cp1 A → B | cp1 +/− boards | p cp1 (Holm) | cpk A → B | p cpk (Holm) | completion A → B | p (Holm) | B − A cp1, 95 % CI | verdict (cp1_mean) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| width-beyond-class-a-rf15 bridge 71daa02 --set width_role_floor=1.5 | 53 | 0 | 2 | 0.245 → 0.226 (1.0000) | 0.245 → 0.226 | +0 / −1 | 1.0000 (1.0000) | 0.245 → 0.226 | 1.0000 (1.0000) | 0.973 → 0.970 | 0.3210 (0.9630) | -0.019 [-0.057, 0.000] | no significant difference |
| width-beyond-class-a-rf2 bridge 71daa02 --set width_role_floor=2 | 53 | 0 | 2 | 0.245 → 0.198 (0.2500) | 0.245 → 0.207 | +0 / −2 | 0.5000 (1.0000) | 0.245 → 0.207 | 0.5000 (1.0000) | 0.973 → 0.970 | 0.3545 (1.0000) | -0.038 [-0.094, 0.000] | no significant difference |

cp1 flips (first 20 each way per method): the board, the method clean on it, and what the other's attempt 0 still had.

| B | board | clean only in | other's unconnected | other's errors by type |
|---|---|---|---|---|
| width-beyond-class-a-rf15 bridge 71daa02 --set width_role_floor=1.5 | ja1umi-mutif09project-gpioexpansion | control bridge single dfbd333 fr37b1a8b | 0 | {"starved_thermal": 1} |
| width-beyond-class-a-rf2 bridge 71daa02 --set width_role_floor=2 | balazsbencs-ardor-ardor-io | control bridge single dfbd333 fr37b1a8b | 0 | {"starved_thermal": 1} |
| width-beyond-class-a-rf2 bridge 71daa02 --set width_role_floor=2 | ja1umi-mutif09project-gpioexpansion | control bridge single dfbd333 fr37b1a8b | 0 | {"starved_thermal": 1} |

### Boards whose human layout is DRC-clean

| method | boards | ok | cp1 (clean) | xc (clean net of input; † placing method, not comparable) | k | cpk (any clean) | completion | not closed | DRC errors / board (boards) | DRC errors / board, 3 common boards | timeouts | no output | errors | CPU s median / p90 / total h | restarts median / p90 | wall s median | physics Σu (boards) | physics Σu, 3 common boards | Σu vs human (median) | module ratio (median) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| human | 3 | 3 | 1.000 | 1.000 | 1 | 1.000 | 1.000 | 0 | 0.00 (3) | 0.00 | 0 | 0 | 0 | 0.0 / 0.0 / 0.0 | — / — | 0 | 5.015 (3) | 5.015 | 1.000 | 1.000 |
| control bridge single dfbd333 fr37b1a8b | 12 | 12 | 1.000 | 1.000 | 2 | 1.000 | 1.000 | 0 | 0.00 (12) | 0.00 | 0 | 0 | 0 | 194.2 / 919.4 / 1.3 | — / — | 138 | 19.576 (12) | 2.763 | — | — |
| width-beyond-class-a-rf15 bridge 71daa02 --set width_role_floor=1.5 | 12 | 12 | 1.000 | 1.000 | 2 | 1.000 | 1.000 | 0 | 0.00 (12) | 0.00 | 0 | 0 | 0 | 194.4 / 935.9 / 1.4 | — / — | 132 | 19.293 (12) | 2.786 | — | — |
| width-beyond-class-a-rf2 bridge 71daa02 --set width_role_floor=2 | 12 | 12 | 0.917 | 1.000 | 2 | 0.917 | 1.000 | 0 | 0.08 (12) | 0.00 | 0 | 0 | 0 | 169.0 / 939.7 / 1.4 | — / — | 115 | 19.854 (12) | 2.883 | — | — |

### Split A (≤ 31 pads)

| method | boards | ok | cp1 (clean) | xc (clean net of input; † placing method, not comparable) | k | cpk (any clean) | completion | not closed | DRC errors / board (boards) | DRC errors / board, 0 common boards | timeouts | no output | errors | CPU s median / p90 / total h | restarts median / p90 | wall s median | physics Σu (boards) | physics Σu, 0 common boards | Σu vs human (median) | module ratio (median) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|

### Split B (≤ 100 pads)

| method | boards | ok | cp1 (clean) | xc (clean net of input; † placing method, not comparable) | k | cpk (any clean) | completion | not closed | DRC errors / board (boards) | DRC errors / board, 6 common boards | timeouts | no output | errors | CPU s median / p90 / total h | restarts median / p90 | wall s median | physics Σu (boards) | physics Σu, 6 common boards | Σu vs human (median) | module ratio (median) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| human | 6 | 6 | 0.333 | 0.667 | 1 | 0.333 | 0.996 | 1 | 5.67 (6) | 5.67 | 0 | 0 | 0 | 0.0 / 0.0 / 0.0 | — / — | 0 | 3.383 (6) | 3.383 | 1.000 | 1.000 |
| control bridge single dfbd333 fr37b1a8b | 7 | 7 | 0.429 | 0.857 | 2 | 0.429 | 0.990 | 1 | 1.00 (7) | 1.17 | 0 | 0 | 0 | 79.5 / 287.2 / 0.3 | — / — | 61 | 2.641 (7) | 2.569 | — | — |
| width-beyond-class-a-rf15 bridge 71daa02 --set width_role_floor=1.5 | 7 | 7 | 0.429 | 0.857 | 2 | 0.429 | 0.986 | 1 | 1.00 (7) | 1.17 | 0 | 0 | 0 | 105.2 / 434.8 / 0.3 | — / — | 83 | 2.845 (7) | 2.666 | — | — |
| width-beyond-class-a-rf2 bridge 71daa02 --set width_role_floor=2 | 7 | 7 | 0.429 | 0.857 | 2 | 0.429 | 0.993 | 1 | 1.00 (7) | 1.17 | 0 | 0 | 0 | 108.5 / 518.2 / 0.3 | — / — | 81 | 2.798 (7) | 2.654 | — | — |

### Split C (> 100 pads)

| method | boards | ok | cp1 (clean) | xc (clean net of input; † placing method, not comparable) | k | cpk (any clean) | completion | not closed | DRC errors / board (boards) | DRC errors / board, 15 common boards | timeouts | no output | errors | CPU s median / p90 / total h | restarts median / p90 | wall s median | physics Σu (boards) | physics Σu, 15 common boards | Σu vs human (median) | module ratio (median) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| human | 15 | 15 | 0.067 | 0.333 | 1 | 0.067 | 0.997 | 2 | 87.53 (15) | 87.53 | 0 | 0 | 0 | 0.0 / 0.0 / 0.0 | — / — | 0 | 11.178 (15) | 11.178 | 1.000 | 1.000 |
| control bridge single dfbd333 fr37b1a8b | 46 | 46 | 0.217 | 0.652 | 2 | 0.217 | 0.970 | 16 | 32.85 (46) | 27.60 | 0 | 0 | 0 | 864.7 / 1605.4 / 11.2 | — / — | 778 | 19.394 (46) | 10.973 | — | — |
| width-beyond-class-a-rf15 bridge 71daa02 --set width_role_floor=1.5 | 46 | 46 | 0.196 | 0.609 | 2 | 0.196 | 0.967 | 18 | 32.89 (46) | 27.40 | 0 | 0 | 0 | 911.1 / 2003.7 / 13.0 | — / — | 818 | 19.024 (46) | 10.871 | — | — |
| width-beyond-class-a-rf2 bridge 71daa02 --set width_role_floor=2 | 46 | 46 | 0.174 | 0.522 | 2 | 0.174 | 0.967 | 21 | 33.07 (46) | 27.80 | 0 | 0 | 0 | 929.6 / 2059.5 / 13.8 | — / — | 847 | 19.306 (46) | 10.983 | — | — |

### 2 layers

| method | boards | ok | cp1 (clean) | xc (clean net of input; † placing method, not comparable) | k | cpk (any clean) | completion | not closed | DRC errors / board (boards) | DRC errors / board, 15 common boards | timeouts | no output | errors | CPU s median / p90 / total h | restarts median / p90 | wall s median | physics Σu (boards) | physics Σu, 15 common boards | Σu vs human (median) | module ratio (median) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| human | 15 | 15 | 0.133 | 0.467 | 1 | 0.133 | 0.997 | 2 | 25.20 (15) | 25.20 | 0 | 0 | 0 | 0.0 / 0.0 / 0.0 | — / — | 0 | 8.098 (15) | 8.098 | 1.000 | 1.000 |
| control bridge single dfbd333 fr37b1a8b | 36 | 36 | 0.278 | 0.750 | 2 | 0.278 | 0.979 | 9 | 32.44 (36) | 13.40 | 0 | 0 | 0 | 337.2 / 1555.4 / 6.5 | — / — | 251 | 15.494 (36) | 7.902 | — | — |
| width-beyond-class-a-rf15 bridge 71daa02 --set width_role_floor=1.5 | 36 | 36 | 0.250 | 0.694 | 2 | 0.250 | 0.979 | 11 | 32.67 (36) | 13.67 | 0 | 0 | 0 | 387.4 / 1625.7 / 7.3 | — / — | 288 | 15.333 (36) | 7.815 | — | — |
| width-beyond-class-a-rf2 bridge 71daa02 --set width_role_floor=2 | 36 | 36 | 0.222 | 0.611 | 2 | 0.222 | 0.979 | 13 | 32.78 (36) | 13.93 | 0 | 0 | 0 | 467.9 / 1750.8 / 7.9 | — / — | 360 | 15.544 (36) | 7.933 | — | — |

### 4 layers

| method | boards | ok | cp1 (clean) | xc (clean net of input; † placing method, not comparable) | k | cpk (any clean) | completion | not closed | DRC errors / board (boards) | DRC errors / board, 6 common boards | timeouts | no output | errors | CPU s median / p90 / total h | restarts median / p90 | wall s median | physics Σu (boards) | physics Σu, 6 common boards | Σu vs human (median) | module ratio (median) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| human | 6 | 6 | 0.167 | 0.333 | 1 | 0.167 | 0.996 | 1 | 161.50 (6) | 161.50 | 0 | 0 | 0 | 0.0 / 0.0 / 0.0 | — / — | 0 | 11.081 (6) | 11.081 | 1.000 | 1.000 |
| control bridge single dfbd333 fr37b1a8b | 17 | 17 | 0.176 | 0.529 | 2 | 0.176 | 0.959 | 8 | 20.59 (17) | 36.67 | 0 | 0 | 0 | 1191.8 / 1873.4 / 5.0 | — / — | 966 | 20.756 (17) | 10.246 | — | — |
| width-beyond-class-a-rf15 bridge 71daa02 --set width_role_floor=1.5 | 17 | 17 | 0.176 | 0.529 | 2 | 0.176 | 0.952 | 8 | 20.24 (17) | 35.50 | 0 | 0 | 0 | 1479.9 / 2116.4 / 6.0 | — / — | 1352 | 20.178 (17) | 10.307 | — | — |
| width-beyond-class-a-rf2 bridge 71daa02 --set width_role_floor=2 | 17 | 17 | 0.176 | 0.471 | 2 | 0.176 | 0.951 | 9 | 20.47 (17) | 35.83 | 0 | 0 | 0 | 1443.5 / 2150.0 / 6.3 | — / — | 1290 | 20.475 (17) | 10.279 | — | — |

### 6+ layers

| method | boards | ok | cp1 (clean) | xc (clean net of input; † placing method, not comparable) | k | cpk (any clean) | completion | not closed | DRC errors / board (boards) | DRC errors / board, 0 common boards | timeouts | no output | errors | CPU s median / p90 / total h | restarts median / p90 | wall s median | physics Σu (boards) | physics Σu, 0 common boards | Σu vs human (median) | module ratio (median) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|

### Physics: valued only, and where anything was measured

Σu = `physics_total` (modules without a value count 3, 36-56 % of the sum on these boards). Σu valued = the same sum over the modules that have a value. Boards with no measured module (`observations` 0) are left out of both means; no module kind in this evaluator is layout-independent, so Σu valued is also the layout-dependent total here (see Intent physics for intent evaluations). Report-only.

| method | boards with physics | observations 0 (left out) | observations / board | Σu mean | Σu valued mean | Σu vs human (median) | Σu valued vs human (median) |
|---|---|---|---|---|---|---|---|
| human | 21 | 2 | 3.3 | 9.261 | 5.314 | 1.000 | 1.000 |
| control bridge single dfbd333 fr37b1a8b | 53 | 7 | 7.4 | 16.600 | 10.796 | — | — |
| width-beyond-class-a-rf15 bridge 71daa02 --set width_role_floor=1.5 | 53 | 7 | 7.4 | 16.261 | 10.391 | — | — |
| width-beyond-class-a-rf2 bridge 71daa02 --set width_role_floor=2 | 53 | 7 | 7.4 | 16.536 | 10.667 | — | — |

### Manufacturability (report-only, not targets)

Medians over the measured runs (lower is usually easier to build; copper flags and fab classes are counts). Definitions, thresholds and limits: `tools/haslamres/README.md`, Manufacturability columns. These are not scoring targets: optimizing any of them alone makes boards worse. Pour-dependent columns need a refilled measurement (`haslamres mfg submit --refill`), and all-board medians are confounded by unrouted copper.

| method | boards | CA short / m (pours, mm²/m) | width at class min | copper Δ between mirror layers (pp) | copper flags (≥ 20 pp) | vias in small signal pads (total) | JLCPCB class std / adv / hdi / none | phantom-layer length share (mean over boards measured) | E[via breakouts, 40 µm] | acute junctions / m |
|---|---|---|---|---|---|---|---|---|---|---|
| human | 14 | 3.675 | 0.790 | 8.5 | 2 | 0 | 9 / 4 / 0 / 1 | — | 0.1211 | 3.37 |

### DRC error types (errors on ok attempts)

| type | human | control bridge single dfbd333 fr37b1a8b | width-beyond-class-a-rf15 bridge 71daa02 --set width_role_floor=1.5 | width-beyond-class-a-rf2 bridge 71daa02 --set width_role_floor=2 |
|---|---|---|---|---|
| solder_mask_bridge | 259 | 514 | 504 | 504 |
| copper_edge_clearance | 117 | 478 | 478 | 478 |
| clearance | 538 | 199 | 199 | 199 |
| hole_clearance | 40 | 100 | 100 | 100 |
| track_width | 246 | 0 | 0 | 0 |
| invalid_outline | 0 | 52 | 52 | 52 |
| drill_out_of_range | 48 | 34 | 34 | 34 |
| annular_width | 14 | 36 | 36 | 36 |
| starved_thermal | 47 | 0 | 12 | 20 |
| footprint_type_mismatch | 5 | 23 | 23 | 23 |
| courtyards_overlap | 6 | 20 | 20 | 20 |
| items_not_allowed | 4 | 16 | 16 | 16 |
| unresolved_variable | 8 | 13 | 13 | 13 |
| shorting_items | 3 | 14 | 14 | 14 |
| malformed_courtyard | 10 | 10 | 10 | 10 |
| zones_intersect | 1 | 4 | 4 | 4 |
| npth_inside_courtyard | 1 | 3 | 3 | 3 |
| pth_inside_courtyard | 0 | 2 | 2 | 2 |
## Bus scorecard (width-beyond-class-af, report-only)

Report-only (haslam.bus.scorecard): none of this enters any score. Open counts: `kicad-cli` DRC `unconnected_items` per net, or the copper graph when the DRC list is capped or missing (`opens_src`). Coupled share is shape only: it has no target and must not be rewarded. Skew budgets are keyed to the controller or interface where known; `assumed` budgets are class defaults (see haslam.bus.limits). Compare methods only on buses complete in both.

### Per class

| method | class | buses | lanes | lanes open % | complete % | vias/lane | via equal % | skew mm | layer agreement | coupled 3W | skew OK keyed | skew OK assumed | via OK % |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| human | pair | 6 | 12 | 0.0 | 100.0 | 0.00 | 100.0 | 1.81 | 1.00 | 0.43 | 0/0 | 0/0 | — |
| human | gpio_bank | 3 | 15 | 0.0 | 100.0 | 0.33 | 33.3 | 3.30 | 0.74 | 0.78 | 0/0 | 0/0 | — |
| human | connector_ribbon | 2 | 12 | 0.0 | 100.0 | 1.00 | 100.0 | 28.28 | 0.91 | 0.88 | 0/0 | 0/0 | — |
| human | unknown | 2 | 10 | 0.0 | 100.0 | 0.50 | 100.0 | 0.57 | 0.91 | 0.35 | 0/0 | 0/0 | — |
| human | sd_emmc | 1 | 4 | 0.0 | 100.0 | 1.00 | 100.0 | 11.15 | 0.95 | 0.73 | 0/0 | 0/1 | — |
| human | serdes_lanes | 1 | 4 | 0.0 | 100.0 | 0.00 | 100.0 | 1.93 | 1.00 | 0.18 | 0/0 | 0/0 | — |

### Skew decomposition (A2, complete point-to-point buses of at least 3 lanes)

Each lane's length minus its bus mean, split into additive terms: `chord` straight-line pad-to-pad difference (placement and pin positions), `fan` length of the fan-in stretches beyond their straight line, `meander` serpentine excess, `turn` trunk net turning d·Σf (a parallel offset around bends), `other` the rest. Delay terms: copper length, layer speed mix, via flight. Shares are pooled covariance shares and sum to 1 per row; R² is each term alone.

| method | class | buses | chord | fan | meander | turn | other | R² chord | R² fan | R² meander | R² turn | R² other | ps: length | layer | via |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| human | gpio_bank | 3 | 0.65 | 0.02 | 0.14 | -0.06 | 0.26 | 0.87 | 0.25 | 0.31 | 0.01 | 0.14 | 0.86 | 0.10 | 0.04 |


### Router final states

| method | COMPLETED | TIMED_OUT | other | none |
|---|---|---|---|---|
| control bridge single dfbd333 fr37b1a8b | 0 | 0 | 0 | 53 |
| width-beyond-class-a-rf15 bridge 71daa02 --set width_role_floor=1.5 | 0 | 0 | 0 | 53 |
| width-beyond-class-a-rf2 bridge 71daa02 --set width_role_floor=2 | 0 | 0 | 0 | 53 |

### Bugs

9 records, 5 signatures; top 15 (all: `bugs/BY-SIGNATURE.md`):

| signature | boards | records | count | example boards | example detail |
|---|---|---|---|---|---|
| `control bridge single dfbd333 fr37b1a8b:drc:clearance:human-fallback` | 1 | 2 | 2 | tyler-ward-stacklight-hardware-stack-light | 1 clearance error(s) beyond the human layout's 2 (fallback: human scored by evaluator 98dc632c1679, on another task of this board, not the experiment's) |
| `control bridge single dfbd333 fr37b1a8b:drc:hole_clearance:human-fallback` | 1 | 1 | 15 | kbx81-climatesprinklercontroller-climatesprinklercontroller-3 | 15 hole_clearance error(s) beyond the human layout's 35 (fallback: human scored by evaluator 98dc632c1679, on another task of this board, not the experiment's) |
| `width-beyond-class-a-rf15 bridge 71daa02 --set width_role_floor=1.5:drc:clearance:human-fallback` | 1 | 2 | 2 | tyler-ward-stacklight-hardware-stack-light | 1 clearance error(s) beyond the human layout's 2 (fallback: human scored by evaluator 98dc632c1679, on another task of this board, not the experiment's) |
| `width-beyond-class-a-rf2 bridge 71daa02 --set width_role_floor=2:drc:clearance:human-fallback` | 1 | 2 | 2 | tyler-ward-stacklight-hardware-stack-light | 1 clearance error(s) beyond the human layout's 2 (fallback: human scored by evaluator 98dc632c1679, on another task of this board, not the experiment's) |
| `width-beyond-class-a-rf2 bridge 71daa02 --set width_role_floor=2:drc:starved_thermal:human-fallback` | 1 | 2 | 2 | balazsbencs-ardor-ardor-io | 1 starved_thermal error(s) beyond the human layout's 0 (fallback: human scored by evaluator 98dc632c1679, on another task of this board, not the experiment's) |

Not DRC findings (crashes, exceptions, translation and harness bugs), 0 signatures:

| signature | boards | records | count | example boards | example detail |
|---|---|---|---|---|---|
