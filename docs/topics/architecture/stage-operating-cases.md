# Fixed-layout operating cases

Run after stock synthesis, with the same bridge, project, libraries, environment and search paths. Use a new directory for every invocation. The command expects the original board and the sibling .work directory produced by stage_synth. Only run on trusted local records.

```sh
python tools/research/elastic/stage_operating.py A/stage.json A/coarse --dense
python tools/research/elastic/stage_operating.py B/stage.json B/coarse --dense
python tools/research/elastic/stage_operating_compare.py A/coarse B/coarse
python tools/research/elastic/stage_operating.py A/stage.json A/fine --fine
python tools/research/elastic/stage_operating.py B/stage.json B/fine --fine
python tools/research/elastic/stage_operating_compare.py A/fine B/fine
```

## Reading the ledger

* The nominal design remains required. Every other generated point is a sensitivity probe. The input records retain sources and intervals. Only evaluation loads with a common schedule and their generated shares vary together. A net endpoint changes the common input rail. Explicit cell voltages and upstream outputs block that sweep. The hot probe uses 50 °C and 8 W/(m² K) from model priors where intent leaves them unspecified. A JSON map passed to --frequency adds single-cell challenges in Hz when cell frequency is unstated. Check evidentiary limits independently before using these probes.
* Each group must pass membership, assembly, positive widths, DRC and physical exit checks. One run owns one immutable board and refill per candidate. The existing interface cache keys board, project, rules, library tables and configuration. Create a new session after any change, including toolchain or in-memory geometry edits. Only the raster at a given pitch and budget and the measured loop L/R are reused within that snapshot. The planner, currents, DC screen, package powers, cooling and coupled thermal state are rebuilt. The fine option halves requested thermal pitch and quadruples the cell budget. Check achieved pitch. DC uses its own paired sheet meshes.
* Copper W is temperature-adjusted loss on solved DC rails. Loop W is a separate switching and resistance surrogate. Package heat includes estimated losses. Never add these numbers or infer efficiency from them. The terminal capacity is the smallest independent width, sheet and barrel estimate under linear DC scaling. It does not certify simultaneous load or component limits. Unknown exit currents, missing heat sources and clipped loads require review. Use winding() with independently confirmed derated limits to check conditional triangular current. A possible mode transition has no CCM peak prediction.
* Worst headroom is the minimum of board rise headroom, junction headroom and equivalent path headroom. Width and via ratios use the feedback heuristic 10 × (1 − ratio²) K. Those equivalents are ranking penalties, not simulated temperatures. The reported controller covers solved terms only. A negative value represents a failing modeled screen. Solver failure is separate. The proposed move uses the worst measured non-challenge case, in the module anchor frame. Apply it only to a copy using stage_feedback.build_move, then run the full checks again. Retain the control.
* Comparison requires identical source hash, scenarios, records and mesh policy. Supply results from the same fabrication and placement context. The Pareto axes are nominal copper W and worst margin. --tolerance permits a fractional nominal loss increase, default zero. Robust ranking protects nominal feasibility and does not deepen a negative nominal margin. Missing or partial candidates cannot win. Even the best ranked geometry can violate limits. The dense comparison includes held-out points and reports missed failures only with complete coverage.
* No automatic synthesis changes, stage import, manufacturing authorization, transient analysis, guaranteed ratings, board certification or expected energy. Thermal material and package assumptions, fallback voltages and ambiguous modes require source review. Record external load, waveform and package evidence before drawing design conclusions.
