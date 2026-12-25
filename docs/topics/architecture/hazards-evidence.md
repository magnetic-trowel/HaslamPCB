<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Hazards: measurements behind the recheck and reading rules in full

Scope: evidence and detailed rules behind [hazards](hazards.md): how often projects switch safety checks off, what the forced-safety recheck found on 12 boards, its cost, how guessed part values are read. Not here: the contract, codes and severities -> [hazards](hazards.md).
Keys: severity downgrade counts, `ignored_checks`, recheck cost, scorer time percentiles, `value_guessed`, thousands separator, capacitor code, 1.57× Z_t, `supply_stand_in`

Status: measured in November 2026 on KiCad 10.0.7 with Freerouting 2.5.0 outputs; the raw outputs are not in the results store, so the recheck and cost numbers were not rerun. The severity counts were recomputed from the local corpus on 2026-12-25 and match.

## Projects that switch safety checks off

Counted over the local [board corpus](../data/local-board-corpus.md) [M]: 7,226 project files in November; the same counts on 2026-12-25 over 7,347 files, 126 of which set no severities.

| Check | `ignore` | `warning` |
|---|---|---|
| `shorting_items` | 11 | 6 |
| `clearance` | 72 | 58 |
| `copper_edge_clearance` | 169 | 69 |
| `hole_clearance` | 96 | 66 |
| `annular_width` | 53 | 25 |
| `courtyards_overlap` | 318 | 202 |
| `unconnected_items` | 7 | 5 |

6,519 of them ignore `pth_inside_courtyard` and 6,513 `npth_inside_courtyard` (the default of KiCad 6–9), which is why those two are only `info`; a real part-to-part conflict also shows as `courtyards_overlap`.

## What the recheck found

Twelve boards whose projects ignore `shorting_items`, `clearance` or `copper_edge_clearance`, routed by Freerouting 2.5.0; hidden violations on 9 of them [M]:

| Board | Hidden by the project |
|---|---|
| rt08-programboard | 199 shorts (KiCad's cap, a floor), 236 clearance |
| perci-detonator-trigger | 12 shorts, 34 clearance |
| gmwm-analysis-board | 16 shorts |
| gy-pcm5102a | 16 copper-to-edge |
| roza-reflow-master | 10 clearance, 28 hole clearance; 0 errors by its own severities |

An ignored check has an error limit of 0 and `ReportViolation` drops every violation past the limit; clearance and opens stop at an extended limit (KiCad 10.0 `drc_engine.cpp`) [P].

## Cost

One more DRC of the output: 1.7, 2.7 and 28.7 s against 2.2, 2.7 and 26.6 s for the plain DRC, on outputs at the median, 90th and 99th percentile of the scorer's time per board (8.9, 16.5 and 81 s over 14,541 boards; the slowest took 1,091 s to score). On the 12 boards above, 1.5–5.6 s [M].

## Reading a guessed value

- **Notation.** One separator and exactly three digits after a non-zero start (`4,700pF`, `1.000k`) is a decimal in one notation and thousands in the other. A point is read as a decimal point, a comma as a thousands comma.
- **Unit.** A bare number is read by the part's convention. Capacitor: `100` = 100 pF, `4.7` = 4.7 µF, `104` = 100 nF (a code when the plain number is no preferred value). Inductor: µH. Resistor: `103` = 10 kΩ (a code when the plain number is no E96 value). Crystal: Hz from 1000 up, MHz below.
- **Not raised** where the text or the part settles it: two separators, repeated groups, a zero before the separator, one or two digits after a comma, a standard crystal frequency (`32,768kHz`, bare `12`), a resistor's plain ohms, a capacitor's `0.1`.

## Supply stand-in

A rail whose finding only the regulator stand-in makes (it meets 1.57× Z_t with the supply damped) is no hazard; it stays in `pdn.rails[].finding` as `supply_stand_in` ([decoupling-pdn](../rules/decoupling-pdn.md#pdn-screener-haslamexcitepdn)).

## Open

- The report cannot say which findings the input board already carried; that needs a DRC of the input.
