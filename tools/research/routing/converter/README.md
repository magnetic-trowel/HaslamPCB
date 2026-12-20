# Choosing power routes with the copper evaluator

## Elastic routing

Use the same policy from the start of the elastic run. With KiCad 10 and HaslamPCB installed, run from the checkout root.

```sh
python -m haslam.elastic input.kicad_pcb output.kicad_pcb \
    --optimization tools/research/routing/converter/policy.json --report elastic.json
```

The example names the four converter benchmark nets. Replace these with the board's own rails and returns. The planner takes explicit RMS currents first. Otherwise it uses the larger of the DC plan and the operating part envelope. Explicit balanced injection weights override the inferred split. Prescribe them for multi-terminal nets when the DC plan has no reliable split.

Placement uses an outer-layer thermal and current-density estimate. After seeding, the planner adds an AC-corrected voltage-drop estimate for two-pad connections. It keeps a narrow class-width seed through obstacles for policy nets, so that the final pass can use wider sections, bypasses and parallel paths. A* prices barrels in equivalent trace length using the larger of the inductive and resistive estimates. Where one barrel exceeds the density gate, sites with room for a row receive preference. The objective breaks search-order ties using marginal loss or cost per mm. Full sheet solves are confined to the bounded candidate search. Inspect `power_plan`, `power.nets`, `power.checked` and `power.accepted`. Acceptance means the edit was kept. Check electrical status separately on each net. The normal CLI compares the candidate's KiCad DRC counts with the input to this step and restores the whole previous board on regression. With `--no-judge` that check is disabled.

## Parallel vias

Set `max_parallel_vias` per net from 1 to 16 (default 4, including the existing barrel). A value of 1 disables row growth. A nonnegative top-level `price_per_via` can accompany the length and area rates. For example, a low-cost assembly can use `"objective": "cheapest", "price_per_via": 0.05, "price_per_mm2": 0.001`. These are illustrative marginal rates. Omitted rates count as zero when any rate is specified.

The search adds transverse rows at through-via transitions between two unlocked track ends when the annuli fit both widened ends. It checks hole spacing, pads, edges and foreign copper on every layer. It skips locked or already clustered barrels and bounds the search to nets with at most 16 initial vias. Use the separate plane and pad search below to add links at loaded terminals. Via arrays and their supporting tracks form one rollback group. The sheet solver reports RMS `barrel_currents` by coordinate and starting layer for every vertical section. It solves the division of current, barrel losses, copper spreading and heat conduction. The AC solve includes same-net mutual inductance between vertical barrel sections.

## Plane stitching and optional via-in-pad

The following complete policy permits in-pad candidates on VIN only. The price units are illustrative.

```json
{
  "objective": "cheapest",
  "budget": 8,
  "plane_stitching": true,
  "price_per_via": 0.05,
  "price_per_via_in_pad": 0.20,
  "nets": {
    "VIN": {"amps": 5.556, "drop_mv": 20, "rise_c": 10, "hz": 400,
            "max_width_mm": 6, "max_parallel_vias": 4, "via_in_pad": true}
  }
}
```

- `via_in_pad` defaults to false. A top-level false vetoes per-net true. Omit the top-level key to allow individual net opt-ins. Top-level true permits all named nets unless overridden. Values must be JSON booleans. A positive `price_per_via_in_pad` is the additional cost per new in-pad via, on top of `price_per_via`. Price the extra fabrication process using your supplier's rates. A fixed board-level setup charge needs a separate comparison of enabled and disabled runs.
- `plane_stitching` defaults to true, in a policy you pass and under the default policy (`auto`); both also grow parallel via rows. Every added via is priced: the net's sheet solve with its barrels, the drill's disc in the net's own copper, and the loss it adds to another loaded net whose fill it cuts (two sheet solves of that net); a via that would cut a loaded net with no known DC plan, sever a net, or open a hole in the reference plane under a third net's track is not offered. It controls the optimization of new off-pad links to planes, separately from the router's existing connectivity repairs. Disabling it still permits authorized in-pad links. Existing or imported vias remain in place unless the separate route replacement pass removes an eligible detour.
- With filled zones the search considers the eight highest-current terminals, proposes up to `max_parallel_vias` new links per terminal, and checks copper overlap, hole pitch, the board edge, pads and keepouts. It can optimize a net with no tracks. In-pad arrays require the entire via land to fit the SMD pad and the opposite conductor. Specify the required fill, cap and planarization process with the fabricator before using this option on hardware.
- Read `power.nets.NET.selected`, `via_sites` and `trials`. Compare final refilled copper against the proposed result. Electrical failure is reported independently of DRC. Extra vias can increase manufacturing cost and sometimes give less benefit than a wider path.

## AC barrel model

The electrical solver uses signed RMS phasors and Grover partial inductance for parallel barrel sections in one net. It computes the diagonal self terms using the mean plating radius. Current direction determines the sign of the mutual contribution. The reported `via_partial_nh` includes the signed `via_mutual_nh`. These are energy-equivalent partial inductances referred to net current, excluding the rest of the loop. The voltage gate uses phasor magnitude and heating uses real power. DC skips inductance. Weak coupling reuses a real sparse factorization. Stronger coupling uses a sparse block solve. Geometry matrices are cached. Above 512 active barrel sections the AC sheet search reports an unsupported result to bound dense coupling cost. Check for unresolved nets in the report.

## Prescribe the objective

Pass the LLM's choice in a JSON policy. The complete converter example is in policy.json. The following example describes a single input path.

```json
{
  "objective": "cheapest",
  "budget": 6,
  "nets": {
    "VIN": {"amps": 5.556, "drop_mv": 25, "rise_c": 10, "hz": 400,
            "max_width_mm": 6, "detour_mm": 3.5}
  }
}
```

- **cheapest** minimizes modeled cost among passing candidates. Optional top-level numeric price_per_mm2 and price_per_mm give the marginal cost per square millimetre of track footprint and per millimetre of centerline. Use a common currency. Absent both, the optimizer uses the union area of tracks by layer as a routing-space proxy. This does not predict a board price. Fixed fabrication costs cancel in this search, which holds the outline, layer count and copper weight fixed. For a flat fabrication price set both rates to zero and the loss tie-break chooses among equal costs.
- **efficiency** minimizes RMS copper loss at the prescribed load, with cost as the tie-break. This is a local bounded search in descending current order. It does not guarantee a global optimum.
- Declare the worst RMS current, maximum resistive drop per conductor, allowed temperature rise and search width ceiling on each selected rail and return. The gate uses 90% of the drop, rise and current-density limits. The width ceiling bounds new growth. Existing wider copper stays intact. Hz defaults to DC. Use the same AC frequency on both sides of an input loop. Add an injections object for multi-pad nets, e.g. `{"J1.1":1,"U1.2":-0.6,"U2.1":-0.4}`. The relative weights must balance. Two terminals imply one source and one sink.
- With no policy (power_copper.optimization="auto", the default) the pass runs objective efficiency on every rail and return with an operating-facts current and a known voltage (the intent's nets.<name>.V_V, else the circuit brief's resolved volts, else the net name) (a return takes the lowest rail among the parts on it, since its drop is in series with every load that returns through it): drop limit 1% of the voltage, 10 °C rise, the normal pass's width cap; nets it cannot solve keep the normal pass. "off" disables it. In a supplied policy the objective defaults to efficiency; unlisted nets retain the normal copper pass and invalid values are errors. For a full pipeline use an absolute JSON path with the run setting power_copper.optimization. The post-route CLI accepts the same JSON file.

```sh
export HASLAM_SET=$(python -m haslam.settings power_copper.optimization="$PWD/policy.json")
python -m haslam.route.power_copper in.kicad_pcb out.kicad_pcb --optimization "$PWD/policy.json" --report report.json
```

## What the search does

Haslam's power pass and width_check.py both call haslam.physics.width.physics_net. The router scores the original geometry, samples legal width profiles and tries alternate geometries before editing the live routing space. It preserves locked tracks, arcs and endpoints. A positive detour_mm enables two opposite 45-degree offsets of that distance and a parallel combination on an obstructed straight two-terminal path. Offsets are restricted to collinear tracks on one layer with no vias or existing net fill. Other shapes can still widen. On an unlocked two-pad route with through vias, a shared pad layer and no zones, an explicit policy also lets a same-layer replacement compete. This includes offset and parallel alternatives. The writer keeps removed vias and their supporting track edits together for DRC rollback.

The planner estimates the needed width using thermal and voltage limits, prioritizes promising candidates by squares of copper and cost, removes duplicates, and uses a two-terminal resistance bound to skip unnecessary solves. A single policy permits 1–32 alternative solves per net, six by default, plus the original. The efficiency search considers each path at its widest sampled profile. The cost search also tries smaller widths. The sheet solver caches unit-current responses. The selection keeps the electrical gate ahead of cost or loss. If no candidate passes, it chooses the lowest worst normalized violation among evaluated paths and reports unmet. Unsupported solves remain unchanged. Inspect planned.optimization in the power pass report, especially status, trials and selected. A DRC rollback invalidates planned results. Recheck the final board after all edits and zone refill.

## Benchmark

The synthetic converter has four 30 mm conductors with independent primary and secondary returns, 0.25 mm seed tracks, 35 µm copper and three obstruction lengths (0, 1 and 16 mm). The same layout is tested with and without two added seed vertices. This gives six layout cases. Each uses 64 load scenarios with 12/48/120/240 V input, DC or 50/60/400 Hz sine, and 5.1/9/12/20 V at 3 A DC output. Assume 90% conversion efficiency and unity power factor. The optimizer designs once per layout for the 12 V input, 20 V output case, at 400 Hz input and DC output. It then reloads the written tracks and evaluates all loads. All four conductors must pass for a complete scenario to pass.

| Mode | Complete passes / 384 | Mean track or pour area (mm²) | Mean copper loss (mW) | Mean loss at 12 V DC in, 20 V out (mW) |
|---|---:|---:|---:|---:|
| Widen | 120 | 318.03 | 260.13 | 837.97 |
| Vector zones | 0 | 436.80 | 272.79 | 878.45 |
| Prior 4 mm cap | 128 | 361.40 | 254.25 | 784.16 |
| Prior 5 mm cap | 128 | 393.84 | 258.85 | 826.23 |
| Prior 6 mm cap | 128 | 424.25 | 258.45 | 822.61 |
| Cheapest, area proxy | 384 | 356.54 | 153.68 | 371.35 |
| Efficiency | 384 | 720.08 | 69.01 | 222.31 |

The arithmetic mean gives all scenarios equal weight. The worst obstruction previously left a 0.25 mm input neck. In the unsplit 16 mm case at 12 V DC input and 60 W output, parallel paths lowered VIN drop from 196.78 mV to 20.63 mV in cheapest mode and 14.01 mV in efficiency mode. These are simulated resistive drops. The default vector pass produced broad zones with narrow pad entries. At least one conductor failed in every vector scenario.

The seven-mode matrix took 24.05 s on the cloud machine (10,752 conductor rows). There were 154 candidate evaluations including originals for the 48 optimized conductor layouts. The two optimized modes were rescored at 0.125 mm target mesh pitch versus 0.25 mm, taking 17.72 s. All 3,072 verdicts agreed and the maximum resistance deviation was 0.323%. Refinement measures numerical consistency. The tests also exercise closed-form slabs, parallel paths, vias, locked tracks, setting propagation and price selection.

## Reproduce

Use the full patch on 0524e596f41da2ed2a0e38316f1c04bf9a370216 or the incremental patch on the previous evaluator version. Run from the repo root in Bash with Python 3.12 and GEOS 3.10+.

```sh
python -m pip install -e 'haslam[dev,fast]'
export OPENBLAS_NUM_THREADS=1
D=tools/research/routing/converter
python "$D/probe.py" --matrix --decisions decisions.jsonl > matrix.csv
python "$D/probe.py" --matrix --modes cheapest efficiency --pitch .125 > fine.csv
python "$D/compare.py" matrix.csv --fine fine.csv
python -m pytest -q haslam/tests/test_{elastic_ground,elastic_outline,facts_value_forms,route_pad_entry,route_power_copper*,em_skin,route_copper_opt,settings,route_power_boards}.py tools/research/llm-design/synth/tests/test_width*.py
```

Run the probe separately as it modifies fixture globals. min_mV is an independent geometric lower bound. mid_width_mm counts all copper on a transverse cut, including parallel arms. The area metric excludes separate pads and counts track and planned polygon coverage once. The benchmark checks Haslam's internal clearance rules and UUID uniqueness on optimized tracks. It uses synthetic KiCad export metadata and planned polygons. It does not exercise placement, initial autorouting, KiCad DRC, actual refill, regulatory isolation, rectifier waveforms or USB negotiation.

The model uses ideal pad contacts, plated via barrels and 20 °C resistivity. AC uses a one-sided thickness correction. Horizontal loop inductance, lateral proximity, cross-net coupling, independent load phases and nonsinusoidal excitation need separate analysis. Plain track heating uses the fin model. Pours and vias use the sheet thermal approximation. Extreme thermal estimates denote failures only. For independent checks pass the frequency map to width_check.py, for example `--frequency-hz '{"VIN":400,"PGND":400}'`.

See the [normal and Elastic profile](PROFILE.md) for reproducible timing, memory and electrical sensitivity tests.
