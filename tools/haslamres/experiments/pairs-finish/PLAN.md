<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# pairs-finish: differential pairs re-laid as one object in finish

**Question.** Does finish's part `pairs` (`haslam.route.pair_relay`), run first, give coupled pairs on routed boards without costing completion or errors, once the other finish parts work on its copper?

**Arms.** Control: current main's bridge recipe. Treatment: the same with `finish_parts` = pairs, tails, taut, power, planes, return_vias. Finish gives the part a budget of its own (`finish.need`), so routing has the same work in both arms.

**Boards.** The default sprint suites, seeds 0 and 1. Boards without a detected pair of tier `rule` or `interface` are inert and reported apart.

**Endpoints** (per board, paired by seed, boards resampled):
1. Opens and KiCad errors of the finished board (guard: identical routing up to finish, so a difference comes from the part or from noise; look at each board that differs).
2. `haslam.bus.scorecard`, tiers rule and interface, lanes of 3 mm or longer: `coupled_3w`, `skew_mm`, `vias_lane`.
3. CPU of the run, and the part's seconds in finish's report (they fit its `finish.NEED` row).

**Decision.** Make `pairs` the first of `finish.PARTS` when coupling rises (95 % interval above 0), and opens, errors, skew and vias are nondominated against the control. Otherwise it stays optional. Undecided is a valid outcome.

**Before it runs.** The offline test on stored routed boards must pass: no board with more errors or opens, coupling interval above 0.
