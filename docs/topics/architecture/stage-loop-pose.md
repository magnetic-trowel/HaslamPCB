<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Loop impedance of capacitor banks and paired pose trials

Scope: the signed drives of a commutation cell's capacitor bank and their independent basis
(`haslam.stage.loop_pose`), the feed/return loop matrix and simultaneous shared-bank sharing
(`haslam.stage.loop_matrix`), and the opt-in pose trial options of `stage_feedback.refine`. Not here: pose proposal
geometry -> [stage-corridor-forces](stage-corridor-forces.md); the broadband reduced model that builds the loop
matrices -> [stage-broadband](stage-broadband.md); shared-bank patterns -> [stage-builder](stage-builder.md).
Keys: loop_pose, Bank, bank, drive_basis, loop_matrix, LoopMatrix, simultaneous, port_moves.impedances, loop_guard,
pose_mode, paired, probe_pose, retain_pose_copper, slides, paired_sampling, routing_probe, paired_pose, check_exits,
return_delta

## Pose trial options in refine

`stage_feedback.refine(..., pose_mode=None, pose_seed=0, paired_sampling=None, slides=(),
retain_pose_copper=False, probe_pose=False, loop_guard=None)`; `stage_synth.py --pose-feedback MODE` sets
`pose_mode` only. Pose trials draw on the ordinary feedback budget.

| option | effect |
|---|---|
| `pose_mode` | `directed`, `blind`, `stationary`, `joint[-blind/-stationary]`, `paired[-blind/-stationary]`; `paired*` = joint search with `paired_pose.pairs` proposals for two exits sharing an obstruction |
| `probe_pose=True` | first a trial with native copper retained and parent footprints restored before refill (`restore_pose`); record keeps the probe pose as `routing_probe` |
| `retain_pose_copper=True` | next a trial at the moved pose with native copper retained; then the full reroute |
| `slides` | `(forward, lateral)` pairs × blocker depth: extra translations along the obstacle face |
| `paired_sampling` | `(fraction, tangent slope)` pairs × joint displacement; replaces the default `(f, 0)`, f ∈ {1, 0.5, 0.25, 0.125, 0.0625} |
| `loop_guard` | callable `(parent_path, trial_path, record) -> reason or None`; a reason rejects the trial |

For `paired*` modes each trial records `return_zones` (`paired_pose.return_delta`: per ground net and layer,
`before_mm2`, `removed_mm2`, `added_mm2`; added area elsewhere does not offset a local loss). On interface problems
`paired_pose.check_exits` raises `WalledPorts` if a previously open exit or a requested paired exit is blocked.

## bank: signed drives of a capacitor bank

`loop_pose.bank(board, cell, elements, shares)` -> `Bank(names, drives, parts, signature)`.

1. `cell["loop"]`: ordered `(footprint uuid, pad number(s))`, even length ≥ 4, first and last on the same
   capacitor; the two end nets differ. Consecutive pairs are copper paths.
2. Each capacitor in `cell["caps"]` (sorted UUID) closes the same switch path: one drive
   `{REF.NUM: ±weight}`, +w at a path start, −w at its end; Σ weights = 0.
3. Multi-pin terminals need `shares["REF.NUM"]` ≥ 0 summing to 1. Same-number lands are one ideal contact.
4. `parts`: `(C, ESR, ESL)` of each capacitor element in the circuit model.

## drive_basis: fewer field solves

1. `drive_basis(drives)`: pivoted QR on the drive incidence matrix `A` selects independent rows `B` and `T` with
   `T·B = A` (checked to 1e-12). N capacitor branches × M switch paths sharing a bank need ≤ N + M − 1 solves.

## loop_matrix: paired feed and return loops

1. `LoopMatrix(patterns, frequency_Hz, resistance_ohm, inductance_H, solved_columns)`: board-copper R and L of
   paired feed and return patterns `((feed+, feed−), (ret+, ret−))`, built by `broadband.Model.at` from the reduced
   network. Package, source, device and capacitor internals are excluded; never add field R to separately computed
   sheet R.
2. `simultaneous(field, series, load_A)`: N sources = `len(series)`, sinks M = patterns/N, sink-major order with
   identical source order; external branch impedances from `port_moves.impedances` (series R-L-C, source first).
   Source currents sum to Σ loads; each extra sink load rides a path difference from the first source. Returns
   `branch_A`, `sink_V`, `copper_W`, `external_W`; checks equal voltage, KCL and power balance. Single tone, complex
   RMS phasors; not a time-domain peak.

Removed from the production path (code at tag `archive/stage-builder-research-j101`): the per-bank field extraction
and paired-refill impedance check (`loop_pose.extract`, `response`, `sweep`, `spectrum`, `screen`, `compare`,
`guard`, `joint_fields`) and `loop_matrix.extract`, `supply_H` ->
[stage builder research modules](../../research/stage-builder-research-modules.md).

Tests: `haslam/tests/test_stage_loop_pose.py`, `test_stage_loop_matrix.py`.
