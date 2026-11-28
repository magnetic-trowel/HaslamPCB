<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Building blocks: parts already carded, cited and used here

Scope: parts with a finished, cited haslamsynth card in one of the designs, so a new design can copy the card instead of
reading the datasheet again; and parts rejected after reading, with the reason. A row states only what its card cites.
Keys: building blocks, known-good parts, part cards, reuse, rejected parts, MPPT charger, buck-boost, USB PD, nano-power LDO

Use: copy the card (and its footprint, if custom) from `<design>/parts.py` into your design; re-check stock with
`haslamsynth parts search` and re-read the cited pages for your operating point (a card is verified for its design's
voltages, not every use). Stock is as of the date in the card's `fields`. Add a row when a design finishes review.

## Carded parts

| Function | Part (card) | Package, pitch | Facts the card cites | Caveats | Design |
|---|---|---|---|---|---|
| Lead-acid PWM buck charger with CV-MPPT | CN3767 (`CN3767`), LCSC C81968 | SSOP-10, 1.0 mm | VCC 6.6-30 V (abs 33 V); fixed 14.8 V absorb, 13.55 V float, trickle 17.5 %; fosc 240-360 kHz (DS p.3-6) | Thresholds fixed: too high for gel; leaves 8 uA BAT/CSP + body-diode path on the battery when dark (DS p.9), so block it | obd-solar |
| 4-switch buck-boost, 40 V in | LTC3115-1 (`LTC3115`), LCSC C580689 | TSSOP-20-EP, 0.65 mm (custom FE20 footprint, enlarged EP) | 2 A step-down / 1.4-2 A at 12 V out (DS p.15, p.35); 3 uA typ / 10 uA max shutdown (DS p.3); output disconnect | PWM/SYNC low = Burst Mode: tie high or drive it (REVIEW.md B-1); low JLC stock | obd-solar |
| USB-PD source controller (MCU) | STM32G071KBT6 (`STM32G071`), LCSC C529348 | LQFP-32, 0.8 mm | UCPD on PA8/PB15 (CC1/CC2) | **Needs PD firmware**; ST datasheet unreachable from the cloud host, ratings marked unverified; stop-mode current not verified (obd-solar Q-4) | obd-solar |
| 1 uA LDO, 30 V in | TPS709B33DBVR (`TPS709`), LCSC C2856710 | SOT-23-5, 0.95 mm | Iq 1 uA typ; VIN abs 32 V, EN/OUT 7 V (DS 6.1); 150 mA | Low stock | obd-solar |
| Nano-power comparator | TLV7031DBVR (`TLV7031`), LCSC C2869832 | SOT-23-5, 0.95 mm | 315 nA, push-pull, fail-safe inputs; supply 7 V abs, inputs to 7 V independent of V+ (DS 5.1) | 7 V supply limit: run it from a regulated rail | obd-solar |
| Small-power solar buck-boost, 25 V | LTC3130 (`LTC3130`), LCSC C684231 | MSOP-16-EP, 0.5 mm | see card | Out of stock at JLC on 2026-11-17 | solar-small |
| Coulomb counter | LTC2959 (`LTC2959`), LCSC C7459683 | DFN-10 (custom, no EP) | see card | Out of stock at JLC on 2026-11-17 | solar-small |
| 30 V 3 A sync buck, 12 uA Iq | TPS62933 (`TPS62933`), LCSC C3200405 | SOT-583-8, 0.5 mm | see card | — | solar-small |

## Rejected after reading

| Part | For | Why (cited) | Log |
|---|---|---|---|
| LM74610 ideal diode | battery-side reverse block, near-zero standby | 60 uA typ / 110 uA max reverse leakage at -13.5 V (DS 6.5 ILKG), despite "zero IQ" marketing | obd-solar FRICTION.md #13 |
| Schottky blocking diode | charger output block (CN3767 DS Fig. 1) | leakage rises steeply with temperature in a car | obd-solar DESIGN.md |
| TPS552892 | USB-PD buck-boost | power stage drawn as copper areas on a 4-layer 2 oz board (DS 8.4, Fig. 8-13), 0.25 mm power bars on 0.5 mm pitch: not drawable track by track on 2 layers | obd-solar FRICTION.md #41 |
| IP6559, IP2736, SW2303, IP6518 | single-chip PD source | no reachable English datasheet; PDO selection in an unpublished app note | obd-solar FRICTION.md #12 |
