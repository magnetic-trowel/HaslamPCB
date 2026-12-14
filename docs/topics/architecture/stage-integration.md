# Combined stage builder · Opus integration review

This cumulative change applies once to HaslamPCB main at
`add96b15b6f0d2604ece7d722aa49edceed1b467`. It includes all six research
arms through J101-Opus, including their stage dependencies. Do not stack any earlier bundles. Compare the
single commit to your actual integration branch before cherry-picking.
Start with the project Python environment, the project's KiCad tools,
datasheets and clean, independent checkouts. Keep the input PCB, project,
rules and intent sidecars together. Use unplaced, unrouted sources.

## Run the default

Install the candidate checkout including Numba and Optuna. For local
development use `python -m pip install -e "./haslam[dev]"` in a dedicated
environment. The LLM workflow's synth/scripts/layout.sh starts fresh
primary attempts with Elastic, retaining restart.py, resume, joint alternate,
last-mile and scoring stages. It requires the project's pinned Freerouting
build and KiCad environment. HASLAM_LEGACY_STAGES=1 restores the previous
primary command for comparisons. The frozen tree includes the elastic
and power workers. Look in each attempt for stage-report.json. Later
finishing or power-copper edits can change that attempt. Repeat verification
on the final selected board before relying on any attempt-level numbers.


    export PYTHONPATH="$PWD/haslam/src:$PWD/tools/research/llm-design/synth/src:$PWD/tools/research/elastic:${PYTHONPATH:-}"
    export HASLAM_STAGE_SRC="$PWD"
    python -m haslam.elastic input.kicad_pcb output.kicad_pcb --report report.json

Automatic stage creation now runs conventional synthesis, then paired pose
and conductor proposals from the original complete roots. Extra layouts
must pass interface and path checks. The primary and its normal alternatives
remain available. Extra layouts are full records to avoid inheriting the
primary's measurements. The host uses physical pad connectivity, lane
launch access, assembly checks, stage widths and Margin obstacles.
`--legacy-stages` disables these additions for attribution. Use the main
baseline for a true control because shared upstream physics also changed.
`--stages none` still skips stages. FILE imports are for explicit replay.
A direct low-level `stage_synth.py` run builds isolated alternatives only.

## What the LLM should supply

Include electrical data with each supported single buck using the existing
converter declaration. Replace every value in this illustrative example.
Use design requirements for limits, cite the source for each model input,
and list assumptions. Never invent a connector, rating, pad split or
parasitic to silence a missing-data result.

```python
d.converter(
    "U1", "buck", vin="VIN", vout="VOUT", v_in=12, v_out=5, i_out=2,
    f_sw_Hz=500000, t_i_s=4e-9, why="Example nominal load and measured current edge",
    electrical=dict(
        source=["J1.1", "J1.2"], load=["J2.1", "J2.2"],
        evidence="Example only. Replace with design requirements and component data.",
        assumptions=["Fixture impedance and effective C values are illustrative"],
        cases={
            "typical": dict(source_ohm=0.020, source_H=10e-9, cap_scale={"C1":0.8}),
            "biased": dict(source_ohm=0.030, source_H=30e-9, cap_scale={"C1":0.5}),
        },
        priority=["edge_ripple_V", "export_conversion_loss_W"],
        limits={"edge_ripple_V":0.25, "export_junction_C":110},
    ),
)
```

The generator writes `knobs.stage.electrical` in the usual
`*.haslam_intent.json`. A JSON producer provides the electrical object
above plus `cell` (for example `cell:buck:U1`) and `frequency_Hz`.
The matching `facts.cells` entry must state positive V_in_V, V_out_V,
I_out_A and f_sw_Hz. Supply t_i_s to replace an edge prior. Both pin lists
use positive then return. Supply all participating input capacitor references
exactly once per case. Each factor multiplies the existing model C.
For repeated physical pads, `split` maps ref.pin to a UUID-to-fraction
mapping. Separate package pin shares use `shares` per stage-broadband.md.
The AC model ties repeated lands ideally. Replay uses the nominal operating
point, varying source and effective capacitance. Different output loads
need separate packages. Only one physical feed and one complete buck
are supported by the automatic electrical comparison. Joint PWM on
shared banks remains available through the broadband Python API.

## How decisions work

The request triggers separate fixed-outline routes for the actual module
variants on the input seed, independent DRC, assembly and return checks,
two electrothermal grids and two AC grids. This can cost minutes per
alternative. Default electrical resolution is 128 harmonics, with direct
field checks at harmonics 3 and 13. The grids, tolerance and frequencies
are initial numerical settings in electrical_request.job. Check mesh and
frequency convergence on each new technology. A failed solve excludes
that alternative. The solver compares maxima across cases and grids on
eight objectives. Explicit limits and unresolved coverage gate eligibility.
The priority list orders the nondominated survivors lexicographically,
then the remaining metrics follow METRICS in electrical_request.py.
No universal temperature-rise threshold is added by this comparison.
Earlier DC screens and operating reports retain their own assumptions.

Inspect `stages.portfolio_trials`, `stages.pick`, `stages.placed`,
`stages.final`, `stages.electrical`, `judge`, `plane_audit` and
`operating_limits`. The comparison leaves raw reports under a fresh
stage-replay directory next to the output. A selected module is tagged
and rerouted in the requested final flow. A changed output digest or
failed final checks require fresh review. Even an identical board remains
conditional. Byte comparison is deliberately conservative about reserialization.
Missing requests and blocked comparisons leave the normal host picker
available for layout generation. They carry no electrical clearance.
A malformed request raises an error. A failed synthesis can still leave
the existing loose-part fallback in the report. Count releases and
fallbacks separately. Process success alone never means board success.

## Matched evaluation

From the candidate checkout, use a fresh results directory.

    python tools/research/elastic/stage_portfolio_bench.py ../main-base results \
        inputs/*/*.kicad_pcb --seeds 0 1 2 --ablate

The harness selects each tree's source explicitly, uses isolated caches and
one board, seed and mode per directory, runs fixed-outline negotiate and
appends results.jsonl. The baseline ignores the new request. For pure
solver attribution, also compare identical frozen logical inputs and
separately compare newly generated LLM packages. Record the base revision,
Python, KiCad, environment and hardware. Verify clean trees. Use identical
time budgets and repeat noisy results. Check each raw report even when the
bench exits successfully. Count unsupported, failed, timed-out, dropped,
unaudited and unverified cases. Compare integrity, DRC, opens, placement,
hazards, retained cells, thermal limits, AC and conversion loss, ripple,
component RMS currents, wall time and peak memory. Never sum overlapping
loss models. Run independent native refill and electrical validation on the
delivered outputs. Investigate every new hard failure before integration.

    python -m pytest -q haslam/tests/test_stage*.py haslam/tests/test_elastic_stages.py \
        haslam/tests/test_barrel_ac.py haslam/tests/test_copper.py haslam/tests/test_physics*.py \
        haslam/tests/test_operating_copper.py tools/research/llm-design/synth/tests/test_{converter,haslam_intent}.py

Earlier research notes describe the component APIs and historical defaults.
This document describes the candidate's entry point and supersedes those defaults.
