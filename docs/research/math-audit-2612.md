# Math audit: research notes -> docs -> code (2026-12-04)

Scope: bugs in formulas, constants, unit conversions and statistics, traced along the chain `research_notes/` -> `docs/` -> code at HEAD (`b668bdf`); for each: where it entered, a reproduction, the size of the error, who consumes the value, the correct expression. Also what was verified correct and what was not checked. Not here: stages that ignore physics -> [physics-coverage-2612](physics-coverage-2612.md); earlier bug audit -> [audit-2611](audit-2611.md).
Keys: math audit, formula bugs, COCG false convergence, tree network, via dipole moment sign, victim_rc, series vs parallel capacitance, seg_mut floor, A2_NEAR, IPC-2221B above 500 V, boost loss split, peak vs RMS, CISPR 3 dB, Holm verdict, rank-score margin, decimal comma, AM62x LPDDR4 skew, decap pad count, Reduced.build calibration

Method: six domains, each formula called through the real function and compared with an independent computation (closed form, quadrature, finite differences, brute-force simulation, `scipy`/`mpmath`). A bug is listed only with a reproduced wrong number. Every reproduction was re-run on 2026-12-04; scripts in `tools/research/math-audit-2612/` (run with haslam installed; `numba` absent, so the pure-Python kernels were tested). The audit itself changed no code; the bugs were then fixed one commit each ([Fixes](#fixes-2026-12-04)), without a re-score or board A/B ([rules](../../CLAUDE.md)): none can be run where the fixes were made. Paths are under `haslam/src/haslam/` unless they start with `tools/` or `bench/`.

## Confirmed bugs in code

| # | Bug | Where | Got -> expected | Consumer | Fix | Script |
|---|---|---|---|---|---|---|
| 1 | **COCG reports convergence with a wrong impedance on a network with no loop.** With the constraint preconditioner, KCL fixes every branch current of a tree, so r·z and p·Ap are rounding noise, the step is 0/0, and convergence is judged on the recurrence residual, not the true one | `em/solve.py` `System.solve`, `solve_many` | one 10 mm track, pitch 0.125, 100 MHz: Z = 101.7 − 9.78j Ω, `converged=True`; exact 0.0309 + 6.095j Ω. 4 of 108 swept cases wrong (3 flagged unconverged, up to 1e51 Ω; 1 silent) | every `potentials`, `solve`, `Reduced.snapshot` caller whose window holds a tree island | test the true residual b − Ax before declaring convergence; when \|p·Ap\| is at rounding level, finish with x += psolve(r) | `bug_cocg_tree.py` |
| 2 | **Via current enters the magnetic dipole moment with the wrong sign.** A via branch runs top landing to next landing (−z); the moment uses dz = z_max − z_min > 0 | `em/reduce.py` `Reduced._element_moments` | 6.75 × 1.535 mm two-layer loop, 1 A: m = 8.0e-7 A·m²; I·area = 1.04e-5 (12× low, −21 dB); the result depends on the z origin | `excite/spectrum.py` `radiated_E(model.moment(...))` | sign dz by the branch direction | `bug_via_moment.py` |
| 3 | **Victim node capacitance read as the series equivalent of a parallel R‖C.** C = −1/(ωX) = C·(1 + 1/(ωRC)²) | `em/cprice.py` `victim_rc` | 1 kΩ‖5 pF, 5 ns edge: C 10 pF, gain 0.62× true; 100 Ω‖10 pF: 260 pF, 0.18×; 29 kΩ‖6 pF (the docstring's case): exact | capacitive harm u and router weight for low-impedance victims and slow edges | C = Im(1/z)/ω | `bug_victim_rc.py` |
| 4 | **Near-field mutual: the 0.3 mm floor is applied to the victim's infinite line, not the segment**, so points beyond the segment's ends are floored although their true distance is ≥ 1 mm; over a close plane the direct and image terms cancel to ~1 % and the residual is wrong | `physics/_kernels.py` `seg_mut` (`A2_NEAR`) | h = 0.2 mm: loop vs end-on trace 0.15× the Neumann integral; collinear traces, 1 mm gap 1.56×; two loops 1 mm apart 1.14×; broadside parallel 1.000 | inductive part of `CouplingComp` (victim mV) and `CmComp` (cable µA) in the placer | with e = max(−t0, t0 − l_v, 0): ρ² = max(ρ², a² − e²); restores 1.000–1.003 | `bug_seg_mut_floor.py`, `fix_seg_mut_floor.py` |
| 5 | **Boost loss split uses V_out as V_in.** `excite.V` of a boost is its output rail, so D = duty(boost, V_out, V_out) = 1 − η | `physics/build.py` `_cell_losses` | 3.3 -> 12 V, 0.5 W: ic 0.125 / inductor 0.075 / diode 0.30 W; expected 0.301 / 0.075 / 0.124 (diode heat 2.4× high) | thermal placement term on every boost with a known output rail | take V_in from the cell's `vin` net first | `bug_boost_loss_split.py` |
| 6 | **IPC-2221B spacing above 500 V is rate × V**, not the 500 V value + rate × (V − 500) | `board_hazards.py` `ipc2221b_spacing`; `tools/research/llm-design/synth/src/haslamsynth/emit/project.py` | B1 600 V: 1.5 -> 0.50 mm; B1 501 V: 1.2525 -> 0.2525; B4 600 V: 1.83 -> 1.105; B2 right by coincidence (0.005 × 500 = 2.5), which is why the existing test passes | haslamsynth net-class clearances and `.kicad_dru` above 500 V (over-wide up to 5×); `ipc2221b_b1_mm` evidence | `row500 + rate·(V − 500)` | `bug_ipc2221b_over_500V.py` |
| 7 | **Secondary metrics' verdict ignores their Holm-corrected p** | `bench/src/haslambench/report.py` `compare` | 40 boards, +8 / −1: p 0.0391, p_holm 0.1173, verdict "B better"; expected no significant difference | `haslambench report A B` verdict column for cp1, cpk, completion (family error up to ~3 × 5 %); the primary and `haslamres` paired table are unaffected | `verdict(dict(t, p=t["p_holm"]))` for secondaries (reporting, not scoring) | `bug_holm_verdict.py` |
| 8 | **Decimal comma parsed as a separator** | `circuit/values.py` (`_SEP`) | `4,7uF` -> 7 µF; `0,1uF` -> 1 µF; `1,5k` -> 1 Ω; also `1% 4.7k` -> 1 Ω (first bare number) | PDN, decap and bias models on boards with European notation; none of the 15 boards in the repo, corpus not checked | read `\d,\d` before a unit as a decimal point | `bug_value_parser.py` |
| 9 | **Emission terms compare peak harmonic amplitudes with RMS-calibrated CISPR limits** | `excite/harm.py` `cm`, `excite/wideband.py`, `excite/spectrum.py`, `intent/objective.py` `_emission` | 1 mV peak line -> 60.0 dBµV; a receiver reads 56.99 | `cable_cm.v`, `emission.cable_E`, `radiated:loop`: every ratio 1.414× high (3.01 dB conservative); ranking unchanged | divide by √2 or raise the limit lines 3.01 dB | `bug_peak_vs_rms.py` |
| 10 | **`--rank-score-margin` is a relative margin on a log score** (Σ ln L + ln R) | `tools/haslamres/restart.py` `score_decides` | 4 cells, every L −15 %: not decided; 1 cell, R −0.1 %: decided; the outcome depends on the units | which equal-rank attempt `--rank-score` keeps | absolute margin for log-valued elements | `bug_rank_score_margin.py` |
| 11 | **AM62x key applies the DDR4 2 ps limit to LPDDR4** | `bus/limits.py` `_CTRL_DDR` | AM6254 + LPDDR4: 0.3 mm; doc and note 150 ps = 22 mm (73× too strict) | bus scorecard `skew_ok` (report only) | key the row to `ddr4`, add an LPDDR4 row | `bug_am62_lpddr4_limit.py` |
| 12 | **Decap budget classes IC current by pad count, not pin count** | `physics/build.py` `_Ctx.decap_alloc` | QFN-28 with the exposed pad drawn as 9 pads: 150 mA, Z_t 1.1 Ω; expected 50 mA, 3.3 Ω; after the clamp the budget moves 8 % | decap term | use `build.n_pins()` as the heat sources do | `bug_decap_pad_count.py` |
| 13 | `Reduced.build` can declare convergence early: the first calibration sample (DC-only basis) scales later estimates by 0.0055 | `em/reduce.py` | claimed 1.3e-4, true 1.3e-2; not seen with the production start `f0 = (0, min(10 MHz, f_max/3))` | latent | never calibrate below 1 | `bug_reduce_calibration.py` |
| 14 | Low: `ipc_rise_c` prints (I/ampacity)²·rise, not IPC-2221's rise·(I/ampacity)^(1/0.44) (40 vs 48.3 K at 2×; the threshold is exact). Resume share uses banker's rounding (`round(0.5·parallel)`: parallel 1 never resumes; none at parallel 4). PCIe `via_max=4` and SATA `via_max=2` against 0–2 and 0 in [pcie](../topics/rules/interfaces/pcie.md), [sata](../topics/rules/interfaces/sata-ufs-sd.md). `units.rate` cannot parse a rate per `dBuV/m` (raises) | `tools/research/llm-design/synth/scripts/width_check.py`; `tools/haslamres/restart.py`; `bus/limits.py`; `intent/units.py` | — | reports | — | — |

## Where each entered

| Link | Bugs |
|---|---|
| Source -> notes | none found |
| Notes -> docs | 6: the notes say "+0.0025 mm/V above 500 V"; [isolation-creepage](../topics/rules/isolation-creepage.md#ipc-2221b-table-6-1) condensed it to "per V" and the code multiplied the whole voltage. 9: [fields-emi-budget](../topics/physics/fields-emi-budget.md) § 1 gives the one-sided peak amplitude without the receiver's √2 |
| Docs -> code | 11 (doc and note give 150 ps), PCIe/SATA via limits |
| Code alone | 1–5, 7, 8, 10, 12, 13 |

## Doc errors fixed in this audit (code was right)

| Doc | Was | Now |
|---|---|---|
| [isolation-creepage](../topics/rules/isolation-creepage.md#ipc-2221b-table-6-1) | ">500 V, per V" | added to the 301–500 V row per volt above 500 V, with the 600 V example (the note on the code defect went with fix 6) |
| [joint-loop § Acceptance](../topics/architecture/joint-loop.md#acceptance) | the old rule: unconnected + errors may not rise, 10 % physics slack, missing module = 3 | the rule the loop runs (`scorecard.accept`): rank first, then physics on an equal rank, missing module = 5 |
| [derivation-audit-table](../topics/physics/derivation-audit-table.md) P03, [rule-basis-set](../topics/physics/rule-basis-set.md) | via 1.3 nH through 1.6 mm, no caveat | Johnson's form is 2–6× the partial L (thin tube: 0.70 nH; code `m_self` 0.689) |
| [benchmark-drift-2611](benchmark-drift-2611.md) | "21 / 54 (p < 0.001)" | that p counts 139 run pairs as independent; by board p = 0.0037 |
| [tombstone-land-balance](routing/tombstone-land-balance.md) | copper adds 4 % of the board's heat | 4 % per 1 oz layer, 7.4 % for the two layers `tau_b` uses |

Left as found: docstrings in code (`ThermalField` "disk-averaged" is the disk-centre rise; `DecapLoop` "r = 0.3 mm" is 0.15; `strip_self` "d_eff -> 2h"; `width_check.py` "289 from 40 °C" is the 25 °C figure; `converter.py:119`); research notes `verification_rules.md:138` and `rules_power_rf_analog_dfm.md:375` ("+0.005 (B2/B4)": B4 is 0.00305).

## Suspect, not reproduced

1. 4-switch buck-boost near V_in = V_out (`physics/converter.py`): D = 0.5 on both legs implies I_L = I_in + I_out, the code uses max(I_in, I_out) with the in-phase ripple; either I_sw is 2× low or ΔI is overstated. A controller waveform settles it.
2. SEPIC/Ćuk helpers (`rectifier_current`, `input_from_inductor`, …) disagree with `operating()` (0.301 vs 0.5 A); latent, since `circuit.structures` emits no SEPIC cell.
3. Boost heat prior P_out = V_out × `excite.I` where `excite.I` is inductor current (`circuit/structures.py` ~2445): about V_out/(V_in·η) high.
4. Converter loss without a stated efficiency: the DC flow draws input at the class efficiency (0.183 W) while `heat.py` places R_on and switching loss (0.049 W) for the same buck.
5. DCM: ΔI capped at 2·I_L; a 12 -> 3.3 V buck at 50 mA reads 0.10 A peak against 0.319 A, `loss.loop` 10× low (listed as open in [converter-currents](../topics/physics/converter-currents.md)).
6. Sign-flip and McNemar tests take the board as unit while the bootstrap resamples repos: with 8 boards per repo and a shared shift the false-positive rate is 28 % (simulation); none on suites with one board per owner.
7. Quantile `v[int(q·n)]` returns the maximum as p90 for n ≤ 10 (`haslamres._q`, `haslamqlib`).
8. Mesh: transverse bars at partly covered edge cells get R/cov; mutuals of partly covered edges stay a full pitch wide (0.7 mm strip at pitch 0.25: L 0.929× the uniform bar).
9. RGMII 74 mm is the transmitter's clock-to-data skew, not a board budget; LVDS 7.4 mm has no source in the docs.

## Verified correct

| Domain | Agreement measured |
|---|---|
| Filament and bar mutuals (`m_par`, `m_seg`, `m_quad`, PEEC `exact.mutual`) vs Neumann quadrature and Grover | 4e-14 to 6e-6; reciprocity 4e-16; bar self-L ≤ 0.2 % |
| Microstrip L′, C′, Z0, ε_eff (Hammerstad-Jensen) vs a 2-D method-of-moments solve | ≤ 4e-5; L′C′c²/ε_eff = 1.000000 |
| `loop_L`, images, vias, ground hops vs brute-force sums and PEEC | 1e-12 between implementations; within 5 % of PEEC |
| Raster solver: bar and cell self terms, FFT products vs dense assembly, DC strip R, two-port symmetry | 1e-10, 9e-12, 1e-13, 6e-13 |
| Skin depth and F(D) limits; via R and L; statics vs transmission-line closed form and Hankel integral | exact; 1e-15; 3e-6 to 1e-4 |
| Thermal: plate ΔT = P/(2hA), fin decay √(kt/2h), `ThermalField` vs a 2-D finite-difference solve, `fin_network` vs 4,000-cell FD | 1e-12; exact; 0.1–0.5 %; 1e-8 |
| IPC-2221 width and rise (five implementations), IPC-2152 fit, via current, Onderdonk fusing | < 1e-12; every doc number reproduced |
| Electro-thermal loop, switching loss, DC injection balance | fixed point within tolerance; Σ V·I = 0 |
| Converter operating points (buck, boost, inverting, LED boost) vs synthesised waveforms | 1e-5 |
| Trapezoid and triangle Fourier coefficients vs FFT; Parseval; envelopes | 1.6e-10; 4e-10 |
| CISPR 32 class B limits, cable current limit 2.635 µA, radiated small-loop and dipole coefficients | match |
| `Terms.delta` vs full recompute; annealer bookkeeping vs `evaluate` | ≤ 1e-12 over 1,500 moves; ≤ 1e-13 after 8,000 |
| Crossing test vs shapely; transforms vs the README formula; arc and tangent geometry | 0 of 36,834 mismatches; 3e-14; 1e-14 |
| McNemar, sign-flip, Holm, bootstrap, cp@k vs `scipy` and enumeration; null false-positive rate of the primary verdict | 6e-16; exact; 0.028–0.037 at 5 % |
| Budget scaling 900 s × √(footprints/40), tier guard, counted-work prices | exact |

## Not checked

`numba` kernels (`physics/jit.py`); `em/strips.py` system, `em/t1.py` and `cprice` prices against a re-solve; `em/pnr.py`, `topology.py`; `dc.plan()` topology inference and 4-switch injections; haslamsynth rating and MLCC dc-bias tables; `place/exact.py` polygon clearance; `haslamres quality` (not in this checkout); `score.py` end to end with KiCad; buried-layer statics; research notes for the solver domain line by line.

## Fixes (2026-12-04)

One commit per bug on `claude/zen-johnson-6x2q6j`, each with a regression test that fails on the old code (the resume rounding has none). The table above describes the code before these commits.

| # | Commit | Change | Test |
|---|---|---|---|
| 1 | `f6d3cf9`, `251d856` | COCG stops a column whose p·Ap is below 1e-13·\|p\|·\|Ap\|, takes one preconditioned step on the true residual, and judges convergence on b − Ax (within 2·tol, or within 1e-11 of the size of its own terms: a DC port behind a capacitor has potentials of 1e15) | `haslam/tests/test_em_solve_tree.py` |
| 2 | `ccfa1d3` | `Network` orients every via branch from the lower landing to the upper one; the fix is in `em/mesh.py`, so `_via_matrix`'s mutuals are right for mixed landing orders too | `test_em_reduce.py` |
| 3 | `918fc6f` | C = Im(1/Z)/ω | `test_em_cprice.py` |
| 4 | `699589f` | ρ² = max(ρ², a² − e²). Conductors whose ends are closer than the 0.3 mm floor still read low (0.19–0.58× in the script's three such cases) | `test_physics_exact.py` |
| 5 | `b0688d5` | a boost's v_in is its `vin` net's voltage | `test_place_terms.py` |
| 6 | `c13cc98` | 500 V row + rate·(V − 500), both copies | `test_board_hazards.py` |
| 7 | `6a21952` | verdict from `p_holm`. Reporting only: no score or p-value moves; earlier reports that quote a secondary verdict with p_holm ≥ 0.05 overstate it | `bench/tests/test_stats.py` |
| 8 | `dca7940` | `\d{1,3},\d{1,2}` before a unit letter is a decimal point; `resistance` drops `N%`. Follow-up: both notations are read (decimal point with thousands comma, decimal comma with thousands point); `32,768kHz` and other groups the text or the part settles are read, and a group that reads two ways (`1,000pF`, `1.000k`) is read by a stated guess (point: decimal; comma: thousands) and raises `value_guessed` ([hazards](../topics/architecture/hazards.md)), as a bare number read by the part's convention does (`100` on a capacitor) | `test_circuit_values.py`, `test_circuit_brief.py` |
| 9 | `303ba5e` | amplitudes stay one-sided peaks; the limits they meet are ×√2 (`criteria.PEAK_PER_RMS`: `observe.cm_v_lim`, `spectrum.cispr_b_amp`), `emission.cable_E` reports the RMS field, and the placer's cable budget follows (2.64 -> 3.73 µA) | `test_physics_criteria.py`, `test_intent.py` |
| 10 | `d1be85b` | `rankscore` writes a `log` list; a flagged element decides at a difference of ln(1 + margin) | `tools/haslamres/tests/test_restart_rank_score.py` |
| 11 | `33e8ea2` | AM62x row keyed to `ddr4`; LPDDR4 row at 22 mm | `test_bus.py` |
| 12 | `bc63f5b` | distinct pad numbers in `decap_alloc` and `ic_power_pins` | `test_place_terms.py` |
| 13 | `79fd9ab` | calibration factor ≥ 1 | `test_em_reduce.py` |
| 14 | `3ea2d7c`, `3cf4de2`, `db41ddc`, `4a96a1c` | `ipc_rise` inverts the ampacity law; resume share rounds half up (`--parallel 1 --resume 0.5` now resumes every attempt after the first, where it resumed none); PCIe 2 vias, SATA 0; `rate` splits at the first `/` | `test_width_physics.py`, `test_bus.py`, `test_intent.py` |

Results these fixes move, none re-measured:
1. Placement cost: 4 (inductive coupling and cable terms for end-on conductors), 5 (boost thermal sources), 9 (cable common-mode term 1.41× lower), 12 (decap budget of ICs with a multi-pad exposed pad). The stored sprint control predates them.
2. Evaluator: 1–3 (impedances of loop-free copper, radiated moment of loops through vias, capacitive victim gain), 9 (`cable_cm.v`, `radiated:loop` ratios 1.41× lower; `emission.cable_E` 3.01 dB lower), 13.
3. Attempt selection and reports: 7, 10, 14 (resume share).

## Suspects followed up (2026-12-04)

One commit each on `claude/zen-johnson-6x2q6j`. Numbers are those of the "Suspect, not reproduced" list above.

| # | Outcome | Commit | Change or reason | Test |
|---|---|---|---|---|
| 1 | open, assumption stated | `a23bf22` | I_L = max(I_in, I_out) is an interleaved controller's current; D and ΔI are the simultaneous scheme's. No number changed: the cell's basis and [converter-currents](../topics/physics/converter-currents.md#open-questions) say so. Needs a controller waveform | — |
| 2 | reproduced, fixed | `8897920` | 12 → 5 V SEPIC, 0.5 A out: the helpers returned 0.731 A out for operating()'s I_sw. They take the commutated current and share it by D for a SEPIC and Ćuk as for an inverting stage. Latent | `test_physics_converter.py` |
| 3 | reproduced, fixed | `209b0b8` | 3.3 → 12 V boost: loss prior 4.1× high. P_out = V_out · I · `converter.output_share` in `circuit.structures` and `intent.facts` | `test_circuit_structures.py`, `test_intent_facts.py` |
| 4 | reproduced, left | — | Two priors by design: the DC flow's input draw at the class η, and the heat placed from R_on and switching loss, capped at the loss η = 0.8 allows (`excite/heat.py`). The gap (0.183 vs 0.049 W) is loss with no part to put it at (inductor core, gate drive, quiescent). Closing it either way moves every converter's heat or input current and needs an A/B on boards | — |
| 5 | reproduced, fixed | `735773b` | DCM peak √(2·I_L·ΔI): 0.319 A where the 2·I_L cap read 0.10 A. `converter.inductor_ripple`, used by `operating`, `turnoff_current`, `ripple_amplitude` | `test_physics_converter.py`, `test_excite_negative_bus.py` |
| 6 | reproduced, fixed | `7fc2ddb` | False positives 31 % (binary) and 37 % (fractional) at 12 repos × 8 boards (`suspect_clustered_tests.py`); 4.5 % and 4.8 % with the repository as the p-value's unit ("sign-flip by cluster") when a repository holds several boards. One board per repository: unchanged | `bench/tests/test_stats.py` |
| 7 | reproduced, fixed | `1243a11` | `haslamres._q` interpolates between order statistics. `haslamqlib.cpu.quantile` left: the scheduler's upper value is the conservative one | `tools/haslamres/tests/test_haslamres.py` |
| 8 | not attempted | — | A raster limit, not a wrong formula: the FFT operator's mutuals are pitch-wide by construction, and a transverse bar into a partly covered cell is full width but takes R/cov. A fix changes every board's mesh and needs the EM validation suite and an evaluator A/B | — |
| 9 | reproduced, fixed | `e1910ca` | RGMII: 1.6 mm data skew (11 ps, TI DP83867), not keyed; LVDS 7.4 mm kept, marked an assumption, not keyed | `test_bus.py` |

Results these move, none re-measured (no KiCad or board corpus where they were made):
1. Evaluator and placement: 3 (smaller heat prior for boost and inverting controllers), 5 (higher I_pk, `loss.loop` and ripple for cells running under half their CCM ripple).
2. Reports: 6 (larger p-values on suites with several boards per repository), 7 (p90 of short lists).
