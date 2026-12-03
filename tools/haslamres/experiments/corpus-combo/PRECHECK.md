<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# corpus-combo: 3 boards, 6 runs (seeds), arms vs their own untouched output

## Width (width_human, subset `power`; mean of seeds per board; arm - control, 95 % board bootstrap)

| arm | boards | share_x | Δ share_x | share_neck | Δ share_neck | deficit | Δ deficit |
|---|---|---|---|---|---|---|---|
| control | 3 | 0.547 | - | 0.005 | - | 0.316 | - |
| zones_neck | 3 | 0.321 | -0.226 [-0.478, +0.000] | 0.003 | -0.003 [-0.008, +0.000] | 0.313 | -0.003 [-0.010, +0.000] |
| zones_pads | 3 | 0.313 | -0.234 [-0.496, +0.000] | 0.003 | -0.003 [-0.008, +0.000] | 0.313 | -0.003 [-0.009, +0.000] |
| zones_selective | 3 | 0.317 | -0.230 [-0.487, +0.000] | 0.003 | -0.003 [-0.008, +0.000] | 0.313 | -0.003 [-0.009, +0.000] |
| zones_selective_bal | 3 | 0.315 | -0.232 [-0.492, +0.000] | 0.003 | -0.003 [-0.008, +0.000] | 0.313 | -0.003 [-0.010, +0.000] |

## Cost (scored by the control's own scorer)

| arm | cp1 | cpk | clean +/- vs control (runs) | completion | DRC errors / run | invalid | fallbacks | zones / run |
|---|---|---|---|---|---|---|---|---|
| control | 0.333 | 0.333 | +0 / -0 | 0.906 | 124.67 | 0 | 0 | 0.0 |
| zones_neck | 0.333 | 0.333 | +0 / -0 | 0.906 | 124.67 | 0 | 0 | 83.5 |
| zones_pads | 0.333 | 0.333 | +0 / -0 | 0.906 | 124.67 | 0 | 0 | 119.0 |
| zones_selective | 0.333 | 0.333 | +0 / -0 | 0.906 | 124.67 | 0 | 0 | 97.7 |
| zones_selective_bal | 0.333 | 0.333 | +0 / -0 | 0.906 | 124.67 | 0 | 0 | 98.5 |

DRC errors by type (all runs):

| type | control | zones_neck | zones_pads | zones_selective | zones_selective_bal |
|---|---|---|---|---|---|
| solder_mask_bridge | 352 | 352 | 352 | 352 | 352 |
| clearance | 314 | 314 | 314 | 314 | 314 |
| invalid_outline | 40 | 40 | 40 | 40 | 40 |
| footprint_type_mismatch | 24 | 24 | 24 | 24 | 24 |
| copper_edge_clearance | 8 | 8 | 8 | 8 | 8 |
| items_not_allowed | 6 | 6 | 6 | 6 | 6 |
| courtyards_overlap | 2 | 2 | 2 | 2 | 2 |
| unresolved_variable | 2 | 2 | 2 | 2 | 2 |

## Tombstones (tombstone_check on the refilled board; warnings summed over runs, Δ per board vs control)

| arm | ratio warnings | Δ ratio per board | physics warnings | Δ physics per board | boards worse (physics) |
|---|---|---|---|---|---|
| control | 68 | - | 331 | - | 0 |
| zones_neck | 72 | +0.67 [+0.00, +2.00] | 331 | +0.00 [+0.00, +0.00] | 0 |
| zones_pads | 245 | +29.50 [+0.00, +85.00] | 291 | -6.67 [-23.50, +3.50] | 1 |
| zones_selective | 71 | +0.50 [-5.50, +7.00] | 223 | -18.00 [-48.50, +0.00] | 0 |
| zones_selective_bal | 71 | +0.50 [-5.50, +7.00] | 221 | -18.33 [-49.50, +0.00] | 0 |

## Land balance (pad_balance's judge, report only, every arm; summed over runs)

| arm | parts | ratio warn | physics warn | would neck | widen | patch | combo | hazard |
|---|---|---|---|---|---|---|---|---|
| control | 744 | 141 | 448 | 0 | 39 | 34 | 0 | 375 |
| zones_neck | 744 | 142 | 448 | 0 | 39 | 34 | 0 | 375 |
| zones_pads | 744 | 328 | 392 | 0 | 21 | 31 | 0 | 340 |
| zones_selective | 744 | 143 | 338 | 0 | 36 | 34 | 0 | 268 |
| zones_selective_bal | 744 | 143 | 320 | 0 | 25 | 27 | 0 | 268 |

Hazards by cause (control, report-only corpus answer):

- 355: no neck, widening or patch (clear of other copper) or neck with either within # mm brings |dT| to # x # K in every model variant
- 20: the late land is solid in a pour or the net passes through it, and the early land has no track to widen

pad_balance fix step (zones_selective_bal): 4 runs, rc != 0 on 0; remedies planned 18, kept 18; copper removed 0.0 mm2, added 26.1 mm2; hazards left 238; physics warnings before 256 -> after 238; gate dropped it on 0 runs.

## Width gate (width_check, corpus_netlist: DC-plan currents x 3; both verdicts per net)

| arm | runs with judged nets | nets judged | fail ipc | fail physics | ipc-only fails | physics-only fails | runs failing ipc | runs failing physics |
|---|---|---|---|---|---|---|---|---|
| control | 6 | 68 | 22 | 23 | 4 | 5 | 6 | 6 |
| zones_neck | 6 | 68 | 17 | 22 | 5 | 10 | 6 | 6 |
| zones_pads | 6 | 68 | 19 | 17 | 6 | 4 | 6 | 6 |
| zones_selective | 6 | 68 | 18 | 17 | 6 | 5 | 6 | 6 |
| zones_selective_bal | 6 | 68 | 18 | 17 | 6 | 5 | 6 | 6 |

Disagreements on `control` (first 8 of each kind):

| board | seed | net | which | i_max A | min mm | short mm (ipc) | hot rise / limit C | drop / allow mV | J / limit A/mm2 |
|---|---|---|---|---|---|---|---|---|---|
| elithper-pocket-reform-pocket-reform-motherboard | 0 | /AUD_3V3 | ipc only | 0.9 | 0.2 | 34.893 | 3.41 / 10.0 | 30.93 / 33.0 | 65.5 / 279.7 |
| elithper-pocket-reform-pocket-reform-motherboard | 1 | USBH_3V3 | ipc only | 0.45 | 0.2 | 3.688 | 0.94 / 10.0 | 10.23 / 33.0 | 32.1 / 279.7 |
| ohwr-project-fmc-dio-16ch-lvds-a-fmc-dio-16-lvds | 0 | GND | ipc only | 4.668679 | 0.2 | 3.802 | 1.77 / 10.0 | 1.59 / 20.0 | 66.7 / 279.7 |
| ohwr-project-fmc-dio-16ch-lvds-a-fmc-dio-16-lvds | 1 | GND | ipc only | 4.668679 | 0.2 | 1.423 | 1.11 / 10.0 | 2.02 / 20.0 | 66.7 / 279.7 |
| elithper-pocket-reform-pocket-reform-motherboard | 0 | GNDA | physics only | 2.790756 | 0.2 | 0.04 | 5.91 / 10.0 | None / 11.0 | 398.7 / 279.7 |
| elithper-pocket-reform-pocket-reform-motherboard | 0 | USBH_1V1 | physics only | 0.45 | 0.2 | 0.0 | 1.85 / 10.0 | 15.32 / 11.0 | 62.0 / 279.7 |
| elithper-pocket-reform-pocket-reform-motherboard | 0 | Net-(U18-IOVDD) | physics only | 1.5 | 0.2 | 0.0 | 15.89 / 10.0 | 20.01 / 33.0 | 214.3 / 279.7 |
| elithper-pocket-reform-pocket-reform-motherboard | 1 | Net-(U18-IOVDD) | physics only | 1.5 | 0.2 | 0.0 | 15.8 / 10.0 | 20.01 / 33.0 | 214.3 / 279.7 |
| ohwr-project-fmc-dio-16ch-lvds-a-fmc-dio-16-lvds | 0 | VDDPIX | physics only | 0.9 | 0.2 | 0.0 | 2.63 / 10.0 | 33.04 / 30.0 | 114.3 / 279.7 |

Netlists: 6 runs; power nets 108, judged (plan current) 68; plan errors 0.
