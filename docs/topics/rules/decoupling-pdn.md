# Decoupling and PDN: mounting inductance, target impedance, flat profiles

Scope: decoupling (mounting inductance, values, myths), target impedance and flat profiles, plane cavities, MLCC/bead components, PDN workflow and rule IDs. Not here: trace/via current -> [power/high-current.md](power/high-current.md); return stitching -> [si-fundamentals.md](si-fundamentals.md#discontinuities-splits-slots-voids-reference-changes); estimator code -> [checkers-power.md](checkers-power.md).
Keys: decoupling, bypass, PDN, PDN screener, haslam.excite.pdn, Z(f), Z0, peak Q, mounting inductance, ESL, ESR, three capacitor values myth, anti-resonance, target impedance, Z_t, flat profile, 1.57 × Z_t, rogue wave, cavity mode, f₁₀, plane capacitance, DC bias, MLCC derating, ferrite bead, SimSurfing, K-SIM, PDN-01, PDN-12, vendor distance, datasheet distance, distance to inductance

## Decoupling and PDN rules
1. Mounting loop inductance (pads, vias, depth to plane pair) sets HF decoupling, not capacitor value: same-package 0.1 µF and 47 µF MLCCs have the same ESL. Implement "smallest closest" as "**lowest mounting inductance closest**", ranked with the [loop-inductance estimator](checkers-power.md) (package, pad-to-via distance, via length to the plane pair); alternate orientation in clusters.
   - Built so far (`haslam.circuit.roles.cap_class`, `CAP_CLASS = 'package'`): a non-polarized chip of 0805 or smaller counts as HF at any value, so a load's pin may be paired with it ([comprehension](../physics/comprehension.md) §3.3). Larger and through-hole bodies fall back to value (≤ 1 µF), and polarized bodies are never HF. Who owns a capacitor, and what a converter loop or bias pin takes, still goes by value, because there the charge it holds matters and humans lay out that way: the ownership eval holds at 74.67% (1,378 caps), and pin pairings rise from 289 to 295: the 6 new ones (4.7–10 µF 0402) sit 1.3–3.7 mm from their pin in the human layouts. `CAP_CLASS = 'value'` restores the old classes. Adding 0805 (2026-11) changes one pairing on those 112 boards: a 22 µF on an INA230 `Vbus` sense pin (a sense input read as a supply pin, a separate fault).
   - Basis [P]: Archambeault's connection-inductance table ([IEEE EMC Society Newsletter, 2009](https://forum.hsbne.org/uploads/default/original/2X/9/946bf58f4e03f86ead589fbf62e3db9c2a1a6ec0.pdf)) rises 0402 < 0603 < 0805 at every via depth (0.9 / 1.1 / 1.2 nH at 10 mil). It puts body ESL at 0.2–0.5 nH "depending on the size". Bogatin, Smith and Sandler (above) give a 10 µF and a 0.1 µF MLCC in one body "exactly the same high frequency impedance". 0805 costs 0.3 nH over 0402 at equal mounting, less than a 50 mil pad-to-via trace (+0.5 nH) or 10 mil more via depth; KYOCERA AVX measures 0.1 µF at 0.87 / 1.05 / 1.20 nH for 0603 / 0805 / 1206, within ±10 % across values ([Cain](https://kyocera-avx.com/docs/techinfo/CeramicCapacitors/parasitc.pdf)) [P]; AMD UG483 Table 2-5 makes its 4.7 µF 0805 the "PCB high-frequency" capacitor (ESL ≤ 0.5 nH) [P]. 1206 and larger stay with the value classes.
2. "Three values per pin" is a myth: equal-ESL values create anti-resonance peaks; damp with ESR or controlled-ESR bulk instead of adding decade values.
3. `Z_t = ΔV/I_transient` is necessary, not sufficient: transient share of the budget only, flat profile, peaks ≤1.57 × Z_t robust (≤3 × tolerated); watch for "rogue waves" from several high-Q peaks.
4. Pre-layout BOM checks: MLCC DC-bias derating; bead at ~20% of rated current; bead + cap resonance vs f_sw. Add beads only on explicit requirement, always with the resonance check.
5. No open-source PDN impedance tool was found, so haslam has its own lumped-RLC screener fed with geometry-derived mounting inductance, run on every placement: [below](#pdn-screener-haslamexcitepdn).

## Decoupling myths vs reality
- **Archambeault**, "PCB Power Decoupling Myths Debunked" (IEEE EMC chapter 2012, [slides](https://ewh.ieee.org/r3/enc/emcs/archive/2012-10-10b_DecouplingMyths.pdf)) [P]: "It's really the inductance that matters!"
  - Use the largest C the package allows.
  - The IC draws charge from between the planes; the caps replenish it.
  - Caps deliver charge better when spread out.
  - Caps placed near each other should alternate power/ground pins; the worst case is all pins the same way.
  - Deep plane pairs have higher effective inductance; avoid long thin power/ground structures.
  - With a thick (35 mil) dielectric, "Location does matter!"
- **Bogatin, Smith & Sandler**, "The Myth of Three Capacitor Values" ([SIJ 2020](https://www.signalintegrityjournal.com/articles/1589-the-myth-of-three-capacitor-values)) [P]:
  - MLCC ESL "will be independent of its capacitance value".
  - Three values with equal ESL create "two parallel resonance peaks".
  - A 47 µF electrolytic can have ~30 nH of ESL ("as much as": an upper bound; TDK B41858 gives 20 nH for 8–12.5 mm cans, Chemi-Con 4 nH for miniature radials, [component-priors](../../research/physics/component-priors.md)); a 0.1 µF disc ~7 nH.
  - The series-RLC model holds "when the mounting inductance is larger than about 1 nH".
  - Place MLCCs early so they get low mounting inductance.
- **Conventional rule, still taught:** ADI MT-101 ([PDF](https://www.analog.com/media/en/training-seminars/tutorials/MT-101.pdf)) [P]: a 10–100 µF electrolytic "no more than 2 in." away, plus 0.01–0.1 µF as close as possible. VR: CONTESTED against Bogatin/Archambeault.
- **Location** ([Altium](https://resources.altium.com/p/when-does-decoupling-capacitor-location-matter-pcb)) [S]: mounting inductance is location-independent; spreading inductance is not. Location matters less on tight-plane boards and matters on 2-layer boards without planes.
- **Jim Williams AN47** ([MIT mirror](https://www.mit.edu/~6.331/an47fa.pdf)) [P]: bypassing is "by far the most common error"; "the right (wrong) combination of supply line parasitics and paralleled dissimilar capacitors can produce a resonant, ringing response".
- **LearnEMC** [P]: with power and ground planes, "no traces should be used to connect to power or ground"; use a via adjacent to the pad. Hubing calls "decoupling caps on both sides of a plane gap" not-so-good: "Don't gap the ground plane!"

## Mounting-inductance data
- **Axotron** ([blog](https://axotron.se/blog/inductance-of-some-decoupling-layouts/)) [S], VR VERIFIED. Setup: 8-layer board, P–G 75 µm, top-to-plane ~300 µm, bottom ~1200 µm.

  | Layout | Top side | Bottom side |
  |---|---|---|
  | 0402, 0.8 mm tracks to vias | 0.63 nH | 1.35 nH |
  | 0402 via-in-pad | 0.44 nH | 1.04 nH |
  | 0306 via-in-pad | 0.29 nH | 0.70 nH |

  - Overplated via-in-pad gives a further 15–30%.
  - Via-in-pad costs fill/plate and can thieve solder ([USPTO 7312402](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/7312402)).
- **Archambeault depth table** (VR addition) [P], 0402:
  - 10 mil pad-to-via: 0.9 nH at 10 mil depth to the planes, 3.2 nH at 100 mil.
  - 50 mil pad-to-via: 1.4 → 4.6 nH over the same depths.
  - Spreading on a 10" wide plane: cap 10" from the IC = 545 pH, 1" = 154 pH. Narrow planes raise L sharply.

## Target impedance and beyond
- Z_t = ΔV/I_transient. Example: 1 V × 5% / 10 A = **5 mΩ**.
- Bands: the VRM covers up to ~100 kHz, board caps the middle, package/die ≳50 MHz. Board mounting inductance sets a floor ([ICD](https://www.icd.com.au/articles/TargetZ_Design007-Feb2018.pdf); [MPS](https://media.monolithicpower.com/mps_cms_document/a/i/aip_meeting-the-impedance-mask_strategies-for-pdn-design-and-optimization_r1.0.pdf); [Altium PDN guide](https://files.resources.altium.com/sites/default/files/2022-02/PDN%20Simulation%20and%20Analysis%20Guide.pdf)) [S].
- **"Target Impedance Is Not Enough"** (Smith, Sandler & Bogatin; [SIJ 2019](https://www.signalintegrityjournal.com/articles/1083-target-impedance-is-not-enough)) [P]:
  - The budget also covers VRM ripple, DC regulation, IR drop and crosstalk; Z_t gets only the transient share.
  - A flat profile below Z_t is "the basic criterion for a 'robust' PDN".
  - Each peak is a parallel RLC (f, Z_peak, Z₀, Q). With t_r <3.5 ns and resonance <100 MHz, noise is governed by Z₀, so Z₀ ≤ Z_t.
  - A square wave at resonance drives 0.64·Q × the step noise after ~Q cycles → **peak ≤ 1.57 × Z_t**. "Many successfully deployed products have a peak height as large as 3× the target impedance."
  - Several high-Q peaks excited in sequence can build a "rogue wave".
- **Other approaches:**
  - Keysight [S]: flat impedance across the band.
  - Witcher & Sandler, DesignCon 2023 [S]: add flatness metrics (Q, group delay, NISM).
  - Sandler [S]: bulk C = L/R².
  - Novak et al. [S] compared synthesis methods; a related patent uses ESR-controlled banks with ESR ≤ Z_t and N = ESR/Z_t(f) ([DC06](http://electrical-integrity.com/Paper_download_files/DC06_TF-MP3_SUN.pdf); [USPTO 6571184](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/6571184)).
- **Plane cavities:**
  - f_mn = (c₀/2√εr)·√((m/a)² + (n/b)²); f₁₀ ≈ 150/(a[mm]·√εr) GHz ≈ **720 MHz** for 100 mm FR-4 (εr 4.3).
  - Vias through hot spots couple noise; stitching and decoupling lower Q ([rftools](https://rftools.io/blog/pdn-impedance-analyzer)) [S].
  - Plane capacitance ≈ 38 pF/cm² at d = 0.1 mm, εr 4.3 [I]. Ott: plane capacitance is insufficient below ~500 MHz [P].
- **Tools:** Murata SimSurfing and KEMET K-SIM give DC-bias, temperature and frequency models with SPICE/S2P export. Both are vendor-locked [S].

## MLCC and ferrite-bead components
- **MLCC DC bias** [S], not re-verified:
  - 0402/0603 X7R at 50–60% of rated V loses 30–50%; 1206/1210 lose 10–20%.
  - A 10 µF 6.3 V 0402 X5R ≈ 1.5 µF at 5 V.
  - Use the part's vendor DC-bias curve (SimSurfing, K-SIM); 50% voltage derating is only a starting point. Delivered C can be 30–70% below nominal ([Octopart](https://octopart.com/pulse/p/breaking-down-mlcc-surprises); [Ultra Librarian](https://www.ultralibrarian.com/2026/03/05/mlcc-capacitor-selection-ulc)).
- **Ferrite beads** (ADI, [Analog Dialogue 50-02](https://www.analog.com/media/en/analog-dialogue/volume-50/number-1/articles/ferrite-beads-demystified.pdf)) [P], VERIFIED:
  - Use at ~20% of rated DC current (the rating is a temperature limit). At 50%, L drops by up to 90% (TDK MPZ1608S101A: 100 Ω → 10 Ω at 100 MHz).
  - Bead + 10 nF resonated at ~2.5 MHz: **+10 dB** at a 2.4 MHz ripple.
  - Damping on the ADP5071 example: (A) series 10 Ω in the cap path, which degrades HF bypass; (B) 10 Ω across the bead; (C) C_DAMP 1 µF + R_DAMP 2 Ω.
  - Weir ([slides](https://emcfastpass.com/wp-content/uploads/2017/04/PDN_Ferrite_Beads.pdf)) [P]: above 30–40% of rated current, L drops 50%+.
  - MT-101: 0.1 µF + 1 nH resonates at 16 MHz; damp with ~10 Ω in the line or a bead (resistive above 100 kHz).
- **Trace and via current** -> [power/high-current.md](power/high-current.md#trace-width).
- **Return stitching** (GND via distance at reference changes, stitching caps at split crossings) -> [si-fundamentals.md](si-fundamentals.md#discontinuities-splits-slots-voids-reference-changes).

## PDN workflow
RPA §17 [I]. Each step is code, not LLM judgement:
1. **Rails** from BOM and datasheets: V, ΔV, I_transient (or I_max × activity), band. Z_t = fraction·ΔV/I.
2. **Model:**
   - VRM = R + L above its bandwidth;
   - MLCCs with bias-derated C, ESR and ESL;
   - mounting L from geometry (tables above);
   - plane C = εA/d plus spreading L.
3. **Check:** |Z| ≤ Z_t across the band; each peak ≤1.57 × Z_t ("robust") or ≤3 × (tolerated), reported as an S2 warning with the margin to both (PDN-09), not a reject; report Q per peak; warn if ≥2 peaks have Q > ~2.
4. **Fix:** same-value caps (lower ESL), ESR-chosen values, or a controlled-ESR bulk cap (C ≈ L/R²). Never pile on decade values.
5. **Cavity modes:** compute f₁₀/f₀₁ from the outline; flag clock harmonics or edges within ±10% of a mode; stitch and decouple at mode maxima (edges, corners).

## PDN screener (`haslam.excite.pdn`)
Report-only: it changes no placement or routing, so it needs no A/B. Runs in `haslam place` (report `pdn`, decap loops from the place terms at the final poses) and in `haslam.route.critical_cli physics` (`_pdn`, the routed recheck's loops).
- **Circuit:** `haslam.excite.models`' board circuit, not a copy. Capacitors keep their bias-derated C, ESR and ESL (PDN-05). Regulator outputs and port supplies stay R + L stand-ins; a rail with neither gets a stated 50 mΩ + 0.2 µH regulator. The loads' supply-pin package and die come out, since the PDN is judged at the pins.
- **Mounting:** each capacitor's series L is max(ESL, its decap loop), because the loop already crosses the body. With no loop it is ESL + 1 nH. AMD UG933 gives 0.3–4 nH for pads, vias and traces.
- **Planes:** facing rail and ground zones add εA/d. Cavity modes come from the overlap's extent.
- **Band:** 100 kHz–100 MHz. UG933 checks decoupling "from 100 KHz to 100 MHz", and the VRM holds the rail "from DC to a few hundred kHz". The upper end is `decap_budget`'s package handover.
- **Target:** Z_t = 5 % × V / I. I is the loads' `ic_current_prior` (by pin count), split over each IC's supply pins as `decap_budget` splits it. Regulators are not loads.
- **Findings:**
  - `pdn_impedance_over_target`: the worst |Z|/Z_t, marked peak, inductive or capacitive, with a fix: a damping ESR ≈ Z_t, the L the rail needs, or the bulk C it needs. Over 1 it is info. It warns only when it stays over 3 (the "tolerated" peak) under three changes to the supply stand-in: halved, doubled, and damped (Z_t in series with its L, as a pass device damps a real regulator). The rail must also have a capacitor, and the worst point must be a peak or a bulk shortfall. The inductive top of the band stays info, because the decap place term's budget (`decap_budget`) already prices it. It never blocks, because the current is a guess. Only ICs are loads.
  - Each rail's `finding` is one of `within_target`, `no_capacitor`, `supply_stand_in` or `board`. `supply_stand_in` means over target, but within 1.57× Z_t once the supply is damped. That finding is made by the regulator stand-in's lossless L, so it stays in the report and is not a hazard. The other two over-target classes are hazards.
  - Peak Q = Z_peak/Z0. Z0 = 2/(ω₀·dB/dω), with B = Im(1/Z), is the equivalent tank's √(L/C).
  - `pdn_rogue_wave_risk`: ≥ 2 peaks with Q > 2 above Z_t/2.
  - `pdn_cavity_mode_clock`: f₁₀, f₀₁ or f₁₁ within ±10 % of a stated clock's harmonic 1, 3, 5 or 7.
- **Validation** (`tools/research/physics/pdn_validate.py`; `haslam/tests/test_excite_pdn.py`):
  - Novak's 100 µF ∥ 1 µF ([Quiet Power 2010](https://iconnect007.com/article/39561/quiet-power-calculating-basic-resonances-in-the-pdn/39564/design)): 0.0794 Ω at 2.87 MHz, against the published "0.08 Ohms" near 3 MHz.
  - The UG583 0.01 µF example: 53.1 and 38.6 MHz, against 53 and 38.
  - A parallel RLC's Q is exact.
  - ngspice AC on real rails agrees to a median of 5e-5.
  - On human boards: [pdn-screener](../../research/physics/pdn-screener.md).
- **Limits:** one node per rail, so a far capacitor counts fully toward every load. Zone outlines are used, not fills. The current is a prior; no datasheet input exists yet.

## Vendor distance as an inductance budget (offline study, not adopted)
- **Idea:** where a datasheet gives a capacitor-to-pin distance and no current, take the inductance L_d of that distance as the loop budget. **Test:** on parts that state both, does L_d track the target the current gives, L_t = 5 % V / (I 2π 100 MHz) (`priors.decap_budget`, one power pin)?
- **Data:** 18 datasheet families, found by a text search of about 2,700 datasheet texts (reprints counted once); table and script: `tools/research/layout-data/vendor_distance.py`. No datasheet stated the height to the plane, so one common height was used.
- **Rule, set before any current was read:** keep it at Spearman ρ ≥ 0.5 with p < 0.05 and a median L_d/L_t equal within 3x across classes.

| Rows | n | ρ | one-sided p | median L_d/L_t (0.2 mm to the plane) |
|---|---|---|---|---|
| all | 18 | 0.42 | 0.04 | 0.85 (0.0002 to 3.7) |
| LDO inputs | 4 | none: all say 10 mm, for 150 to 500 mA | | 1.5 |
| converters, gate driver | 3 | 0.87 | 0.33 | 1.1 |
| signal ICs | 11 | 0.43 | 0.09 | 0.004 |

- **Dropped:** both parts of the rule fail. Many distances are vendor boilerplate: 2 mm for parts from 0.17 mA to 2 A.
- **Post hoc, so a lead and not evidence:** on the 11 parts whose *load* current is stated, ρ = 0.85 and L_d/L_t is 0.6 to 3.7. The other 7 state only a quiescent supply current, which understates the transient, so the test says little about them; they are the parts the idea was for. A fair retest needs measured transient currents of signal ICs, or a second set of power parts.

## PDN rule IDs
RPA §2, §17 [I].

| ID | Rule | Numeric | Check | Sev |
|---|---|---|---|---|
| PDN-01 | Local HF cap per power pin, vias at the pads on the IC side | ≤2–3 mm; via-to-pad ≤0.5 mm; ≥1 via per pad (heuristic) | Nearest same-net-pair cap distance; via count and distance | S2 |
| PDN-02 | Order by mounting L; bulk anywhere local | Bulk within ~10–20 mm | Lowest estimated mounting L closest (package, pad-to-via distance, via depth) | S3 |
| PDN-03 | Tight power/ground plane pair | ~38 pF/cm² at 0.1 mm | Stack-up adjacency and thickness | S3 |
| PDN-04 | Cap count/values from the Z_t profile, not "0.1 µF per pin" | Z_t = ΔV/ΔI | Derated admittance sum vs Z_t | S3 |
| PDN-05 | Derate MLCCs at DC bias | Vendor bias curve; 50% voltage derating as a start | BOM: derated C from the part's bias curve (fallback: `haslam.excite.models.mlcc_bias_factor`, field proxy V·√(C/body volume), fitted to vendor points; [component-priors](../../research/physics/component-priors.md)) | S2 |
| PDN-06 | Bead only where needed; I_DC ≤20% rated; f_res = 1/(2π√(L·C)) well below f_sw. An undamped LC has gain ≥1 at every f_sw < √2·f_res, so RPA's "not within ±50%" window passes amplifying filters (f_res = 1.6·f_sw gives +4 dB) [I] | — | BOM + datasheet L; computed attenuation at f_sw and its harmonics; Q or damping | S2 |
| PDN-08 | No plane cuts under referenced signals; stitch at layer changes | ≥1–2 GND vias near each reference-changing via | Nearest-GND-via distance; zone-void crossings | S2 |
| PDN-09 | Peak ≤1.57 × Z_t (robust) / ≤3 × (risk) | — | RLC sweep (`haslam.excite.pdn`) | S2 |
| PDN-10 | Flat profile, controlled-ESR damping | Q ≲ 1–2 | Q per peak (`haslam.excite.pdn`) | S3 |
| PDN-11 | Cavity mode vs clock/edge spectrum | f₁₀ formula | Zone overlap + the brief's clocks (`haslam.excite.pdn`) | S3 |
| PDN-12 | Plane pairs high in the stack, thin, no long thin necks | — | Stack-up position; neck width/length | S3 |

## Open questions
- **"Smallest closest":** MT-101 (2009) vs Bogatin (2020) and Archambeault (2012). Default to mounting L; context switch for legacy designs.
- **No authoritative cap-to-pin maximum distance exists.** The mm values are heuristics; prefer the inductance estimate.
- **Not read in full:** Keysight and Novak. MLCC derating figures are secondary.
- **Transient share of the tolerance:** no source gives a universal fraction. AMD UG863 gives ±2 % of a ±3 % rail to the transient; Intel's PDN tool examples use 5 % at 50 % dynamic current. haslam uses 5 % of the full current prior.

## Sources
- [rules_power_rf_analog_dfm.md § 2, § 17, § 19](../../../research_notes/LLM%20driven%20PCB%20placement%20and%20routing/rules_power_rf_analog_dfm.md); [verification_rules.md § 1B, § 2](../../../research_notes/LLM%20driven%20PCB%20placement%20and%20routing/verification_rules.md)

See also: [checkers-power.md](checkers-power.md), [power/high-current.md](power/high-current.md), [power/class-d-audio.md](power/class-d-audio.md), [analog-mixed-signal.md](analog-mixed-signal.md)
