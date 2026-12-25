# Verification and limits

Scope: which computed claims passed an independent method, the validated domain and scope of each script and quantity, the regimes where the closed forms fail (§6), where competent rule-following beats physics-first, falsification tests, and how independent the evidence is. Not here: the measurement plan -> [validation-program](validation-program.md); critic validation -> [physics-critics-validation](physics-critics-validation.md).
Keys: independent method, refinement study, validated domain, model scope, cut law, Q = h/δ, snubber tuning, ℓ50, ℓ_m, wire medium, world-charge identity, T1 first-order delay, MS2, PEECN filaments, graded filaments, thermal length λ, ground fill Z0, VOI prior sweep, steelman of rule-based expert, falsification, one idea several ids, rt_*.py, closed-form error by regime, validity limits, finite copper thickness

Tags: [P] primary, [S] secondary, [I] inference, [C] computed (model against model, uncalibrated) by the `rt_*` scripts in [`tools/research/physics/`](../../../tools/research/physics/).

**Results:**
- Three checks per computed number: an independent method, a refinement study, a reference validated where the optimizer selects. Optimizers drift to the edges of validated domains, so that is where the checks bind. Put them in the regression suite ([research-gaps](research-gaps.md) gap 20).
- The closed forms haslam uses hold within about 20% for tracks ≤ 0.5 mm over a plane ≤ 0.2 mm away. They fail for slots under traces at h ≥ 0.5 mm (up to 16× high), the overshoot budget above about 2 A (up to 2.3× too loose) and cable field above the first resonance (≤ 5.5 dB low) (§6) [C].
- "Exact" and "certified" mean "inside a discretized or idealized model" (floors, removal prices and rank-1 passports all carry a grid or algebra scope, §1). Every guarantee carries its scope ("raster 0.1 mm", "square grid", "ideal plane, HF"); model error is reported apart from solver error.

## 1. Claims verified by an independent method

| Claim (doc) | Independent method (script) | Agreement [C] | Validated domain and scope |
|---|---|---|---|
| Cut law (2/π)R_s·ln sec(πx/2), 2× edge notch ([lens-ct](lens-ct.md), [lens-sy](lens-sy.md), [lens-cd](lens-cd.md), [lens-vp](lens-vp.md)) | Galerkin crack-row solution ([rt_cut_law](../../../tools/research/physics/rt_cut_law.py)) | 6 digits, x = 0.02–0.9; classical (Johnson; polarization tensors) | DC and sheet inductance. The ×2 interior removal price is a square-grid property (×1.5 triangular, ×3 honeycomb). CD's strip model gives 1.57 / 1.14 / 1.02 / 0.96 of exact at 1 / 4 / 16 / 32 strips: use ≥ 16 |
| Copper Q = h/δ ([lens-th](lens-th.md)) | plate and microstrip eddy model ([rt_sheet_return](../../../tools/research/physics/rt_sheet_return.py) `q`) | microstrip (w/h ≥ 0.5): −7% to +18% of h/δ | rings ≳ 50 MHz with h ≫ δ. A 0.1 mm, 1 oz plane pair: Q = 1.0 / 2.8 / 6.2 / 9.3 at 1 / 3 / 10 / 30 MHz (25 µm core: 4.8 at 100 MHz), so copper loss counts in PDN damping |
| Snubber tuning L_s·C_s ≈ L·C_oss ([lens-th](lens-th.md) D3) | state-space ring model ([rt_damping](../../../tools/research/physics/rt_damping.py)) | Q 0.96 and 1.59 (n = 3) over C_oss 0.5–2×; tuned n = 1: 1.05 and 2.69 | with the edge spectrum, Q 10 → 1 buys 12.5–15 dB, Q 20 → 1 18–21 dB: ring term = 20 log Q₀ minus the edge floor |
| Convex copper floors ([lens-vp](lens-vp.md)) | grid refinement | math holds; at equal area the floor falls 2.2–12.8% from 0.2 to 0.1 mm grid (5.6% near the headline area) | "within 1.6% of the floor" and "14.5–15.8% avoidable" hold on the 0.1 mm raster |
| ℓ50 = R_s/(2πμ0f) and the R–L band ([lens-vp](lens-vp.md), [lens-sy](lens-sy.md), [lens-ls](lens-ls.md)) | separate PEEC | ℓ50/ℓ_m = 0.42–0.53 for h ≤ 0.1ℓ_m; band edges f10, f90 within 1.4–1.6× | ℓ ≥ 6h (at ℓ = 3h, f50·ℓ = 79 Hz·m). Current outside = \|1 − F\|: 18% outside ±5 mm at 100 kHz for h = 0.1 mm, 27% at 1.6 mm; band numbers for a 50 mm plane |
| Loop mirroring by a plane ([lens-sy](lens-sy.md), [lens-ls](lens-ls.md)) | 2-D sheet model ([rt_sheet_return](../../../tools/research/physics/rt_sheet_return.py)) vs LS's 3-D table | agree | half-mirroring needs a/ℓ_m = 2.2–4.8 (~93 kHz for a 5 mm loop on 1 oz; share 0.06 at 12 kHz); 90% needs a/ℓ_m ≈ 10–45. "Fundamentals return under the loop" needs f_sw ≳ 300 kHz on 1 oz |
| Decaps and stitching as one wire medium ([lens-ls](lens-ls.md)) | lumped anti-resonance | ω_p equal by identity (975 MHz both); reach ≈ 23.6 mm reproduces | uniform lattice; a 2–6× via-model spread gives 1.4–2.4× in reach (input uncertain, not the method) |
| World-charge identity I_CM = −jω·ΣC_ext·V ([lens-ct](lens-ct.md) D2) | circuit solve with cable impedance ([rt_world_cm](../../../tools/research/physics/rt_world_cm.py)) | identity holds; CT's D2 table solves the circuit | V must be world-referenced; circuit voltages over-predict by \|1 + jωC_tot·Z_A\|: ≤ 5 dB for a free 5 pF board to 300 MHz, 10–29 dB at 100–300 MHz for 30 pF and 150–500 Ω. Pair C_ext with the CM path impedance |
| T1 first-order delay ([foundations](foundations.md) §3) | terminated-line transfer ([rt_impedance_match](../../../tools/research/physics/rt_impedance_match.py)) | H/H0 = 1/(cos θ + jκ sin θ), κ = (Z0 + Z_S·Z_L/Z0)/(Z_S + Z_L): pure delay κ·T_d to first order for any Z0; matching removes the second-order error −(κ² − 1)θ²/2 | resistive terminations; between unequal ends an intermediate Z0 is a transformer. 30 Ω into 5 pF is delay-only at Z0 = R_S (0% overshoot vs 19–66% at 50–150 Ω). Outside the ~0.3–170 Ω PCB Z0 spans, T1 reduces to min L for low-Z and min C for high-Z pieces. In power cells PW2's R term moves the width 2.3× |
| Loop proxy MS2 ([lens-in](lens-in.md)) | graded-filament PEEC reference ([rt_loop_proxy](../../../tools/research/physics/rt_loop_proxy.py)) | MS2 picks the best loop 96.8%, area 17.3% (stackups mixed); MS2 bias +7.7% | fixed stackup: perimeter 82–99%. Reference shares MS2's idealizations. Full table: [solver-ladder](solver-ladder.md#measured-trust-radii-for-loop-inductance-c) |
| Image PEEC (PEECN) | FastHenry | within 1.3% | 4 rectangles, w/h 0.3–5, 100 MHz. With 7 equal filaments PEECN reads 11% low at w/h 10–20, 21% at 20–60 (p10: 42%), up to 65% at w/h ≥ 30: use ≥ 31 graded (cosine) filaments, or converged 2-D L′ + corner terms, outside w/h 0.3–5 |
| Passport counterfactuals ([lens-cd](lens-cd.md)) | refactoring | rank-1 updates match to 2×10⁻⁹ (solver error only) | model error separate: ε_r = 1 electrostatics overstates world-charge shares up to ~4× (0.5 mm cells on 0.8 mm) |
| Thermal length λ ([thermal-physics](thermal-physics.md)) | recomputed from G_s and h_tot | λ = 37.7 mm reproduces; 21–64 mm across docs agree once both are named | 1–6 copper layers, h_tot 10–60 W/m²K. The ~2% kernel + images figure is method vs the same fin model, not independent |
| Ground fill Z0 shift ([rule-genealogy-si-emi-rf](rule-genealogy-si-emi-rf.md)) | converged 2-D solve ([rt_fill_z0](../../../tools/research/physics/rt_fill_z0.py)) | −5.0% at gap h (thin copper) to −8.4% (t = 0.35h); ≤ 2.2% at g ≥ 2h | fill harmless at ≥ 2h |
| Off-board share of VOI ([lens-in](lens-in.md)) | prior sweep ([rt_voi_sensitivity](../../../tools/research/physics/rt_voi_sensitivity.py)) | 84% reproduces under its prior | 10–49% under other plausible priors (offset ~U(0,10) dB: 49%; same-edge benefit ~U(6,30) dB: 13%). A post-build pre-scan has EVSI 0 for that board's own layout. Report VOI over a prior sweep |
| Joint place-and-route ([joint-place-route-experiment](joint-place-route-experiment.md)) | equal-CPU restart portfolio; paired statistics ([rt_jpr_stats](../../../tools/research/physics/rt_jpr_stats.py)) | refinement improves a proxy-optimized start 10/10 (−18%) | vs portfolio: 5/10, p = 1.0 (median J ratio 0.96, 95% CI 0.83–1.24); vs longer SA at N = 30: 5/5, p = 0.06. Architecture claims wait for ≥ 20 boards against an equal-CPU portfolio |



## 2. Script and quantity scopes

| Script or quantity | Scope |
|---|---|
| `sl_loop_peec.py` (PEECN) | equal filaments with GMD self terms converge slowly and non-monotonically; 7 filaments read up to 65% low at w/h ≥ 30; valid at w/h 0.3–5 |
| `fe_emi_budget.py`, `in_emi_voi.py` | same-edge benefit is an input (`same_edge_db`), not a result; a lumped board-vs-cable estimate gives 6–30 dB (24–48 dB if the return voltage runs parallel to the cable edge). `in_emi_voi.py` draws it from U(35,60) dB and times the scan before the layout decision. The worked case's order slot > cap > edge is one case, not a law; its 3 dB edge-rate figure is for one 50 MHz clock without the ring term |
| `pw_cells.py ring` | R from a fixed 2-square loop while L is free: its Q values belong to no single geometry |
| `vp_rl_band.py` | reports 1 − \|F\|, not current outside \|1 − F\|; band numbers for a 50 mm plane |
| `vp_floors.py` | floors grid-dependent; its two grids used different areas (107.8 vs 104.9 mm²) |
| `cd_conductor_passport.py` | ε_r = 1; its sheet sketch flags 44 of 63 high-leverage strips with 35 false flags; board result holds for ρ ≈ 1 |
| `th_damping_ledger.py` | ring model without the edge spectrum |
| `rg_fill_and_decaps.py`, `fe_field2d.py` | under-resolved by 1.3–1.9 points |
| f_x, ℓ50, ℓ_d, ℓ_m, PW24 onset | one length up to factors of 2: ℓ50 = ℓ_d = ℓ_m/2, f_x ↔ ℓ_m = 2h, PW24 ↔ ℓ_m = a. Each "50% point" uses a different observable (L drop, containment, mirroring, share under the trace), so a "transition" moves up to 10× with the observable: name it ([vocabulary](vocabulary.md)) |
| Slot inductance "0.08–0.13 nH/mm" | law is ℓ/ln(4ℓ/g), not linear; per-mm figure holds for 10–40 mm slots over a trace at h ≤ 0.2 mm; fails for thicker dielectrics (§6); Ott's data grow as ℓ ln ℓ |
| Heatsink capacitance 22–26 pF | parallel-plate estimates differing in area, ε_r, pad thickness (1.4 dB). Deciding number: heatsink C to chassis, which sets where current returns (CT D2) |

## 3. Where competent rule-following beats physics-first

Steelman of the rule-based expert (the baseline [validation-program](validation-program.md) must beat):
1. **Rules are robust policies; optimizers spend margin where the model is confident.** "Connectors on one edge" and "solid reference under fast nets" work across unknown enclosures, cables, substitutions, fab spread; [lens-in](lens-in.md) D5: a robust action caps VOI. Optimizers drift to where models are least validated (PEECN with 7 equal filaments rewards width spuriously at w/h > 30).
2. **Rules are calibrated by failures; our numbers by other models.** The first comparisons with published measurements (audit, 2026-12-24): the heat solver ranks layouts right and misses absolute rise by up to 39%, planar coils read 2–9% high ([thermal-physics](thermal-physics.md#ipc-22212152-as-a-thermal-model-vs-a-thermal-network)). No plane, via, hot-loop, coupling or EMI number has met a measurement.
3. **Rules cover unmodeled physics.** One keep-out guards C, M, heat, ESD and stress; we model no ESD, immunity, nonlinear victims or mechanics. Optimizing modeled terms can spend unmodeled margin.
4. **Rules need no inputs we lack.** Physics needs stackup with tolerances, C_oss(V), edge rates, cables, enclosure; with default inputs a physics engine is a rule engine with more failure modes.
5. **The big computed wins are rules:** no slot under the net (24–38 dB), thin dielectric (15–17 dB), connectors together. Geometry optimization adds (−14.5% pour loss, MS2's 98% vs perimeter's 95%) about the size of fab and part tolerance.
6. **A better rule often suffices:** at fixed stackup "minimize length × h/w" picks the best loop 82–99%, vs 66–97% for "minimize area".

Physics wins [I] where rules conflict, at regime boundaries, on out-of-distribution designs, where trades must be priced (SW copper at 400 V), and as a generator of better rules. No data either way.

## 4. Falsification tests

Any one, pre-registered, falsifies the thesis:
- On ≥ 10 measured boards (ripple, overshoot, pre-scan, IR), physics-critic scores rank outcomes no better than a rule-violation count (ΔSpearman < 0.1).
- Physics-optimized layouts beat rule-following ones by no more than measurement and fab scatter (≈ 2–3 dB, 10% ripple, 2 K) at equal cost.
- Joint P&R fails to beat an equal-CPU portfolio on ≥ 20 real boards.
- Physics critics cannot tell autorouted from human boards above their false-alarm rate.

## 5. Independence of the evidence

- The lenses ran in sequence and cite each other: "found four ways" is four routes to textbook results, not independence.
- A [C] tag certifies a computation, not the physics; an identity or a script input is not evidence. "Topology beats tweaks" and "off-board unknowns are the most valuable" are single-case or prior-driven [I]. The 160-rule audit is one auditor's judgement ([derivation-audit](derivation-audit.md)).
- One idea, several ids: cut pricing CT1, CT2, SY6–SY9, VP D4, CD2, CD6; regime selector LS5, LS12, VP17, SY25, CT26, CD17; antiphase pairing SY16 = CT10; loop-honest ledger CT22, SY22/23, CD9, CD11; topological events CT28 = CD27; damping TH1/2/4/6, VP15, VP18, LS15; world node CT9, CT15, CT16, IN6, SY27, CD33, TH11.
- Make guarantee a result field (exact / bound / estimate / calibrated) rather than another tier ladder beside F0–F4 + S, T0–T3, C0–C3 and critic levels ([solver-ladder](solver-ladder.md#name-mapping)).

## 6. Closed forms by regime: where they stop being valid

Checked 2026-12-25 with [closed_form_checks](../../../tools/research/physics/closed_form_checks/README.md) [C]; BEM = 2-D boundary elements. Copper 35 µm; sign = closed form minus reference. Model against model, nothing measured. The package's field solver was not the reference (angle bias, [hot-loop-evaluation](hot-loop-evaluation.md#3-the-window-solve)).

| Closed form (user) | Second method | Error by regime | Use |
|---|---|---|---|
| Strip L′, Hammerstad–Jensen (`place_terms`, `fastloop`) | BEM | 0.03% at zero thickness. Real copper: +16% (w 0.1, h 0.1 mm), +9% (0.25, 0.1–0.2), +5% (0.5), +3% (1), +1% (3) | valid; high for narrow tracks (C′ −0.3…−7%) |
| Hot-loop L (`fastloop`) | nested-filament PEEC, HF | w ≤ 0.5 mm: +1…+19% for h ≤ 0.2, to +30% at h 1.5 or no plane. w 1 mm: −2…+16% for h ≤ 0.2, +4…+51% above; worst where the strip is as wide as the loop's gap. No angle bias | ranks at one stackup; high for wide strips in tight loops without a near plane |
| Strip fed by one via | sheet PEEC | ±2% for w ≤ 0.5; w 1: −16% (l 1 mm) to −5% (4 mm); w 2: −27…−15% (h 0.1) | low where current must spread from a via |
| Via self + image | tube average | ≤ +4% at 1.5 mm; +29…+109% at 0.1 mm length, ≤ 0.02 nH | valid |
| Plane-pair spreading ln(D/r) | acosh(D/2r) | +10% at D 0.5 mm (r 0.15), +1% at 1 mm, 0 beyond 2 | valid with r the barrel |
| Slot or void L (`return_path`; the page formula is similar) | sheet PEEC, extrapolated in pitch | 0.4 mm slots, l ≥ 20h, h 0.1–0.2: ±17%; wide voids (1.2–2 mm): −10…−32%; h 0.5: +16…+207%; h 1.5: +65% (16 × 2 mm) to 16× (2 × 0.4 mm) | h ≤ 0.2 mm only |
| Coupling K_L, K_C from thin strips | BEM | copper thickness adds about 40% to NEXT at h 0.1, 20% at 0.2, 6% at 1.5 | D ≥ 3h |
| Overshoot from L, C_oss, t_sw | ODE; then half-bridge with body diode and load | same circuit: 1% for t_sw/T ≤ 0.5, budget 3–12% tight at 0.7–0.93. With load current the true limit is 0.7–1.4× the budget to 2 A, 0.43–1.1× at 5–10 A | ±40% to 2 A; up to 2.3× too loose above |
| Edge term L·I/t_i (`harm.peak`) | LC ring, Q 8, ramped edge | 3.6 / 1.8 / 1.1 / 0.78 / 0.55× at t_i/T 0.05 / 0.1 / 0.16 / 0.25 / ≥ 0.5 | order only; high for fast edges, low for slow |
| dV/V = L/(Z₀t_r) | matched line | 1% to 0.4; 2.0 where 1.26 is exact. This is the voltage across L; the reflection is half | < 0.4 |
| Target impedance \|Z\| ≤ Z_t | 400 random rail networks, 100 MHz | one step: droop 0.44 Z_t·I median, 0.82 max (flat rail 1.14). Worst repeating pattern: 1.3 median, 2.55 max | steps; not resonant patterns |
| Track rise, IPC-2221 external | 2-D FV, h 10 per side, no plane | 1.3–1.8× at w ≤ 0.5 mm, 1.0× at 1, 0.65–0.75× at ≥ 2.5; internal layers 5–14× | see [thermal-physics](thermal-physics.md#ipc-22212152-as-a-thermal-model-vs-a-thermal-network) |
| Fin K₀(r/λ) | FV with separate layers | 2 × 1 oz unstitched: −26 / −19 / −10 / −3% at 3 / 5 / 10 / 19 mm; own rise −35%, −66% with 20% top copper | ≥ 10 mm, or layers stitched |
| Cable CM field (Ott, capped); Z_cm = 150 Ω | thin wire with standing wave, 1 m | field per A of peak current +6 dB at 30–50 MHz, 0 at 150, −3.5…−5.5 dB above 200; \|Z\| 1628 / 241 / 64 / 1885 Ω at 30 / 100 / 130 / 230 MHz | upper bound only below resonance; current 2.3× low at it |
| Feed 0.015 dB/mm | BEM, 50 Ω, 2.44 GHz, 1.6× roughness | 0.0152 (h 0.1), 0.0116 (0.2), 0.0098 (0.36), 0.0080 (1.5); the dielectric form π·f·√ε_eff·tanδ/c alone +12…+17% | right for h 0.1; 1.3–1.9× high on thicker |
| Slab skin factor (`em.skin`) | 2-D filaments over a plane | to +20% at 10 MHz (h ≤ 0.2); +15…+66% from 30 MHz; −24% for a 3 mm track at h 1.5, 2 MHz | ≤ 10 MHz |
| Plane as a perfect mirror | 35 µm sheet | mm-scale fields: 97% at 0.5 MHz, 63% at 100 kHz, 8% at 10 kHz | ≥ 0.5 MHz |

The decap loop was checked by parts (strips, vias, spreading), not end to end.

## Open questions

- Board-vs-cable and CM estimates are lumped, quasi-static, plate capacitances: they bound the same-edge benefit, do not fix it; a full-wave board-plus-cable run should settle it.
- The graded reference is unconverged at w/h ≥ 30 (+4–7% from 31 to 61 filaments).
- Plate Q assumes wide plates; narrow traces and vias add loss.


## Sources

- Scripts [C]: the nine `rt_*.py` linked above (reusing `sl_loop_peec`, `in_decision_quality`, `in_emi_voi` unchanged), plus re-runs of §2 scripts.
- [P], full text: Kotiuga & Lahtinen, [arXiv:1809.01002](https://arxiv.org/abs/1809.01002); Benz et al., [arXiv:1101.0312](https://arxiv.org/abs/1101.0312); Liu & Belcher, [arXiv:0712.0182](https://arxiv.org/abs/0712.0182) eq. (1).
- [S]: Wheeler's incremental-inductance rule (Proc. IRE 1942); Foster's theorem; Hockanson et al., IEEE T-EMC 38(4), 1996 (single-cable current-driven CM).
- Related: lenses [VP](lens-vp.md), [CT](lens-ct.md), [SY](lens-sy.md), [LS](lens-ls.md), [TH](lens-th.md), [IN](lens-in.md), [CD](lens-cd.md).
