<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# post-pass arms vs their own control output (128 boards, subset `power`)

## Width (mean of seeds per board; arm - control with 95 % board bootstrap)

| arm | boards | deficit | Δ deficit [CI] | share_x | Δ share_x [CI] | share_neck | Δ share_neck [CI] |
|---|---|---|---|---|---|---|---|
| control | 128 | 0.227 | - | 0.418 | - | 0.116 | - |
| widen_class | 128 | 0.214 | -0.013 [-0.018, -0.008] | 0.391 | -0.027 [-0.039, -0.017] | 0.100 | -0.016 [-0.026, -0.008] |
| zones_neck | 128 | 0.227 | 0.000 [0.000, 0.000] | 0.288 | -0.130 [-0.155, -0.107] | 0.081 | -0.035 [-0.047, -0.024] |
| wc_zn | 128 | 0.215 | -0.012 [-0.017, -0.008] | 0.279 | -0.139 [-0.165, -0.115] | 0.074 | -0.042 [-0.057, -0.028] |

## Cost

| arm | boards | cp1 | cpk | clean +/- vs control (runs) | completion | DRC errors / run | invalid | fallbacks | zones added / run | tombstone warnings (arm - control) |
|---|---|---|---|---|---|---|---|---|---|---|
| control | 128 | 0.562 | 0.586 | +0 / -0 | 0.982 | 11.91 | 0 | 0 | 0.0 | - |
| widen_class | 128 | 0.562 | 0.586 | +0 / -0 | 0.982 | 11.91 | 0 | 0 | 0.0 | 0 |
| zones_neck | 128 | 0.562 | 0.586 | +0 / -0 | 0.982 | 11.91 | 0 | 0 | 34.0 | 0 |
| wc_zn | 128 | 0.562 | 0.586 | +0 / -0 | 0.982 | 11.91 | 0 | 0 | 33.9 | 32 |

No-outline guard (power_copper 5b06c39) applied after the fact, runs: {'zones_neck': 6, 'wc_zn': 6}

## DRC errors by type (all runs)

| type | control | widen_class | zones_neck | wc_zn |
|---|---|---|---|---|
| solder_mask_bridge | 1020 | 1020 | 1020 | 1020 |
| copper_edge_clearance | 959 | 959 | 959 | 959 |
| clearance | 400 | 400 | 400 | 400 |
| hole_clearance | 201 | 201 | 201 | 201 |
| invalid_outline | 104 | 104 | 104 | 104 |
| annular_width | 72 | 72 | 72 | 72 |
| drill_out_of_range | 68 | 68 | 68 | 68 |
| footprint_type_mismatch | 46 | 46 | 46 | 46 |
| courtyards_overlap | 40 | 40 | 40 | 40 |
| items_not_allowed | 32 | 32 | 32 | 32 |
| shorting_items | 28 | 28 | 28 | 28 |
| unresolved_variable | 26 | 26 | 26 | 26 |
| malformed_courtyard | 20 | 20 | 20 | 20 |
| starved_thermal | 14 | 14 | 14 | 14 |
| zones_intersect | 8 | 8 | 8 | 8 |
| npth_inside_courtyard | 6 | 6 | 6 | 6 |
| pth_inside_courtyard | 4 | 4 | 4 | 4 |
