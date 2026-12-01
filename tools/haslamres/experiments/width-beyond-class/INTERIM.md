<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# width-beyond-class: 25 % look (2026-11-29, width-beyond-class-af at 27/106 jobs)

Interim, not a verdict. sprint-frontier, boards with both seeds of rf15 (20 boards with width rows), subset power,
mean of seeds, width_human option set d:

| arm | deficit | share_x | share_neck | method - human floor, deficit |
|---|---|---|---|---|
| control (288a499c) | 0.237 | 0.480 | 0.085 | 0.187 [0.135, 0.238] |
| rf15 (width_role_floor=1.5) | 0.182 | 0.366 | 0.078 | 0.132 [0.086, 0.179] |
| rf2 (width_role_floor=2) | 0.180 | 0.371 | 0.134 | 0.130 [0.081, 0.181] |

exp report (14 boards paired): cp1 0.143 -> 0.143 both arms, completion 0.982 -> 0.978 (rf15) / 0.977 (rf2), p 0.63.
rf2 widens no more than rf15 and necks more (share_neck 0.085 -> 0.134): a wider planned class meets more pads it cannot
enter. Post-pass campaign (exp-width-beyond-class): not started yet.

## 25 % of width-beyond-class-a (sprint-quality, 18 boards with width rows) and first 27 post-pass boards

| arm (quality sprint) | deficit | share_x | share_neck |
|---|---|---|---|
| control | 0.310 | 0.500 | 0.044 |
| cm3 | 0.304 | 0.489 | 0.065 |
| rf15 | 0.282 | 0.461 | 0.057 |
| rf2 | 0.253 | 0.451 | 0.059 |

cm3 does almost nothing, as predicted (DC-plan currents on 499 of 1,682 power nets). Post-pass, 27 boards: widen
deficit -0.018 [-0.035, -0.005], widen_class -0.021, zone arms share_x -0.17 / -0.15, no cost change once the
no-outline guard is applied (acmo0-pedalboard: added zones invalid on a board without a closed outline; fixed in
power_copper 5b06c39, applied after the fact as the untouched output); zones_pads +189 tombstone warnings, zones_neck 0.

## width-beyond-class-af final (sprint-frontier, 53 boards, seeds 0-1); WIDTH.md in its folder

| arm | deficit | paired Δ deficit per run [95 %] | share_x | share_neck | cp1 | completion | starved_thermal |
|---|---|---|---|---|---|---|---|
| control | 0.250 (60 boards) | - | 0.477 | 0.112 | 0.245 | 0.973 | 0 |
| rf15 | 0.217 | -0.034 [-0.047, -0.020] | 0.443 | 0.124 | 0.226 (-1) | 0.970 | 12 |
| rf2 | 0.211 | -0.040 [-0.056, -0.024] | 0.417 | 0.165 | 0.207 (-2) | 0.970 | 20 |
Gap to the human floor (deficit): 0.206 -> 0.172 (rf15), 0.166 (rf2). Part 3 (rf15z) re-tests rf15 with poured layers left alone.

## Re-routing arms, final width (paired per board and seed, option set d, subset power)

| suite | arm | runs | Δ deficit [95 %] | Δ share_x | Δ share_neck |
|---|---|---|---|---|---|
| quality | cm3 | 146 | +0.004 [-0.007, +0.015] | +0.007 | +0.035 [+0.015, +0.059] |
| quality | rf15 | 146 | -0.027 [-0.040, -0.013] | -0.016 | +0.052 |
| quality | rf2 | 146 | -0.039 [-0.058, -0.020] | -0.050 | +0.081 |
| frontier | rf15 | 106 | -0.034 [-0.047, -0.020] | -0.043 | +0.027 |
| frontier | rf2 | 106 | -0.040 [-0.056, -0.024] | -0.068 | +0.068 |
| frontier | rf15z | 106 | -0.026 [-0.038, -0.014] | -0.041 [-0.080, -0.005] | +0.024 [+0.000, +0.051] |
Every planned-width arm raises share_neck: a wider class meets more pads it cannot enter, the fork retries the whole
connection at the board minimum and start_necked keeps the net there (power-net-track-width.md W2). The neck fixes of
the power-width study (start_necked off, pin-local neck) and the role floor are complementary.
| quality | rf15z | 146 | -0.021 [-0.033, -0.010] | -0.018 | +0.048 [+0.025, +0.073] |

## Part 4 (d), preliminary at 16/128 boards (2026-12-01)

control outputs: wc_zn deficit -0.016 [-0.038, -0.002], share_x 0.407 -> 0.239 (-0.168 [-0.237, -0.103]), cp1/completion/DRC
equal, tombstone +1. rf15z outputs: widen_class share_x -0.019, zones_neck -0.121, wc_zn -0.129 [-0.196, -0.073], no cost.
Full (d) path on these boards: share_x 0.407 (control-w48) -> 0.361 (rf15z) -> 0.232 (rf15z + wc_zn).
