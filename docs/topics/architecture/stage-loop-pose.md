# Impedance checks for congestion-driven placement

The default search is unchanged. Use these options on generated isolated
stages. Each option consumes the ordinary feedback budget.

* In stage_feedback.refine use pose_mode="paired", probe_pose=True and
  retain_pose_copper=True to try the discovered exit with the original
  placement first, followed by the moved placement and full reroute.
  The probe retains native copper, replaces only requested footprint blocks,
  and restores parent blocks before refill. It makes no claim about the
  width after restoration. Use the measured width and access checks.
  The recorded routing_probe preserves the displacement and limiting objects.
* Supply slides as (outward fraction, lateral fraction) pairs relative to
  the blocker depth. paired_sampling takes (fraction, tangent slope) pairs
  relative to the joint displacement. The latter replaces the default grid.
  Both remeasure swept clearances. Keep a stationary and blind control.
* Run the original launch alone and the same launch without the requested
  spreader as ablations. Evaluate all variants under identical boundary
  currents and port access. Check displaced nets, raw zone text, assembly
  and fixed pad identities. Fresh DRC and opens remain mandatory.

## Electrical adapter

Construct one callback per cell and operating case. Stage 03 port_moves
at d421db76 supplies impedances. A compatible replacement takes frequencies
in Hz and an ordered sequence of (ohm, H, F), returning the complex series
impedance of each capacitor excluding copper. Capacitance scales refer to
the effective component model, which may be a prior. Match the bank order
by sorted footprint UUID. Provide complete physical membership.

```python
from functools import partial
from haslam.stage import loop_pose, port_moves

run = partial(loop_pose.screen, cell=cell_id, shares=package_shares,
              extra_caps=shared_ids, contacts=all_pad_tokens,
              pitches=mesh_pair_mm, scales=cap_scenarios,
              frequencies=frequencies_hz, impedances=port_moves.impedances)
review = loop_pose.guard({case_name: run}, metrics=[
    "low_R_ohm", "high_R_ohm", "high_L_H", "high_Z_ohm", "peak_share"])
# Pass loop_guard=review to refine. Supply the other cases in the same map.
```

Specify fractions for *every* multi-pin group by ref.pin. A repeated pad
number forms one ideal equipotential. Use identical physical contacts even
for idle terminals because they alter the mesh. Supply explicit extra_caps
for the other members of a shared bank. The commutation loop is ordered from
one capacitor terminal through paired conductor spans to the other terminal.
The injected copper basis closes each branch through the same switching
contacts. The bare mesh includes via and planar mutual inductance. Adding
a second vertical inductance estimate would double count those vias.

For multiple cells use joint_fields on a common complete module. It selects
independent real drive rows and reconstructs each block by congruence.
The blocks are separate excitations. For simultaneous phases solve the
complete coupled circuit. A finite pulse argument to spectrum is an array
of **RMS phasors** at the supplied frequencies. The watts and RMS voltage
refer only to those bins. Do not sum unrelated stress cases, add these
losses to an overlapping quote, or infer waveform peaks from a sparse sweep.

The guard compares equal scenario keys on the finest two requested pitches.
A change no larger than its own grid drift is unresolved. This heuristic
can miss errors common to both meshes. Keep other grids for independent
review. Require valid anchors, neighbor and package impedances, measured
capacitance under bias, current-sharing and finite-edge voltage checks
before promotion. A passing local guard does not qualify a host board.

Run `python -m pytest -q haslam/tests/test_stage_loop_pose.py` with kit Python.
For consolidation use one proposal stream with Stage 07 search, Stage 03
contact and port checks, Stage 12 voltage and RMS checks, and independent
Stage 04/08 thermal and return vetoes. Preserve the original host.
