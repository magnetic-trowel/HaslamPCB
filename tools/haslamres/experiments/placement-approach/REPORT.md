<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Haslam-placed arms on the power width bench

Seeds 1,2,3; neck mm and physics width fails are means over the seeds that finished (n).

| arm | board | n | neck mm | phys fails | unrouted | DRC errors | hot loop max / hand | after repair | wall s |
|---|---|---|---|---|---|---|---|---|---|
| nd_corridor_end | buck_tssop | 3/3 | 3.9 | 0.0 | 0 | 0 | - | - | 26 |
| nd_corridor_end | dense_cross | 3/3 | 13.4 | 0.0 | 0 | 0 | - | - | 35 |
| nd_corridor_end | ldo_sot23 | 3/3 | 0.3 | 0.0 | 0 | 0 | - | - | 18 |
| nd_corridor_end | obd_u301 | 3/3 | 29.0 | 3.3 | 2 | 0 | - | - | 63 |
| rails_whole+rwr+z | buck_tssop | 3/3 | 0.0 | 0.0 | 0 | 0 | - | - | 173 |
| rails_whole+rwr+z | dense_cross | 3/3 | 3.6 | 1.3 | 0 | 0 | - | - | 364 |
| rails_whole+rwr+z | ldo_sot23 | 3/3 | 0.0 | 0.0 | 0 | 0 | - | - | 56 |
| rails_whole+rwr+z | obd_u301 | 3/3 | 31.2 | 4.0 | 0 | 0 | - | - | 118 |
| hp+ndce | buck_tssop | 3/3 | 8.5 | 0.0 | 0 | 0 | 0.85 | - | 28 |
| hp+ndce | dense_cross | 3/3 | 10.3 | 0.7 | 0 | 0 | 1.05 | - | 41 |
| hp+ndce | ldo_sot23 | 3/3 | 1.4 | 0.0 | 0 | 0 | 1.25 | - | 20 |
| hp+ndce | obd_u301 | 3/3 | 27.7 | 3.3 | 1 | 0 | 1.06 | - | 58 |
| hp+ndce+rep | buck_tssop | 3/3 | 8.5 | 0.0 | 0 | 0 | 0.85 | 1.00 | 31 |
| hp+ndce+rep | dense_cross | 3/3 | 10.3 | 0.7 | 0 | 0 | 1.05 | 1.00 | 46 |
| hp+ndce+rep | ldo_sot23 | 3/3 | 1.4 | 0.0 | 0 | 0 | 1.25 | 1.00 | 24 |
| hp+ndce+rep | obd_u301 | 3/3 | 27.7 | 3.3 | 1 | 0 | 1.06 | 1.00 | 63 |
| hp+rwrz | buck_tssop | 3/3 | 0.3 | 0.0 | 0 | 0 | 0.85 | - | 136 |
| hp+rwrz | dense_cross | 3/3 | 3.5 | 1.3 | 0 | 0 | 1.05 | - | 608 |
| hp+rwrz | ldo_sot23 | 3/3 | 0.7 | 0.0 | 0 | 0 | 1.25 | - | 121 |
| hp+rwrz | obd_u301 | 3/3 | 7.7 | 3.3 | 1 | 0 | 1.06 | - | 302 |
| hp+rwrz+rep | buck_tssop | 3/3 | 0.0 | 0.0 | 0 | 0 | 0.85 | 1.00 | 121 |
| hp+rwrz+rep | dense_cross | 2/3 | 0.9 | 1.0 | 0 | 0 | 1.05 | 1.00 | 1284 |
| hp+rwrz+rep | ldo_sot23 | 3/3 | 0.0 | 0.0 | 0 | 0 | 1.25 | 1.00 | 124 |
| hp+rwrz+rep | obd_u301 | 3/3 | 5.6 | 3.0 | 1 | 0 | 1.06 | 1.09 | 411 |
| hpa+ndce | buck_tssop | 3/3 | 4.3 | 0.0 | 0 | 0 | 0.85 | - | 28 |
| hpa+ndce | dense_cross | 3/3 | 8.9 | 0.3 | 0 | 0 | 1.05 | - | 47 |
| hpa+ndce | ldo_sot23 | 3/3 | 4.9 | 0.0 | 0 | 0 | 1.25 | - | 20 |
| hpa+ndce | obd_u301 | 3/3 | 15.2 | 3.0 | 3 | 0 | 1.06 | - | 62 |
| hpa+rwrz | buck_tssop | 3/3 | 0.4 | 0.3 | 0 | 0 | 0.85 | - | 160 |
| hpa+rwrz | dense_cross | 3/3 | 22.3 | 1.3 | 0 | 0 | 1.05 | - | 485 |
| hpa+rwrz | ldo_sot23 | 3/3 | 0.6 | 0.0 | 0 | 0 | 1.25 | - | 133 |
| hpa+rwrz | obd_u301 | 3/3 | 18.9 | 3.7 | 0 | 0 | 1.06 | - | 299 |
| hpa+rwrz+rep | buck_tssop | 3/3 | 0.1 | 0.3 | 0 | 0 | 0.85 | 1.00 | 155 |
| hpa+rwrz+rep | dense_cross | 2/3 | 0.9 | 0.5 | 0 | 0 | 1.05 | 1.09 | 1244 |
| hpa+rwrz+rep | ldo_sot23 | 3/3 | 0.6 | 0.0 | 0 | 0 | 1.25 | 1.00 | 121 |
| hpa+rwrz+rep | obd_u301 | 3/3 | 19.2 | 3.3 | 0 | 0 | 1.06 | 1.09 | 370 |

## Paired (same board and seed): arm - baseline

| arm | baseline | pairs | Δ neck mm (mean) | better / worse (0.5 mm band) | Δ phys fails | Δ unrouted | Δ DRC errors | hot loop > 1.2 x | verdict by the rule |
|---|---|---|---|---|---|---|---|---|---|
| hp+rwrz | rails_whole+rwr+z | 12 | -5.7 | 5 / 3 | -2 | +1 | +0 | 1 | worse (rule) |
| hp+ndce | nd_corridor_end | 12 | +0.4 | 4 / 7 | +2 | -1 | +0 | 1 | worse (rule) |
| hpa+rwrz | hp+rwrz | 12 | +7.5 | 1 / 4 | +2 | -1 | +0 | 0 | worse |
| hpa+ndce | hp+ndce | 12 | -3.7 | 6 / 2 | -2 | +2 | +0 | 0 | worse (rule) |
| hp+rwrz+rep | hp+rwrz | 11 | -0.8 | 3 / 1 | -1 | +0 | +0 | 0 | better |
| hp+ndce+rep | hp+ndce | 12 | +0.0 | 0 / 0 | +0 | +0 | +0 | 0 | undecided |
| hpa+rwrz+rep | hpa+rwrz | 11 | -0.3 | 2 / 1 | -2 | +0 | +0 | 0 | better |

## Seed portfolio: hp+rwrz, placement seeds 1-6, best routed result per board

| board | seeds run | best seed | best: unrouted, DRC, phys fails, neck mm | single seed (seeds in --seeds): mean neck, fails | worst single seed neck | hot loop max / hand of the best |
|---|---|---|---|---|---|---|
| buck_tssop | 6 | 1 | 0, 0, 0, 0.0 | 0.3, 0.0 | 0.9 | 0.81 |
| dense_cross | 6 | 4 | 0, 0, 0, 6.3 | 3.5, 1.3 | 8.6 | 1.29 |
| ldo_sot23 | 6 | 4 | 0, 0, 0, 0.0 | 0.7, 0.0 | 2.0 | 1.27 |
| obd_u301 | 6 | 3 | 0, 0, 3, 7.7 | 7.7, 3.3 | 13.0 | 0.80 |
