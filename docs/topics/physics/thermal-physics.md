# Thermal and electro-thermal physics of the board

Scope: the board as a 2-D fin (G_s, λ), heat-transfer coefficients, TI thermal rules decompressed, IPC-2221/2152 vs a thermal network, TCR feedback, heatsinks and standoffs, pulsed loads, placement scoring by superposition, temperature-sensitive victims. Not here: dissipation, noise, electro-thermal stability theory -> [lens-th](lens-th.md); copper current physics -> [power-copper](power-copper.md).
Keys: fin, sheet conductance G_s = Σ k·t, spreading length λ = √(G_s/h_total), K₀ kernel, heat-transfer coefficient h, natural convection, radiation, emissivity, 15.3 cm²/W, 261 K/W via, thermal via fill, copper weight, cuts across heat flow, IPC-2221, IPC-2152, line conductance, TCR fixed point, fusing 254 K, TIM, metal standoff, diffusion length √(αt), image lattice kernel, superposition, Arrhenius electrolytic, 32 kHz crystal ppm/K², voltage reference stress, thermocouple error, Seebeck, isotherm alignment

**Results**
- A board is a 2-D fin with spreading length λ (table below). Below ~2λ a board is nearly isothermal plus local peaks: spacing hot parts lowers the mean rise little (total power / total area sets the floor), still moves a neighbour's peak 10–20% (E5) and matters for fatigue, current hogging, plumes ([lens-th](lens-th.md)) [C]. Express every thermal spacing in units of λ (per region, from stackup and local copper fraction); below ~2λ stop spreading hot parts for the mean rise (still price neighbour peaks; current-hogging parts want proximity); maximise connected copper, edge exposure and metal-standoff paths; use moats to protect victims.
- Vias matter only when heat must change layers; a cut across the heat flow costs 20–30× the same cut along it in our model [C]; TI measured 5.5 against 1.5 K, about 4× [P].
- Placement scoring by superposition is exact and cheap once edge images are added (within ~3% of a full solve with one image ring, ~2% with six) [C].
- Electro-thermal and precision effects (TCR fusing, Seebeck offsets in gradients, electrolytic life, crystal drift) drive layout near sensitive parts; numbers in the victims section.

[C] scripts: [tm_board_thermal_fv.py](../../../tools/research/physics/tm_board_thermal_fv.py) (multi-layer finite-volume (FV) solver with via barrels and h on both faces; defaults k_Cu 390, FR-4 k_xy 0.8, k_z 0.3 W/mK, 1.6 mm board, h = 10 W/m²K per side), [tm_thermal_analytic.py](../../../tools/research/physics/tm_thermal_analytic.py), [tm_solder_reflow.py](../../../tools/research/physics/tm_solder_reflow.py). Record h assumptions explicitly in the IR `heat_path` (orientation, enclosure, airflow, mask vs bare emissivity): they move results ±40% ([physics-ir](physics-ir.md)).

## The board as a fin

Steady state is G_s∇²T = h_total·T − q, where h_total is both faces. A point source in an infinite sheet gives T(r) = P/(2πG_s)·K₀(r/λ). That is ln-like inside λ and exponential beyond it. The FV solver matches K₀ within 4% at 5–40 mm when the layers are thermally tied. Two unstitched 1 oz layers read 1.35× K₀ at 3 mm, 1.23× at 5, 1.11× at 10 and equal beyond 19, and the source's own rise is 1.5× (3× with 20% top copper), so K₀ holds from about 10 mm or where vias stitch the layers [C].

| Stackup (1.6 mm) | G_s (mW/K) | λ, still air (h_tot 20) | λ, forced air (h_tot 60) | K per W per e-fold |
|---|---|---|---|---|
| bare FR-4 | 1.3 | 8 mm | 5 mm | 124 |
| 2L 1 oz both sides | 28 | 38 mm | 22 mm | 5.6 |
| 2L 2 oz | 56 | 53 mm | 30 mm | 2.9 |
| 4L 1/0.5/0.5/1 oz planes | 42 | 46 mm | 27 mm | 3.8 |
| 6L all 1 oz | 83 | 64 mm | 37 mm | 1.9 |

[C], [tm_thermal_analytic.py](../../../tools/research/physics/tm_thermal_analytic.py) §C. [rule-genealogy-power-analog-thermal](rule-genealogy-power-analog-thermal.md) quotes 21–29 mm for one 1 oz layer; ours counts both layers and FR-4.

**Rise at distance d from a 1 W, 3×3 mm source** on a 10×10 cm board with full planes [C, E5]:

| Board | d = 0 | 5 mm | 10 mm | 20 mm | 30 mm | 45 mm |
|---|---|---|---|---|---|---|
| 2L 1 oz | 25.8 K | 14.4 | 10.2 | 6.7 | 5.1 | 4.2 |
| 4L planes | 20.3 | 11.8 | 8.8 | 6.2 | 5.1 | 4.4 |

At 10 mm a neighbour sees 40% of the source's own rise. The ~4–5 K floor is P/(2hA_board).

## Heat-transfer coefficients

[C], [tm_thermal_analytic.py](../../../tools/research/physics/tm_thermal_analytic.py) §B, H. These are laminar natural-convection correlations for a 50 mm plate in 25 °C air, plus linearised radiation 4εσT³.

| ΔT | Vertical convection | Facing up | Facing down | Radiation, ε 0.9 (mask) | Radiation, ε 0.05 (bare/ENIG) |
|---|---|---|---|---|---|
| 10 K | 5.3 | 5.0 | 2.2 | 5.7 | 0.3 |
| 40 K | 7.6 | 7.0 | 3.1 | 6.6 | 0.4 |

- **Still-air totals are 10–15 W/m²K per side.** TI's h = 10 is a fair still-air value. A board's downward face is about half as effective.
- **Radiation is roughly half the cooling in still air.** Solder mask emits at ε ≈ 0.9–0.95; bare copper and ENIG at 0.03–0.1 ([vendor guide](https://www.allpcb.com/allelectrohub/ir-temperature-sensors-for-non-contact-pcb-testing-a-practical-guide) [S]). Stripping mask off a spreader "for cooling" loses about 40% of its h, so keep mask on spreaders [C].
- **Forced air at 1–2 m/s gives h ≈ 20–50** (λ/√3).

## Decompressing the TI thermal rules

| Rule (values and sources: [thermal.md](../rules/thermal.md)) | Physics | Our check | Verdict |
|---|---|---|---|
| ≥15.3 cm²/W two-sided copper for 40 K | Isothermal plate: A = 1/(2hΔT) = 12.5 cm² at h = 10; TI subtracts θ_JC ≈ 7 K/W from the 40 K, hence 15.3 [I] ([thermal](../rules/thermal.md#ti-snva419c-rules)) | FV, 1 W in a 3×3 mm EP, stitched pours: 40 K at 12.1 cm² (35 mm square) [C, E1] | Physics. Valid while the pour side is < λ. Beyond ~2λ extra area does nothing; at 64 cm² the rise is still 27.6 K |
| 261 °C/W per 12 mil via | R = L/(k·π·t_p·(d−t_p)): 1.6 mm, 0.305 mm, 17.5 µm → 260 K/W [C] | 0.3 mm drill with 25 µm (IPC class 3; class 2 is 20 µm) → 190 K/W, or 160 if 0.3 mm is the finished hole; one L1→L2 hop in 0.2 mm → 24 K/W [C] | Physics. Use the real plating and path length, and say whether d is drill or finished hole (`barrel_area` takes the finished hole; up to 14%) |
| "As many vias as fit" | Vias in parallel with spreading and the FR-4 column (a 1×1 mm FR-4 cell is 5333 K/W) | Top pour attached: 0→9 vias, 41.9 → 36.4 K. EP-only top copper: 126 → 97 (1 via) → 53 K (9 vias) [C, E2] | Physics, but conditional. Vias pay only when the heat must change layer |
| 1 / 2 / 4 oz by dissipation | λ ∝ √t, near-field slope ∝ 1/t | 0.5 → 1 → 2 → 4 oz: 49.8 → 35.6 → 27.6 → 23.3 K (40×40 mm pour) [C, E3]; TI: −25% for 1 → 2 oz [P] | Physics, with diminishing returns once λ exceeds the pour |
| No cuts across heat flow | Directional resistance in the flux field | 20 × 0.5 mm cut at 5 mm: across the flow +0.87 K (top layer), +1.61 K (both layers); along the flow +0.04 to +0.06 K [C, E4]; TI +5.5 vs +1.5 K [P] | Physics. Score cuts by flux·normal (TM5) |
| SLVA959 5.73 °C/W per via | Would need 0.72 mm² of copper, a 0.95 mm solid rod | [C] §A | Error, as flagged in [motor-drivers](../rules/power/motor-drivers.md) |

TI's "500 °C·cm²/W" is 1/(2h) at h = 10. Replace fixed rules with conditional physics: via counts by ∂T/∂N_via; copper weight by ∂T/∂oz against the fab spacing penalty (47 µm + 1.65·t, [hv-and-manufacturing-physics](hv-and-manufacturing-physics.md)); cuts by a flux-direction penalty instead of "no cuts".

**Fills** [C, §A]:
- 0.3 mm, 25 µm, 1.6 mm via, epoxy-filled: 190 K/W, no gain.
- Conductive paste: 185 K/W.
- Solder-filled: 144 K/W.
- Copper-filled: 58 K/W, a 3.3× gain.
- The "6–8× better filled vias" claim ([thermal.md](../rules/thermal.md) [S]) holds only against thinner plating.

## IPC-2221/2152 as a thermal model vs a thermal network

**Where the charts come from.**
- IPC-2221's I = k·ΔT^0.44·A^0.725 descends from 1956 National Bureau of Standards (NBS) curves, which were "tentative" and poorly controlled ([PCD&F](https://pcdandf.com/pcdesign/index.php/2009-archive-articles/5731-determining-current-carrying-capacity) [S]).
- IPC-2152 re-measured traces on a 14 × 7 × 0.07 in polyimide board with no planes, then added correction factors ([Olson](https://blog.mbedded.ninja/pdfs/JackOlson-HowTo2152.pdf) [S]).

**Both charts are the same physics, fitted to one test geometry.** The trace makes heat I²ρ(1+αΔT)/(w·t) per metre. It sheds heat through a line conductance G′, which is set by the fin around it and by any plane under it.

**A line-source model reproduces IPC-2221 within 2× from first principles** [C, §D]. Widths for a 10 K rise on external 1 oz:

| Current | IPC-2221 | Bare board | Plane 0.2 mm below |
|---|---|---|---|
| 1 A | 0.30 mm | 0.16 mm | 0.11 mm |
| 2 A | 0.79 mm | 0.62 mm | 0.37 mm |
| 5 A | 2.78 mm | 3.32 mm | 1.58 mm |

Consequences:
- **A plane under the trace roughly halves the rise.** IPC-2152 found the same [S].
- **Neighbouring heat adds linearly,** which no chart captures.
- **Exponents:** narrow traces I ∝ ΔT^0.5·A^0.5; wide ones I ∝ A·t^−0.5. The 0.44 exponent absorbs the TCR.
- **So use a network:** per-net line conductance from stackup and planes, plus superposed part heat, plus the TCR fixed point. The charts are a fallback, and neither is always the conservative one: for an external 1 oz trace the IPC-2221 rise is above the IPC-2152 fit at narrow widths (0.25 mm, 1 A: 13.5 vs 11.3 K) and half of it at wide ones (5 mm, 8 A: 11.0 vs 23.0 K) ([anchors-2611](../../research/physics/anchors-2611.md)). A 2-D FV of the lone trace (h 10 per side, no TCR) gives 8.4 and 17.0 K: IPC-2221 is 1.3–1.8× high to 0.5 mm, equal at 1 mm, 0.65–0.75× from 2.5 mm; IPC-2221's internal constant reads an inner track's rise 5–11× high to 1 mm and about 3× from 2.5 mm without a plane, about twice that with one [C, [inner_track_heat.py](../../../tools/research/physics/inner_track_heat.py); widths: [high-current](../rules/power/high-current.md#inner-layer-track-width)]. So haslam reads outer tracks by IPC-2221 and inner ones by IPC-2152's inner fit ([high-current](../rules/power/high-current.md#trace-width)). Log which one bound.
- **How `heat.track` applies the chart** (`haslam.excite.dc.track_currents`): current is the DC flux through a grid line across the track, exact for a raster staircase at any angle or offset. The width is the track's, or its net's copper across it (board geometry). Cells counted along a perpendicular gave 0.7–2× the current, so the rise moved up to 3× when a route merely shifted [C].

**Against published measurements** (audit, 2026-12-24; `haslam.em.thermal`, h = 10 per side, nothing fitted) [C]. Computed before #337, whose heat solve gives narrow copper its own width and conducts only within a net; not repeated since:

| Data | Model vs data |
|---|---|
| TI SLVAE85A, θ_JA on 5 layouts (76 mm, 4 layers) | order right 5 of 5 in both packages; absolute −23…+9% (WSON), −39…+17% (TO-252) |
| IPC-2152 fit, lone 1 oz trace, no plane | 20–36% low |
| TI TL1963A, 50 × 50 mm board | 27–56% high |

So the model ranks layouts; it supports no junction-temperature limit. A plane 0.2 mm below cuts the modelled trace rise 2.5–2.7× (not measured by us). Since #337 copper conducts only within a net (`Mesh.bars`): touching cells of two nets no longer conduct as one sheet, which read a tab with 0.15 mm antipads 12 % low at 0.25 mm pitch ([field-solver-accuracy](../../research/physics/field-solver-accuracy.md) §5).

**TCR feedback** [C, §E]. At constant current, ΔT = ΔT₀/(1 − αΔT₀) with α = 0.00393/K.
- A constant-R estimate of 40 K becomes 47.5 K; 100 K becomes 165 K.
- No steady state exists above ΔT₀ = 254 K. That is the clean physics behind fusing.
- IR drop at 40 K above ambient is 16% higher than the 20 °C value most calculators print.
- **Built** in the evaluator's heat band (`haslam.excite.heat.tcr_solve`): each cell's copper heat scales by 1 + α(T_amb + ΔT − 20 °C) on the board's own conduction network (`etc_solve`). The loop gain is bounded independently of the starting temperatures: a Rayleigh quotient above 1 (a lower bound) certifies runaway, the block hazard `thermal_runaway_copper`; a weighted infinity norm below 1 (an upper bound) certifies a steady state, solved directly on the shifted network and accepted when its error bound is under 0.1 K. A corner neither certifies leaves the thermal observations and the DC band's TCR factor uncomputed (the evaluation is incomplete). The DC band's copper loss and drops take the same factor. Conduction, cooling, sinks and sources cover only the board's substrate (Edge.Cuts outline less its cut-outs and unplated drills, at the mesh pitch), not the whole field window. Effect on real boards: [field-solver-accuracy](../../research/physics/field-solver-accuracy.md).

## Heatsinks, interfaces and alternative paths

[C, §H]:

| Path | R |
|---|---|
| TIM pad 0.5 mm, k 3, 10×10 mm | 1.7 K/W |
| Grease 50 µm | 0.17 K/W |
| Insulating pad under a TO-220 tab | ~1.9 K/W |
| FR-4 1.6 mm under 1 cm² with no vias | 53 K/W |
| Brass M3 standoff (10 mm) to a metal chassis, including spreading into a 6 mm plated screw pad on 2L 1 oz and contacts | ~22 K/W |

- **A metal standoff is a heat sink,** worth about 23 cm² of two-sided board at h = 10. Put hot parts near it.
- **Package tops are poor paths.** θ_JT of plastic packages is 50–200 °C/W, so heat-sink EP parts from the board bottom ([thermal.md](../rules/thermal.md) [P]).
- **A floating heatsink is a capacitively coupled antenna.** Ground it deliberately; see [emc-placement](../rules/emc-placement.md).

## Pulsed loads: diffusion length, not area

Diffusion length is √(αt) [C, §I]:

| Time | Copper | FR-4 (through-plane) |
|---|---|---|
| 1 ms | 0.34 mm | 0.01 mm |
| 0.1 s | 3.4 mm | 0.12 mm |
| 1 s | 10.6 mm | 0.38 mm |
| 10 s | 34 mm | 1.2 mm |

For a pulse shorter than about 1 s, only copper within a few mm of the source and above the first dielectric stores the heat. Local copper mass (thicker copper, a copper coin, a local pour on the same layer) beats spreading area. Board area acts only on 10–100 s time scales.

## Placement scoring by superposition

Test case: four sources (1.0, 0.5, 0.8 and 0.3 W) on a 60×40 mm 2-layer board with planes [C, E6]:

| Source | Exact FV | Kernel only | Kernel + 1 ring of images | Kernel + 6 rings |
|---|---|---|---|---|
| 1.0 W at (10,10) mm | 79.3 K | 36.0 | 77.5 | 80.1 |
| 0.5 W at (30,20) mm | 63.8 | 25.1 | 61.9 | 64.9 |
| 0.3 W at (45,8) mm | 58.9 | 18.0 | 57.1 | 60.0 |

- **Edges are adiabatic, so mirror sources represent them.** On small boards the image lattice carries most of the answer.
- **Status at 2026-12-25:** built as the placer's thermal term (fin kernel, one image ring; OP23) and `haslam.em.thermal` in the evaluator; thermal vias are placed by default on a 1 mm grid up to 16, their count not derived from power (TM pricing not built). Human placements beat shuffles on every term but this one ([study](../../research/placement/haslam-physics-terms.md#human-board-perturbation-study)).
- **Non-uniform copper breaks shift invariance.** Use the kernel for proposals and one FV solve (~1 s at 0.5 mm grid, 2 layers) for accepted moves; THERM-DT and THERM-COUPLE ([physics-critics-catalog](physics-critics-catalog.md)) do the same and report ΔT in K and victim drift in ppm, µV or life fraction, never in mm.

## Temperature-sensitive victims

| Victim | Physics | Sensitivity | Layout lever |
|---|---|---|---|
| Al electrolytic | Electrolyte loss, Arrhenius | Life ×0.5 per +10 K (Ea ≈ 0.79 eV implied); +35 K → ×0.09 [C, §F] ([CapXon](https://www.capxongroup.com/files/Lifetime%20Compendium_EN.pdf) [V]) | Keep outside the near field; budget ΔT from life (TM15) |
| 32.768 kHz crystal | Parabolic tuning-fork curve | −0.034 ± 0.006 ppm/K² around 25 ± 5 °C ([Raltron R38](https://www.raltron.com/webproducts/specs/CRYSTAL/R38.pdf) [S]); +20 K → −13.6 ppm ≈ 1.2 s/day | Board ΔT budget, not mm |
| AT-cut MHz crystal | Cubic curve, flat near 25 °C | Few ppm over tens of K | Usually not limiting |
| Voltage reference | TC (1–50 ppm/K) plus board stress | TI: "the center of a PCB generally has the highest mechanical and thermal expansion stress"; a U-slot "helps in reducing the impact of the PCB stresses" ([LM4132](https://www.ti.com/document-viewer/LM4132/datasheet/layout) [P]) | Edge or corner placement, U-slot (thermal and stress moat, TM12) |
| Thermocouple CJ, RTD, NTC sensing ambient | Measures local board T | 1 K = 1 K error | Isotherm with the junction; away from sources |
| Precision DC path | Seebeck at dissimilar junctions | Cu–Kovar ≈ 35 µV/K, Cu–solder 1–3 µV/K; thick-film resistor about 40 µV for an 8 °C difference ([Vishay FACTS #108](https://xdevs.com/doc/VPG/theremf.pdf) [P]; [Keithley](https://docs.ampnuts.ru/eevblog.docs/Keithley/Ch3_LowLevMsHandbk.pdf) [S]) | Isotherm-aligned orientation (TM13); "thermal bridges" (Vishay) |

**The thermocouple error is quantified** [C, §G]. Use 2L 1 oz planes and a 0603 (1.6 mm) lying along the gradient of a 1 W source:

| Distance | Gradient | Solder joint (3 µV/K) | Kovar pins (35 µV/K) |
|---|---|---|---|
| 3 mm | 1.9 K/mm | 9 µV | 105 µV |
| 10 mm | 0.56 K/mm | 2.7 µV | 31 µV |

Rotating the part 90° puts both terminals on one isotherm and removes the first-order term. A matched pair astride a symmetry axis of the heat field sees equal temperatures the same way.

## Other electro-thermal couplings

- **Positive feedback:** silicon MOSFET R_DS(on) rises about 0.5–0.8%/K (typical datasheet curves [I]), and copper 0.39%/K. Hot copper next to a FET raises both losses.
- **Current-sense errors:** the shunt TCR (50–100 ppm/K) plus copper in the sense path (3900 ppm/K) ([current-sense-kelvin](../rules/power/current-sense-kelvin.md)).
- **Intentional coupling:** a protection NTC must sit thermally close to the part it protects. The placer needs both "repel" and "attract" thermal relations (TM17).

## Open questions

- **The 15.3 cm²/W rule is conservative for one ~1 W source in our model** (26% above our FV answer). It turns anti-conservative for multi-watt sources on 1 oz and in enclosures: in E1 the rise saturates near 27 K/W beyond 64 cm², so 3 W cannot meet 40 K on any 1 oz area.
- **The FV solver is steady-state and 2.5-D.** It ignores package θ_JC, contact resistance, enclosure air temperature rise and non-uniform h. Do not trust absolute values (comparison above); our own boards were never measured.
- **IPC-2152 charts were not read** (paywalled).
- **The thermocouple coefficients for resistor terminations are vendor-level.** Kovar vs copper ranges from 35 to 75 µV/K across sources.

## Sources

- research notes: [rules_power_rf_analog_dfm.md § 5, § 11, § 14, § 18](../../../research_notes/LLM%20driven%20PCB%20placement%20and%20routing/rules_power_rf_analog_dfm.md); [verification_rules.md § 1B](../../../research_notes/LLM%20driven%20PCB%20placement%20and%20routing/verification_rules.md)
- TI SNVA419C, SPRA953D, SLMA002H, SLVA959B via [thermal.md](../rules/thermal.md) [P]
- IPC chart history: https://pcdandf.com/pcdesign/index.php/2009-archive-articles/5731-determining-current-carrying-capacity [S]; IPC-2152 test board: https://blog.mbedded.ninja/pdfs/JackOlson-HowTo2152.pdf [S]
- Thermal EMF: https://xdevs.com/doc/VPG/theremf.pdf [P]; https://docs.ampnuts.ru/eevblog.docs/Keithley/Ch3_LowLevMsHandbk.pdf [S]
- Reference stress: https://www.ti.com/document-viewer/LM4132/datasheet/layout [P]; https://www.ti.com/document-viewer/LM4140/datasheet/layout [S]
- Crystal curvature: https://www.raltron.com/webproducts/specs/CRYSTAL/R38.pdf [S]
- Emissivity: https://www.allpcb.com/allelectrohub/ir-temperature-sensors-for-non-contact-pcb-testing-a-practical-guide [S]
- Scripts: [tm_board_thermal_fv.py](../../../tools/research/physics/tm_board_thermal_fv.py), [tm_thermal_analytic.py](../../../tools/research/physics/tm_thermal_analytic.py)

See also: [hv-and-manufacturing-physics](hv-and-manufacturing-physics.md), [thermal-hv-mfg ideas](../../ideas/physics-first/thermal-hv-mfg.md), [../rules/thermal.md](../rules/thermal.md), [../rules/power/high-current.md](../rules/power/high-current.md)
