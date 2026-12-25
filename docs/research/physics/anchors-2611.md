# Physics anchors 2026-11: four checks against published data

**Status:** worked as a check: AN-139 fails as posed and anchors only the trend; shipped boards mark the commutation and ESD budgets as priors, decap at the line, crystal and antenna as limits; track heating passes after two doc cells were corrected, and "IPC-2221 is conservative" is rejected; the predicted junction-to-ambient resistance fails on 15 measured boards (check 4, 2026-12-25): right order; WSON within 7 %, SOT-23 7 to 23 % below the measurement, TO-252 28 to 39 % below it on four of five boards. The gap is not attributed to the copper.
**First published:** 2026-11-20, branch `physics-anchors`; criteria in commit 825e4e95, before any run.

Scope: first checks of the project's physics against published measurements and shipped products, with pass and fail lines written before each run: AN-139 loop inductance vs plane distance, budget utilisation on boards of vendors that sell assembled products, track heating by IPC-2221 and IPC-2152, board thermal resistance of 15 measured regulator boards. Not here: the validation plan with fabricated coupons -> [validation-program](validation-program.md); the measured tables -> [hot-loops](../../topics/rules/power/hot-loops.md), [high-current](../../topics/rules/power/high-current.md).
Keys: anchors, published measurement, AN-139, fixture inductance, L0, resonance method, image plane, shipped-product quantile, survivorship anchor, practice quantile, P(u > 2), vendor-sold boards, IPC-2221, IPC-2152, Brooks-Adam, HASLAM_TRACK_HEAT, an139_fit.py, shipped_quantiles.py, track_heating.py, SLVAE85A, theta_JA, measured boards, LDO, TO-252, WSON, SOT-23, junction-to-air, board_theta_ja.py

Scripts: `tools/research/physics/anchors/{an139_fit,shipped_quantiles,track_heating,board_theta_ja}.py`; each prints its numbers and a verdict line and exits 0 on pass, 1 on fail, 2 between the lines.

## Criteria, fixed before the runs

Pass and fail lines: the 2026-11 gap audit's validation plan (its checks 1, 2 and 7), with the modelling choices each needs. A failed check is a result: no constant is tuned to pass.

### Check 1 criteria: AN-139 loop inductance vs plane distance

- Data: the seven rows of AN-139 Table 1 ([hot-loops](../../topics/rules/power/hot-loops.md#measured-loop-inductance-vs-plane-distance)): a 10 × 10 cm loop, resonated with C = 400 pF; the table prints d, f, C and L.
- Model: `haslam.physics.kernels.loop_L` (partial inductances with a perfect image plane, Hammerstad-Jensen strip term), the law the placer's and router's loop terms use. Geometry as in the earlier comparison in [pdn-and-commutation](../../topics/physics/pdn-and-commutation.md#1-commutation-loop-geometry): square loop, 100 mm centreline side, 3 mm trace, 35 µm copper, infinite plane at distance d; no plane for the open loop.
- The two rows without a plane under the trace are shorted turns: L = L1 − M²/L2, the shorted ring perfectly conducting, same trace width, concentric, its outer edge 1 mm inside the loop's inner edge; coplanar for "inner copper short-circuit loop", 1.5 mm below for "rectangular loop no overlap".
- One free parameter: a fixture inductance L0 ≥ 0 in series with every row (capacitor and its connection), fitted by least squares on ln(model / measured).
- **Pass:** all seven rows within ±15 %. **Fail:** any row beyond ±30 %: the plane-distance law, as applied with this geometry, is wrong. Between the lines: undecided.
- Exploratory, announced here, not part of the verdict: the trace width as a second free parameter (the note does not give it), with 100 mm read as centreline or as outer edge; the four plane rows alone.

### Check 2 criteria: shipped-product quantile audit

- Terms: the placer's budgeted commutation loop, decap loop, antenna feed, ESD path and crystal. u = spend / allocation per structure.
- Groups: *vendor-sold* = repository owner sparkfun, sparkfunx, adafruit, olimex, antmicro or arduino; *rest* = every other board. The rest contains other sellers (Tinkerforge, Watterott, Soldered), which pulls the group difference toward zero.
- Data set A (stored): the human layouts' routed physics evaluations in the results store (`$HASLAM_RESULTS`), by the evaluator with the most human evaluations and by each later one. Commutation, decap, ESD and crystal on routed copper; structures with a value and no open hop.
- Data set B (computed, current code): the place terms (`haslam.physics.place_terms`) at the human placement on a seeded sample of 150 vendor-sold and 150 other boards, drawn in rotation over the structure kinds data set A found. All five terms, today's allocations, all valued structures; the *credible* subset (hops within 15 mm, as `pt_human_perturb.py`) beside it.
- Reported per term and group: structures, boards, median u, P(u > 1), P(u > 2), each with a 95 % bootstrap interval that resamples repositories.
- **Reading (fixed):** a real limit is exceeded at 2× by under 10 % of products sold for years. P(u > 2) < 10 % on vendor-sold boards: the budget behaves as a limit. Otherwise the budget is a prior and is labelled so. An interval that contains 10 % is reported as uncertain. The verdict is taken on data set B (today's allocations); data set A shows whether it depends on the code version and on routed against placed copper.
- **Kill rule:** where vendor-sold and other boards have the same u distribution (the intervals of the differences in P(u > 1) and in P(u > 2) both contain 0), the audit carries no information for that term beyond "human practice".

### Check 3 criteria: track heating

- Functions: IPC-2221 (`ipc_dT`, `ipc2221_width`) and the Brooks-Adam fit of IPC-2152's external chart, ΔT = 215.3·I²·W^−1.15·Th^−1 (mils).
- Points: every tabulated value in [high-current](../../topics/rules/power/high-current.md#trace-width): 0.30 mm at 1 A and 2.77 mm at 5 A (10 K, 1 oz, IPC-2221); the 3 mm table (1 oz and 2 oz, 5/8/10/12/15 A, both formulas: 20 values); the widths at 10 K, 1 oz (IPC-2152 4.6 mm at 5 A and 15 mm at 10 A; IPC-2221 2.8 and 7.2 mm).
- **Pass:** each function reproduces each printed value to its last printed digit (±0.5 of that digit; rises under 10 K, printed without a decimal, ±1 K). **Fail:** any value outside: the doc or the code is wrong.
- Claim test: "IPC-2221 is conservative against IPC-2152" holds only if the IPC-2221 rise is at least the Brooks-Adam rise at every tabulated point. Where it fails, the comment in `haslam/src/haslam/excite/dc.py` states where each formula is the hotter one.
- Limit of the check: both formulas are published fits and the table is this project's arithmetic; a pass ties code and doc to the fits, not to a measurement.

### Check 4 criteria: board thermal resistance

- Data: θ_JA of three regulators (WSON-6, TO-252, SOT-23-5) on five 3 × 3 in, 4-layer boards each, from one of copper under the part only to one with every layer filled (TI SLVAE85A). The report found each by thermal shutdown: power against the highest ambient, in an oven switched off for the reading.
- Model: `haslam.em.thermal` as the heat band uses it: h = 10 W/m²K on both faces, laminate and copper of `haslam.materials`, the junction joined to the part's pads by the first datasheet resistance `haslam.excite.heat.JUNCTION_KEYS` takes. Nothing is fitted. Mesh 0.25 mm, the evaluator's default.
- **Pass:** all 15 within ±20 %, and every pair of boards of one package measured more than 10 % apart is ranked as measured. **Fail:** a case beyond ±30 %, or a pair misordered. Between the lines: undecided.
- Known before the run: a rough local comparison of the WSON and TO-252 boards (−39 to +17 %, order right). A fail on TO-252 was expected; SOT-23 was new.

## Check 1 result: AN-139

Run: `PYTHONPATH=haslam/src python tools/research/physics/anchors/an139_fit.py` [C].

**Verdict: fail.** With the geometry our docs assumed, every row reads high and the fitted L0 is 0 (unconstrained it is −8.6 nH, which a series inductance cannot be).

| Row | d (mm) | Measured (nH) | Model, 3 mm trace | Error | Exploratory: 13.5 mm trace + L0 10.4 nH | Error |
|---|---|---|---|---|---|---|
| Single-layer open loop | – | 187 | 338 | +81 % | 191 | +2 % |
| Inner copper short-circuit loop | 0 | 141 | 224 | +59 % | 162 | +15 % |
| Solid plate | 1.5 | 42 | 117 | +178 % | 45 | +8 % |
| Rectangular loop no overlap | 1.5 | 53 | 230 | +334 % | 48 (ring read as under the trace) | −10 % |
| Thin rectangular | 0.5 | 23 | 57 | +148 % | 24 | +5 % |
| (next row) | 0.27 | 21 | 35 | +68 % | 18 | −13 % |
| Paper | 0.12 | 13 | 17.5 | +35 % | 14 | +8 % |

1. **The 3 mm trace is not the fixture.** A 100 mm square of 3 mm trace has 338 nH with no plane; the note measured 187 nH. Our docs' ratios (17.5 / 6.2 / 3.0 / 1.9 against the measured 14.4 / 3.2 / 1.8 / 1.6; `loop_L` gives 19.3 / 6.7 / 3.3 / 2.0) compared a geometry the note does not have.
2. **Method of the note.** Resonance with C = 400 pF: L = 1/((2πf)²C) reproduces every printed L within 0.5 nH from the printed f (18.4–69 MHz). The capacitor and its connection are inside every L: that is L0.
3. **Exploratory fit (announced, not the verdict).** Width free: best 16 mm (100 mm as centreline) or 13.5 mm (as outer edge), L0 = 9.6–10.4 nH. The four plane rows then lie within ±14 %: a pass by the same lines, on two free parameters and four rows.
4. **The shorted-turn rows depend on drawings the note does not give.** The coplanar ring reads +15 to +31 %. "Rectangular loop no overlap" reads +205 % with the ring inside the loop as pre-registered; read as a ring of the loop's own footprint 1.5 mm under the trace (post hoc, after the first run) it reads −10 %, and all seven rows lie within ±15.1 %: undecided by the same lines.
5. **What the table cannot see.** With the plane term halved and width and L0 refitted, the plane rows still fit within 13 % (w = 6.5 mm); doubled, the worst row is 31 %. A law that read 2× low would pass.

Meaning:
- `haslam.physics.kernels.loop_L` and the loop terms built on it: no constant changes. The table is consistent with L − L0 ∝ h for h ≪ w; it does not fix the magnitude, because the unknown trace width absorbs any constant factor.
- Evidence class of loop inductance vs plane distance stays cross-model (PEEC, FastHenry, closed forms). AN-139 is a trend anchor only ([hot-loops rule 3](../../topics/rules/power/hot-loops.md#hot-loop-rules-all-topologies)); "anchored within 1.3–2×" cannot cite it.
- The anchors that can test the magnitude have known geometry: the EPC layout matrix and the Antmicro VNA board (gap-audit checks 5 and 3), both open.

## Check 2 result: shipped-product quantiles

Run: `shipped_quantiles.py stored`, `sample`, `compute`, `report` (header of the script) [C]. Vendor-sold boards in the corpus: 1,874 of 14,597 (Adafruit 809, SparkFun 761 + 90, Olimex 116, Antmicro 98, Arduino 0).

**Verdict (data set B, all valued structures, vendor-sold boards): commutation and ESD budgets are priors; decap sits at the line; crystal and antenna behave as limits, antenna on too few structures to exclude 10 %.**

Data set B: place terms of this branch's code, 150 + 150 boards (seed 2611), 0 failed, 10 CPU-min. Intervals: 95 %, repositories resampled.

| Term | Group | Structures (boards) | Median u | p90 u | P(u > 1) | P(u > 2) | P(u > 2), credible only |
|---|---|---|---|---|---|---|---|
| commutation | vendor | 186 (68) | 1.07 | 6.19 | 53 % (43–63) | **29 % (20–39)** | 20 % (13–29) |
| commutation | rest | 161 (77) | 1.35 | 4.57 | 61 % (52–70) | 35 % (27–44) | 33 % (24–43) |
| decap | vendor | 4479 (148) | 0.82 | 1.81 | 37 % (31–42) | **9 % (6–11)** | 5 % (4–7) |
| decap | rest | 3630 (143) | 0.86 | 2.32 | 40 % (36–44) | 13 % (10–16) | 6 % (5–8) |
| antenna | vendor | 29 (19) | 0.28 | 0.49 | 0 % | **0 %** | 0 % |
| antenna | rest | 70 (20) | 0.41 | 3.00 | 20 % (3–37) | 13 % (0–24) | 13 % (0–24) |
| ESD | vendor | 1593 (86) | 0.59 | 8.90 | 35 % (26–44) | **24 % (18–29)** | 1 % (0–2) |
| ESD | rest | 1024 (87) | 0.85 | 6.76 | 44 % (34–55) | 28 % (19–37) | 6 % (3–10) |
| crystal | vendor | 126 (79) | 0.62 | 1.33 | 26 % (18–33) | **1 % (0–3)** | 1 % (0–3) |
| crystal | rest | 138 (82) | 0.58 | 1.92 | 31 % (22–41) | 9 % (4–16) | 9 % (4–16) |

Data set A: stored routed physics of the human layouts, evaluator `0443d04994d6` (haslam of 2026-10-25; 14,575 human evaluations, 534 vendor-sold boards with a valued structure); last column: evaluator `7a034daa028b` (2026-10-28, pin types from schematics, 1,857 boards). It has no antenna term.

| Term | Group | Structures (boards) | P(u > 1) | P(u > 2) | P(u > 2), later evaluator |
|---|---|---|---|---|---|
| commutation | vendor | 201 (85) | 37 % (28–47) | 16 % (10–24) | 26 % (19–34) |
| commutation | rest | 1782 (1027) | 51 % (47–54) | 31 % (28–34) | 34 % (26–43) |
| decap | vendor | 1506 (157) | 27 % (24–31) | 11 % (9–13) | 16 % (14–19) |
| decap | rest | 14914 (4131) | 38 % (37–40) | 19 % (18–20) | 23 % (21–25) |
| ESD | vendor | 3253 (263) | 41 % (36–46) | 25 % (21–29) | 23 % (17–29) |
| ESD | rest | 20896 (2061) | 56 % (54–59) | 32 % (29–35) | 26 % (17–37) |
| crystal | vendor | 422 (321) | 14 % (10–18) | 3 % (2–5) | 0 % |
| crystal | rest | 3530 (2544) | 26 % (24–29) | 9 % (8–11) | 12 % (8–18) |

The two 213-board November evaluators hold 30 vendor-sold boards: too few (commutation 5 % (0–20)).

Per term:

| Term | Reading | Basis | What it means for the budget |
|---|---|---|---|
| Commutation loop | **prior** | 29 % over 2× placed (20 % credible), 16–26 % routed | `priors.hot_loop_budget` (overshoot ≤ 0.85·V_abs, 1.25·V_in rating ladder, class C_oss and t_sw) is exceeded at 2× by a fifth to a quarter of structures on sold boards: the allocation is 2–3× tight or the loop L reads high. Vendor p90 spend 9.6 nH against a 2.1 nH median allocation; p90 u = 3.0 among credible structures. |
| ESD path | **prior** as priced; limit among credible structures | 24 % over 2× placed, 23–25 % routed; 1 % (0–2) where the protector is within 15 mm | The excess is the 26 % of structures whose protector sits more than 15 mm from its connector (p90 spend 47 nH against 5.3 nH): a question of the brief's pairing, not of the 5.3 nH. |
| Decap loop | **at the line** | 9 % (6–11) placed, 11–16 % routed, 5 % credible | Undecided between limit and prior; p90 u = 1.8. |
| Crystal | **limit** | 1 % (0–3) placed, 0–3 % routed | Consistent with a real limit near 2× the 5 ppm allocation; other boards exceed it 9–12 %. |
| Antenna feed | **limit, underpowered** | 0 of 29 structures (19 boards) | Zero of 19 boards bounds the share below about 15 % only (rule of three). The earlier census (44 % over 2×, 25 structures, [haslam-physics-terms](../placement/haslam-physics-terms.md#results)) does not recur under today's code. |

1. **Kill rule.** On data set B it fires for commutation (difference in P(u > 2): −6 pt, −19..+7) and ESD (−4 pt, −15..+7): 150 boards a side cannot separate the groups. On data set A the same differences are −15 pt (−22..−7) and −7 pt (−12..−2), and vendor-sold boards are lower on every term at both thresholds. The groups differ; the audit carries information.
2. **No vendor carries the result.** In data set A each vendor with more than 10 structures has 15–33 % over 2× for commutation, 10–15 % for decap and 18–37 % for ESD; Antmicro supplies 61–76 % of the structures.
3. **Not done:** re-basing the commutation allocation to the shipped 90th percentile ("practice quantile", 3× today's). It changes the placer's objective and needs the sprint A/B; no setting exists yet.

Labels applied: `haslam/src/haslam/physics/priors.py` (module docstring) and [haslam-physics-terms](../placement/haslam-physics-terms.md#results) name commutation and ESD as priors that shipped boards exceed.

## Check 3 result: track heating

Run: `PYTHONPATH=haslam/src python tools/research/physics/anchors/track_heating.py` [C].

**Verdict: fail on the first run (24 of 26 values), pass after the doc was corrected.** Two cells of the 3 mm table were printed one too high: 146 K (1 oz, 15 A, IPC-2152; the fit gives 145.50) and 14 K (2 oz, 10 A, IPC-2221; 13.49). [high-current](../../topics/rules/power/high-current.md#trace-width) now prints 145 and 13. No constant changed: the code's are the published ones (IPC-2221; 215.3, −1.15, −1 of the article's Eq. 1).

**Claim "IPC-2221 is conservative against IPC-2152": rejected.** IPC-2152 reads the hotter at all 10 tabulated points, by 1.37–1.85× on 1 oz and 2.15–2.90× on 2 oz.

| Sized for | Equal widths at | Above it IPC-2152 asks for | Below it |
|---|---|---|---|
| 10 K, 1 oz | 1.25 A (0.41 mm) | ×1.65 at 5 A, ×2.11 at 10 A | ×0.72 at 0.5 A |
| 40 K, 1 oz | 3.44 A (0.71 mm) | ×1.14, ×1.47 | ×0.50 |
| 10 K, 2 oz | 0.97 A (0.14 mm) | ×1.80, ×2.31 | ×0.79 |

Inner layers: IPC-2221 internal (k = 0.024) asks for 0.78 / 7.2 / 18.7 mm at 1 / 5 / 10 A (10 K, 1 oz), wider than the external-chart fit (0.28 / 4.6 / 15.2 mm) and than the inner-chart fit found later (0.25 / 4.0 / 13.4 mm).

Changes:
- `haslam.excite.dc`: the comment now says where each formula is the hotter; `ipc2152_dT` added beside `ipc_dT`. The heating observer still reports IPC-2221 (an evaluator is not changed by a check).
- `haslam.route.critical_physics`: `ipc2152_width`, and `track_width`, which the critical router, the intent widths and `haslam.em.pnr` now size with. Setting `HASLAM_TRACK_HEAT` = `ipc2221` (default, widths unchanged), `ipc2152` (the fit on outer layers) or `hotter` (the wider of the two on outer layers); inner layers keep IPC-2221 internal; since 2026-12 only the evaluators' `heat.track` reads them by the inner-chart fit ([high-current](../../topics/rules/power/high-current.md#trace-width)).
- Tests (`haslam/tests/test_excite_dc.py`): both formulas against the tabulated values, the crossing, the default returning `ipc2221_width` exactly.

Meaning:
- `DT_MAX` (10 K) in the DC evaluator and the IPC width in the router: for outer tracks wider than 0.41 mm the evaluator's rise is 1.4–1.9× below the IPC-2152 fit (1 oz, 3 mm, 5–15 A). The fit has no plane under the track; a plane on the far side of a 63 mil board halved the rise in Brooks and Adam's test ([high-current](../../topics/rules/power/high-current.md#trace-width)), so on boards with planes the truth lies between the two formulas.
- Evidence class: unchanged, two published fits (IPC-2221 to 1950s charts, Brooks-Adam to IPC-2152's paid chart).
- Ready for an A/B, not run: `HASLAM_TRACK_HEAT=hotter` against the default; cost, 1.65–2.1× wider power tracks at 5–10 A.

## Check 4 result: 15 measured regulator boards

Run: `PYTHONPATH=haslam/src python tools/research/physics/anchors/board_theta_ja.py --sensitivity` [C]. θ_JA in K/W.

**Verdict: fail.** Order right for all three packages; largest error −39 %. The predicted junction-to-ambient resistance is below TI's on 11 of 15 boards. It is the sum of a datasheet's junction-to-pad resistance and the computed board, so the error is not the error of the copper's temperature: that was not measured.

| Board (copper joined to the ground pad outside the top layer) | WSON-6 measured | Model | TO-252 measured | Model | SOT-23-5 measured | Model |
|---|---|---|---|---|---|---|
| Top layer only (1S0P) | 169.2 | 176.8 (+4 %) | 91.2 | 87.7 (−4 %) | 227 | 199.0 (−12 %) |
| Inner copper in pieces, not joined (0.07 in²) | 83.1 | 77.6 (−7 %) | 46.1 | 28.3 (−39 %) | 156 | 121.2 (−22 %) |
| JEDEC-like high-K (10.2 in²) | 61.3 | 65.5 (+7 %) | 31.9 | 20.3 (−36 %) | 155 | 118.8 (−23 %) |
| Enhanced: ground pour and via array | 46.8 | 49.7 (+6 %) | 26.8 | 19.3 (−28 %) | 108 | 100.6 (−7 %) |
| All layers filled | 43.2 | 46.2 (+7 %) | 26.3 | 16.2 (−38 %) | 104 | 93.9 (−10 %) |

These are the figures of the mesh and heat solve of 2026-12-25 (#337), which give a narrow track its own width. The first run of this check used the solve before it, which gave a one-cell track a cell's width, and a script that put pads and lands on nets of their own; its figures (−44 to +5 %) are withdrawn.

1. **What the report leaves open, each varied alone.** Range of the error over the five boards of a package:

   | Varied | WSON | TO-252 | SOT-23 |
   |---|---|---|---|
   | as posed (h 10, dielectric 0.21/1.07/0.21 mm) | −7 to +7 % | −39 to −4 % | −23 to −7 % |
   | h = 8 W/m²K | −4 to +12 % | −34 to +4 % | −22 to −5 % |
   | h = 15 | −11 to +2 % | −49 to −17 % | not redone |
   | h = 20 | not redone | not redone | not redone |
   | dielectric 0.36/0.78/0.36 mm | not redone | not redone | not redone |
   | dielectric 0.5/0.5/0.5 mm | not redone | not redone | not redone |
   | heat by the exposed pad alone | not redone | not redone | not redone |
   | laminate k 0.4 through, 1.06 in plane | not redone | not redone | not redone |

   Not varied, not stated either: airflow left after the oven is switched off, board orientation, solder mask, the drift of the shutdown temperature with power, solder voids. The oven was held to ±2 °C.
2. **No single cooling coefficient explains it.** At 0.5 mm mesh the TO-252 board with all layers filled needs h between 4 and 5 W/m²K to reach the measured 26.3; at h = 5 the WSON board then reads 37 % high.
3. **Not all of the TO-252 gap can lie in the board.** With the datasheet's junction path taken off (2.8 K/W for TO-252, 20.8 for WSON), the filled boards leave 23.5 K/W measured for TO-252 and 22.4 for WSON (model 13.4 and 25.4). The copper is nearly the same and the TO-252 tab is far larger, so its board part should be clearly the smaller, not the larger. Part of the gap must therefore lie in the package path (die to copper, solder joint) or in the measurement (the shutdown temperature read as the junction's). How much is not known.
4. **Another TI tab part misses the other way.** The same model at the same h, against both:

   | Tab part | Boards | Measured θ_JA | Model against measured |
   |---|---|---|---|
   | TO-252 (TPS7B82-Q1, this check) | 3 × 3 in, 4 layers, 2/1 oz, four boards with inner copper | 26.3 to 46.1 K/W | 28 to 39 % below |
   | TL1963A, KTT package (datasheet table 7-3) | 50 × 50 mm, 1 oz, 125 to 2,500 mm² on top | 23 to 33 K/W | 27 to 56 % above |

   The TL1963A row is a comparison of 2026-12-24 that is not in the repository, made with the heat solve before #337 and not repeated since. It assumes θ_JC = 1.0 K/W, full copper on the back, and no heat leaving by the package body or leads. The two rows allow no general correction for tab parts, in either direction.
5. **The mesh.** Top-layer-only WSON at 1.0 / 0.5 / 0.25 mm: 265 / 171 / 177 K/W. In a 12 mm window round the part the solve moves by 1 % from 0.5 to 0.25 mm and by less than 0.2 % from there to 0.0625 mm. The other boards were not run finer than 0.25 mm; from 0.5 to 0.25 mm WSON and TO-252 move by at most 10 %, SOT-23 by 3 %.
6. **The report's own numbers agree with each other.** Its θ_JA values are the slopes of its power and ambient points within 3 %, and the copper drawn here has its stated areas within 3 % (`haslam/tests/test_measured_board_thermal.py`). The dimensions were read off the layer drawings to about 0.1 mm; the other parts' lands, the jumper block and the bodies are left out.

Meaning:
- Rankings of layouts by copper are supported by measurement; absolute junction temperatures are not. The WSON boards agree within 7 % (one part, five boards). For tab parts the junction prediction missed by up to 39 % below and 56 % above, and no factor follows from that. Nothing here shows that the computed copper is too cool or too hot.
- SOT-23 says little about the copper: 63.8 of its 94 to 199 K/W is the datasheet's ψ_JB, a characterisation number, not a resistance to the pads.
- No constant changes. The cause on TO-252 is open: the datasheet's θ_JC(bottom) as the whole path from die to copper, the solder joint, the shutdown reading, and the board's cooling.
- **What would separate them:** the copper temperature measured beside the tab, together with the junction's, at a known power. Junction minus copper tests the package path and the junction reading; copper minus ambient tests this solver. Neither TI source gives the copper temperature.
- The hot region of these boards is one part on 58 cm²; boards with several sources and enclosures are not covered.

## Sources

- Texas Instruments SLVAE85A, "An empirical analysis of the impact of board layout on LDO thermal performance" (2019, rev. 2025), Table 1-1, Figs. 3-1 to 3-4, Table B-1 [P]; junction resistances from the TPS745, TPS7B82-Q1 and TLV755P datasheets [P]. Numbers only; the drawings are not in the repository.

- Linear Technology AN-139 (C. Kueck), Table 1 [P].
- Brooks and Adam, Signal Integrity Journal, 2019, Eq. 1 ([article](https://www.signalintegrityjournal.com/articles/1406)) [P].
