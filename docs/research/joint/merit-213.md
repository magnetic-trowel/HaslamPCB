<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# The merit comparison: every method on the 213 merit boards (merit-500r3, merit-500r3k)

Scope: what the October 2026 comparison of all our merit methods measured, on which boards, under which rules, and what it does and does not decide. Not here: the methods -> the linked pages; later comparisons on the same boards -> [s2-merit213](#re-baseline-s2-merit213).
Keys: merit-500, merit-500r, merit-500r2, merit-500r3, merit-500r3k, 500-board comparison, 213 merit boards, merit suite, merit arms, pnr vs haslam, lm-base, pruned arms, task spec 8, score v7, s2-merit213

**Status:** finished on 213 boards, 2026-10-30; the planned 500-board result does not exist. **Written up:** 2026-12-25, recomputed from the stored runs (`$HASLAM_RESULTS/experiments/merit-500r3`, `merit-500r3k`: `results.csv`, `REPORT.md`; recipe [merit-restart.sh](../../../tools/haslamres/experiments/merit-restart.sh)). All numbers below are measured.

## Verdicts

- **haslam staged and the joint loop beat every pnr method on clean boards.** Staged vs jc: 16 boards clean only with staged, 2 only with jc (exact McNemar p 0.0013); fewer opens on 64 boards, more on 27. Joint loop vs jc: 18 against 1. No pnr method cleaned a board that no haslam-router method cleaned.
- **haslam's bridge leaves fewer opens than haslam's own placement.** Staged vs bridge on the human placement: clean 13 against 8 (p 0.38, undecided); opens fewer on 13 boards, more on 55 (p 3e-7).
- **Joint loop vs staged: undecided on clean** (4 against 1), more opens on 50 boards and fewer on 21 (p 0.0008).
- **All haslam-router methods beat Freerouting 2.5.0 on the human placement** (staged 43 against 0, bridge 38 against 0).
- **autoplace with haslam's router equals jc on clean** (14 against 12) and loses to staged (4 against 16, p 0.012; more opens).
- **Among the pnr arms nothing beats jc.** jc2_fix (opens Δlog1p −0.015 [−0.059, +0.026]) and hjc_press tie it on clean; pjc2 leaves slightly more opens (+0.047 [+0.010, +0.090]); anneal_phys, repair, grad_phys and combo leave more (+0.19 to +0.24, every interval above 0).
- **Not decided here:** anything on the other 287 boards, seed-to-seed spread (k = 1), and today's code, tasks and scorer ([limits](#limits)).

## Results

213 boards, attempt 0 (each attempt is a best of restarts within one wall budget). Opens leave out runs without output.

| method | kind | cp1 | completion | boards with opens | no output | opens | CPU h |
|---|---|---|---|---|---|---|---|
| human layout | reference | 0.225 | 0.949 | 36 | 0 | 1,948 | |
| [haslam joint loop](haslam-joint-loop.md) | joint-fixed | **0.305** | 0.898 | 72 | 6 | 5,675 | 133 |
| [haslam staged](haslam-staged.md) | joint-fixed | 0.291 | 0.906 | 69 | 6 | 4,884 | 127 |
| [haslam bridge](../routing/haslam-freerouting-bridge.md) | route | 0.268 | **0.927** | **53** | 4 | 6,160 | 107 |
| [haslam critical+bridge](../routing/haslam-critical-copper.md) | route | 0.263 | 0.916 | 70 | 0 | 8,639 | 98 |
| [autoplace sa-loop, haslam router](../placement/autoplace-haslam-router.md) | place-fixed | 0.235 | 0.791 | 98 | 15 | 8,649 | 29 |
| [pnr pjc2](pour-models.md#pour-damage-maps-in-jc-t4) | joint-fixed | 0.230 | 0.842 | 97 | 12 | 4,644 | 151 |
| [pnr jc2_fix](jc.md#jc2-jc-hardened) | joint-fixed | 0.230 | 0.847 | 93 | 12 | 4,050 | 142 |
| [pnr jc](jc.md#jc) | joint-fixed | 0.225 | 0.850 | 91 | 12 | 4,386 | 149 |
| [pnr hjc_press](jc-extensions.md#harmonic-field-routing-and-field-pressure) | joint-fixed | 0.225 | 0.847 | 96 | 11 | 4,770 | 154 |
| [pnr combo](combo.md) | joint-fixed | 0.221 | 0.769 | 90 | 25 | 2,817 | 156 |
| [pnr grad_phys](forces-and-fields.md#soft-route-gradients-ideas-22-23-17) | joint-fixed | 0.216 | 0.822 | 104 | 10 | 5,599 | 145 |
| [pnr repair](anneal-and-repair.md) | joint-fixed | 0.216 | 0.808 | 104 | 13 | 5,605 | 139 |
| [pnr anneal_phys](anneal-and-repair.md) | joint-fixed | 0.207 | 0.820 | 108 | 10 | 6,287 | 151 |
| [pnr route_only](engine.md) | route | 0.188 | 0.843 | 100 | 12 | 3,181 | 6.8 |
| Freerouting 2.5.0 | route | 0.089 | 0.834 | 162 | 1 | 8,642 | 11 |

cp1 by split (split A, 15 boards: 0.667 for the haslam and pnr methods, autoplace 0.533, Freerouting 0.400) and on the 48 boards whose human layout is clean:

| method | B (72) | C (126) | human-clean (48) |
|---|---|---|---|
| staged | 0.458 | 0.151 | 0.812 |
| joint loop | 0.458 | 0.175 | 0.833 |
| bridge | 0.319 | 0.190 | 0.896 |
| critical+bridge | 0.347 | 0.167 | 0.875 |
| autoplace, haslam router | 0.347 | 0.135 | 0.625 |
| jc | 0.375 | 0.087 | 0.708 |
| Freerouting 2.5.0 | 0.139 | 0.024 | 0.354 |

**Physics** (module total Σu, only boards both methods route fully with the same modules missing; boards lower / higher): critical+bridge vs bridge 48 / 12; joint loop vs staged 33 / 22; staged vs bridge 25 / 38; jc vs joint loop 19 / 25; jc vs staged 24 / 21; staged vs human 19 / 34. jc shows no physics advantage.

## Setup

- **Code.** pnr arms: engine at `7b50773`, 120 CPU-s per attempt. Staged, joint loop, bridge and critical+bridge: haslam `78d3de7`. autoplace: `54be032` with haslam `1650f8e`. All under `tools/haslamres/restart.py` (4 attempts at a time, 900 s × √(footprints / 40)). The recipe on main later moved to haslam `9a21bbf`.
- **Judge.** Task spec 8, score v7, DRC evaluator `98dc632c1679`, physics evaluator `7a034daa028b`, KiCad 10.0.7; runs 2026-10-27 to 30. The human rows were rescored later with another evaluator (`7868e10b621b`), so method against human mixes evaluators; method against method does not.
- **Pruned arms.** 13 pnr arms were stopped on 2026-10-29 as near-duplicates or inferior and have no result here: seq, seq_phys, seq_collapse, negotiate, anneal, beam, combo_full, jc_lv, jc_full, xf_h, qd, pjc2_lv_nopol, jc2_fixmp_lv; also haslam critical soft.
- **Forerunners, superseded:** `merit-500` (no restart wrapper, 145 boards for our methods), `merit-500r` (45–75 boards), `merit-500-pnrfast` (14–19), `merit-500r2`.

## Limits

1. **213 boards, not 500.** On 2026-10-28 the series was cut to the boards with merit work running or finished. Only the human layout (cp1 0.214), Freerouting 2.5.0 (0.076) and the Freerouting fork's master (0.120) have all 500.
2. **The 213 were picked by job completion, not at random, and are smaller and easier:** median pads 132 against 185 on the other 287, largest board 3,025 against 12,134, human layout clean 0.225 against 0.206, Freerouting clean 0.089 against 0.066.
3. **Unwinnable boards.** On 95 of the 213 the fixed input already has a placement-type DRC error, so no method that keeps it can be clean: cp1 is compressed.
4. **Summed opens are a ten-board number:** the 10 boards above 1,000 pads hold 67–86 % of the haslam methods' opens. Read the paired board counts.
5. **Mixed task kinds.** Route methods keep the human placement; the others place under a fixed interface.
6. **Old tasks and scorer.** Spec 8 left the human's copper pours in the task (removed at spec 12) and unused inner layers (spec 11); score v7 charged a method with errors the input already had. Do not compare these numbers with runs at the [current versions](../../STATE.md#versions).

## Re-baseline: s2-merit213

Same boards, 2026-11-21, haslam `44041bc`, task spec 11, score v12, DRC evaluator `7868e10b621b`, k = 1, 3,600 s base budget (place-and-route 8,000 s) in place of 900 s:

| method | cp1 | completion | boards with opens | cp1 on the 113 winnable boards |
|---|---|---|---|---|
| human layout | 0.225 | 0.949 | 36 | 0.425 |
| haslam place-and-route, completion-first | 0.296 | 0.934 | 59 | 0.558 |
| haslam joint loop | 0.277 | 0.943 | 71 | 0.522 |
| haslam bridge | 0.272 | 0.969 | 48 | 0.513 |
| haslam critical+bridge | 0.258 | 0.958 | 67 | |
| Freerouting fork | 0.160 | 0.898 | | |

As in October, haslam's own methods lead and Freerouting trails; among them the order changed (October: joint loop 0.305, staged 0.291, bridge 0.268), by differences this k = 1 run does not resolve. What it corrected: [audit-2611b](../audit-2611b.md#corrected-beliefs).
