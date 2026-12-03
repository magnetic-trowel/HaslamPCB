<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# corpus-combo: 147 boards, 294 runs (seeds), arms vs their own untouched output

## Width (width_human, subset `power`; mean of seeds per board; arm - control, 95 % board bootstrap)

| arm | boards | share_x | Δ share_x | share_neck | Δ share_neck | deficit | Δ deficit |
|---|---|---|---|---|---|---|---|
| control | 147 | 0.442 | - | 0.092 | - | 0.248 | - |
| zones_neck | 147 | 0.309 | -0.133 [-0.157, -0.110] | 0.062 | -0.030 [-0.041, -0.019] | 0.248 | -0.001 [-0.001, -0.000] |
| zones_pads | 147 | 0.302 | -0.140 [-0.164, -0.117] | 0.060 | -0.032 [-0.045, -0.020] | 0.248 | -0.001 [-0.001, -0.001] |
| zones_selective | 147 | 0.305 | -0.137 [-0.160, -0.114] | 0.061 | -0.031 [-0.044, -0.020] | 0.248 | -0.001 [-0.001, -0.000] |
| zones_selective_bal | 147 | 0.304 | -0.138 [-0.162, -0.115] | 0.061 | -0.031 [-0.044, -0.020] | 0.247 | -0.001 [-0.002, -0.001] |

## Cost (scored by the control's own scorer)

| arm | cp1 | cpk | clean +/- vs control (runs) | completion | DRC errors / run | invalid | fallbacks | zones / run |
|---|---|---|---|---|---|---|---|---|
| control | 0.503 | 0.510 | +0 / -0 | 0.975 | 17.26 | 0 | 0 | 0.0 |
| zones_neck | 0.503 | 0.510 | +0 / -0 | 0.975 | 17.26 | 0 | 0 | 35.0 |
| zones_pads | 0.510 | 0.517 | +2 / -0 | 0.975 | 17.22 | 0 | 1 | 46.9 |
| zones_selective | 0.503 | 0.510 | +0 / -0 | 0.975 | 17.26 | 0 | 0 | 38.9 |
| zones_selective_bal | 0.503 | 0.510 | +0 / -0 | 0.975 | 17.26 | 0 | 0 | 38.9 |

DRC errors by type (all runs):

| type | control | zones_neck | zones_pads | zones_selective | zones_selective_bal |
|---|---|---|---|---|---|
| solder_mask_bridge | 1725 | 1725 | 1719 | 1725 | 1725 |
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
| starved_thermal | 34 | 34 | 29 | 34 | 34 |
| unresolved_variable | 28 | 28 | 28 | 28 | 28 |
| malformed_courtyard | 20 | 20 | 20 | 20 | 20 |
| pth_inside_courtyard | 12 | 12 | 12 | 12 | 12 |
| npth_inside_courtyard | 10 | 10 | 10 | 10 | 10 |
| zones_intersect | 8 | 8 | 8 | 8 | 8 |

## Tombstones (tombstone_check on the refilled board; warnings summed over runs, Δ per board vs control)

| arm | ratio warnings | Δ ratio per board | physics warnings | Δ physics per board | boards worse (physics) |
|---|---|---|---|---|---|
| control | 1634 | - | 4435 | - | 0 |
| zones_neck | 1655 | +0.07 [+0.03, +0.12] | 4438 | +0.01 [-0.01, +0.03] | 2 |
| zones_pads | 3297 | +5.66 [+3.93, +7.61] | 4338 | -0.33 [-1.62, +0.98] | 47 |
| zones_selective | 1465 | -0.57 [-1.21, -0.01] | 3312 | -3.82 [-5.10, -2.75] | 0 |
| zones_selective_bal | 1503 | -0.45 [-1.07, +0.12] | 3350 | -3.69 [-4.99, -2.63] | 3 |

## Land balance (pad_balance's judge, report only, every arm; summed over runs)

| arm | parts | ratio warn | physics warn | would neck | widen | patch | combo | hazard |
|---|---|---|---|---|---|---|---|---|
| control | 11720 | 1564 | 4706 | 0 | 347 | 460 | 9 | 3890 |
| zones_neck | 11720 | 1587 | 4706 | 0 | 346 | 455 | 9 | 3896 |
| zones_pads | 11720 | 4000 | 4746 | 0 | 217 | 295 | 8 | 4226 |
| zones_selective | 11720 | 1720 | 3609 | 0 | 301 | 394 | 9 | 2905 |
| zones_selective_bal | 11720 | 1780 | 3411 | 0 | 201 | 295 | 8 | 2907 |

Hazards by cause (control, report-only corpus answer):

- 3826: no neck, widening or patch (clear of other copper) or neck with either within # mm brings |dT| to # x # K in every model variant
- 54: the late land is solid in a pour or the net passes through it, and the early land has no track to widen
- 10: no neck at # A, widening or patch (clear of other copper) or neck with either within # mm brings |dT| to # x # K in every model variant

pad_balance fix step (zones_selective_bal): 286 runs, rc != 0 on 0; remedies planned 231, kept 209; copper removed 2.5 mm2, added 733.7 mm2; hazards left 3229; physics warnings before 3460 -> after 3258; gate dropped it on 0 runs.

## Width gate (width_check, corpus_netlist: DC-plan currents x 3; both verdicts per net)

| arm | runs with judged nets | nets judged | fail ipc | fail physics | ipc-only fails | physics-only fails | runs failing ipc | runs failing physics |
|---|---|---|---|---|---|---|---|---|
| control | 254 | 1041 | 246 | 231 | 95 | 80 | 138 | 129 |
| zones_neck | 254 | 1041 | 211 | 199 | 89 | 77 | 122 | 113 |
| zones_pads | 254 | 1041 | 227 | 178 | 107 | 58 | 130 | 101 |
| zones_selective | 254 | 1041 | 215 | 185 | 97 | 67 | 124 | 107 |
| zones_selective_bal | 254 | 1041 | 215 | 185 | 97 | 67 | 124 | 106 |

Disagreements on `control` (first 8 of each kind):

| board | seed | net | which | i_max A | min mm | short mm (ipc) | hot rise / limit C | drop / allow mV | J / limit A/mm2 |
|---|---|---|---|---|---|---|---|---|---|
| 8-lambda-8-showcontrollpcbs-buttonmatrixboard | 0 | VCC | ipc only | 1.53 | 0.5 | 5.426 | 3.83 / 10.0 | 63.55 / None | 87.4 / 279.7 |
| acmo0-pedalboard-power-supply-diy-alim10o | 0 | Net-(C2-Pad1) | ipc only | 7.29 | 2.0 | 4.471 | 7.03 / 10.0 | 15.99 / None | 104.1 / 279.7 |
| acmo0-pedalboard-power-supply-diy-alim10o | 0 | Net-(C1-Pad1) | ipc only | 6.39 | 0.2 | 2.845 | 1.28 / 10.0 | 13.56 / None | 91.3 / 279.7 |
| acmo0-pedalboard-power-supply-diy-alim10o | 1 | Net-(C2-Pad1) | ipc only | 7.29 | 2.0 | 4.471 | 7.03 / 10.0 | 15.99 / None | 104.1 / 279.7 |
| acmo0-pedalboard-power-supply-diy-alim10o | 1 | Net-(C1-Pad1) | ipc only | 6.39 | 0.2 | 2.845 | 1.28 / 10.0 | 13.56 / None | 91.3 / 279.7 |
| azoninc-doorman-doorman-slot | 0 | +5V | ipc only | 3.0 | 0.8 | 2.046 | 1.87 / 10.0 | 10.15 / 50.0 | 85.7 / 279.7 |
| azoninc-doorman-doorman-slot | 1 | +5V | ipc only | 3.0 | 0.8 | 2.046 | 1.87 / 10.0 | 10.15 / 50.0 | 85.7 / 279.7 |
| benvonhandorf-minstro-minstro-combined-board | 1 | /Power/SW | ipc only | 1.83 | 0.2 | 0.456 | 2.77 / 10.0 | None / None | 261.4 / 279.7 |
| arnarg-f3-backplane-f3-backplane | 0 | +3.3V | physics only | 0.15 | 0.127 | 0.0 | 0.74 / 10.0 | 35.78 / 33.0 | 77.7 / 279.7 |
| arnarg-f3-backplane-f3-backplane | 1 | +5V | physics only | 0.24 | 0.127 | 0.0 | 0.68 / 10.0 | 85.97 / 50.0 | 54.0 / 279.7 |
| arnarg-f3-backplane-f3-backplane | 1 | +3.3V | physics only | 0.15 | 0.127 | 0.0 | 0.75 / 10.0 | 60.64 / 33.0 | 33.7 / 279.7 |
| azoninc-doorman-doorman-slot | 0 | Net-(U2-VIN) | physics only | 3.0 | 0.2 | 0.0 | 17.51 / 10.0 | 36.22 / 50.0 | 428.6 / 279.7 |
| azoninc-doorman-doorman-slot | 1 | Net-(U2-VIN) | physics only | 3.0 | 0.2 | 0.0 | 17.51 / 10.0 | 36.22 / 50.0 | 428.6 / 279.7 |
| beagleboard-pocketbeagle-pocketbeagle | 0 | GND | physics only | 8.976471 | 0.152 | 0.064 | 2.1 / 10.0 | 25.01 / 33.0 | 562.4 / 279.7 |
| bitluni-pciesandbox-pciesandbox-pcie-x1-esp32s3 | 0 | AVDD33 | physics only | 0.45 | 0.1 | 0.0 | 8.96 / 10.0 | 144.1 / 33.0 | 128.6 / 279.7 |
| bitluni-pciesandbox-pciesandbox-pcie-x1-esp32s3 | 0 | GND | physics only | 2.67 | 0.1 | 0.0 | 1.35 / 10.0 | 13.84 / 33.0 | 759.2 / 279.7 |

Netlists: 294 runs; power nets 1950, judged (plan current) 1066; plan errors 4.
