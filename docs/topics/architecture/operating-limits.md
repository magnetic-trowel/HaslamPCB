# Operating limits on the delivered layout

Read `operating_limits` after layout. Preserve the requested conditions and any unrelated failures. The report is evidence for an LLM design review. It cannot authorize operation, fabrication, a new ambient requirement or an invented package tie.

Elastic attaches the report to its final JSON and prints a line after the final copper and stage checks. The LLM layout workflow writes `eval/operating_limits.json` at the end of physics evaluation. The synthesis pipeline computes it for the selected seed and embeds it in the physics record. It does not change seed ranking or a manufacturing gate. A skipped physics evaluation does not refresh it. Compare the board and intent SHA-256 values with the files under review.

## Run separately

Use the repository environment with KiCad refill support. Read the sibling intent by default, or pass the matching input file explicitly.

```sh
python -m haslam.stage.operating_limits final.kicad_pcb \
  --intent design.haslam_intent.json --request scenario.json -o limits.json
```

Omit the request for an automatic screen. The LLM scripts accept an explicit scenario through HASLAM_OPERATING_REQUEST. Elastic accepts --operating-request. Use a new output file. The tool never edits the board or the intent.

For a single continuous-conduction buck or boost, the optional scenario names terminal pairs and the sweep domain. This illustrative example uses a buck with a single unambiguous switch pad.

```json
{
  "cell": "cell:buck:REG",
  "feed": {"IN.1": 1, "IN.2": 1},
  "load": {"OUT.1": 1, "OUT.2": 1},
  "switch_tracks_output": true,
  "search_A": [0.1, 4.0],
  "ambient_search_C": [-20, 85],
  "ambient_cases_C": [45, 65],
  "rise_K": 10
}
```

Use actual reference.pin names and a search interval containing the requested current. Each rail and its return must sum independently to one. Specify any repeated switch terminals in a split object mapping logical terminals to physical pad UUIDs and current shares. Test alternatives when uncertain. Never deduce sharing from a pin number. Declare switch_tracks_output only if a buck's stated switch current equals and tracks its output. Preserve independent drive limits. The stage ledger supplies typical operating values. Do not assume independent changes to voltage, current, frequency, cooling and ambient can be combined.

## Interpret the report

* **Requested** records the original working point. Compare its margins, package names, mean net results, signed via RMS utilization and host blockers before considering a change. A failure at that point takes priority over success at reduced demand.
* **Fixed loads** use the sustained sheet and package model. Solve ambient separately at fixed loads, including temperature feedback and known sink offsets. The independent DC scale assumes proportional branch currents with unchanged shares. A DC scale is not a new converter operating point.
* **Ideal cooling** uses the Stage 12 conduction floor. ideal_upper_bound_A is a necessary bound with ideal spreading and film-only cooling. It omits switch transitions, ripple, routing and other losses. minimum_extra_W_K is optimistic. Size a real thermal path with interface, spreading and ambient resistances and rerun. No additive credit across cells. Explicit sinks can invalidate the floor.
* **Full export** reuses Stage 12 signed maps, changing one operating axis at a time. It rebalances input power, ripple and dissipation on every trial and checks package limits, board rise and driven barrel RMS. Fine and coarse refer to the board thermal grid. Sheet settings stay fixed and the sheet solver can adapt its mesh. Review mean_paths separately at demand and the thermal edge. The local capacitor supplies the chopped component. Recheck real source impedance, other DC loads, ratings, return paths, contact sharing and every AC and transient limit independently.
* **Brackets** give an observed within-model endpoint and the next failing endpoint. Refinement stops at 0.01 A or 0.25 °C. The requested point is sampled directly. Unmodeled conduction modes remain unknown. A sampled sweep cannot rule out an unsampled island or establish a global maximum. A search ceiling is not a limit. No single operating rating follows from conflicting meshes, vetoes or unresolved evidence. The flags verified=false and host_blockers travel with the result.
* **Next actions** are choices for the LLM. Check assumptions first. If cooling is insufficient, compare lower-loss components, an explicit thermal path or another topology. For copper constraints inspect affected nets and individual barrels. Ask before relaxing requirements. Re-run the finished layout after changing any component, structure, current split or boundary condition.

## Incremental heat from other solvers

Use `heat_headroom.headroom(scene, board_W, junction_W)` for an incremental spatial load with fixed proportions. Remove every corresponding source from the baseline first. Stage 03 contact_heat.partition on Stage 08 tagged deposits can supply these arrays. Its fraction is the interface share going to copper. Weights apply once. Lead heat stays with package contacts. The response uses two thermal solves and takes the smallest allowance over every board sample and package. A third solve replays that boundary with an energy check. This is exact within the affine background feedback model. Do not convert watts to current without a loss law.

## Checks

Run `python -m pytest -q haslam/tests/test_stage_operating_limits.py haslam/tests/test_stage_cycle*.py haslam/tests/test_stage_thermal*.py`. The optional tagged-contact test additionally needs Stage 03 J103-9c83 and Stage 08 J108-212f on the stage package path. This branch incorporates Stage 12 J112-barrel at c119c28f with the shared Scene hooks reconciled. Keep one copy of those interfaces at integration.

## Optional supply and via checks

Add these fields to a detailed converter request to test a hypothetical supply.
This one-bypass example uses illustrative values only.

```json
{
  "extra_bypass_pairs": [],
  "supply_cases": {
    "lead_sensitivity": {
      "category": "probe",
      "evidence": "Hypothetical source and local capacitor",
      "additional_H": 4.99e-7,
      "source_limit_A": 2.5,
      "case": {
        "resistance_ohm": [[0,0,0],[0,0.015,0],[0,0,0.005]],
        "inductance_H": [[0,0,0],[0,1e-9,0],[0,0,2e-9]],
        "capacitance_F": [1e-5]
      }
    }
  }
}
```

Follow [the supply model](stage-cycle-supply.md) for the SI matrices in
winding, external port and local bypass order. Append verified rail and
return pad pairs such as `["C9.1","C9.2"]` inside extra_bypass_pairs and
expand both matrices and the capacitance vector accordingly. Exclude extracted
copper resistance. The operating solver supplies currents, ripple and frequency.
The source limit applies to external RMS only. An absent rating stays unknown.
Use `required` only for documented conditions. A probe alarm asks for evidence
and cannot change the design target.

Read supply_review for required vetoes, probe alerts and incomplete analyses
at the requested load and any available thermal edge on both meshes. At each
point the solver checks via sections at a source RMS witness. That witness
does not maximize every via current. The default band check has no thermal feedback. Never add its losses on top of the existing copper loss or claim clearance.
Omitted bypasses, unresolved ratings and stalled meshes stay visible.

For independent CLI checks vary `--sheet-pitch-mm`, `--thermal-pitch-mm`
and `--thermal-budget`. The second thermal solve halves pitch and quadruples
budget. With supply cases the second sheet request also halves pitch. A sheet
budget can clamp both requests to one discretization. Compare actual node
counts and repeat from a coarser start if necessary. Growth alone cannot
establish convergence. Retain the original fine-grid result for comparison.

## Rebalance the board at a source witness

With a detailed converter and supply_cases, add `"rebalance_supply": true`
to the scenario. For each case on both meshes, search the external inductance range at the
original demand and any baseline thermal edge. Find separate witnesses for
external RMS, signed via section stress, explicit branch ratings and combined
reference loss in both switched sheets plus local ESR. Hold each distinct
inductance fixed and sweep the original load domain at the specified ambient.
Use only one copy of the inductance increment. A single sweep can have several
drivers. Different named cases remain separate even at the same inductance. Read
`checks.fixed_impedance.cases` and the corresponding `coarse` records.
The brackets cover board and junction temperature only. Section, source,
DC, host, missing-data and manufacturing checks remain independent. A probe
cannot change a requirement. A thermal edge can violate an electrical limit.

Use a fully identified host with one to four local bypasses. Every extra pair
must be an actual two-terminal bypass with both physical pads verified.
Supply independent series resistances in winding, port, local order. Set the
winding entry to zero because the device model owns it. Supply effective
capacitances and a passive inductance matrix with damped circulating modes.
An omitted cell bypass, shared loss ownership, unknown land or unsupported
waveform leaves this analysis incomplete. Validate the capacitor inventory
outside the detected cell too. A zero ESR assumption removes modeled loss.

The voltage convention is mean voltage at board contacts. External DC drop
is already outside that boundary. External ripple work counts in converter
power balance. External heat stays off the board. `external_excluded_W`
reports total external dissipation and `external_ripple_W` its AC share.
Do not subtract both. Each iteration uses Stage 12 periodic second moments
to replace the original copper heat. Signed pair solves include common return,
switch, winding path and via losses. Local ESR is deposited once as fixed
heat over that part's land cells. The model omits capacitor body temperature,
frequency-dependent sheet resistance and redistribution due to hot copper.
It checks per-net terminal power, harmonic enclosures, current balance and
heat rejection. `thermal_rebalanced` remains false for the whole band.
A fixed witness does not bound all impedance or load combinations.

## Rank small changes and replay finite cooling

At a bracketed edge the differential map holds one limiting temperature fixed.
It uses two adjoints, one for that temperature and one for temperature-dependent
converter power. Neighboring parts heat the board but their losses stay outside
the converter input balance. The input and output derivatives include external
ripple work. At the lower bracket sample, positive values indicate potential
additional load. A moving hotspot, several simultaneous limits or a change of
conduction mode can invalidate this local approximation.

For arrays use `supply_heat.Basis(export, plan, extra=pairs).current_field(plan, op, dev, case)`
at the desired current, with the witness inductance already included. The
default target is peak board rise. Set `ref` for a junction. The output gives
a value per grid cell for copper coverage in A/mm², a through-barrel fraction
in A and conductance to ambient in A per W/K. The package dictionary uses the
same conductance units. Geometry changes hold electrical paths fixed locally.
A barrel derivative has no land or plating qualification. The LLM summary
retains common cell areas only when the best raster cells overlap across
grids and cases on the same layer. A package lead requires its smallest
sensitivity to exceed all alternatives. Recheck placement, nets, refill,
creepage, assembly, current sharing and all operating limits after any edit.

To test an actual finite change, add e.g.
`"sink_trials_W_K": {"one_path": {"D1": 0.01}, "two_paths": {"D1": 0.01, "U1": 0.02}}`.
Use references from the plan and additional effective junction-to-ambient
conductances, including interfaces. Each disposable trial reruns the power
balance at original demand and reports thermal, source and section results
separately. An ideal path cannot establish physical heatsink feasibility.
The board, selected seed, intent and original blockers are unchanged.

Run `python -m pytest -q haslam/tests/test_stage_{current_field,supply_heat,cycle_supply,source_veto,operating_limits}.py`.

## Reading multiple peaks

Within a supply case, optional `"branch_limits_A": {"0": 4.0, "2": 1.1}`
gives illustrative RMS limits on the winding and first local branch.
Index 1 is the external port. Use source_limit_A or index 1 once. With no
explicit ratings only modeled spans participate in the capacity search.
Keep omitted branch ratings unknown. Reported band intervals are for fixed
drive before thermal rebalancing. The board-loss interval excludes other nets,
device losses and external heat. It cannot certify a maximum temperature.

Read `supply_review.fixed_drive_bands` for the enclosures and the original
supply case records for convergence, evidence and controlling indices.
`fixed_impedance_thermal` lists the separate nonlinear replays, including
what selected each point. A witness from an unresolved search can still
demonstrate a failure. `hottest_observed_at_request` separates required and
probe cases. Its bracket belongs to that particular witness and mesh.
Do not infer that the hottest point at demand has the smallest current
limit or that the search covered all thermal peaks. More distinct witnesses
mean more sweeps. Use this detailed check selectively on final candidates.

For mesh comparison both jobs use the union of all witness inductances.
The fine-grid demand also supplies a 512-harmonic check through
`cycle_band.thermal_cases`. The matched span and loss increments join the
same set before either grid is replayed. The original branch ratings remain
in force on every solve. Equal increments for one parent case share a solve,
with the highest requested harmonic count for the independent enclosure.
A failed matching step stays in the incomplete list. Reusing a source
challenge never permits reusing a heat map across physical grids.
