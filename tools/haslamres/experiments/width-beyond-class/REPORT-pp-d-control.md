<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# post-pass arms vs their own control output (128 boards, subset `power`)

## Width (mean of seeds per board; arm - control with 95 % board bootstrap)

| arm | boards | deficit | Δ deficit [CI] | share_x | Δ share_x [CI] | share_neck | Δ share_neck [CI] |
|---|---|---|---|---|---|---|---|
| control | 128 | 0.250 | - | 0.446 | - | 0.078 | - |
| wc_zn | 128 | 0.238 | -0.012 [-0.018, -0.008] | 0.303 | -0.142 [-0.170, -0.117] | 0.045 | -0.033 [-0.050, -0.019] |

## Cost

| arm | boards | cp1 | cpk | clean +/- vs control (runs) | completion | DRC errors / run | invalid | fallbacks | zones added / run | tombstone warnings (arm - control) |
|---|---|---|---|---|---|---|---|---|---|---|
| control | 128 | 0.562 | 0.562 | +0 / -0 | 0.983 | 12.00 | 0 | 0 | 0.0 | - |
| wc_zn | 128 | 0.562 | 0.562 | +0 / -0 | 0.983 | 12.00 | 0 | 0 | 34.1 | 22 |

No-outline guard (power_copper 5b06c39) applied after the fact, runs: {'wc_zn': 6}

## DRC errors by type (all runs)

| type | control | wc_zn |
|---|---|---|
| solder_mask_bridge | 1018 | 1018 |
| copper_edge_clearance | 976 | 976 |
| clearance | 400 | 400 |
| hole_clearance | 217 | 217 |
| invalid_outline | 104 | 104 |
| annular_width | 72 | 72 |
| drill_out_of_range | 68 | 68 |
| footprint_type_mismatch | 46 | 46 |
| courtyards_overlap | 40 | 40 |
| items_not_allowed | 32 | 32 |
| shorting_items | 28 | 28 |
| unresolved_variable | 26 | 26 |
| malformed_courtyard | 20 | 20 |
| zones_intersect | 8 | 8 |
| starved_thermal | 7 | 7 |
| npth_inside_courtyard | 6 | 6 |
| pth_inside_courtyard | 4 | 4 |
