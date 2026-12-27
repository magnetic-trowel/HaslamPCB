<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# External-FET converters: the power path in the brief, the DC plan, the heat model and the copper widths (2026-12)

**Status:** on branch `fix/external-fet-power-path`, from main 83377eb8; measured on one board and a corpus plan scan (§ 5).
**First published:** 2026-12-25 on that branch.
Scope: four faults found on a 15 A solar charger (a buck charger controller with four external FETs, a blocking FET, a charge shunt and an output fuse), and their general fixes. Not here: the plan's earlier bugs -> [evaluator-dc-heat-fixes](evaluator-dc-heat-fixes.md); the converter equations -> [converter-currents](../../topics/physics/converter-currents.md#1-equations-ccm-steady-state); the width post-pass itself -> [haslam-power-copper](../routing/haslam-power-copper.md#idea-and-how-it-works).
Keys: external FET, discrete FET, controller, high-side FET drain, blocking FET, charge shunt, sense pin, R_on_ohm, switch_fets, fet_on_resistance, pass_transistor, far_rail, stated_net_currents, nets I_A, switch node width, thermal runaway, FUSE_V, charger, MPPT, power path

## 1. The four faults

| # | Fault | Effect on the charger |
|---|---|---|
| 1 | The cell's input was the controller's supply-named pin before the high-side FET's drain. A charger senses its adapter (VAC) ahead of the blocking FET | wrong rail and wrong hot-loop capacitors |
| 2 | Switch loss used the priors of integrated switches (on-resistance by the controller's package, 30–300 mΩ; edge time; C_sw) for discrete FETs | tens of watts in the controller: a thermal runaway that is not there |
| 3 | The DC plan stopped the converter's current at the controller's SW and sense pins, and lost it at the shunt, the blocking FET and the output fuse | 15 A nets carried 0.03 A or nothing; `heat.track` met on a 0.25 mm trace |
| 4 | The router's width need came from that plan and left switch nodes out | the 15 A path routed 0.20–0.25 mm wide |

## 2. The brief: where the input is

- Input of a buck with an external high side: that FET's drain net. A pin name decides only when no high-side FET is found, or when its far side is the switch node itself (`haslam/src/haslam/circuit/structures.py`).
- A commutation cell's input, output and bus nets are rails whatever their names (`circuit/brief.py`): the net between a blocking FET and the bridge has only FETs and capacitors on it, and read as a signal it got no voltage, feed or copper.
- A rail joined by a shunt, fuse or bead to a converter's inductor output takes its current through that part, not from the controller pin that senses it (`circuit/roles.py`).

## 3. The evaluator

- **Current path** (`excite/dc.py`). Injections go to the elements that carry the current: the external FETs' drain and source pads, the inductor, the shunt, the fuse, the terminal. A transistor channel between two rails is a linear feed when only one side has a source; `nets.<rail>.kind: "external"` keeps a rail the board's own input.
- **Stated beats prior.** A class-prior converter rating no longer scales down a load the facts state. A stated `parts.<ref>.I_A` that finds no place in the plan is named in the plan's notes.
- **On-resistance** (`excite/params.py` `fet_on_resistance`), first that exists: `parts.<ref>.R_on_ohm`; the library record; the part and package class, ×0.5 to ×2, marked as a prior. Each switch heats by its own value and its own share of the duty (`excite/heat.py`); C_sw is the sum of the FETs' C_oss.
- **Fuse resistance**: 0.1 V at the rated current (`excite/models.py` `FUSE_V`), so a 20 A fuse is 5 mΩ and not 0.1 Ω.
- **Stated ports**: a one-terminal part (a battery stud) or a capacitor with a stated current passes its power off the board; none of V I is its loss (`off_board`).

## 4. The router's widths

- Width need (`route/constraints.py` `drop_targets`) includes switch nodes at their IPC-2221 heating width, and a net's stated `nets.<net>.I_A`; it is capped at the 3 mm of `current_cap`.
- `route/power_copper.py` widens a switch node to the width its current needs and no further, since its area is an E-field source. A switch node that needs more than 3 mm is poured like a stranded rail.

Limits:
- A net behind a fuse whose name is not a supply name, on a board where nothing else marks it, is not a rail; the plan only notes the stated load on it.
- The need is one number per net, so a ground or battery net with one 15 A terminal asks for 3 mm at every pin.

## 5. Results

Measured before the merge with #356 and #362, which also moved the switched current to the external FETs; where both did the same, theirs is kept. On the merged code the charger's plan and width needs match the ones below; layouts and scores were not rerun.

DC plan of the charger at its stated 14.9 A (typical point), before (main 83377eb8) and after:

| net | before | after |
|---|---|---|
| switch node, inductor output, battery rail, fused output, ground | ≤ 0.032 A | 14.9 A |
| panel input, bridge input | ≤ 0.032 A | 2.99 A |

Router width need: before, 0.07 mm on the battery rail and nothing on the rest; after, 3.0 mm (the cap) on the five 14.9 A nets and 1.14 mm on the two input nets.

Layouts of the charger (4 layers, 64 footprints, default recipe, 3 seeds per tree), every board scored by the fixed evaluator at 14.9 A (`--no-cells --scope losses`).

| | before s1 / s2 / s3 | after s1 / s2 / s3 |
|---|---|---|
| copper loss (budget 0.50 W) | 20.7 / 7.6 (a) / 12.2 W | 1.74 / 2.48 / **0.48 W** |
| `heat.track`, median over corners | 1651 / 148 (a) / 569 K | 39 / 69 / 5.9 K |
| unconnected items | 2 / 2 / 3 | 4 / 2 / 2 |
| DRC errors | 0 / 0 / 0 | 0 / 0 / 0 |

(a) Thermal runaway at several corners: no steady state, so its loss is without the copper's heating. The rises above some hundred K only say that the trace fails.

The old evaluator read `heat.track` under 1 K on the same kind of board (15 A in 0.25 mm). On a board without FET facts it reported a thermal runaway and withheld the heat terms; the fixed one completes.

Corpus, plan only (1500 boards drawn at random, 35 with an external-FET cell): 171 boards' plan or width need changed, 0 new errors. The cell's input rail changed on 6 boards, each to the high-side FET's drain. Planned current fell on 9; of the two traced, one now takes a rail's current through its converter's shunt (so the cell's assumed load caps it), the other lost a load that had been on the wrong input rail.

Test suite on both trees: one new failure, fixed. 14 tests fail on both.

Not settled: three seeds per arm on one board show the width gain, not whether completion changes. The part temperatures rest on prior inductor and fuse resistances and junction-to-pad resistances.

## 6. Code and tests

`haslam/tests/test_external_fet_power_path.py` (the charger topology end to end), `test_excite_dc.py`, `test_excite_heat_switch_parts.py`, `test_route_power_copper.py`.
