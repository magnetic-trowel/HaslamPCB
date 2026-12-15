<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Stage integration: converter stages in the elastic flow

Scope: how `python -m haslam.elastic` synthesizes converter stages, holds them as rigid modules, picks among their
variants in the board, checks the delivered copper and reports operating limits; the optional electrical request an
intent file may carry; how `layout.sh` selects this flow. Not here: the stage synthesis search ->
[stage exploration](stage-exploration.md); package checks, load definition and the final audit's statuses ->
[stage connectivity](stage-connectivity.md); environment flags -> [stage host feeds](stage-host-feeds.md); AC
extraction and the hosted front -> [stage broadband](stage-broadband.md); post-route limits ->
[operating limits](operating-limits.md).
Keys: haslam.elastic, --stages, --legacy-stages, --stage-trials, --no-stage-pick, --planned-heat, --operating-request,
--print-plan, stages.synthesize, synth_need, stages.pick, stages.final_audit, stage_via_violations,
portfolio_environment, HASLAM_STAGE_SRC, HASLAM_STAGE_CACHE, HASLAM_STAGE_SYNTH_S, HASLAM_LAYOUT_PRIMARY,
HASLAM_OPERATING_REQUEST, haslam.stage.electrical_request, knobs.stage.electrical, electrical frontier,
stage-report.json, stages.electrical, stages.final, operating_limits

## Run

```sh
export PYTHONPATH="$PWD/haslam/src:$PWD/tools/research/llm-design/synth/src:$PWD/tools/research/elastic"
python -m haslam.elastic input.kicad_pcb output.kicad_pcb --outline fixed --report report.json
```

The flow needs Numba (the elastic planner) and Optuna (stage synthesis), both haslam dependencies. `layout.sh` keeps
`haslam.joint.cli` as its primary; `HASLAM_LAYOUT_PRIMARY=elastic` selects this flow for the primary attempts (opt-in
until an A/B decides; the frozen run tree then also carries `tools/research/{elastic,power}`).

## Flow of one run

1. **Electrical request** (`--stages auto`): `electrical_request.read` on the intent sidecar. Absent ->
   `stages.electrical.state = "missing_request"`; unreadable or invalid -> `"invalid_request"` with the error. Neither
   stops the run.
2. **Synthesis**: `stages.synthesize` calls `haslam.stage.build` ([stage build](stage-build.md), shared with
   `haslam.joint`'s `stage_modules=auto`), which runs `tools/research/elastic/stage_synth.py` in a subprocess, one stage per supported commutation cell, cached under `HASLAM_STAGE_CACHE` (key:
   board, intent, stage code including `tools/research/power`, and the environment inputs that change synthesis). A
   board with no converter cell starts no subprocess.
3. **Budget**: synthesis gets its own need, `synth_need` (counted work on `haslam.budget`'s clock, sized by the
   board's commutation cells; `HASLAM_STAGE_SYNTH_S` overrides). The run clock starts after synthesis and pick
   (`start_run(T, after_s=...)`), so they never shorten placement or routing. `--print-plan` shows the planned total
   with synthesis; `--time` is a minimum of that total.
4. **Electrical frontier** (valid request only): the request's variants are compared (below); the nondominated set
   comes back as one stage spec whose variants are its members.
5. **Pick**: `stages.pick` places each stage's variants in the board (seeded trials with the physics terms) and keeps
   the best; a failure is recorded as `pick_error` and the run continues with variant 0.
6. **Load, plan, draw, finish** as for any elastic run, with the stage bodies held rigid.
7. **Final audit** (`stages.final_audit`, after every copper writer): KiCad refill and DRC plus the copper graph on the
   stage bodies. Via-in-pad is judged only on stage-body pads and only for vias the flow added
   (`assembly.check_board(..., baseline=input)`). Recorded under `stages.final`.
8. **Operating limits** on the delivered board (`haslam.stage.operating_limits`; scenario from `--operating-request`
   or `HASLAM_OPERATING_REQUEST`), recorded as `operating_limits`.

| option | effect |
|---|---|
| `--stages auto` (default) | steps 1-8 |
| `--stages none` | no stage work; the plan equals that of a run whose synthesis holds no module |
| `--stages FILE` | import a stage file (explicit replay); no synthesis |
| `--legacy-stages` | skip the electrical request and the portfolio options; for comparisons, not main's code path |
| `--no-stage-pick` | take each stage's first variant; an electrical frontier is then blocked (it needs the pick) |

The planner options the stage flow switches on (`portfolio_environment`: widths, physical pad bonds, Margin walls,
lane launch, assembly permissions) act only on held stage bodies and their pads, except that Margin drawings keep
copper off them board-wide while a stage is held. With no module held a run equals `--stages none`
([stage host feeds](stage-host-feeds.md#environment-flags-read-by-the-router)).

## The electrical request

Optional, per supported single buck, in the converter declaration. Give it only when the datasheet or design data
for its fields is known; leave it out rather than invent a connector, rating or parasitic.

```python
d.converter(
    "U1", "buck", vin="VIN", vout="VOUT", v_in=12, v_out=5, i_out=2, f_sw_Hz=500e3, t_i_s=4e-9,
    why="nominal load; current edge from the datasheet",
    electrical=dict(
        source=["J1.1", "J1.2"], load=["J2.1", "J2.2"],
        evidence="bench supply lead model; C1 DC-bias curve",
        assumptions=["source inductance from the lead length"],
        cases={
            "typical": dict(source_ohm=0.020, source_H=10e-9, cap_scale={"C1": 0.8}, why="lead model; C1 at 12 V"),
            "biased": dict(source_ohm=0.030, source_H=30e-9, cap_scale={"C1": 0.5}, why="long leads; C1 at 85 C"),
        },
        limits={"edge_ripple_V": 0.25, "export_junction_C": 110},
    ),
)
```

1. Fields: `cell, source, load, frequency_Hz, cases, evidence, assumptions`, optional `limits`; per case `source_ohm,
   source_H, cap_scale`, optional `why`. Unknown fields are refused with the allowed list. Values above are
   illustrative.
2. `source`, `load`: positive pin first, then return. The build checks that each REF.PIN exists, that the positive
   pins sit on the converter's input and output nets, and that every `cap_scale` reference is a capacitor; a factor
   multiplies the model's C.
3. The generator writes `knobs.stage.electrical` in `*.haslam_intent.json`; the matching `facts.cells` entry states
   `V_in_V, V_out_V, I_out_A, f_sw_Hz` (and `t_i_s` when given).
4. Pad current shares are not supplied: the engine divides a terminal's current among its pins and repeated lands by
   land area (solder-joint conductance), recorded under `stages.electrical.plan`.

## How the comparison decides

1. Each variant is routed on the input seed with the outline fixed, checked (DRC, assembly, return paths) and solved
   electrothermally and in AC for every case.
2. Resolution is the engine's, refined to convergence at the solver tolerance `broadband.TOL` (relative): harmonics
   until the truncated tail holds less than TOL of the switching pulse's AC energy; anchor frequencies added where
   held-out checks miss by more than TOL; AC and export grids halved from the narrowest contact land until port
   impedance, conversion loss and junction rises change by less than TOL. A level that would not fit in available
   memory stops refinement, recorded as `memory_bound`.
3. Objectives: every metric in `electrical_request.METRICS` (maximum over cases and grids) plus, per stated limit, its
   exceedance (amount over the limit, 0 within). A failed solve or unresolved coverage excludes a variant (a missing
   measurement, listed under `excluded`); nothing else does.
4. The nondominated set is the frontier. `stages.electrical` lists each member's metrics, `exceeds` and `loss_W`, and
   each dominated variant with what dominates it. The pick (step 5 above) chooses among the members in the board.
5. `confirm` binds the decision to the delivered member: `conditional` when the delivered board equals the member's
   compared routing, else `recheck_required` with the reason. Measurements never transfer to another routing.

## Reports

| key | content |
|---|---|
| `stages.portfolio_trials`, `stages.pick` | synthesis trials; per stage the variants' pick scores and the chosen one |
| `stages.electrical` | request state, frontier, excluded and dominated variants, resolution, chosen member |
| `stages.placed`, `stages.final` | held stages and ports; final audit status ([stage connectivity](stage-connectivity.md)) |
| `operating_limits` | post-route limits of the delivered board ([operating limits](operating-limits.md)) |

Exit status 0 is not a board verdict: read `stages.final` and `operating_limits`, and score the delivered board with
KiCad DRC.

## Tests

`haslam/tests/test_elastic_stage_scope.py` (scoping, budgets, final audit, invalid request),
`test_stage_portfolio_integration.py` (request validation, frontier, confirm), `test_stage_via_in_pad.py`,
`test_stage_export_refinement.py`, `test_stage_broadband.py`.
