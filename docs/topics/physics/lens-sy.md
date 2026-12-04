# Lens SY: symmetry, reciprocity and duality

Scope: reciprocity and lead fields, adjoint vs reciprocity, EM/sheet/network duality, images, mirror decomposition and mode conversion, gauge, wedge scaling, Noether-style invariants. Not here: F4 statement -> [foundations](foundations.md); symbols -> [vocabulary](vocabulary.md#glossary).
Keys: reciprocity, lead field, adjoint ≠ reciprocity, periodic adjoint, PXF, duality, Babinet–Booker, cut↔needle, images PEC/PMC, mirror decomposition, imbalance χ, imbalance-difference model, mode conversion, null plane, gauge, wedge exponent r^(π/α−1), mode-III crack, ln cos law, MREMC edge law, Maxwell strip distribution, h^0.19 vs h^1.98, guard traces, SY1-SY32

**Results**
- Reciprocity is why "one solve per victim" works, and it is not the adjoint: the board's field problem (copper, laminate, linear ferrite) is reciprocal, the circuit is not, and an adjoint needs only linearity (P1, P1′). Both break at nonlinear victims and periodic switching or sampling. The lead field unifies susceptibility maps, κ_ab maps and Kelvin taps; MREMC's edge law = reciprocity × Maxwell's strip distribution (D2).
- Planes break electric/magnetic duality (D1): thin prepreg is a lever on loops only; coplanar guards do almost nothing over thin dielectric; over a plane, capacitive coupling from wide dv/dt copper dominates beyond a few mm for kΩ victims.
- Images and 2-D duality make empirical cut laws exact (D3); Babinet reproduces the slotline slot inductance (§3).
- Mode conversion = symmetry breaking at *changes* of imbalance (P4): Bal and Vcm are one quantity. Leg-width mismatch outweighs nearby copper; mirrored halves cut the far field, not the halo.
- Wedge scaling r^(π/α−1) explains the computed corner exponents (§3); only loop EMFs are physical, so every voltage budget names its loop (P5).

[C] = [sy_duality_balance.py](../../../tools/research/physics/sy_duality_balance.py), [sy_images_symmetry.py](../../../tools/research/physics/sy_images_symmetry.py). Ideas SY1–SY32: [lens-sy ideas](../../ideas/physics-first/lens-sy.md).

## 1. Principles

Circuits are the limit where these symmetries hold trivially (one ground node, equipotential wires, invisible fields); layout is where they bend or break.

Statement, then board meaning:
- **P1 Reciprocity.** ∫(E_a·J_b − H_a·M_b)dV = ∫(E_b·J_a − H_b·M_a)dV for symmetric ε, μ, σ; Z = Zᵀ. Lead field: a port reads a source as V = (1/I_L)∫J_src·E_L dV, where E_L is the field of current I_L fed into the port ([Malmivuo & Plonsey ch. 11](https://www.bem.fi/book/11/11.htm) [P]). *Coupling a→b = b→a; a victim's susceptibility map is its own field when driven; for linear victims immunity mirrors emission.*
- **P1′ Adjoint ≠ reciprocity.** dJ/dp = −λᵀ(∂A/∂p)u with Aᵀλ = c for any linear(ized) A. Reciprocity only lets the forward solver supply λ. *`.noise` handles active parts. Switching and sampling need the periodic adjoint, which maps f → f ± k·f_s (PXF, Telichevesky–Kundert–White 1996 [S]).*
- **P2 Duality.** (a) EM: E→η0H, H→−E/η0, PEC↔PMC; Babinet–Booker Z_slot·Z_strip = η0²/4 [S]. (b) Sheets: K = −∇φ/R_s = ∇ψ×ẑ, so φ/R_s↔ψ and cut↔needle (Keller [S]). (c) Planar networks: node↔mesh, C↔L, V↔I. *Every loop rule has a node twin; every cut a bridge twin; every slot a floating-strip twin.*
- **P3 Images.** PEC: q→−q, horizontal I→−I, vertical I→+I, vertical m→−m, horizontal m→+m. Neumann edges (sheet edge, adiabatic edge, open cavity edge = PMC): same sign. *Half-valid for patterns of size a ≈ 4–10·ℓ_d, and within 10% for a ≳ 20–90·ℓ_d, a few h from edges, below cavity modes.*
- **P4 Mirror decomposition.** If PXPᵀ = X (X = R, Lp, C), even (CM) and odd (DM) modes do not mix; conversion is first order in the antisymmetric part. At a change of the current-division factor χ = C1g/(C1g+C2g), V_cm = Δχ·V_dm (imbalance-difference model [S]). Odd sources are null on their mirror plane. Curie: responses keep the symmetry of cause plus structure. *Balance, cancellation, current sharing. Cancellation acts on the far field and null planes, capped near 20·log ε by the imbalance ε; it barely shrinks the near halo (3 mm halves, 10 mm halo: −2% radius over a plane, −16% in free space [C]), so "cancel, then pack tighter" (S5) buys little. Pair numbers [C]: near a 100 Ω pair copper matters only within ~3h (−60 dB at 2h); a 10 µm leg-width mismatch converts −41 dB, a slot under one leg −22 dB; mirrored halves give −22 dB far field at 100 mm; a victim on the mirror plane sits in an exact null, −20 dB at 10% imbalance.*
- **P5 Gauge.** φ and A are not physical; ∮E·dl = −dΦ/dt and port quantities are. Partial inductance fixes a gauge (A → 0 at infinity): partial-L "bounce" is 30–96% of L_p depending on the victim's closure ([lens-ct](lens-ct.md) D4), so ledger spend (LA21) comes from sensitivities of loop or port quantities. *"Ground" means earth, reference or return ([André 2025](https://digital.incompliancemag.com/issue/april-2025/grounds-and-returns/) [P]); only the return is a conductor role, a reference is a measurement loop.*
- **P6 Scale.** Near a wedge of angle α, fields go as r^(π/α−1) (Jackson §3.4 [S]). The intrinsic lengths are h, ℓ_d(ω), screening λ, δ and λ_g. Similarity: L, C ∝ s and E ∝ 1/s; for gas breakdown, p·d. *Regimes per structure.*
- **P7 Noether-style pairs.** Gauge ↔ KCL; time translation ↔ frequency conservation (switching breaks it to f mod f_s); passive time reversal ↔ Z = Zᵀ; mirror ↔ mode parity; permutation ↔ equal sharing; matched moments ↔ gradient cancellation to order k. *Each gives a checkable invariant.*

## 2. Three derivations

**D1. Planes break node/loop duality.** Consider lateral distance D ≫ h, w (2-D, per unit length).
- **Loop.** Current I at height h_a plus its image is a line dipole 2I·h_a. Its flux through the victim's strip-to-plane loop gives L_m′ = μ0·h_a·h_v/(πD²), independent of width.
- **Node.** A wide strip at V on thin dielectric is, seen from above, a potential patch. Its field is a line dipole 2ε0·w_a·V, and a grounded victim intercepts ε0·E_z·w_v. So C_m′ ≈ ε0·w_a·w_v/(πD²), nearly independent of h for wide copper (FD below: h^0.19 for 2 mm strips, h^0.74 for 0.15 mm; the patch formula reads 26–50% low for 2 mm strips).
- **Why they differ** [I]: in the gentle regime loops are current-forced and nodes voltage-forced, so a plane images a loop's current but only screens a node's fixed potential.
- **3-D.** p = 2ε0∫V dA gives C_m = ε0·A_a·A_v/(2πr³), while M ≈ (μ0/4π)·18h²·A_a·A_v/r⁵.
- **Consequence.** Dielectric height is the strongest lever on loops only. Over a plane, magnetic coupling falls 30 dB per doubling of distance; what remains is electric coupling, which prepreg thickness barely touches.

FD check (microstrip, εr 4.3, D = 5 mm, h = 0.05–0.4 mm) [C]:

- 2 mm / 2 mm: L_m′ ∝ h^1.98, C_m′ ∝ h^0.19.
- 2 / 0.15 mm: L_m′ ∝ h^1.92, C_m′ ∝ h^0.47.
- 0.15 / 0.15 mm: L_m′ ∝ h^1.85, C_m′ ∝ h^0.74.

Also [C]:
- A grounded 0.5 mm coplanar guard cuts both couplings by only 1–3% at h = 0.1 mm, and by 48% at 1.6 mm.
- For a 20 mm² switch node (6 V/ns) and an 8 mm² hot loop (5.5 A/ns) over a plane 0.1 mm down, capacitive pickup exceeds magnetic beyond 9.7, 2.2 and 0.7 mm for 50 Ω, 1 kΩ and 10 kΩ victims.

**D2. The MREMC edge law is reciprocity.** By P1, the voltage a trace's DM current induces between cable points a and b equals its overlap with the antenna-mode current the plane would carry if a–b were driven: V_ab/I = jω·μ0·h·K_ext(x)/(2I_ext) per unit length. For a strip plane of width W, K_ext is Maxwell's distribution I_ext/(π√((W/2)²−x²)). Hence L_ret(x) = μ0·h/(2π√((W/2)²−x²)).
At the centre this is MREMC's (μ0/π)·h/W ([fields-emi-budget](fields-emi-budget.md)); toward the edge it is MREMC's 1/√(1−(2x/W)²), the −1/2 exponent of a thin sheet's edge. FD/prediction is 0.90–0.99 for x/(W/2) = 0–0.975 [C]. The voltage-driven twin is χ_C(x) = w_e/(2π√((W/2)²−x²)) with capture width w_e ≈ w + 2–4h [C]. Current-driven common mode scales with height, voltage-driven with width: D1 again.

**D3. The slit law is a crack with images.**
- **Small cut.** In 2-D, a thin cut across sheet current K0 has polarizability π(ℓ/2)², so ΔP = (π/4)R_s·Δψ², the XD2 law.
- **Centred cut.** A strip's edges are mirrors, so a centred cut and its images form a periodic collinear array of period W. Its exact mode-III energy gives ΔR = −(2/π)R_s·ln cos(πq/2) with q = Δψ/I.
- **Edge notch.** A notch plus its image is a centred cut in a period-2W array, so ΔR = −(4/π)R_s·ln cos(πq/2): twice an interior cut at every q.
- **Check:** zero-width-cut FD agrees within 0.7–1.5% (0.05 mm cells); the quadratic law reads 28% low at q = 0.75 [C].
- **Dual (Keller).** A conducting needle along the flow saves (π/4)·R_s·(Δφ/(R_s·I))² (FD within 0.2% at q = 0.25 [C]). Long needles saturate where long cuts diverge.
- **Any objective.** By reciprocity plus the crack's polarization tensor, ΔJ = (π/4)R_s·Δψ_u·Δψ_λ, using the stream-function steps of the forward and adjoint solutions across the cut. For a Kelvin-pair objective it is within 3–12% of FD, where the first-order adjoint over the removed links was 13–35× low [C].

So the adjoint's 30× miss on a slot ([solver-ladder](solver-ladder.md#6-caching-and-incremental-re-extraction)) is a missing polarization tensor, not an adjoint failure. [Lens CT](lens-ct.md) reaches the same ln-cos law from conservation; the cross-objective and needle forms come from this lens.

## 3. More derivations, checked against computed numbers [C]

- **Bend peak J 2.6/3.3/4.1 per mesh doubling; pulse J² 7.7/3.7/1.75 at 10 µs/100 µs/1 ms; 135° bend r^(−0.2); HV (g/r)^(1/3) ([power-copper](power-copper.md), [hv](hv-and-manufacturing-physics.md)).** Wedge exponent π/α−1 = −1/3 (270°), −0.2 (225°). ⟨J²⟩ over a diffusion disk ∝ ρ^(−2/3) ∝ t^(−1/3). *Check:* Ratios 1.27/1.24 vs 2^(1/3) = 1.26; 2.08/2.11 vs 10^(1/3) = 2.15.
- **Corners (duality).** Concave copper corners crowd current and are E-free; convex corners crowd E (270° gap) and carry no current (+1). *Check:* Round convex HV corners, fillet concave pulse corners; chamfer convex pour corners freely.
- **Slot ΔL ≈ μ0·l/(2 ln(4l/g)) ([fields-si-emi](fields-si-emi.md)).** Babinet: L = (η0²/4)·C_strip = π·μ0·l/(8(ln(4l/g)−1)). *Check:* Within 0.3–6%. Both exceed PEEC by up to 1.5× for short narrow slots, so an openEMS slot check should target those.
- **Reverse return 13.6 → 2.4 ([cross-domain-lessons](cross-domain-lessons.md)).** Z2 symmetry (180° turn plus rail swap) forces I_k = I_(N+1−k): pairs only. A binary tree's group is transitive. *Check:* Pairs equal to 1e-15. Tree 1.000; 1.067 with one branch +20%.
- **Perimeter stitching raises f₁ "only ~1.5×".** Edges PMC → PEC (TM10 → TM11): √(1+(a/b)²). *Check:* 1.67 at 40×30 mm; cavity model 1.56.
- **f_x found four times ([research-gaps](research-gaps.md)).** One length ℓ_d vs each scale. ℓ_d = a marks only the onset: at that frequency a loop is about 5% mirrored. Half-mirroring needs a/ℓ_m ≈ 2–5 (ℓ_m = 2ℓ_d), e.g. ~93 kHz for a 5 mm loop at h = 0.1 mm on 1 oz (a 20 mm region: ~23 kHz by scaling [I]); 90% needs a/ℓ_m ≈ 10–45 [C, rt_sheet_return; lens LS's 3-D table agrees]. A trace return at h = 0.1 mm forms above 0.6 MHz. At f_sw ≥ ~300 kHz on 1 oz the plane mirrors a 5–10 mm hot loop by 78–89% (2-D, h = 0.1 mm), at 100 kHz by 52–62% [C, rt_sheet_return]: switching ripple does not wander under a distant ADC; DC and low frequencies do. The return width at the scale of h still sets L (L′ 0.39 → 0.068 nH/mm from 1 kHz to 1 MHz, [power-copper](power-copper.md)). *Check:* ℓ_d = 0.12 mm at 500 kHz.
- **Weave rotation up to 45° (FE42).** Cloth is a 2-D lattice: skew grows along directions normal to strong reciprocal vectors (axes; the diagonal if crossings add Dk). *Check:* Toy square weave: 45° 1.5 ps per 2 in, others ≤0.5, aligned 31.

## 4. Human rules and their principles

- Return under the trace; no slots under fast nets (P3, P2a): Keep the image intact. A slot is a magnetic dipole.
- Many small holes, not one slot (P2a): Aperture polarizability ∝ size³ (Bethe [S]).
- Connectors on one edge; nothing fast between them; 2h/3h/90 mil from edges (P1, P6): κ_ab is the antenna-mode current density, with the −1/2 edge law.
- Symmetric pairs, matched lengths, twisting (P4): Only the antisymmetric part converts, where it changes.
- Symmetric feeds; alternating decaps; opposite-current vias; common centroid (P4, P7): Transitive groups share equally; odd arrangements make mutuals negative; matched moments cancel gradients.
- Split or star ground (P5, P6): Ground potential exists only below the region's mirroring frequency.

## 5. Convergences and synergies

- **One lead-field theorem (P1, P1′).** XD35, FE3, DR3, S3, S11, XD53, XD72, LA7, LA8, DR26 and the Kelvin L_err analysis ([pdn-and-commutation](pdn-and-commutation.md)) are one theorem. So exclusion zones are sufficient, not necessary: a measurement needs orthogonality, R_s∫K_aggr·K_lead dA = 0 and ∫J·A_lead dV = 0, and foreign current may cross its region along lead equipotentials.
- **One Babinet object.** Slot ΔL (FE2), slot antennas, merged antipads (FE4), stitching pitch from slot modes (XD83), can seams (FE32), hatched planes (XD80) and floating copper (PW11) are all apertures or islands with a polarizability and a half-wave resonance c/(2ℓ√ε_eff).
- **One wedge exponent** spans power, HV, routing style, EMI edges and slit tips (§3).
- **One image machinery.** Thermal edge lattices (TM2), slit images (D3), the Maxwell strip (D2) and open cavity edges are one construction; the boundary type sets the sign.
- **One Z2 mechanism behind 16 ideas from seven workstreams:** XD11, LA35, PW27, PW33, PW36, PW51, PW14, XD47, XD58, TM14, XD76, FE16, DR44, PC16, FE35, FE36. Each reduces to: declare a symmetry, compute its antisymmetric residual.
- **Synergy: one map, both CM mechanisms.** FE3's map (one solve per connector pair) gives current-driven coupling ∝ h·K_ext and voltage-driven ∝ A·σ_ext (CT's board–world cut gives the latter exactly).
- **Synergy: cuts as measurement tools.** Pricing a cut by Δψ_aggr·Δψ_lead finds slots that reduce foreign coupling into a measurement: the physics of a split ground that works.

## 6. Transfers

- Thermal image lattice (TM2) → IR, decap reach (XD113), slit prices, κ maps near edges.
- Fracture mechanics (mode III, polarization tensors) → Cut prices in XD2, SIM25, OP41, PW10, S2.
- Bioelectromagnetic lead fields → Kelvin and measurement design (S11, XD72, DR26).
- RF-IC periodic analysis (PXF, PNoise) → DR3, S1 for switching and sampled victims; S8 modulo f_s.
- Imbalance-difference model (EMC) → FE35 (sum Δχ steps with phase), PC16, XD24 pin maps.
- Group theory (Curie, transitive actions) → PW14, XD58, multiphase converters, 3-phase drives.
- Gradiometers and array null steering → S5 and LA35: put victims on null planes.
- Commensurability (crystallography) → FE42 weave angles.

## 7. What each conductor is doing, in symmetry terms

Per band, each body gets a symmetry passport ([lens-cd](lens-cd.md)):
1. **Mode content:** imbalance χ(z); where χ changes, it sources common mode.
2. **Image:** which reference mirrors it, and whether that holds (ℓ ≫ ℓ_d, away from edges, below cavity modes). Where it breaks, it radiates.
3. **Multipole with image:** I·A·h for a flat loop, ∫V dA for a node.
4. **Lead field:** what it hears, which equals what it radiates.
5. **Group:** its pair, bridge or paralleled set, and antisymmetric residual.
6. **Gauge:** its voltage means something only with its measuring loop.

## Use in haslam

Status at HEAD (2026-12-03): item 2 in part: each observer is read through its adjoint pad-current pattern on the field solve (`excite/observe.py`, `excite/evaluate.py`), linear and per harmonic (`excite/spectrum.py`), and the same patterns price the router's copper (`em/t1.py`, `em/spectral.py`, `em/cprice.py`); no periodic adjoint, no rectifying-victim flag. Items 1, 3, 5 not built (no symmetry declarations, slit or bridge price law, image-lattice library); item 4: capacitive coupling is solved on the raster (`em/static.py`, `excite/capacitive.py`), not budgeted in ∫V dA. Prototypes [sy_images_symmetry.py](../../../tools/research/physics/sy_images_symmetry.py), [sy_duality_balance.py](../../../tools/research/physics/sy_duality_balance.py).

1. Symmetry declarations (permutations on the physics graph) with residual critics; duality map (P2) as a rule generator. Merge Bal into Vcm ([rule-basis-set](rule-basis-set.md)) as "mode conversion" with a level index (SY13–SY15); conversion happens at changes of χ, not by accumulation along the route (FE35).
2. Split the solver API into `adjoint(J)` (circuit, LTI or periodic) and `lead_field(port)` (field); flag rectifying and threshold victims (SY1–SY4).
3. Replace Δψ² with the image-exact law and the cross-objective crack price; add the needle price (SY6–SY9).
4. Budget dv/dt nodes in ∫V dA with nearly h-independent coupling; prepreg is a loop lever; bury victims rather than guard them (SY10–SY12).
5. One image-lattice kernel library; choose solvers per structure by ℓ_d (SY24, SY25).
6. Every voltage budget names its loop; attribute spend by sensitivity (SY22, SY23).

## Open questions

- Immunity: reciprocity gives the linear coupling; rectifying and threshold victims remain open.
- D1 and D2 are 2-D quasi-static; the 3-D formulas assume r ≫ sizes and an unbroken plane.
- In microstrip χ_C ≠ χ_L: neighbour asymmetries give χ_L 3–15× larger [C]. The termination decides which applies; Scd21 needs full-wave checks.
- The weave result is a toy (crossing Dk unknown).
- No open SPICE has a periodic adjoint [I]; build one on Xyce's harmonic balance.
- Whether one-sided copper skews leg widths through etch loading is untested; 10 µm would dominate.

## Sources

- Physics topic docs linked above and the two scripts above [C]; notes: [rules_highspeed_emi.md § 7, 9](../../../research_notes/LLM%20driven%20PCB%20placement%20and%20routing/rules_highspeed_emi.md).
- Malmivuo & Plonsey, *Bioelectromagnetism* ch. 11 [P]; André, In Compliance, April 2025 [P] (both linked above).
- Su & Hubing, IEEE T-EMC 53(1):150, 2011; Watanabe et al., IEICE Trans. Commun. E87-B(8):2327 [S].
- Booker, J. IEE 93(IIIA), 1946; Bethe, Phys. Rev. 66:163, 1944; Keller, J. Math. Phys. 5:548, 1964; Jackson, *Classical Electrodynamics* §3.4; Telichevesky, Kundert, White, DAC 1996; Curie, J. Phys. 3, 1894 [S].

See also: [README](README.md) · [cross-workstream-synthesis](cross-workstream-synthesis.md) · [research-gaps](research-gaps.md) · [lens-vp](lens-vp.md) · [lens-ct](lens-ct.md) · [lens-ls](lens-ls.md) · [lens-th](lens-th.md) · [lens-in](lens-in.md) · [lens-cd](lens-cd.md)
