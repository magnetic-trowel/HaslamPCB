<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Two physics tests on stored boards, 2026-12: filter coupling and copper rings

Scope: tests 7 and 8 of [unbuilt-2612](unbuilt-2612.md#tests-nobody-has-run), read against the kill rules written there before the runs. Tests 4 and 6 still run; test 5 is finished, not written up here.
Keys: CT25, CT6, filter bypass, series inductor, ferrite, mutual capacitance, shorted turn, copper ring, stray field, filter_coupling.py, ring_loss.py

**Data:** 110 boards, each with a human layout and a finished joint run of ours (c47c7ad3); 50 also with a route-only run on the human placement. No new routing.
**Code:** `tools/research/diagnostics/test-physics-2612/`: `census.py` (which parts), `filter_coupling.py` (7), `ring_loss.py` (8), `read_7_8.py`. Kept as run: they expect a board list and an output folder in `$S`.

## 7. Copper that couples around a filter part (CT25)

**Dead as a cause worth a check** (2026-12-25; kill rule fired).

- **Tried:** the capacitance Cm between the copper on the two sides of each series inductor or ferrite with a capacitor beside it, from the electrostatic solve of the whole board. Ratio = part impedance × ωCm at 30 MHz; at 1 the copper passes as much as the part. Rule: ceiling above the part's own attenuation up to 30 MHz on 9 of 10 boards.
- **Evidence (measured):**

| Layout | boards (parts) | boards under 1 | median ratio | largest | Cm median / 90th percentile, pF |
|---|---|---|---|---|---|
| human | 31 (62) | 31 | 0.002 | 0.32 | 0.007 / 0.09 |
| ours, joint | 31 (62) | 30 (97 %) | 0.002 | 1.53 | 0.04 / 1.2 |
| ours, route only | 13 (25) | 12 (92 %) | 0.007 | 1.44 | 0.05 / 0.6 |

- **Why:** a few hundredths of a picofarad are over 100 kΩ at 30 MHz.
- **What is ours to note:** routing on the human placement raises Cm 5.8 times in the median (20 of 25 parts); the joint flow 1.3 times, with a long tail (largest 48 pF, across a ferrite). The two boards above 1 have 33 and 47 µH inductors.
- **Limits:** strict converter input filters exist on 4 of the 110 boards (3 measured, ratio at most 0.015), so the test covers every such series part instead. 19 ferrites carry an assumed 600 Ω. Inductors count as ideal; their own winding capacitance lowers their attenuation, which makes the rule fire more easily, not less. Coupling through a third net, and magnetic coupling, are not covered. One further board returned zero for every capacitance and is left out as not measured.
- **Reopen if:** the question is above 30 MHz (the ratio of an inductor grows with f²), or boards with real mains or cable filters enter the set.

## 8. Closed copper rings under inductors (CT6)

**Undecided** (2026-12-25): the kill rule has not fired, and half of the first run did not measure the rings.

- **Tried:** the inductor as one winding loop over the board, with the whole ripple energy in its air field, so an upper bound for any real part. Loss in the copper with each ring closed, minus the loss with the ring slit. Rule: under 1 % of the stage's loss on every board.
- **Evidence (measured, first run):** of 117 inductor layouts (51 human, 49 joint, 17 route only), 47 have a ring of copper round a hole that reaches under the part. In 24 of these the slit removed no copper, because the ring reached beyond the 4 mm window: **not measured**, although the raw output says 0. Of the other 23, one passes 1 %: a human layout, 15 µH at 24 V, 18 mW or 1.4 % of the stage. Largest of ours: 0.16 %.
- **Not yet known:** `ring_loss.py` as committed takes a window that holds every ring within 30 mm of the part and records the copper each slit removes; the 22 boards with rings are queued again. One has finished, none of its four inductor layouts above 0.01 % (one reads −0.13 %, which shows the noise of the difference).
- **Beside the rule:** all copper round the inductor, rings or not, takes 2.8 % of the stage's loss in the median, for ours and human alike (same upper bound).
- **Limits:** ripple at duty 1/2; currents and switching frequency are class estimates on most boards; without a readable inductance 30 % ripple is assumed; rings closed through vias across layers are not found; holes under 1 mm² are left out; one joint layout failed.
- **Decides it:** the rerun. If every board is under 1 %, dead. If only the one human layout stays above, the bound itself has to be tightened with that part's real stray field before anything is built.
- **If it survives:** a shorted-turn check in the evaluator, which names the ring and the loss, on the search already in `ring_loss.py`. Expected cost: about a day, and 5 to 60 CPU-s per inductor. Not started.
