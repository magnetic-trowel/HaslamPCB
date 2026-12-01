<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Experiment width-beyond-class-a

sprint on sprint-quality.txt: 'control bridge single dfbd333 fr37b1a8b' against itself at 71daa02 (cm3:width_current_margin=3; rf15:width_role_floor=1.5; rf2:width_role_floor=2); control runs of control-w48 reused

Generated 2026-11-30T06:51:48+00:00. Boards with results: 75 / 75; prepare failed: 0. Harness dfbd333 (prepare, human scoring), haslam dfbd333 (physics), KiCad 10.0.7. Evaluators: DRC `7577aea9d70e`, physics `3814c9157282`.

Methods:

- **control bridge single dfbd333 fr37b1a8b** `288a499c28d9` : command, {"timeout_s": "3600", "timeout_scale": "sqrt-fp40", "timeout_cap_s": "57600"}; haslam [dfbd333](https://github.com/magnetic-trowel/HaslamPCB/commit/dfbd333e1d8ec648936555ef3c40ffce5656a0f2); harness [dfbd333](https://github.com/magnetic-trowel/HaslamPCB/commit/dfbd333e1d8ec648936555ef3c40ffce5656a0f2)
- **width-beyond-class-a-cm3 bridge 71daa02 --set width_current_margin=3** `1e1901ab6bda` : command, {"timeout_s": "3600", "timeout_scale": "sqrt-fp40", "timeout_cap_s": "57600"}; haslam [71daa02](https://github.com/magnetic-trowel/HaslamPCB/commit/71daa025eb05d4ede9a90896d166dbfaf543a35d); harness [dfbd333](https://github.com/magnetic-trowel/HaslamPCB/commit/dfbd333e1d8ec648936555ef3c40ffce5656a0f2)
- **width-beyond-class-a-rf15 bridge 71daa02 --set width_role_floor=1.5** `a98dfe69a6d8` : command, {"timeout_s": "3600", "timeout_scale": "sqrt-fp40", "timeout_cap_s": "57600"}; haslam [71daa02](https://github.com/magnetic-trowel/HaslamPCB/commit/71daa025eb05d4ede9a90896d166dbfaf543a35d); harness [dfbd333](https://github.com/magnetic-trowel/HaslamPCB/commit/dfbd333e1d8ec648936555ef3c40ffce5656a0f2)
- **width-beyond-class-a-rf2 bridge 71daa02 --set width_role_floor=2** `30bbb267259c` : command, {"timeout_s": "3600", "timeout_scale": "sqrt-fp40", "timeout_cap_s": "57600"}; haslam [71daa02](https://github.com/magnetic-trowel/HaslamPCB/commit/71daa025eb05d4ede9a90896d166dbfaf543a35d); harness [dfbd333](https://github.com/magnetic-trowel/HaslamPCB/commit/dfbd333e1d8ec648936555ef3c40ffce5656a0f2)

**Note:** 75 runs were scored by a different DRC evaluator than this experiment's (reused runs from an older scorer). Rescore them before comparing numbers.

**Warning:** on 75 boards the methods' runs were made more than 12 h apart (runs reused from other experiments). Host load moves results by ~14 % on this host (zone-keepout-ab2), so differences on those boards are not reliable; register replicates and run the arms side by side.

Columns: cp1 = share of boards routed clean (valid, 0 unconnected, 0 DRC errors) on attempt 0; k = the most attempts a board has; cpk = share of boards with any clean attempt among k (equal to cp1 when k = 1). xc (clean net of the input) = valid, 0 unconnected, and no DRC error type above its count in the route task's input DRC (the human placement, copper stripped): the same test restart.py stops on, report-only, `clean` unchanged. It is meant for route-only methods; a placing method (marked †) moves parts, so the input's errors are not its to inherit and its xc is not comparable. A method named *restarts* is wrapped by restart.py, so one of its runs is already the best of its internal restarts (restarts column): its cp1 is a best-of-N over seeds within one wall budget; completion = share of initially unconnected items routed (0 for no output); not closed = boards with unconnected items left; timeouts = stopped at the deadline (partial); CPU s = the method's own processes (router, DSN export, SES import), not scoring; physics Σu = haslam module physics total (lower is better; modules without a value count 3); Σu vs human = per-board ratio to the human board's; module ratio = per-board median of method / human module value over modules routed in both (lower is better). The human method is the original copper scored the same way.

### All boards

| method | boards | ok | cp1 (clean) | xc (clean net of input; † placing method, not comparable) | k | cpk (any clean) | completion | not closed | DRC errors / board (boards) | DRC errors / board, 75 common boards | timeouts | no output | errors | CPU s median / p90 / total h | restarts median / p90 | wall s median | physics Σu (boards) | physics Σu, 75 common boards | Σu vs human (median) | module ratio (median) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| human | 75 | 75 | 1.000 | 1.000 | 1 | 1.000 | 1.000 | 0 | 0.00 (75) | 0.00 | 0 | 0 | 0 | 0.0 / 0.0 / 0.0 | — / — | 0 | 21.129 (75) | 21.129 | 1.000 | 1.000 |
| control bridge single dfbd333 fr37b1a8b | 75 | 75 | 0.787 | 0.800 | 2 | 0.787 | 0.991 | 14 | 0.07 (75) | 0.07 | 0 | 0 | 0 | 442.7 / 1444.7 / 13.3 | — / — | 355 | 22.650 (75) | 22.650 | — | — |
| width-beyond-class-a-cm3 bridge 71daa02 --set width_current_margin=3 | 75 | 75 | 0.720 | 0.733 | 2 | 0.760 | 0.990 | 19 | 0.13 (75) | 0.13 | 0 | 0 | 0 | 539.4 / 1821.3 / 15.7 | — / — | 425 | 22.678 (75) | 22.678 | — | — |
| width-beyond-class-a-rf15 bridge 71daa02 --set width_role_floor=1.5 | 75 | 75 | 0.720 | 0.733 | 2 | 0.787 | 0.990 | 19 | 0.09 (75) | 0.09 | 0 | 0 | 0 | 506.3 / 1729.2 / 15.1 | — / — | 404 | 22.610 (75) | 22.610 | — | — |
| width-beyond-class-a-rf2 bridge 71daa02 --set width_role_floor=2 | 75 | 75 | 0.773 | 0.773 | 2 | 0.800 | 0.991 | 16 | 0.08 (75) | 0.08 | 0 | 0 | 0 | 430.3 / 1497.9 / 14.4 | — / — | 332 | 22.360 (75) | 22.360 | — | — |

### Winnable boards

Winnable: 75 of 75 boards. 0 have a placement-type DRC error in the fixed input of their task (`place-fixed.input_drc`), so no method can be `clean` on them (`clean` needs a legal placement); 0 have no such task at this experiment's task spec (11), so are left out of the winnable set. The set depends on the task spec (95 boards at spec 8, 100 at specs 9-10, of the 213 merit boards). Report-only, not a score or a task change.

| method | boards | cp1 (all) | winnable boards | cp1 (winnable) | clean on non-winnable |
|---|---|---|---|---|---|
| human | 75 | 1.000 | 75 | 1.000 | 0 of 0 |
| control bridge single dfbd333 fr37b1a8b | 75 | 0.787 | 75 | 0.787 | 0 of 0 |
| width-beyond-class-a-cm3 bridge 71daa02 --set width_current_margin=3 | 75 | 0.720 | 75 | 0.720 | 0 of 0 |
| width-beyond-class-a-rf15 bridge 71daa02 --set width_role_floor=1.5 | 75 | 0.720 | 75 | 0.720 | 0 of 0 |
| width-beyond-class-a-rf2 bridge 71daa02 --set width_role_floor=2 | 75 | 0.773 | 75 | 0.773 | 0 of 0 |

### Legal, and not worse than the human layout

legal_h (user decision 2026-11-22): for every placement-type DRC error kind, no more errors than the board's human layout has (the route task's input DRC). On boards whose human layout breaks the board's own rules, `legal` asks more than the human met. Report-only: `legal` and `clean` are unchanged, and the column is new, so baselines show it once their reports are regenerated.

| method | boards | legal | legal_h | boards without a human DRC |
|---|---|---|---|---|
| human | 75 | 0.000 | 1.000 | 0 |
| control bridge single dfbd333 fr37b1a8b | 75 | 0.000 | 0.973 | 0 |
| width-beyond-class-a-cm3 bridge 71daa02 --set width_current_margin=3 | 75 | 0.000 | 0.960 | 0 |
| width-beyond-class-a-rf15 bridge 71daa02 --set width_role_floor=1.5 | 75 | 0.000 | 0.973 | 0 |
| width-beyond-class-a-rf2 bridge 71daa02 --set width_role_floor=2 | 75 | 0.000 | 0.973 | 0 |

### Paired against control bridge single dfbd333 fr37b1a8b

Boards both methods ran (a failed run counts as not clean; boards one has not run yet are left out and counted). p: exact McNemar for cp1/cpk, sign-flip for completion and cp1_mean; Holm over cp1, cpk, completion; CI: 95 % bootstrap of B − A resampling repositories. Significant at p < 0.05.

| B | boards | not run by one | k | cp1_mean A → B (p) | cp1 A → B | cp1 +/− boards | p cp1 (Holm) | cpk A → B | p cpk (Holm) | completion A → B | p (Holm) | B − A cp1, 95 % CI | verdict (cp1_mean) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| width-beyond-class-a-cm3 bridge 71daa02 --set width_current_margin=3 | 75 | 0 | 2 | 0.753 → 0.713 (0.2949) | 0.787 → 0.720 | +1 / −6 | 0.1250 (0.3750) | 0.787 → 0.760 | 0.6875 (0.6875) | 0.991 → 0.990 | 0.3301 (0.6602) | -0.067 [-0.133, 0.000] | no significant difference |
| width-beyond-class-a-rf15 bridge 71daa02 --set width_role_floor=1.5 | 75 | 0 | 2 | 0.753 → 0.740 (0.7266) | 0.787 → 0.720 | +0 / −5 | 0.0625 (0.1875) | 0.787 → 0.787 | 1.0000 (1.0000) | 0.991 → 0.990 | 0.2803 (0.5606) | -0.067 [-0.120, -0.013] | no significant difference |
| width-beyond-class-a-rf2 bridge 71daa02 --set width_role_floor=2 | 75 | 0 | 2 | 0.753 → 0.753 (1.0000) | 0.787 → 0.773 | +2 / −3 | 1.0000 (1.0000) | 0.787 → 0.800 | 1.0000 (1.0000) | 0.991 → 0.991 | 0.5870 (1.0000) | -0.013 [-0.067, 0.040] | no significant difference |

cp1 flips (first 20 each way per method): the board, the method clean on it, and what the other's attempt 0 still had.

| B | board | clean only in | other's unconnected | other's errors by type |
|---|---|---|---|---|
| width-beyond-class-a-cm3 bridge 71daa02 --set width_current_margin=3 | jacktoaster-framework-debug-probe-pcb | width-beyond-class-a-cm3 bridge 71daa02 --set width_current_margin=3 | 1 | {} |
| width-beyond-class-a-cm3 bridge 71daa02 --set width_current_margin=3 | einrainerzufall-smart-curtain-smart-curtain | control bridge single dfbd333 fr37b1a8b | 3 | {} |
| width-beyond-class-a-cm3 bridge 71daa02 --set width_current_margin=3 | enkhbold470-iron-node-iron-node | control bridge single dfbd333 fr37b1a8b | 1 | {} |
| width-beyond-class-a-cm3 bridge 71daa02 --set width_current_margin=3 | fabiansteiner-openvalve-pg-attiny404 | control bridge single dfbd333 fr37b1a8b | 0 | {"starved_thermal": 1} |
| width-beyond-class-a-cm3 bridge 71daa02 --set width_current_margin=3 | fujinetwifi-fujinet-hardware-fujiversal-atari2600-rev1 | control bridge single dfbd333 fr37b1a8b | 1 | {"starved_thermal": 2} |
| width-beyond-class-a-cm3 bridge 71daa02 --set width_current_margin=3 | pcbcorpus-bentwire-usb-c-fusb302-pi-usb-c-fusb302-pi | control bridge single dfbd333 fr37b1a8b | 1 | {} |
| width-beyond-class-a-cm3 bridge 71daa02 --set width_current_margin=3 | quantum-electronic-devices-one-inch-photodetector-1inch-photodetector | control bridge single dfbd333 fr37b1a8b | 1 | {} |
| width-beyond-class-a-rf15 bridge 71daa02 --set width_role_floor=1.5 | einrainerzufall-smart-curtain-smart-curtain | control bridge single dfbd333 fr37b1a8b | 1 | {} |
| width-beyond-class-a-rf15 bridge 71daa02 --set width_role_floor=1.5 | odz-ujf-av-cr-hv-spx01-hv-spx01 | control bridge single dfbd333 fr37b1a8b | 1 | {} |
| width-beyond-class-a-rf15 bridge 71daa02 --set width_role_floor=1.5 | pcbcorpus-tomtor-stm32-rfm95-pcb-avr-lora-805 | control bridge single dfbd333 fr37b1a8b | 1 | {} |
| width-beyond-class-a-rf15 bridge 71daa02 --set width_role_floor=1.5 | tobycm-skibidi-thinkbook-14-hub-skibidi-thinkbook-14-hub | control bridge single dfbd333 fr37b1a8b | 1 | {} |
| width-beyond-class-a-rf15 bridge 71daa02 --set width_role_floor=1.5 | yukidama-patchouli-prj-4 | control bridge single dfbd333 fr37b1a8b | 1 | {} |
| width-beyond-class-a-rf2 bridge 71daa02 --set width_role_floor=2 | barsy-barsevich-ah3-hardware-ah3 | width-beyond-class-a-rf2 bridge 71daa02 --set width_role_floor=2 | 2 | {} |
| width-beyond-class-a-rf2 bridge 71daa02 --set width_role_floor=2 | jordanaceto-rust-ribbon-controller-ribbon-controller | width-beyond-class-a-rf2 bridge 71daa02 --set width_role_floor=2 | 1 | {} |
| width-beyond-class-a-rf2 bridge 71daa02 --set width_role_floor=2 | 8-lambda-8-showcontrollpcbs-buttonmatrixboard | control bridge single dfbd333 fr37b1a8b | 1 | {} |
| width-beyond-class-a-rf2 bridge 71daa02 --set width_role_floor=2 | einrainerzufall-smart-curtain-smart-curtain | control bridge single dfbd333 fr37b1a8b | 5 | {} |
| width-beyond-class-a-rf2 bridge 71daa02 --set width_role_floor=2 | quantum-electronic-devices-one-inch-photodetector-1inch-photodetector | control bridge single dfbd333 fr37b1a8b | 1 | {} |

### Boards whose human layout is DRC-clean

| method | boards | ok | cp1 (clean) | xc (clean net of input; † placing method, not comparable) | k | cpk (any clean) | completion | not closed | DRC errors / board (boards) | DRC errors / board, 75 common boards | timeouts | no output | errors | CPU s median / p90 / total h | restarts median / p90 | wall s median | physics Σu (boards) | physics Σu, 75 common boards | Σu vs human (median) | module ratio (median) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| human | 75 | 75 | 1.000 | 1.000 | 1 | 1.000 | 1.000 | 0 | 0.00 (75) | 0.00 | 0 | 0 | 0 | 0.0 / 0.0 / 0.0 | — / — | 0 | 21.129 (75) | 21.129 | 1.000 | 1.000 |
| control bridge single dfbd333 fr37b1a8b | 75 | 75 | 0.787 | 0.800 | 2 | 0.787 | 0.991 | 14 | 0.07 (75) | 0.07 | 0 | 0 | 0 | 442.7 / 1444.7 / 13.3 | — / — | 355 | 22.650 (75) | 22.650 | — | — |
| width-beyond-class-a-cm3 bridge 71daa02 --set width_current_margin=3 | 75 | 75 | 0.720 | 0.733 | 2 | 0.760 | 0.990 | 19 | 0.13 (75) | 0.13 | 0 | 0 | 0 | 539.4 / 1821.3 / 15.7 | — / — | 425 | 22.678 (75) | 22.678 | — | — |
| width-beyond-class-a-rf15 bridge 71daa02 --set width_role_floor=1.5 | 75 | 75 | 0.720 | 0.733 | 2 | 0.787 | 0.990 | 19 | 0.09 (75) | 0.09 | 0 | 0 | 0 | 506.3 / 1729.2 / 15.1 | — / — | 404 | 22.610 (75) | 22.610 | — | — |
| width-beyond-class-a-rf2 bridge 71daa02 --set width_role_floor=2 | 75 | 75 | 0.773 | 0.773 | 2 | 0.800 | 0.991 | 16 | 0.08 (75) | 0.08 | 0 | 0 | 0 | 430.3 / 1497.9 / 14.4 | — / — | 332 | 22.360 (75) | 22.360 | — | — |

### Split A (≤ 31 pads)

| method | boards | ok | cp1 (clean) | xc (clean net of input; † placing method, not comparable) | k | cpk (any clean) | completion | not closed | DRC errors / board (boards) | DRC errors / board, 0 common boards | timeouts | no output | errors | CPU s median / p90 / total h | restarts median / p90 | wall s median | physics Σu (boards) | physics Σu, 0 common boards | Σu vs human (median) | module ratio (median) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|

### Split B (≤ 100 pads)

| method | boards | ok | cp1 (clean) | xc (clean net of input; † placing method, not comparable) | k | cpk (any clean) | completion | not closed | DRC errors / board (boards) | DRC errors / board, 8 common boards | timeouts | no output | errors | CPU s median / p90 / total h | restarts median / p90 | wall s median | physics Σu (boards) | physics Σu, 8 common boards | Σu vs human (median) | module ratio (median) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| human | 8 | 8 | 1.000 | 1.000 | 1 | 1.000 | 1.000 | 0 | 0.00 (8) | 0.00 | 0 | 0 | 0 | 0.0 / 0.0 / 0.0 | — / — | 0 | 4.748 (8) | 4.748 | 1.000 | 1.000 |
| control bridge single dfbd333 fr37b1a8b | 8 | 8 | 0.875 | 0.875 | 2 | 0.875 | 0.994 | 1 | 0.00 (8) | 0.00 | 0 | 0 | 0 | 52.5 / 442.7 / 0.3 | — / — | 43 | 4.980 (8) | 4.980 | — | — |
| width-beyond-class-a-cm3 bridge 71daa02 --set width_current_margin=3 | 8 | 8 | 0.750 | 0.750 | 2 | 0.750 | 0.991 | 2 | 0.00 (8) | 0.00 | 0 | 0 | 0 | 56.9 / 539.4 / 0.3 | — / — | 52 | 4.978 (8) | 4.978 | — | — |
| width-beyond-class-a-rf15 bridge 71daa02 --set width_role_floor=1.5 | 8 | 8 | 0.750 | 0.750 | 2 | 0.875 | 0.994 | 2 | 0.00 (8) | 0.00 | 0 | 0 | 0 | 55.2 / 778.4 / 0.5 | — / — | 50 | 4.890 (8) | 4.890 | — | — |
| width-beyond-class-a-rf2 bridge 71daa02 --set width_role_floor=2 | 8 | 8 | 0.875 | 0.875 | 2 | 0.875 | 0.996 | 1 | 0.00 (8) | 0.00 | 0 | 0 | 0 | 55.9 / 430.3 / 0.3 | — / — | 47 | 5.247 (8) | 5.247 | — | — |

### Split C (> 100 pads)

| method | boards | ok | cp1 (clean) | xc (clean net of input; † placing method, not comparable) | k | cpk (any clean) | completion | not closed | DRC errors / board (boards) | DRC errors / board, 67 common boards | timeouts | no output | errors | CPU s median / p90 / total h | restarts median / p90 | wall s median | physics Σu (boards) | physics Σu, 67 common boards | Σu vs human (median) | module ratio (median) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| human | 67 | 67 | 1.000 | 1.000 | 1 | 1.000 | 1.000 | 0 | 0.00 (67) | 0.00 | 0 | 0 | 0 | 0.0 / 0.0 / 0.0 | — / — | 0 | 23.086 (67) | 23.086 | 1.000 | 1.000 |
| control bridge single dfbd333 fr37b1a8b | 67 | 67 | 0.776 | 0.791 | 2 | 0.776 | 0.991 | 13 | 0.07 (67) | 0.07 | 0 | 0 | 0 | 526.2 / 1446.5 / 13.0 | — / — | 414 | 24.760 (67) | 24.760 | — | — |
| width-beyond-class-a-cm3 bridge 71daa02 --set width_current_margin=3 | 67 | 67 | 0.716 | 0.731 | 2 | 0.761 | 0.990 | 17 | 0.15 (67) | 0.15 | 0 | 0 | 0 | 642.6 / 1899.4 / 15.3 | — / — | 524 | 24.792 (67) | 24.792 | — | — |
| width-beyond-class-a-rf15 bridge 71daa02 --set width_role_floor=1.5 | 67 | 67 | 0.716 | 0.731 | 2 | 0.776 | 0.990 | 17 | 0.10 (67) | 0.10 | 0 | 0 | 0 | 630.0 / 1735.9 / 14.7 | — / — | 514 | 24.726 (67) | 24.726 | — | — |
| width-beyond-class-a-rf2 bridge 71daa02 --set width_role_floor=2 | 67 | 67 | 0.761 | 0.761 | 2 | 0.791 | 0.990 | 15 | 0.09 (67) | 0.09 | 0 | 0 | 0 | 536.6 / 1529.4 / 14.1 | — / — | 415 | 24.403 (67) | 24.403 | — | — |

### 2 layers

| method | boards | ok | cp1 (clean) | xc (clean net of input; † placing method, not comparable) | k | cpk (any clean) | completion | not closed | DRC errors / board (boards) | DRC errors / board, 37 common boards | timeouts | no output | errors | CPU s median / p90 / total h | restarts median / p90 | wall s median | physics Σu (boards) | physics Σu, 37 common boards | Σu vs human (median) | module ratio (median) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| human | 37 | 37 | 1.000 | 1.000 | 1 | 1.000 | 1.000 | 0 | 0.00 (37) | 0.00 | 0 | 0 | 0 | 0.0 / 0.0 / 0.0 | — / — | 0 | 20.081 (37) | 20.081 | 1.000 | 1.000 |
| control bridge single dfbd333 fr37b1a8b | 37 | 37 | 0.811 | 0.811 | 2 | 0.811 | 0.988 | 7 | 0.03 (37) | 0.03 | 0 | 0 | 0 | 236.5 / 1246.2 / 4.6 | — / — | 168 | 21.596 (37) | 21.596 | — | — |
| width-beyond-class-a-cm3 bridge 71daa02 --set width_current_margin=3 | 37 | 37 | 0.784 | 0.811 | 2 | 0.784 | 0.990 | 7 | 0.05 (37) | 0.05 | 0 | 0 | 0 | 264.7 / 1618.5 / 5.3 | — / — | 206 | 21.415 (37) | 21.415 | — | — |
| width-beyond-class-a-rf15 bridge 71daa02 --set width_role_floor=1.5 | 37 | 37 | 0.757 | 0.757 | 2 | 0.811 | 0.987 | 9 | 0.03 (37) | 0.03 | 0 | 0 | 0 | 275.6 / 1558.2 / 5.6 | — / — | 190 | 21.337 (37) | 21.337 | — | — |
| width-beyond-class-a-rf2 bridge 71daa02 --set width_role_floor=2 | 37 | 37 | 0.811 | 0.811 | 2 | 0.838 | 0.989 | 7 | 0.03 (37) | 0.03 | 0 | 0 | 0 | 249.3 / 1461.1 / 5.3 | — / — | 170 | 21.070 (37) | 21.070 | — | — |

### 4 layers

| method | boards | ok | cp1 (clean) | xc (clean net of input; † placing method, not comparable) | k | cpk (any clean) | completion | not closed | DRC errors / board (boards) | DRC errors / board, 38 common boards | timeouts | no output | errors | CPU s median / p90 / total h | restarts median / p90 | wall s median | physics Σu (boards) | physics Σu, 38 common boards | Σu vs human (median) | module ratio (median) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| human | 38 | 38 | 1.000 | 1.000 | 1 | 1.000 | 1.000 | 0 | 0.00 (38) | 0.00 | 0 | 0 | 0 | 0.0 / 0.0 / 0.0 | — / — | 0 | 22.150 (38) | 22.150 | 1.000 | 1.000 |
| control bridge single dfbd333 fr37b1a8b | 38 | 38 | 0.763 | 0.789 | 2 | 0.763 | 0.994 | 7 | 0.11 (38) | 0.11 | 0 | 0 | 0 | 638.4 / 1541.1 / 8.7 | — / — | 512 | 23.677 (38) | 23.677 | — | — |
| width-beyond-class-a-cm3 bridge 71daa02 --set width_current_margin=3 | 38 | 38 | 0.658 | 0.658 | 2 | 0.737 | 0.991 | 12 | 0.21 (38) | 0.21 | 0 | 0 | 0 | 794.7 / 2031.6 / 10.4 | — / — | 647 | 23.909 (38) | 23.909 | — | — |
| width-beyond-class-a-rf15 bridge 71daa02 --set width_role_floor=1.5 | 38 | 38 | 0.684 | 0.711 | 2 | 0.763 | 0.993 | 10 | 0.16 (38) | 0.16 | 0 | 0 | 0 | 730.2 / 1996.8 / 9.5 | — / — | 653 | 23.850 (38) | 23.850 | — | — |
| width-beyond-class-a-rf2 bridge 71daa02 --set width_role_floor=2 | 38 | 38 | 0.737 | 0.737 | 2 | 0.763 | 0.993 | 9 | 0.13 (38) | 0.13 | 0 | 0 | 0 | 720.6 / 1751.0 / 9.1 | — / — | 643 | 23.616 (38) | 23.616 | — | — |

### 6+ layers

| method | boards | ok | cp1 (clean) | xc (clean net of input; † placing method, not comparable) | k | cpk (any clean) | completion | not closed | DRC errors / board (boards) | DRC errors / board, 0 common boards | timeouts | no output | errors | CPU s median / p90 / total h | restarts median / p90 | wall s median | physics Σu (boards) | physics Σu, 0 common boards | Σu vs human (median) | module ratio (median) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|

### Physics: valued only, and where anything was measured

Σu = `physics_total` (modules without a value count 3, 36-56 % of the sum on these boards). Σu valued = the same sum over the modules that have a value. Boards with no measured module (`observations` 0) are left out of both means; no module kind in this evaluator is layout-independent, so Σu valued is also the layout-dependent total here (see Intent physics for intent evaluations). Report-only.

| method | boards with physics | observations 0 (left out) | observations / board | Σu mean | Σu valued mean | Σu vs human (median) | Σu valued vs human (median) |
|---|---|---|---|---|---|---|---|
| human | 75 | 5 | 7.9 | 20.882 | 12.224 | 1.000 | 1.000 |
| control bridge single dfbd333 fr37b1a8b | 75 | 5 | 8.4 | 22.383 | 13.083 | — | — |
| width-beyond-class-a-cm3 bridge 71daa02 --set width_current_margin=3 | 75 | 5 | 8.4 | 22.413 | 13.113 | — | — |
| width-beyond-class-a-rf15 bridge 71daa02 --set width_role_floor=1.5 | 75 | 5 | 8.4 | 22.339 | 12.954 | — | — |
| width-beyond-class-a-rf2 bridge 71daa02 --set width_role_floor=2 | 75 | 5 | 8.4 | 22.071 | 12.729 | — | — |

### DRC error types (errors on ok attempts)

| type | human | control bridge single dfbd333 fr37b1a8b | width-beyond-class-a-cm3 bridge 71daa02 --set width_current_margin=3 | width-beyond-class-a-rf15 bridge 71daa02 --set width_role_floor=1.5 | width-beyond-class-a-rf2 bridge 71daa02 --set width_role_floor=2 |
|---|---|---|---|---|---|
| starved_thermal | 0 | 3 | 6 | 4 | 4 |
| clearance | 0 | 1 | 2 | 1 | 1 |
| copper_edge_clearance | 0 | 1 | 1 | 1 | 1 |
| hole_clearance | 0 | 0 | 1 | 1 | 0 |
## Bus scorecard (width-beyond-class-a, report-only)

Report-only (haslam.bus.scorecard): none of this enters any score. Open counts: `kicad-cli` DRC `unconnected_items` per net, or the copper graph when the DRC list is capped or missing (`opens_src`). Coupled share is shape only: it has no target and must not be rewarded. Skew budgets are keyed to the controller or interface where known; `assumed` budgets are class defaults (see haslam.bus.limits). Compare methods only on buses complete in both.

### Per class

| method | class | buses | lanes | lanes open % | complete % | vias/lane | via equal % | skew mm | layer agreement | coupled 3W | skew OK keyed | skew OK assumed | via OK % |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| human | pair | 29 | 58 | 0.0 | 100.0 | 1.00 | 91.3 | 0.51 | 0.93 | 0.88 | 2/3 | 0/0 | 100.0 |
| human | gpio_bank | 25 | 140 | 0.0 | 100.0 | 0.67 | 64.0 | 7.51 | 0.91 | 0.54 | 0/0 | 0/0 | — |
| human | unknown | 20 | 86 | 0.0 | 100.0 | 0.67 | 68.4 | 10.56 | 0.91 | 0.68 | 0/0 | 0/0 | — |
| human | connector_ribbon | 18 | 99 | 0.0 | 100.0 | 0.50 | 38.9 | 13.35 | 0.92 | 0.41 | 0/0 | 0/0 | — |
| human | serdes_lanes | 3 | 18 | 0.0 | 100.0 | 0.67 | 66.7 | 6.30 | 0.92 | 0.94 | 0/0 | 0/0 | — |
| human | sd_emmc | 3 | 14 | 0.0 | 100.0 | 1.20 | 66.7 | 6.23 | 0.92 | 0.78 | 0/0 | 1/3 | — |
| human | spi_i2s | 3 | 10 | 0.0 | 100.0 | 0.00 | 66.7 | 10.69 | 1.00 | 0.52 | 0/0 | 0/0 | — |
| human | qspi | 2 | 9 | 0.0 | 100.0 | 1.60 | 50.0 | 3.72 | 0.64 | 0.40 | 0/0 | 0/0 | — |
| human | fpga_fpga | 2 | 11 | 0.0 | 100.0 | 3.57 | 0.0 | 66.97 | 0.81 | 0.27 | 0/0 | 0/0 | — |
| human | parallel_lcd | 1 | 3 | 0.0 | 100.0 | 1.67 | 0.0 | 37.64 | 0.81 | 0.42 | 0/0 | 0/0 | — |

### Skew decomposition (A2, complete point-to-point buses of at least 3 lanes)

Each lane's length minus its bus mean, split into additive terms: `chord` straight-line pad-to-pad difference (placement and pin positions), `fan` length of the fan-in stretches beyond their straight line, `meander` serpentine excess, `turn` trunk net turning d·Σf (a parallel offset around bends), `other` the rest. Delay terms: copper length, layer speed mix, via flight. Shares are pooled covariance shares and sum to 1 per row; R² is each term alone.

| method | class | buses | chord | fan | meander | turn | other | R² chord | R² fan | R² meander | R² turn | R² other | ps: length | layer | via |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| human | gpio_bank | 19 | 0.31 | 0.02 | 0.00 | 0.33 | 0.34 | 0.47 | 0.05 | 0.00 | 0.23 | 0.20 | 1.00 | 0.00 | -0.00 |
| human | unknown | 16 | 0.45 | 0.08 | 0.00 | 0.07 | 0.41 | 0.36 | 0.19 | 0.00 | 0.06 | 0.36 | 0.99 | 0.00 | 0.01 |
| human | connector_ribbon | 16 | 0.65 | 0.08 | -0.00 | 0.16 | 0.11 | 0.80 | 0.09 | 0.00 | 0.17 | 0.06 | 0.98 | 0.00 | 0.02 |
| human | serdes_lanes | 3 | 0.24 | -0.00 | 0.13 | -0.13 | 0.76 | 0.22 | 0.02 | 0.06 | 0.24 | 0.52 | 0.84 | 0.00 | 0.16 |
| human | sd_emmc | 3 | 0.31 | 0.08 | 0.06 | 0.11 | 0.44 | 0.57 | 0.10 | 0.02 | 0.11 | 0.59 | 0.98 | 0.00 | 0.02 |
| human | spi_i2s | 3 | 0.35 | 0.08 | 0.06 | 0.17 | 0.34 | 0.71 | 0.42 | 0.04 | 0.69 | 0.59 | 0.95 | 0.00 | 0.05 |


### Router final states

| method | COMPLETED | TIMED_OUT | other | none |
|---|---|---|---|---|
| control bridge single dfbd333 fr37b1a8b | 0 | 0 | 0 | 75 |
| width-beyond-class-a-cm3 bridge 71daa02 --set width_current_margin=3 | 0 | 0 | 0 | 75 |
| width-beyond-class-a-rf15 bridge 71daa02 --set width_role_floor=1.5 | 0 | 0 | 0 | 75 |
| width-beyond-class-a-rf2 bridge 71daa02 --set width_role_floor=2 | 0 | 0 | 0 | 75 |

### Bugs

34 records, 17 signatures; top 15 (all: `bugs/BY-SIGNATURE.md`):

| signature | boards | records | count | example boards | example detail |
|---|---|---|---|---|---|
| `width-beyond-class-a-cm3 bridge 71daa02 --set width_current_margin=3:drc:starved_thermal:human-fallback` | 3 | 6 | 12 | arnarg-f3-backplane-f3-backplane, fabiansteiner-openvalve-pg-attiny404, fujinetwifi-fujinet-hardware-fujiversal-atari2600-rev1 | 3 starved_thermal error(s) beyond the human layout's 0 (fallback: human scored by evaluator 7868e10b621b, not the experiment's) |
| `width-beyond-class-a-cm3 bridge 71daa02 --set width_current_margin=3:drc:clearance:human-fallback` | 2 | 3 | 3 | arnarg-f3-backplane-f3-backplane, fantomsam-nixie-clock-dcf-rtc-dcf-hw | 1 clearance error(s) beyond the human layout's 0 (fallback: human scored by evaluator 7868e10b621b, not the experiment's) |
| `width-beyond-class-a-rf15 bridge 71daa02 --set width_role_floor=1.5:drc:starved_thermal:human-fallback` | 2 | 3 | 10 | arnarg-f3-backplane-f3-backplane, demarco-dmh-dual-vca-mk2-dmh-dual-vca-mk2-pcb-1 | 4 starved_thermal error(s) beyond the human layout's 0 (fallback: human scored by evaluator 7868e10b621b, not the experiment's) |
| `width-beyond-class-a-rf2 bridge 71daa02 --set width_role_floor=2:drc:copper_edge_clearance:human-fallback` | 2 | 2 | 3 | hasan-abuzaid-nft-hydroponic-controller-nft-hydroponic-controller, nanassound-eurorack-nanassound-europlatvorm | 1 copper_edge_clearance error(s) beyond the human layout's 0 (fallback: human scored by evaluator 98dc632c1679, not the experiment's) |
| `control bridge single dfbd333 fr37b1a8b:drc:clearance:human-fallback` | 1 | 2 | 2 | fantomsam-nixie-clock-dcf-rtc-dcf-hw | 1 clearance error(s) beyond the human layout's 0 (fallback: human scored by evaluator 7868e10b621b, not the experiment's) |
| `control bridge single dfbd333 fr37b1a8b:drc:copper_edge_clearance:human-fallback` | 1 | 2 | 2 | nanassound-eurorack-nanassound-europlatvorm | 1 copper_edge_clearance error(s) beyond the human layout's 0 (fallback: human scored by evaluator 98dc632c1679, not the experiment's) |
| `control bridge single dfbd333 fr37b1a8b:drc:hole_clearance:human-fallback` | 1 | 1 | 1 | nanassound-eurorack-nanassound-europlatvorm | 1 hole_clearance error(s) beyond the human layout's 0 (fallback: human scored by evaluator 98dc632c1679, not the experiment's) |
| `control bridge single dfbd333 fr37b1a8b:drc:starved_thermal:human-fallback` | 1 | 2 | 6 | arnarg-f3-backplane-f3-backplane | 3 starved_thermal error(s) beyond the human layout's 0 (fallback: human scored by evaluator 7868e10b621b, not the experiment's) |
| `width-beyond-class-a-cm3 bridge 71daa02 --set width_current_margin=3:drc:copper_edge_clearance:human-fallback` | 1 | 1 | 1 | nanassound-eurorack-nanassound-europlatvorm | 1 copper_edge_clearance error(s) beyond the human layout's 0 (fallback: human scored by evaluator 98dc632c1679, not the experiment's) |
| `width-beyond-class-a-cm3 bridge 71daa02 --set width_current_margin=3:drc:hole_clearance:human-fallback` | 1 | 1 | 1 | nanassound-eurorack-nanassound-europlatvorm | 1 hole_clearance error(s) beyond the human layout's 0 (fallback: human scored by evaluator 98dc632c1679, not the experiment's) |
| `width-beyond-class-a-cm3 bridge 71daa02 --set width_current_margin=3:drc:items_not_allowed:human-fallback` | 1 | 1 | 1 | fabiansteiner-openvalve-pg-attiny404 | 1 items_not_allowed error(s) beyond the human layout's 0 (fallback: human scored by evaluator 98dc632c1679, not the experiment's) |
| `width-beyond-class-a-rf15 bridge 71daa02 --set width_role_floor=1.5:drc:clearance:human-fallback` | 1 | 2 | 2 | fantomsam-nixie-clock-dcf-rtc-dcf-hw | 1 clearance error(s) beyond the human layout's 0 (fallback: human scored by evaluator 7868e10b621b, not the experiment's) |
| `width-beyond-class-a-rf15 bridge 71daa02 --set width_role_floor=1.5:drc:copper_edge_clearance:human-fallback` | 1 | 2 | 2 | nanassound-eurorack-nanassound-europlatvorm | 1 copper_edge_clearance error(s) beyond the human layout's 0 (fallback: human scored by evaluator 98dc632c1679, not the experiment's) |
| `width-beyond-class-a-rf15 bridge 71daa02 --set width_role_floor=1.5:drc:hole_clearance:human-fallback` | 1 | 1 | 1 | nanassound-eurorack-nanassound-europlatvorm | 1 hole_clearance error(s) beyond the human layout's 0 (fallback: human scored by evaluator 98dc632c1679, not the experiment's) |
| `width-beyond-class-a-rf2 bridge 71daa02 --set width_role_floor=2:drc:clearance:human-fallback` | 1 | 2 | 2 | fantomsam-nixie-clock-dcf-rtc-dcf-hw | 1 clearance error(s) beyond the human layout's 0 (fallback: human scored by evaluator 7868e10b621b, not the experiment's) |

Not DRC findings (crashes, exceptions, translation and harness bugs), 0 signatures:

| signature | boards | records | count | example boards | example detail |
|---|---|---|---|---|---|
