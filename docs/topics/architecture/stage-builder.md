# Combined power-stage builder experiment

This isolated integration snapshot starts at Stage 01 e835530e. It incorporates
Stage 03 fe4ac3f2, Stage 04 688ace4f, Stage 07 527748eb, Stage 08 f2f83040
and Stage 12 c7b01e68 (tree e94b8a34). Apply the snapshot once against the
main baseline described in stage-integration.md. It already contains the original placement work. Keep the
individual branches for attribution and comparisons.

The combined copper sheet accepts exact_pitch, signed_dc, terminal_model
and section_model. Keep 04's extended Cycle and thermal implementation.
The newer cycle_energy, sharing, temperature, rail and voltage code from 12
is included once. Shared feedback runs planning, native refill, DRC, affected
path checks, thermal opportunities and exploration. See stage-integration.md for current default behavior.
Review 04's post-route operating-limit diagnostics in elastic and synth scripts
before adopting the snapshot. They run even outside the new builder.

## Integration point

Use the kit environment with tools/research/elastic on PYTHONPATH. At the
refine_candidates call in stage_synth, a research caller with a complete
isolated interface can use this API. Start from the identical seed on each run.

```python
from haslam.stage import builder, exploration
from stage_builder import build_stage

selection, review = build_stage(
    pair, full, facts, cells, checks, fresh_directory, attempts,
    config=exploration.Config(exact_terminals=True),
    scenarios=cases, allowances=allowed_increases, max_rise_K=cooling_budget,
    host_check=builder.host_replay(route_and_audit, required_host_cases),
)
```

pair is (module, native stage path). full is the original loaded host.
Pass the same facts, cells, InterfaceChecks and aim as the parent search.
Use one identified cell with a physically complete bank. Each named case
supplies the arguments to builder.evaluate_bank excluding path.

* cell is the circuit structure ID. Provide shares by ref.pin and all additional
  participating capacitor UUIDs in extra_caps. Include matching idle contacts.
* sources is a sequence of external (ohm, H) pairs at the switch. scales holds
  tuples of positive effective C factors in capacitor UUID order. Values
  multiply the existing model, which may be a prior.
* pitches specifies two or more mesh pitches in mm. frequencies are extraction
  frequencies in Hz. grid supplies positive impedance search tones in Hz.
* operating specifies buck, winding_A, port_A, ripple_pp_A, frequency_Hz,
  edge_s and optionally tolerance_V. Use valid finite-edge CCM cases only.
* Give absolute increases for every builder.METRICS key, in SI units. cap_share
  is a magnitude ratio for unit RMS excitation of the capacitor bank alone.
  These are comparison tolerances, separate from device ratings. Inspect raw
  changes, grid drift and ripple enclosure widths in the review.

The builder interleaves congestion probes and profile widening with conventional
edits. Stage 07 compares each finalist against the root and incumbent. It
screens Stage 08 signed R/L with the Stage 03 series models and checks
Stage 12 finite-edge Vpp independently of impedance. The peak search augments
07 tones with coupled modes and damped poles. It coalesces nearly equal tones
before refining sampled maxima. Verify difficult peaks independently.

route_and_audit(pair) must return the actual full-board report and a mapping
from every required host load name to a host_feeds.rank record for that refill.
Host retention, complete membership, exits, unknown currents, judge and load
screens are required. No adapter can establish that the callback actually
routed the requested geometry. Bind the design and loads in the host runner.
With no callback the search can record isolated alternatives only. A selected
pair is still a research result. The original remains available on rejection.
Read review and trajectory.json. Do not reuse a mutable stage path during a run.

## Boundaries and next work

* The voltage model freezes the copper R/L at each extraction frequency.
  It treats the source as external at the switch and omits separate winding
  and package coupling. Copper includes vertical terms once. Do not use the
  voltage-only sheet allocation for heat. Fit passive broadband matrices and
  calibrate pin splits, ESR, ESL, C under bias, temperature and actual edges.
* For shared banks, build all loop_pose.Bank objects on one complete BoardMesh
  with consistent capacitor order and terminal inventory. Use shared_field
  and phase_envelope for separate one-tone stress checks. The graph labels
  represent complete multi-span loops, never pad identities. Each worst branch
  can require different phases. Do not add maxima as simultaneous powers.
  The search still excludes shared-cell promotion pending joint time-domain
  and spatial heat closure.
* Geometry coverage remains incomplete for coordinated phase routing, shields,
  bottom-side replacements and legal transitions. Test multi-step edits with
  fixed constraints. Preserve original copper, full reroute and stationary
  controls. Inspect placement, assembly, creepage, EMI and manufacturing separately.
* Confirm with paired whole-board refills on independent converter families and
  real source and cooling envelopes. Success means robust feasible layouts at
  comparable runtime. A finite beam does not prove a global optimum.

Run python -m pytest -q haslam/tests/test_stage_builder.py for small controls,
then the full stage and elastic regression suite with KiCad and kit Python.
