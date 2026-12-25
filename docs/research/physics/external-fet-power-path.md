<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# External-FET converters: the power path in the brief, the DC plan, the heat model and the copper widths (2026-12)

**Status:** on branch `fix/external-fet-power-path`, from main 83377eb8; unit tests pass, A/B runs queued (§ 5).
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

## 4. The router's widths

- Width need (`route/constraints.py` `drop_targets`) includes switch nodes at their IPC-2221 heating width, and a net's stated `nets.<net>.I_A`; it is capped at the 3 mm of `current_cap`.
- `route/power_copper.py` widens a switch node to the width its current needs and no further, since its area is an E-field source. A switch node that needs more than 3 mm is poured like a stranded rail.

Limits:
- A net behind a fuse whose name is not a supply name, on a board where nothing else marks it, is not a rail; the plan only notes the stated load on it.
- The need is one number per net, so a ground or battery net with one 15 A terminal asks for 3 mm at every pin.

## 5. Results

DC plan of the charger at its stated 14.9 A (typical point), before (main 83377eb8) and after:

| net | before | after |
|---|---|---|
| switch node, inductor output, battery rail, fused output, ground | ≤ 0.032 A | 14.9 A |
| panel input, bridge input | ≤ 0.032 A | 2.99 A |

Router width need: before, 0.07 mm on the battery rail and nothing on the rest; after, 3.0 mm (the cap) on the five 14.9 A nets and 1.14 mm on the two input nets.

Queued, not in yet: the full test suite on both trees, the plan of 1500 corpus boards on both trees, the evaluator on two routed versions of the charger, and layouts of it at three seeds per tree.

## 6. Code and tests

`haslam/tests/test_external_fet_power_path.py` (the charger topology end to end), `test_excite_dc.py`, `test_excite_heat_switch_parts.py`, `test_route_power_copper.py`.
