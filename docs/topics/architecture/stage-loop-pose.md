<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Loop impedance of capacitor banks and paired pose trials

Scope: copper loop impedance of a commutation cell's capacitor bank (`haslam.stage.loop_pose`), feed/return loop
matrices and shared-bank sharing (`haslam.stage.loop_matrix`), and the opt-in pose trial options of
`stage_feedback.refine` that this impedance guards. Not here: pose proposal geometry ->
[stage-corridor-forces](stage-corridor-forces.md); broadband sweeps on the same operators ->
[stage-broadband](stage-broadband.md); builder use of these functions -> [stage-builder](stage-builder.md);
`copper_shield.port_rl` -> [stage-copper-shield](stage-copper-shield.md).
Keys: loop_pose, Bank, bank, extract, response, sweep, spectrum, compare, screen, guard, drive_basis, joint_fields,
loop_matrix, LoopMatrix, supply_H, simultaneous, port_rl, port_moves.impedances, loop_guard, loop_checks,
low_R_ohm, high_R_ohm, high_L_H, high_Z_ohm, peak_share, copper_W, esr_W, ripple_V, peak_cap_rms_A, pose_mode,
paired, probe_pose, retain_pose_copper, slides, paired_sampling, routing_probe, paired_pose, check_exits,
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
| `loop_guard` | callable `(parent_path, trial_path, record) -> reason or None`, e.g. `loop_pose.guard` |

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

## extract, response and spectrum metrics

1. `extract(path, board, fills, drives, frequencies, *, pitch, nsub=2, contacts=())`: one `BoardMesh` of the
   module, every drive and `contacts` pad registered (idle terminals too: they change the mesh). Per frequency,
   skin-scaled R and one batched solve; yields `(f, Z)` with `Z` symmetric (reciprocity checked at rtol 1e-4).
   Via and planar mutual inductance are in `Z`; adding a separate via L double counts.
2. `response(copper, external, hz)`: branch currents `x` with `Σx = 1` and equal port voltage `V`, external series
   impedance per branch from `port_moves.impedances(hz, [(R, L, C)])`. Returns `amps`, `impedance = V`,
   `copper_ohm = Re(xᴴZx)`, `copper_H = Im(xᴴZx)/(2πf)`, `esr_ohm = Σ|x|²·Re z_ext`.
3. `sweep(bank, copper, hz, scales, *, impedances)`: one response per capacitance scenario (per-member C factor).
4. `spectrum(..., pulse=None)` metrics per scenario:

   | metric | value |
   |---|---|
   | `low_R_ohm`, `high_R_ohm` | copper R at first, last frequency |
   | `high_L_H`, `high_Z_ohm` | copper L, abs(V) at last frequency |
   | `peak_share` | max abs(x) |
   | `copper_W`, `esr_W` (pulse) | `Σ abs(p)²·copper_ohm`, `Σ abs(p)²·esr_ohm`, `p` = RMS phasor per bin |
   | `ripple_V`, `peak_cap_rms_A` (pulse) | `‖p·V‖`, max branch `√(Σ abs(p)²·abs(x)²)` |

   Values cover only the supplied bins: no waveform peaks from a sparse sweep.

## screen, compare and guard: paired-refill impedance check

1. `screen(path, cell, shares, *, scales, pitches, frequencies, impedances, pulse=None, extra_caps=(),
   contacts=())`: rebuilds brief, model and `bank` from one native refill; `extra_caps` adds shared-bank capacitor
   UUIDs. Needs ≥ 2 distinct pitches. Returns `(key, {pitch: spectrum})`; `key` fixes names, signature, parts,
   contacts, lands, frequencies, pulse.
2. `compare(before, after, *, metrics)` on the two finest pitches: `Δ = after − before` (fine), `prior` (coarse),
   `drift = |Δ − prior|`. Flags: `regressed` any `Δ > drift`; `improved` all `Δ < −drift`; `unresolved` any
   `|Δ| ≤ drift`. `rejection`: `loop regression`, else `loop unresolved`, else None; `verified` is always False.
3. `guard({case: run}, metrics)` -> `loop_guard` callback: per case runs parent and trial, `changed loop basis` if
   keys differ, stores `record["loop_checks"]`, returns the first rejection.

```python
from functools import partial
from haslam.stage import loop_pose, port_moves
run = partial(loop_pose.screen, cell=cell_id, shares=shares, extra_caps=shared_ids, contacts=pads,
              pitches=(p_coarse, p_fine), scales=cap_scenarios, frequencies=hz,
              impedances=port_moves.impedances)
refine(..., pose_mode="paired", probe_pose=True, retain_pose_copper=True,
       loop_guard=loop_pose.guard({case: run}, ["low_R_ohm", "high_R_ohm", "high_L_H", "high_Z_ohm", "peak_share"]))
```

## drive_basis and joint_fields: fewer field solves

1. `drive_basis(drives)`: pivoted QR on the drive incidence matrix `A` selects independent rows `B` and `T` with
   `T·B = A` (checked to 1e-12). N capacitor branches × M switch paths sharing a bank need ≤ N + M − 1 solves.
2. `joint_fields(path, board, fills, banks, hz, *, pitch, contacts=())`: one extraction for several cells; block
   per bank `Tₖ·Z·Tₖᵀ`. Blocks are separate excitations; simultaneous phases need the full coupled circuit.

## loop_matrix: paired feed and return loops

1. `extract(mesh, patterns, f, *, port_rl, drive_basis=None)` -> `LoopMatrix(patterns, frequency_Hz,
   resistance_ohm, inductance_H, solved_columns)`. Pattern `((feed+, feed−), (ret+, ret−))` drives
   `{feed+: +1, feed−: −1, ret+: +1, ret−: −1}`; the four terminals are distinct, feed and return on two islands,
   the same two in every column; `mesh` carries no lumped loads. `port_rl` = `copper_shield.port_rl`; with
   `drive_basis` (`loop_pose.drive_basis`) the result is `T·M·Tᵀ`, checked symmetric (1e-8) and PSD.
2. Board copper only: package, source, device and capacitor internals are excluded. Never add field R to
   separately computed sheet R.
3. `supply_H(result, model, terminals)`: maps `model["patterns"]` (pad UUID pairs) through `terminals` (UUID ->
   EM label); order and polarity must equal `result.patterns`. `model["pulse_only"]` (first pattern None) prepends a
   zero winding row and column.
4. `simultaneous(field, series, load_A)`: N sources = `len(series)`, sinks M = patterns/N, sink-major order with
   identical source order. Source currents sum to Σ loads; each extra sink load rides a path difference from the
   first source. Returns `branch_A`, `sink_V`, `copper_W`, `external_W`; checks equal voltage, KCL and power
   balance. Single tone, complex RMS phasors; not a time-domain peak.

Tests: `haslam/tests/test_stage_loop_pose.py`, `test_stage_loop_matrix.py`.
