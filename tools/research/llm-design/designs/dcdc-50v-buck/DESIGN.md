<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# dcdc-50v-buck: 8-50 V input buck module, 5 V / 1.5 A, 50 x 35 mm

Scope: the design decisions and numbers of the dcdc-50v-buck board, made from the brief
`tools/research/board-descriptions/out/design-briefs/olimex-dcdc-50-5-12-dcdc-50-5-12-rev-a1.md` sections 1-8 (a
description-only test: the reference board was not read). Not here: the issues met on the way -> FRICTION.md; the
calculations -> `out/report.md` (Calculations); part provenance -> `parts.py`.
Keys: dcdc-50v-buck, 50 V buck, LMR38020, industrial input, automotive 24 V, reverse polarity, OLinuXino supply

## 1. Circuit

| Block | Parts | Facts |
|---|---|---|
| Input | J1 terminal 5.08 mm, J2 DC jack (DC-005-A200), F1 2 A 63 V, D1 SS310B (100 V 3 A Schottky, series), D2 SMBJ54A, C1 47 uF 100 V electrolytic | reversed supply blocked by D1; D2 after D1 (VBR 60-66.3 V: off on a 58 V suppressed load dump, VC 87.1 V at 6.9 A); C1 damps the lead inductance against C2-C4 |
| Buck | U1 LMR38020SDDAR (4.2-80 V, 85 V abs max, 2 A sync, PFM + spread spectrum), L1 15 uH SWPA8040S, C2/C3 4.7 uF 100 V 1210, C4 100 nF 100 V, C5 CBOOT 100 nF | f_sw 388 kHz (RT 68 k, DS eq. 2); EN UVLO 6.9 V on / 6.1 V off (100 k / 22 k); FB 120 k / 30 k = 5.00 V |
| Output | C6-C8 22 uF 25 V 1206, C9 100 nF, LED1 + R6 2.2 k, J3 terminal 5.08 mm, J4 2.54 mm header | ripple 0.77 A pp at 50 V in; 25 V caps also fit the 12 V variant |

Changed from the brief's reference parts: TX4138 (62 V abs max, non-synchronous, catch diode) -> LMR38020
(85 V, synchronous). With transients to 60 V (brief s.5 item 5) no TVS can hold a 62 V part; the synchronous stage
removes the catch diode's ~1 W at 50 V in / 5 V out (brief s.5 item 2).

## 2. Variants and open questions

- 12 V variant (Q-1): R5 11 k (11.9 V), L1 33 uH (DS Table 9-1), R2 9.1 k (UVLO ~15 V), R6 4.7 k. Needs VIN >= ~14 V.
- J2 DC jack (Q-2): every stocked barrel jack is rated <= 30 V and -20/-30 C. Fitted for <= 30 V supplies only.
- Second output connector (Q-3): a 2.54 mm 2-pin header. Input protection level (Q-4, A-1): suppressed load dump.

## 3. Thermal (85 C ambient, worst corners)

| Part | Loss | Tj |
|---|---|---|
| U1 at 50 V in, 1.5 A | 0.64 W (conduction + 20 ns edges) | 107 C at 35 K/W assumed |
| D1 at 8 V in, 1.5 A out | 0.83 W | 135 C at 60 K/W (DS, 5 x 5 cm copper; this board has less: bench check) |
| L1 | 0.11 W | — |

## 4. Layout intent

Connectors fixed on the short edges (inputs west, outputs east), four M3 corner holes (A-3). Everything else is
haslam's: the buck cell (V, I, f_sw), FB pickup 10 mV limit, SW overshoot 24.5 V hard, Tj 150 C hard, U1 theta_JB
13.6 K/W, load currents on J3/J4. One relation: the FB divider near U1.5 (a resistor's node the physics prices only
through pickup).
