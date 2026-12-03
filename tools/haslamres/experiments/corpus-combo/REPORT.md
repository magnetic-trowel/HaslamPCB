<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# corpus-combo: 147 boards, 291 runs (seeds), arms vs their own untouched output

## Width (width_human, subset `power`; mean of seeds per board; arm - control, 95 % board bootstrap)

| arm | boards | share_x | Δ share_x | share_neck | Δ share_neck | deficit | Δ deficit |
|---|---|---|---|---|---|---|---|
| control | 147 | 0.443 | - | 0.092 | - | 0.249 | - |
| zones_neck | 147 | 0.310 | -0.133 [-0.157, -0.110] | 0.062 | -0.030 [-0.041, -0.019] | 0.248 | -0.001 [-0.001, -0.000] |
| zones_pads | 147 | 0.303 | -0.140 [-0.164, -0.117] | 0.060 | -0.032 [-0.045, -0.020] | 0.248 | -0.001 [-0.001, -0.001] |
| zones_selective | 147 | 0.306 | -0.137 [-0.161, -0.114] | 0.061 | -0.031 [-0.044, -0.020] | 0.248 | -0.001 [-0.001, -0.000] |
| zones_selective_bal | 147 | 0.305 | -0.138 [-0.162, -0.115] | 0.061 | -0.031 [-0.044, -0.020] | 0.247 | -0.001 [-0.002, -0.001] |

## Cost (scored by the control's own scorer)

| arm | cp1 | cpk | clean +/- vs control (runs) | completion | DRC errors / run | invalid | fallbacks | zones / run |
|---|---|---|---|---|---|---|---|---|
| control | 0.503 | 0.510 | +0 / -0 | 0.974 | 17.41 | 0 | 0 | 0.0 |
| zones_neck | 0.503 | 0.510 | +0 / -0 | 0.975 | 17.41 | 0 | 0 | 34.3 |
| zones_pads | 0.510 | 0.517 | +2 / -0 | 0.975 | 17.37 | 0 | 1 | 45.7 |
| zones_selective | 0.503 | 0.510 | +0 / -0 | 0.975 | 17.41 | 0 | 0 | 38.0 |
| zones_selective_bal | 0.503 | 0.510 | +0 / -0 | 0.975 | 17.41 | 0 | 0 | 38.0 |

DRC errors by type (all runs):

| type | control | zones_neck | zones_pads | zones_selective | zones_selective_bal |
|---|---|---|---|---|---|
| solder_mask_bridge | 1725 | 1725 | 1719 | 1725 | 1725 |
| copper_edge_clearance | 1498 | 1498 | 1498 | 1498 | 1498 |
| clearance | 972 | 972 | 972 | 972 | 972 |
| hole_clearance | 219 | 219 | 219 | 219 | 219 |
| invalid_outline | 144 | 144 | 144 | 144 | 144 |
| drill_out_of_range | 110 | 110 | 110 | 110 | 110 |
| annular_width | 72 | 72 | 72 | 72 | 72 |
| footprint_type_mismatch | 70 | 70 | 70 | 70 | 70 |
| shorting_items | 58 | 58 | 58 | 58 | 58 |
| courtyards_overlap | 48 | 48 | 48 | 48 | 48 |
| items_not_allowed | 38 | 38 | 38 | 38 | 38 |
| starved_thermal | 33 | 33 | 28 | 33 | 33 |
| unresolved_variable | 28 | 28 | 28 | 28 | 28 |
| malformed_courtyard | 20 | 20 | 20 | 20 | 20 |
| pth_inside_courtyard | 12 | 12 | 12 | 12 | 12 |
| npth_inside_courtyard | 10 | 10 | 10 | 10 | 10 |
| zones_intersect | 8 | 8 | 8 | 8 | 8 |

## Tombstones (tombstone_check on the refilled board; warnings summed over runs, Δ per board vs control)

| arm | ratio warnings | Δ ratio per board | physics warnings | Δ physics per board | boards worse (physics) |
|---|---|---|---|---|---|
| control | 1585 | - | 4350 | - | 0 |
| zones_neck | 1606 | +0.07 [+0.03, +0.12] | 4353 | +0.01 [-0.01, +0.03] | 2 |
| zones_pads | 3201 | +5.66 [+3.93, +7.61] | 4222 | -0.34 [-1.62, +0.96] | 47 |
| zones_selective | 1424 | -0.58 [-1.22, -0.01] | 3242 | -3.83 [-5.11, -2.76] | 0 |
| zones_selective_bal | 1450 | -0.45 [-1.08, +0.12] | 3269 | -3.70 [-5.00, -2.64] | 3 |

## Land balance (pad_balance's judge, report only, every arm; summed over runs)

| arm | parts | ratio warn | physics warn | would neck | widen | patch | combo | hazard |
|---|---|---|---|---|---|---|---|---|
| control | 11396 | 1511 | 4597 | 0 | 335 | 440 | 9 | 3813 |
| zones_neck | 11396 | 1534 | 4597 | 0 | 334 | 435 | 9 | 3819 |
| zones_pads | 11396 | 3892 | 4615 | 0 | 206 | 285 | 8 | 4116 |
| zones_selective | 11396 | 1670 | 3516 | 0 | 289 | 374 | 9 | 2844 |
| zones_selective_bal | 11396 | 1718 | 3337 | 0 | 198 | 285 | 8 | 2846 |

Hazards by cause (control, report-only corpus answer):

- 3749: no neck, widening or patch (clear of other copper) or neck with either within # mm brings |dT| to # x # K in every model variant
- 54: the late land is solid in a pour or the net passes through it, and the early land has no track to widen
- 10: no neck at # A, widening or patch (clear of other copper) or neck with either within # mm brings |dT| to # x # K in every model variant

pad_balance fix step (zones_selective_bal): 283 runs, rc != 0 on 0; remedies planned 212, kept 190; copper removed 2.5 mm2, added 709.5 mm2; hazards left 3155; physics warnings before 3367 -> after 3184; gate dropped it on 0 runs.

## Width gate (width_check, corpus_netlist: DC-plan currents x 3; both verdicts per net)

| arm | runs with judged nets | nets judged | fail ipc | fail physics | ipc-only fails | physics-only fails | runs failing ipc | runs failing physics |
|---|---|---|---|---|---|---|---|---|
| control | 251 | 1030 | 243 | 229 | 93 | 79 | 136 | 127 |
| zones_neck | 251 | 1030 | 208 | 197 | 87 | 76 | 120 | 111 |
| zones_pads | 251 | 1030 | 224 | 176 | 105 | 57 | 128 | 99 |
| zones_selective | 251 | 1030 | 212 | 183 | 95 | 66 | 122 | 105 |
| zones_selective_bal | 251 | 1030 | 212 | 183 | 95 | 66 | 122 | 104 |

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
| bitluni-pciesandbox-pciesandbox-pcie-x1-esp32s3 | 0 | GND | physics only | 2.67 | 0.1 | 0.0 | 1.35 / 10.0 | 13.84 / 33.0 | 759.2 / 279.7 |
| bitluni-pciesandbox-pciesandbox-pcie-x1-esp32s3 | 0 | AVDD33 | physics only | 0.45 | 0.1 | 0.0 | 8.96 / 10.0 | 144.1 / 33.0 | 128.6 / 279.7 |

Netlists: 291 runs; power nets 1911, judged (plan current) 1055; plan errors 4.
