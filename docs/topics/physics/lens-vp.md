# Lens VP: variational principles and energy

Scope: energy-minimum principles for R, L, C and heat; layout as a bilevel problem; term classes A/A′/B/C; certified floors and two-sided bounds; capacity theory of vias; polarization pricing of edits; the R–L crossover as a spectrum; equipartition width. Not here: F3 statement -> [foundations](foundations.md); pour synthesis -> [copper-shape-synthesis](copper-shape-synthesis.md); symbols -> [vocabulary](vocabulary.md#glossary).
Keys: Thomson, Dirichlet, minimum magnetic energy, Rumsey, Rayleigh quotient, Tellegen, Poynting, Hashin–Shtrikman, logarithmic capacity, bilevel, class A A′ B C, convex relaxation, SIMP, Beckmann floor, earth-mover W1, dual certificate, Prager–Synge, avoidable loss, polarization tensor, ℓ50, receding image, Foster modal model, equipartition, monotonicity, VP1-VP30

**Results**
- Self-energy objectives that copper lowers (loss, loop L, thermal resistance, 1/C) form one joint minimization, convex in a relaxed copper density, with free gradients, certified floors and monotonicity; couplings, single-load drops and EMI masks lack these (§2, D7). Energy is the right currency only for self terms (S10, PW30).
- Floors are cheap and tight (D1); the raster floor is not grid-converged ([verification-and-limits](verification-and-limits.md#1-claims-verified-by-an-independent-method)): certificates for real layouts need a refinement study or a discretization with known-sign error [C].
- Complementary principles give two-sided bounds (D2 corners, D3 via capacity, Hashin–Shtrikman).
- The R–L crossover is a spectrum (D5): ℓ50 = ℓ_m/2 ≈ R_s/(2π·μ0·f), 62 mm at 1 kHz, 0.12 mm at 500 kHz (1 oz); f_x is the case ℓ = h. Converter fundamentals above ~300 kHz on 1 oz return under the loop; the open regime is DC to tens of kHz near precision analog.

[C] = [vp_floors.py](../../../tools/research/physics/vp_floors.py), [vp_rl_band.py](../../../tools/research/physics/vp_rl_band.py), [vp_edit_pricing.py](../../../tools/research/physics/vp_edit_pricing.py) (quasi-static, uncalibrated). Ideas VP1–VP30: [lens-vp ideas](../../ideas/physics-first/lens-vp.md).

## 1. The principles

Each principle, then its PCB reading:
- **V1 Thomson (DC).** I²R = min ∫R_s·|K|² over sheet currents K with the given sources. A trial K bounds R from above. *Current spreads to minimize loss; added copper never raises a two-terminal R.*
- **V2 Dirichlet (DC).** V²/R = min ∫|∇φ|²/R_s over φ fixed on the terminals. A trial φ bounds R from below. *Dual of V1.*
- **V3 Maxwell, minimum magnetic energy (ωL ≫ R).** ½LI² = min ½·IᵀL_p·I over KCL currents. *The return rides under the trace; coarse PEEC over-estimates HF L; added copper never raises it.*
- **V4 Stationary reaction (Rumsey).** Z is the *stationary* value of Iᵀ(R + jωL)I. *The transition is the spectrum of R·v = λ·L·v (eddy modes).*
- **V5 Electrostatics.** CV² = min ∫ε|∇φ|²; Q²/C = min ∫|D|²/ε. *C is bracketed; added copper never lowers a node's C; ε·A/h is a lower bound.*
- **V6 Rayleigh quotient.** ω1² = min of the energy ratio over fields vanishing at shorts. *More vias never lower the first cavity mode.*
- **V7 Tellegen.** Σ V_k·I_k = 0 for any KCL currents and KVL voltages on one graph. *∂Z_ab/∂z_k = I_k^a·I_k^b/(I_a·I_b): a self price is a current squared.*
- **V8 Poynting.** −dW/dt = ∮S·dA + P_diss. *Power flows in the dielectric; conductors guide, absorb or release it.*
- **V9 Least action + Rayleigh dissipation.** Euler–Lagrange for ½q̇ᵀLq̇ − ½qᵀPq, F = ½q̇ᵀRq̇. *A circuit is a lumped Lagrangian.*
- **V10 Composite and capacity bounds.** σ_eff ≤ σ(1−f) for any pattern; ≤ σ(1−f)/(1+f) for an isotropic one (Hashin–Shtrikman, HS). Capacity = exp(−minimum log energy). *Floors for perforated planes and via sets.*

**The gentle limit, variationally.** A schematic is the stationary point of a Lagrangian over lumped charges and loop currents (V9), exact when hidden field modes (eddy patterns, cavity modes, common-mode currents) relax much faster than the circuit or are damped, and energy matrices are block-diagonal between nets. Layout bends it: hidden modes fall in band, off-diagonal energy appears, energy leaves by retardation. Invisibility means hidden modes out of band or damped, and small interaction energies where they matter [I].

## 2. Layout as a bilevel problem

Outer: the designer's domain D (copper, parts, stackup). Inner: nature's u*(D) = argmin E(u; D).

- **A. Self-energy that copper lowers** (R, loop or pour L, spreading L, Σ P·T at given currents or heat; decoupling 1/C at given charge). Structure: min over D of min over the flux: ∫|J|²/(σ·ρ) is jointly convex in (J, ρ). Convex floors. Free gradients (envelope theorem: a pad's pose gradient is a Maxwell-stress force). Monotone.
- **A′. Self-energy that copper raises** (C of a dv/dt node at given voltage). Structure: min of affine terms: concave in ρ. Monotone; floor = mandatory copper only; free gradients.
- **B. Interaction** (aggressor–victim M or C; one load's drop; one part's ΔT). Structure: truly bilevel. One adjoint per objective; non-convex; adding copper can hurt.
- **C. Non-variational** (EMI mask, i.e. max over f; thresholds; corners). Structure: many inner solves. Sensitivities per binding frequency.

Class A needs one dominant energy in the band: PDN |Z| near an anti-resonance is class C (a decap raised |Z_AA| at 0/150 sites at 300 MHz, 150/150 at 1 GHz; [physics-core-v2](physics-core-v2.md)). Pours are class A: the adjoint is the state itself, and SIMP with p = 1 is convex, so its optimum floors every binary layout of that area. Non-convexity in pour synthesis comes from the p = 3 penalty, not the physics. Near-optimality is therefore certifiable for class A on a fixed raster; couplings and joint placement have no such certificate.

## 3. Derivations

- "Short and wide"; R·A = R_s·l² ([power-copper](power-copper.md)) (V1): N□ ≥ d²/A for any shape (D1).
- Topology optimization −14.5% (OP2) (V1): At most 15.8% was available on the 0.1 mm raster (D1).
- Inductance-only pour worse than a 50/50 mix ([copper-shape-synthesis](copper-shape-synthesis.md), L9) (V3): A penalty artifact (D1).
- DC- and HF-optimal pours coincide over a uniform plane (V1 ∝ V3): both are ∫c·|K|² (c = R_s or μ0·h); they differ only where h or R_s varies.
- Loop L ∝ perimeter near a plane (0.052–0.055 nH/mm) (V3): The energy sits under the copper: L = μ0·h·P/w.
- Via clusters: "outer size, not count" (PW32) (V10): Capacity (D3).
- Rayleigh's via-field formula "under-predicts" (V10): It is the HS bound (D3).
- Largest empty circle "±30%" (FE26) (V6): One-sided: f1 ≤ 0.766·c/(D·√εr). The fitted κ = 0.32–0.64 all lie below 0.766.
- Adjoint misses a slot 30× ([solver-ladder](solver-ladder.md#6-caching-and-incremental-re-extraction)) (V1): Polarization of the edit's shape (D4).
- f_x = R_s/(2π·μ0·h), "found four times" ([research-gaps](research-gaps.md)) (V3, V4): One of two distinct crossovers (D5).
- w* at Z0 = V/I (PW2) (V3, V5): Equipartition (D6).

**D1. Floors for copper of area A.** By Cauchy–Schwarz,

 P = R_s·∫\|K\|² ≥ R_s·(∫\|K\|)²/A ≥ R_s·W1²/A,

where W1 = min ∫\|K\| is the earth-mover distance between sources and sinks (Beckmann 1952); with one source, W1 = Σ I_k·d_k. [cross-domain-lessons](cross-domain-lessons.md) L2 applies it to trees; Cauchy–Schwarz makes it a floor for any shape.

A tighter floor makes conductance linear in a density ρ ∈ [0, 1], so P(ρ) = max_v [2fᵀv − vᵀK(ρ)v] is convex. For any trial potential v, P* ≥ (fᵀv)²/max_ρ vᵀK(ρ)v, a fractional knapsack.

On the [copper-shape-synthesis](copper-shape-synthesis.md) pour [C, 0.1 mm grid, 105 mm², 6 A]: Beckmann floor (156 µs) ≥ 1.527 mΩ; convex floor (dual gap 4×10⁻⁴) ≥ 1.761 mΩ; SIMP, binary, 1.789 mΩ (+1.6%); human trunk and branches 2.092 mΩ (+18.8%), so the human tree carries 14.5–15.8% avoidable loss (valid on this 0.1 mm raster only). "Copper everywhere" (0.677 mΩ) ignores the area budget and lies 2.6× below the convex floor.

- **Area sweep:** at 20–70% of free area, SIMP is 0.5–10% above the floor.
- **Slotted reference** (0.2 mm grid; convex inductance floor 0.524 nH). From a uniform p = 3 start vs a convex start: inductance only 0.613 nH, 2.40 mΩ vs 0.546 nH, 2.02 mΩ; a 50/50 mix 0.604 nH, 2.05 mΩ vs 0.562 nH, 1.91 mΩ.

**D2. Certified evaluation of a fixed geometry.** In 2-D, K = ∇ψ × n turns V1 into a Dirichlet problem for the stream function ψ with terminals and sides swapped. Conforming FEM on φ over-estimates conductance and on ψ resistance, so R_φ ≤ R ≤ R_ψ on any mesh (Prager–Synge).

A sharp 90° bend's corner excess is bracketed at 0.483–0.610 squares with 2 cells per width, 0.530–0.581 with 4 and 0.5571–0.5603 with 32 (exact 0.5587) [C].

Decisions are certified when intervals do not overlap ([lens-in](lens-in.md)).

**D3. Vias are a capacity problem.** The spreading inductance from a via set into a plane pair of spacing d, out to radius R, is (μ0·d/2π)·ln(R/cap), with cap the set's logarithmic capacity. Closed forms: r for one via, √(r·s) for two, (N·r·ρ^(N−1))^(1/N) for N on a circle, 0.590·s for a filled square.

Spreading L (pH), grid solves vs capacity [C]: 85/83.9, 70/69.5, 59/58.0, 61/60.2, 44/43.3, 41/41.2, 30/29.4, 43/42.5, 34/33.7.

Capacity grows with the set, so the convex hull gives a floor (4 vias at 2 mm: ≥ 40.1 pH vs 44 realized); vias inside the hull add almost nothing.

The same object recurs: Peaceman's sub-cell radius 0.198·Δx is e^(−γ)/(2√2), the capacity of one 5-point-grid node [I]; the stitching-lattice cut-off has the homogenized-capacity form 2π/(a²·ln(a/2πr)); the empty circle is a domain-monotonicity bound (V6).

Perforated planes:
- Rayleigh's (1+f)/(1−f) is the 2-D HS lower bound for isotropic hole patterns; 1/(1−f) bounds any pattern, and cuts along the flow attain it.
- Square lattices exceed HS by 4/15/40% at D/p = 0.8/0.9/0.95; a hexagonal lattice with the same via density stays within 5% [C].

**D4. Pricing an edit is a polarization problem.** Lenses CT and SY found this too. Cutting a small insulating hole B where the current density is K costs ΔP = R_s·KᵀM(B)K. A disc has M = 2·area, exactly the area-based estimate. An ellipse with semi-axis b across the flow and a along it has M = π·b·(a+b), so a slit across costs πℓ²/4, one along about 0, and an edge slit twice the interior value. The area estimate thus misses slits by about ℓ/(2w), or ℓ/w from an edge: 30 for the 6 × 0.2 mm slot of [solver-ladder](solver-ladder.md#6-caching-and-incremental-re-extraction).

On 16 edits [C], the area estimate gave 0.03–0.88× the exact change and the polarization estimate 0.78–0.89×. Polarizability grows with the set, so the inscribed ellipse under-prices a rectangle (the one-sided bias). CT adds the exact strip law; SY extends it to any objective.

**D5. The R–L crossover is a spectrum.** A thin sheet's eddy pattern of wavenumber k relaxes at λ(k) = 2R_s·\|k\|/μ0. This is Maxwell's receding image (2R_s/μ0 ≈ 780 m/s in 1 oz copper). Confining a return within ±ℓ needs \|k\| ≳ 1/ℓ, which forms above f ≈ R_s/(π·μ0·ℓ).

2-D PEEC with exact Galerkin kernels [C; 0.3 mm trace, 50 mm plane unless noted]:
- **Containment.** The half-containment frequency gives f50·ℓ = 56–70 Hz·m for ℓ ≥ 6h, matching R_s/(2π·μ0) = 62 Hz·m, but 80–84 Hz·m at ℓ = 3h; exactly, ℓ50 = 0.42–0.53·ℓ_m for h ≤ 0.1·ℓ_m [C, [rt_sheet_return](../../../tools/research/physics/rt_sheet_return.py)].
- **Away from the trace.** The current outside ±5 mm, |1 − F|, is 18% (h 0.1 mm) and 27% (1.6 mm) at 100 kHz, 3.4% and 20% at 500 kHz, 61–62% at 20 kHz. At 100 kHz most is in quadrature, which the in-band 1 − |F| (1.6%, 21%) hides, but a common-impedance victim sees it [C].
- **Spectrum.** A Foster modal model of (R, L) reproduces the direct solve exactly and puts 10/50/90% of the DC-to-HF inductance drop at 17/65/360 kHz for h = 0.1 mm on a 50 mm plane and 8.6/41/315 kHz on 100 mm (f_x = 622 kHz); an independent PEEC gives 10.7/60/490 kHz (50 mm), so band edges are uncertain by ±50% and width-dependent [C].

Two crossovers are distinct: the R/ωL corner of a fixed distribution, and the frequency at which the return narrows to its image width h (f_x). On 1 oz, ~12 kHz is only the onset of mirroring for a 5 mm loop; half-mirroring needs ~93 kHz ([red team](../../research/physics/redteam-corrections.md)). Lenses SY and LS reach the same length independently ([lens-ls](lens-ls.md)).

**D6. Width as equipartition.** Copper of length l switching I and V stores ½LI² + ½CV² per cycle, with LC = (l/v)². By AM–GM this is ≥ V·I·l/v, the Poynting energy in flight, with equality at Z0 = V/I (PW2's optimum; LS too). For 2 mm at 12 V, 10 A and 500 kHz it is 0.8 mW: the parts' C_oss and package L set the real floors.

**D7. Monotonicity has a scope.** Self quantities are monotone (R and HF L fall, node C rises with any copper); transfer quantities are not, so Rayleigh arguments for pours (XD122) cover self terms only: ∂R_ab,cd/∂g_k = −ΔV_k^ab·ΔV_k^cd (V7) changes sign with the alignment of the two fields.

On the human trunk-and-branch pour [C], a 1.5 mm bridge between branches cut total loss 1.0% and raised load C's drop 1%; on a 0.2 mm grid, B and C rose about 3%. Small, but the sign is wrong: "star versus plane" is a dispute about transfer terms (also lens CD, CD24).

## 4. Convergences and synergies

- **φ, ψ, adjoints and prices are one object.** In V1 the potential is the multiplier of current conservation (∂P/∂I_k = 2V_k), so "everything is a price" ([research-gaps](research-gaps.md)) is an identity; objects 1, 2, 4 and 5 of [cross-workstream-synthesis](cross-workstream-synthesis.md) are primal, dual, gradient and multiplier of one saddle point, and (φ, ψ) give certified error bars.
- **S7's "unified via theory" is capacity theory** (PW32, PW13, FE26, FE27, via fields; D3).
- **Cuts and holes are one formula** (OP38, OP41, XD2, SIM24, SIM25; D4).
- **Multi-load (XD62), multi-rail (OP4), DC+HF (OP5) and fixed-resistivity electro-thermal (OP11) pours are sums of compliances,** convex when relaxed: one pre-solve gives a joint floor and warm start.
- **OP6, XD56 and the floors are one formula:** P ≥ R_s·(Σ W1,n)²/A_total, so area shares go ∝ W1,n; at the Beckmann floor dP/dA = −P/A, an elasticity of −1.

## 5. Transfers

- Topology optimization (solve at p = 1, then penalize) → non-convex OP and JPR terms; floors for OP57.
- FEM error bounds (Prager–Synge) → SIM1's σ as certified intervals; SIM10 escalates only on overlap.
- Composite bounds (Voigt, HS) → XD108 homogenization; PW12 neck detection.
- Potential theory (capacity) → N8 via patterns, stitching, Peaceman cells.
- Power-module damping layers (Hartmann, Müsing and Kolar 2009) → hot-loop damping as a stackup choice (VP15).

## 6. What each conductor is doing, energetically

Per piece and band, one PEEC or sheet solve gives six numbers [I]: **guide** (Poynting flux along its gap), **store** (½·I_k·(L_p·I)_k and ½·q_k·φ_k), **dissipate** (I_k²·R_k, the Poynting flux into its surface), **radiate** (its share of the cell's dipole moment), **couple** (interaction energy with each victim) and **damp** (participation in each ringing mode's loss).

A budget's sensitivity to the piece is the energy density at its boundary: free for self terms, one adjoint for interactions. Lens CD builds the passport ([lens-cd](lens-cd.md)); VP supplies the energies.

## Use in haslam

Status at HEAD (2026-12-03): not built: no floor stage, primal–dual bracket, term-class tags or avoidable-loss report in `haslam/src/haslam/`; prototypes [vp_floors.py](../../../tools/research/physics/vp_floors.py), [vp_edit_pricing.py](../../../tools/research/physics/vp_edit_pricing.py), [vp_rl_band.py](../../../tools/research/physics/vp_rl_band.py), [val_floor_census.py](../../../tools/research/physics/val_floor_census.py).

1. Floor stage before optimization: certified floors per structure (Beckmann, convex relaxation, hull capacity, HS, empty circle) feed τ (DR17), pruning (JPR30), the stop rule (OP57), infeasibility certificates (DR41).
2. Tag every term A, A′, B or C: optimize A jointly and convexly first, continue into B, give C worst-frequency sensitivities. Every class-A F2 evaluator returns a primal–dual bracket as σ. Price edits by polarization tensors (with CT, SY).
3. Replace the single f_x with ℓ50(f) against victim distance; Foster eddy models for kHz returns.
4. Variational regression tests: coarse PEEC L ≥ fine; FEM R ≤ true; in RL extractions L(f) non-increasing, R(f) non-decreasing.
5. Report avoidable loss (R − floor)/R at three levels: shape (own zones), routing (other tracks movable), partition (zone fills negotiable). Pilot census of 4 real boards: shape-level loss near 0 (median 4%) except where thermal reliefs isolate pads (7–48%); partition held 107 of 135 mW ([validation-program](validation-program.md)).

## Open questions

- **Floors assume fixed terminals;** as parts move, Beckmann becomes a placement term.
- **The convex floor assumes variable-thickness copper;** minimum width and space raise the real floor (TM52).
- **D5 is 2-D;** the 3-D extension follows from the receding image [I]; verify with meshed-plane PEEC.
- **The damping film needs about 0.1 Ω/sq;** standard resistor foils start near 10 Ω/sq.

## Sources

- Classical results [S]: Maxwell, *Treatise* (1873) and Proc. R. Soc. 20 (1872, receding images); Pólya and Szegő, *Isoperimetric Inequalities* (1951); Beckmann, Econometrica 20 (1952); Hashin and Shtrikman, J. Appl. Phys. 33 (1962); Prager and Synge, Q. Appl. Math. 5 (1947); Penfield, Spence and Duinker, *Tellegen's Theorem* (1970); Rumsey, Phys. Rev. 94 (1954); Bendsøe and Sigmund (2003); Ammari and Kang (2007).
- Hartmann, Müsing and Kolar, J. Power Electron. 2009 ([record](https://graz.elsevierpure.com/de/publications/switching-transient-shaping-by-application-of-a-magnetically-coup)) [S]

See also: [README](README.md) · [cross-workstream-synthesis](cross-workstream-synthesis.md) · [research-gaps](research-gaps.md) · [lens-ct](lens-ct.md) · [lens-sy](lens-sy.md) · [lens-ls](lens-ls.md) · [lens-th](lens-th.md)
