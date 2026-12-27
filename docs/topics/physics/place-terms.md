# Place terms: what a placement spends, estimated fast

Scope: the fast placement physics terms of `haslam.physics.place_terms` (one currency u = v/a with barrier φ; loop, decap, coupling, crystal, thermal, world, rail distribution and feed terms), their closed forms, validation, human-board results and speed. Not here: exact physics instead - [exact-physics-options](exact-physics-options.md); the brief -> [comprehension](comprehension.md); PDN and loop physics -> [pdn-and-commutation](pdn-and-commutation.md).
Keys: place terms, Terms(board, brief), total, delta, breakdown, spend, allocation, u = v/a, φ(u) barrier, β = 4, u_sat = 10, loop inductance images, Grover, GMD, Hammerstad–Jensen strip self term, detour 1 + c√ℓ, decap clusters, n_IC·Z_t, L_c, coupling quadrupole, crystal pulling, thermal fin K0, heat balance theorem, cable CM, ESD surge path 5.3 nH, human-board perturbation, pt_validate_kernels.py, pt_routed_calib.py, pt_human_perturb.py

Code: [`haslam.physics.place_terms`](../../../haslam/src/haslam/physics/place_terms.py) (`Terms(board, brief)`: `total`, `delta`, `breakdown`, `parts`, `structures_of`); kernels [`_kernels.py`](../../../haslam/src/haslam/physics/_kernels.py); priors [`priors.py`](../../../haslam/src/haslam/physics/priors.py). The brief is [comprehension](comprehension.md). Tags: [C] computed by the scripts under Sources; [S] secondary.

Checked 2026-12-25 at `900723e1b`: §1, §2 formulas, §3 budgets, §5–§7 constants recomputed and match the code; the validation statistics (tables of §2, §4, §8) stand as measured before the GMD floor of 2026-12-18 (commits `65e6724a8`, `1d37a71d1`).

## 1. One currency

Each structure s returns a spend v_s in physical units, with allocation a_s and u_s = v_s/a_s:

J = Σ_s c_s φ(u_s),  φ(u) = u (u ≤ 1);  u + β(u−1)² (1 < u ≤ u_sat);  φ(u_sat) + φ′(u_sat)·u_sat·ln(u/u_sat) (beyond),

with β = 4, u_sat = 10 and c_s = confidence × calibrated ownership; φ is C¹. Over-budget structures dominate; beyond 10× a structure has failed (usually misidentified), and the log tail keeps a gradient. The annealer uses the same terms with β = 0 and u_sat = 3 (`pipeline.SA_U_SAT`): linear to 3× budget, logarithmic beyond.

| Term | Spend | Default allocation (E5) |
|---|---|---|
| (a) commutation | loop L (nH) of the cell with all owned input caps, solved as one network | overshoot: L_max = σ²/(2C_oss ln(1/a′)), σ = t_sw/2.563, a = (0.85V_abs − V_in)/V_in |
| (a′) power path | loop L (nH) C_in → pass elements → C_out | load step: L ≤ 5%·V·100 ns/I, ≤ 50 nH |
| (b) decap | loop L (nH) per power-pin cluster or capacitor | n_IC·Z_t/(2π·100 MHz) per pin, held to [L_c, 2L_c]; stability and module caps max(10 nH, L_c) |
| (c) coupling | noise (mV) = 1e3·M·dI/dt + ΔV·C_m/(C_m + C_v + t_sw/Z_v), each through the victim pin's pole ([victim-pickup §5](victim-pickup.md)) | the pin's receiver budget (a loop 1 % of its reference, an analog input 1 mV); without an IC pin feedback 10, sense 1, analog 1 mV |
| (d) crystal | pulling (ppm) = S·C′·ℓ/4, S = C1/(2(C0 + C_L)²); C_L 12.5 / 12 pF (32 kHz / MHz), or the board's (`HASLAM_CRYSTAL_CL=board`, [A/B undecided](../../research/physics/component-priors.md#crystal-load-capacitance)) | 5 ppm |
| (e) thermal | rise above the board mean (K) | sources 20 K; victims by class |
| (g) distribution | rms routed source-to-load length D_rms (mm) of a rail | l* = w_f ΔV/(R_s I_tot): where the rail's free width spends its drop budget (§7a) |
| (f) world | cable CM (µA); ESD surge path (nH); feed loss (dB) | 3.7 µA peak amplitude (the evaluator's line at 100 MHz, 2.6 µA as a receiver reads it); 5.3 nH; 0.5 dB |

The (a) allocation's V_abs is a prior, the smallest standard rating ≥ 1.25 × the bus's nominal V_in: half the research case's budget ([schematic-to-physics](schematic-to-physics.md), 0.78 vs 1.36 nH at 12 V). A rating the board's facts state (`v_sw_max_V`) always replaces it; `HASLAM_SHARED_OVERSHOOT=1` uses a part-table rating too (kept off: its A/B grew the loops 1.4× with no gain elsewhere, [component-priors](../../research/physics/component-priors.md#overshoot)); a loop that lets the ring pass V_abs is always a hazard. A cell whose input voltage nothing states takes the brief's value, marked assumed ([comprehension §3.1](comprehension.md#31-part-kinds-and-net-roles)): 12 V typical in 3.3–48 V, capped at V_abs / 1.25 when the switch's rating is known (`haslam.circuit.resolve`, #226; before, 24 V). With a prior V_in the overshoot hazard is a warning. A power path (load switch, eFuse, ideal diode) is priced like a cell, each stage's parallel elements one network; it does not commutate, so its budget comes from a full-load step, L·I/t ≤ 5% of V at t = 100 ns. Ownership is recalibrated, logit q = 0.67 + 0.515·logit p, to haslam.circuit's measured reliability.

## 2. Loop inductance (a, b)

**Theorem 1.** For a closed chain of straight segments over a perfectly conducting plane, L = Σ_ij [M(s_i, s_j) + M(s_i, s_j*)], where s_j* is the mirror image of s_j (horizontal parts reversed). Self terms use the conductor's GMD; a chain ending on the plane is closed by it. *Proof:* images replace the plane; a partial inductance is ∫A·dl (Ruehli [S]). Parallel filaments give M = (μ0/4π)[G(e1) − G(e1−l1) − G(e0) + G(e0−l1)], G(u) = u·asinh(u/d) − √(u² + d²) (Grover [S]).

**Strip self term.** A filament overstates wide strips over a near plane by 20–107% [C]. L_self = M(ℓ, a) − M(ℓ, d_eff), with a = 0.2235(w + t) and d_eff = a·exp(L′_HJ/0.2), has the Hammerstad–Jensen slope L′ = Z0,air/c0 (within 1%) and keeps the end terms.

**Estimator.** Terminals are pad-group centroids in current order.
- *Board hops* are strips at the height h of the nearest plane, the median of five samples along the hop; a side whose hops lie mostly over a plane is referenced throughout, so a hop across a hole or notch is not a free-space loop.
- *Detour.* A hop of length ℓ (mm) is stretched about its midpoint by 1 + c√ℓ (§2a).
- *Body hops* inside a part sit at h + z_body; side changes add a via.
- *Pairs* with |cos θ| ≥ 0.3 use the parallel-filament formula at the GMD of the linearly varying offset, ln GMD = [F(d2) − F(d1)]/(d2 − d1), F(p) = ½p·ln(p² + z²) − p + z·atan(p/z), finite for crossing hops; adjacent oblique pairs use Grover's corner formula.
- *Parallel branches* (input caps of a cell, parallel pass elements, the caps of a pin cluster) are one network, not independent loops: M_ii = L_i, M_ij = (L_i + L_j − L_ij)/2 with L_ij the loop the two branches close between themselves, L = 1/(1ᵀM⁻¹1) (`place_terms.loop_network`, #223–#226). Combining them as 1/Σ(1/L_i) divided the shared path by N.
- *Ground return.* A ground hop over its own plane runs in parallel with the via return C: L = A + M_AB + (B + M_AB)(C − M_AB)/(B + C).

**Guards** keep every human-board loop positive [C]: same-layer conductors stay ≥ (w1 + w2)/2 + clearance apart, and L is at least the parts' internal loops over an ideal return.

**Validation [C]** against PEEC (pw_peec) on A*-routed loops (a cap 1.5–7 mm from an IC pin pair; h 0.1–1.5 mm, w 0.25–2 mm): the closed forms are within 5.0% (hot, n 180) and 5.3% (decap, n 144) median, max 9.4%. Straight hops read 8–11% low but order cap poses as PEEC does in 93–94% of pairs. Oblique pair rules are within 0.5% of quadrature. The regime is quasi-static (loops ≪ λ/10); planes act as PEC above about 1 MHz. Against real 35 µm copper the strips read 3–16% high, and wide strips in tight loops with no near plane up to 1.5×: [errors by regime](verification-and-limits.md#6-closed-forms-by-regime-where-they-stop-being-valid) (also for K0, spreading, Z_cm and the feed loss below).

### 2a. Routed copper

[pt_routed_calib.py](../../../tools/research/physics/pt_routed_calib.py) follows each hop of 693 modules on 69 human boards along its least-L′ copper path (the critical router's recheck, KiCad-refilled zones) [C].

| Hop class | Hops | Routed/straight length, median (p90) | c in 1 + c√ℓ (90% board bootstrap) |
|---|---|---|---|
| decap rail | 614 | 1.17 (2.22) | 0.127 (0.100–0.145) |
| surge path | 297 | 1.17 (2.45) | 0.110 (0.065–0.130) |
| hot loop | 32 | 1.02 (1.51) | 0.087 (0.035–0.155) |
| crystal net | 41 | 0.97 (1.97) | 0.048 (0.010–0.100) |

The detour grows with distance (decap hops 1.13 below 2 mm, 1.67 beyond 15 mm). Inductance routed/estimate, median (p10–p90):

| Kind | n | Straight hops | With detour |
|---|---|---|---|
| decap, all | 211 | 1.17 (0.49–1.87) | 1.07 (0.45–1.68) |
| decap, pin clusters | 158 | 1.28 (0.79–2.04) | 1.16 (0.71–1.84) |
| hot loop, loop's own cap | 32 | 1.08 (0.72–1.75) | 1.00 (0.67–1.60) |
| surge path, reference's via | 214 | 1.23 (0.78–2.86) | 1.00 (0.63–1.77) |

Like for like uses the reference's definitions: a cell loop through the brief loop's capacitor only (Terms: owned caps in parallel, 1.46), a protector via through the whole board (Terms: to the plane, 1.44), a crystal pulled by the whole trace capacitance (Terms: (ΔC1 + ΔC2)/4, 4.0).

Outliers were estimator faults: an outer pour taken for the return plane (bldcm U2, 3.8 → 1.2) and a hop across an outline notch that found no plane (doorman D3, 0.15 → 0.52).

## 3. Decoupling (b)

- *Clusters.* Power pins cluster at 1.6 mm, each returning through its nearest ground pin. Parts without one (inductors, diodes, fuses) close through the plane under the power pin; split_supply returns on V−.
- *Pairing* follows the brief. With 'pin', the pin's paired caps and the spec's other owned caps are taken together as in the next point. With 'nearest_pin', each cap is charged its loop to the IC's nearest pin cluster at the current poses. Unowned caps (caps_p < 0.5) and 'nearest_load' caps go to the nearest load pin on the rail (in a rail group, of its loads).
- *Several capacitors on one pin* (pairing `pin`): each is priced by its own loop to the pin (`build._each_cap`, ids `decap:<ic>:<rail>|<cap>`), the smallest against the pin's budget, a larger one against Z²·C_smaller (Z = 2π·100 MHz·L_pin: it holds Z up to where the smaller one takes over), both held to [L_c, 2L_c]. The parallel network of all of them (`loop_network`) keeps its value and budget for the routed check but prices nothing: it follows the nearest capacitor alone, and with straight-hop loops that do not fit together it can cancel (loops of 20.1 and 2.2 nH with a 9.1 nH pair loop read 0.011 nH).
- *Pours.* When, at the current poses, a rail zone joins the power pin and the cap's rail pad and a ground zone joins the cap's ground pad and the return, L = L_mount,cap + L_mount,IC + (μ0d/π)·ln(D/r), mountings down to the nearer layer of the pair. Inner pairs come first (an outer pour under the parts is perforated by their pads), then thinner dielectrics; otherwise the straight-hop loop applies, for near and far caps alike. The spreading term matches a sheet solve to 0.4% median with r the via radius, `pour_r_eff` = 0.15 mm since 2026-11-22; the old 0.3 read 17–27% low at 2–10 mm. On 58 routed pour-mode decaps of 50 human boards (`pt_routed_calib.py`), routed/estimate is 1.29 at r = 0.15 against 1.37 at 0.3 (42 of 58 closer), 1.21 for straight hops; pour-mode estimates still read low [C]. Placement A/B (18 pour boards, k = 2): decaps 0.95× (CI 0.88–1.05), clean boards 17 vs 13 of 36 (0 lost), completion +0.6 pp [C].
- *Budgets.* An IC's transient splits over all its power pins on every rail, so each pin may present n_IC·Z_t (Z_t = 5%·V/I) up to the 100 MHz handover to package and die capacitance; before, a 100-pin MCU's lone VDDA pin carried all 300 mA (0.9 nH). A 100 nF 0402 (ESL 0.5 nH) meets that target while L_loop ≤ L_pin − ESL, 3–8 nH per MCU pin, so it rarely binds. The budget is therefore held between L_c, the loop with the capacitor beside its pin (four rotations, evaluated on the board), and 2L_c: u = 1 marks careful practice, since the loop also carries HF current that radiates and couples. Because of that band the term reads "as close as careful practice" more than a target impedance, and both callers of `decap_budget` leave out a stated IC current: the class current by pin count is used (open 2026-12-24, audit finding). Stability capacitors (VCAP, LDO output) and module bulk capacitors get max(10 nH, L_c): they need C and ESR at the regulator's crossover (≤ 1 MHz), where 10 nH adds 63 mΩ, below LDO ESR windows of 0.1–1 Ω.
- *Human boards:* the budget sits at careful practice (median u 0.82) -> [perturbation study](../../research/placement/haslam-physics-terms.md#human-board-perturbation-study).

## 4. Coupling (c)

**Theorem 2.** At r ≫ h, a closed loop of area A at height h over a plane is a quadrupole, dipoles +Aẑ at +h and −Aẑ at −h; a path closed through the plane by vias is a horizontal dipole 2hẑ × chord. Two closed loops couple as M ∝ h_a·h_v·A_a·A_v/r⁵ ([lens-sy](lens-sy.md) D1).

**Near field.** M = (μ0/4π)Σ∫∫ds·dt/|r| over segment pairs, the aggressor imaged: the inner integral is closed-form, asinh((l−t0)/ρ) + asinh(t0/ρ), the outer uses 3–6 Gauss points, ρ ≥ 0.3 mm. Point-to-point quadrature overstates crossing pairs up to 12× [C].

**Capacitive.** First order in potential coefficients with the image: C_m = Σ C_a C_v p_av, p_av = (1/4πε0)(1/r − 1/√(r² + 4h²)). Patch strength comes from the air side: C_x = s(2C′_air(s, h) − ε0s/h), within 4% of a moment-method solve for s/h ≥ 1.5 [C].

**Validation [C].** Inductive, against PEEC-solved loops with probes 4–20 mm away: median 10.6%, p90 36%. Capacitive, against moment-method patches: median 9.8%, p90 16%.

**Aggressors** are the hot loops with their switch-node copper, and oscillator outputs as capacitive sources (3.3 V, 2 ns).

## 5. Crystal (d)

C′(w, h, εr) times the XIN and XOUT nets' half-perimeters, stretched by 1 + 0.05√ℓ, changes the Pierce load by (ΔC1 + ΔC2)/4 and pulls by S: 16 ppm/pF for an AT-cut MHz crystal, 8 ppm/pF at 32 kHz. Hammerstad–Jensen C′ reads 3.8% low (max 5.7%) against fe_field2d [C]. A vendor minimum ([XTAL-DMIN](../rules/crystals-clocks.md): ESP32 `budget.d_min`) adds a `#d_min` row: the nearest pad's shortfall (mm) against 0.1·d_min.

## 6. Thermal (e)

**Fin.** G_s = Σ k_cu t_i f_i + k_FR4 t_FR4 (f = 1 for layers half covered by zones, else 0.2); λ = √(G_s/h_tot), h = 10 W/m²K per side. A point source raises T = P·K0(r/λ)/(2πG_s), its own disk (1 − xK1(x))/(πa²h_tot), x = a/λ. Adiabatic edges are images: one ring (36) computed, the rest a continuum λR·K1(R/λ)/(G_s L_x L_y).

**Theorem 3 (heat balance).** The board-average rise is ΣP/(h_tot·A) for every placement. Placement moves only the excess T − T̄, so budgets apply to it: a hot spot ≤ 20 K above the mean, and victims' rise from neighbours. olimex-dcdc (5.4 W) peaks 157 K above ambient, 149 K of it the mean (excess 18 K, u 0.9).

**Loss split (E5).** A converter's loss goes 0.5 V·I_out·(1 − D) to the rectifier, 15% to the inductor and the rest to the switches; power-path heat, (I/n)²R_on per element, comes from the brief. Against tm_board_thermal_fv (two-layer board, five sources) the fin is within 7.2% median (p90 13.4%) [C]; closer than 10 mm on unstitched layers it reads up to 26% low.

## 7. World node (f)

- *Cable CM.* ωMI/Z_cm + ωC_mV at 100 MHz (Z_cm 150 Ω), against 3.7 µA, the evaluator's line as a peak amplitude (`criteria.cable_i_lim` × √2: CISPR 32 B from 1 m of cable, capped at resonance; a receiver reads a harmonic of peak amplitude a as a/√2); Ott's 5 µA, the budget until 2026-11, is 6 dB over it ([fields-emi-budget](fields-emi-budget.md#4-consistency-checks)). Windowed by the copper gap between aggressor and connector: 1 to 15 mm, 0 beyond 30 mm, a cubic step between (past 15 mm, < 10⁻³ of the budget). Human boards sit 3–4 orders below.
- *ESD surge path.* L′·ℓ·(1 + 0.11√ℓ) (connector → protector) + L_via; distance past the protected pin counts twice, a lateral offset is free. An adjacent trace picks up k·L·dI/dt (k ≈ 0.2); ≤ 40 V at 37.5 A/ns (IEC 61000-4-2 level 4) gives 5.3 nH.
- *Antenna feed.* 0.015 dB/mm (right for a 0.1 mm dielectric at 2.44 GHz, 1.3–1.9× high on thicker) × the feed terminals' minimum spanning tree.

### 7a. Rail feeds (g)

- *Distribution* ([`physics/distribution.py`](../../../haslam/src/haslam/physics/distribution.py), #219; flow default on, constraint `distribution`): u = D_rms/l*, D_rms² = Σ I_s I_l D²/I_tot², w_f the IPC-2221 width of the rail's current (at least its class width), ΔV the rail's 80% (ground zone present) or 50% share of the drop budget. A rail whose u stays below 0.1 anywhere on the board is not built; confidence 0.7. A pour that joins source and load costs nothing.
- *Rail loss* ([`physics/feeds.py`](../../../haslam/src/haslam/physics/feeds.py), #324; constraint `power_pull`, current default in [STATE](../../STATE.md)): `i2r` prices each rail's feed loss (mW) at the evaluator's own DC plan against its loss share. The gain in rail loss stands; "more clean boards" from the same A/B is undecided.

## 8. Human boards: does the physics prefer the human placement? [C]

Perturbation study on 112 boards (shuffles worse than human for every term but thermal; where human boards spend their budgets; 2,321 better-than-human moves triaged) -> [haslam-physics-terms](../../research/placement/haslam-physics-terms.md#human-board-perturbation-study).

## 9. Performance [C]

Caches are invalidated per sub-term. Every coupling sub-term a move touches goes to one kernel call; cable pickup beyond its window is exactly zero; a thermal move updates one column and row. A cap serving the nearest of n loads caches each candidate loop against its parts' pose ids, so a load move that keeps the cap's nearest load costs only the search. Timings -> [haslam-physics-terms](../../research/placement/haslam-physics-terms.md#delta-speed).

## 10. Priors that matter, and open questions

Within a term rankings ignore the budget (u is linear below it); budgets balance the terms. The priors that matter most: the hot-loop class priors (L_max ∝ t_sw²/C_oss), the ESD pickup (k, 40 V), the victim budgets and the converter loss split. Known limits (audit, 2026-12-24, open): the (a) budget depends on edge time and C_oss but not on load current (0.7–1.4× a half-bridge transient's limit to 2 A, up to 2.3× too loose at 5–10 A [C]), and steps with the rating ladder (allowed overshoot 6–42% of V_in); the ESD term prices connector → protector inductance only, while the clamp voltage also carries the protector's own leg to ground. Fixed since the audit (#358): the (c) terms held the raw peak to the budget, without the evaluator's receiver response, so one feedback pin could carry nearly the whole objective (99.5% of the coupling term on obd-solar, u 43.5); they now read the evaluator's receivers ([victim-pickup § 5](victim-pickup.md#5-the-placer-reads-the-same-receivers)). Open: snubber, bootstrap and charge-pump loops are unpriced; multi-drop victims follow netlist order; antenna overruns come from misidentified feeds.

## Sources

- Grover, *Inductance Calculations* [S]; Ruehli 1972 [S]; Hammerstad and Jensen 1980 [S]; Ott, *EMC Engineering* [S]; Abramowitz and Stegun 9.8 [S].
- Scripts: [pt_validate_kernels.py](../../../tools/research/physics/pt_validate_kernels.py), [pt_routed_calib.py](../../../tools/research/physics/pt_routed_calib.py), [pt_human_perturb.py](../../../tools/research/physics/pt_human_perturb.py), [pt_grid_route.py](../../../tools/research/physics/pt_grid_route.py); solvers [pw_peec.py](../../../tools/research/physics/pw_peec.py), [pw_sheet.py](../../../tools/research/physics/pw_sheet.py), [fe_field2d.py](../../../tools/research/physics/fe_field2d.py), [tm_board_thermal_fv.py](../../../tools/research/physics/tm_board_thermal_fv.py).

- Related: [fields-si-emi](fields-si-emi.md), [thermal-physics](thermal-physics.md), [lens-sy](lens-sy.md), [schematic-to-physics](schematic-to-physics.md), [joint-place-route](joint-place-route.md), [physics-in-the-loop-optimization](physics-in-the-loop-optimization.md).
