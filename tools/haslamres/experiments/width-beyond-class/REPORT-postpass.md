<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# post-pass arms vs their own control output (147 boards, subset `power`)

## Width (mean of seeds per board; arm - control with 95 % board bootstrap)

| arm | boards | deficit | Δ deficit [CI] | share_x | Δ share_x [CI] | share_neck | Δ share_neck [CI] |
|---|---|---|---|---|---|---|---|
| control | 147 | 0.249 | - | 0.442 | - | 0.092 | - |
| widen | 147 | 0.233 | -0.016 [-0.022, -0.011] | 0.411 | -0.031 [-0.044, -0.020] | 0.076 | -0.016 [-0.026, -0.008] |
| widen_class | 147 | 0.231 | -0.018 [-0.024, -0.012] | 0.407 | -0.035 [-0.048, -0.023] | 0.072 | -0.020 [-0.032, -0.011] |
| zones_pads | 147 | 0.249 | 0.000 [0.000, 0.000] | 0.303 | -0.139 [-0.163, -0.116] | 0.061 | -0.031 [-0.043, -0.020] |
| zones_neck | 147 | 0.249 | 0.000 [0.000, 0.000] | 0.310 | -0.132 [-0.155, -0.110] | 0.063 | -0.029 [-0.041, -0.019] |

## Cost

| arm | boards | cp1 | cpk | clean +/- vs control (runs) | completion | DRC errors / run | invalid | fallbacks | zones added / run | tombstone warnings (arm - control) |
|---|---|---|---|---|---|---|---|---|---|---|
| control | 147 | 0.503 | 0.510 | +0 / -0 | 0.975 | 17.26 | 0 | 0 | 0.0 | - |
| widen | 147 | 0.503 | 0.510 | +0 / -0 | 0.975 | 17.26 | 0 | 0 | 0.0 | 0 |
| widen_class | 147 | 0.503 | 0.510 | +0 / -0 | 0.975 | 17.26 | 0 | 0 | 0.0 | 0 |
| zones_pads | 147 | 0.510 | 0.517 | +2 / -0 | 0.975 | 17.22 | 0 | 1 | 46.7 | 1624 |
| zones_neck | 147 | 0.503 | 0.510 | +0 / -0 | 0.975 | 17.26 | 0 | 0 | 34.9 | -2 |

No-outline guard (power_copper 5b06c39) applied after the fact, runs: {'zones_pads': 10, 'zones_neck': 10}

## DRC errors by type (all runs)

| type | control | widen | widen_class | zones_pads | zones_neck |
|---|---|---|---|---|---|
| solder_mask_bridge | 1725 | 1725 | 1725 | 1718 | 1724 |
| copper_edge_clearance | 1498 | 1498 | 1498 | 1498 | 1498 |
| clearance | 972 | 972 | 972 | 972 | 972 |
| hole_clearance | 227 | 227 | 227 | 227 | 227 |
| invalid_outline | 144 | 144 | 144 | 144 | 144 |
| drill_out_of_range | 110 | 110 | 110 | 110 | 110 |
| annular_width | 72 | 72 | 72 | 72 | 72 |
| footprint_type_mismatch | 70 | 70 | 70 | 70 | 70 |
| shorting_items | 58 | 58 | 58 | 58 | 58 |
| courtyards_overlap | 48 | 48 | 48 | 48 | 48 |
| items_not_allowed | 38 | 38 | 38 | 38 | 38 |
| starved_thermal | 34 | 34 | 34 | 29 | 34 |
| unresolved_variable | 28 | 28 | 28 | 28 | 28 |
| malformed_courtyard | 20 | 20 | 20 | 20 | 20 |
| pth_inside_courtyard | 12 | 12 | 12 | 12 | 12 |
| npth_inside_courtyard | 10 | 10 | 10 | 10 | 10 |
| zones_intersect | 8 | 8 | 8 | 8 | 8 |
