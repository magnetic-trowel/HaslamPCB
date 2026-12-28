<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Component priors and shared criteria (2026-11 audit decisions)

**Status:** decided in the 2026-11 audit; A/Bs of both method switches run 2026-11-22: `HASLAM_SHARED_OVERSHOOT` kept off, `HASLAM_CRYSTAL_CL` undecided (kept off).
**First published:** 2026-11-03, commit [d433880](https://github.com/magnetic-trowel/HaslamPCB/commit/d433880f42bf6db608a1454c75fa3299c69bc347) on branch `decide-2611`.

Scope: the component priors and shared criteria haslam's checkers and evaluators use (switch-node overshoot, cable common mode, MLCC DC bias and ESR, polarized-capacitor ESL/ESR, part numbers in value fields, crystal load capacitance and ground scheme), with the measurements behind them. Not here: the rules themselves -> [hot-loops](../../topics/rules/power/hot-loops.md), [crystals-clocks](../../topics/rules/crystals-clocks.md), [decoupling-pdn](../../topics/rules/decoupling-pdn.md).
Keys: overshoot criterion, 0.85 × V_abs, V_abs block hazard, cable common mode, Ott short-cable law, 2.6 µA, MLCC DC bias, `mlcc_bias_factor`, ESR vs C, tantalum ESL, part number in a value field, `order_number`, `CLASS_VALUES`, `value_unstated`, Würth order number, body size as value, crystal C_L, `HASLAM_CRYSTAL_CL`, `crystal_ground_no_plane`, `haslam.physics.criteria`, `haslam.excite.models`, `priors.crystal_budget`

**Results**
- **One overshoot criterion everywhere:** the switch-node peak V_in + overshoot ≤ 0.85 × V_abs; above V_abs itself the place report carries a **block hazard** and the evaluators a warning. The rule docs' "0.2 × V_DS,max" has no primary source and is dropped.
- **Cable common mode:** Ott's short-cable law is capped at the resonant cable's 2·60·I/r (knee 95 MHz for 1 m). The placer's budget is now the evaluator's own line, 2.6 µA at 100 MHz, not 5 µA.
- **MLCCs are derated for DC bias** with a field proxy V·√(C/body volume) fitted to vendor points, and get an ESR that falls with C. **Polarized capacitors** get ESL/ESR by body (tantalum case, can diameter), from vendor data.
- **Crystals:** C_L comes from the board (stated, or load caps in series + 3.5 pF stray); the term uses it behind `HASLAM_CRYSTAL_CL=board` until an A/B. Load-cap grounds stay **stitched into the plane**; with no plane under them, haslam flags it.
- Code: [`haslam.physics.criteria`](../../../haslam/src/haslam/physics/criteria.py), [`haslam.excite.models`](../../../haslam/src/haslam/excite/models.py), [`priors.crystal_budget`](../../../haslam/src/haslam/physics/priors.py); corpus scan [`corpus_parts_scan.py`](../../../tools/research/physics/corpus_parts_scan.py).

## Overshoot

Before: the placer allowed a peak of 0.85·V_abs (V_abs a ladder prior one step above 1.25·V_in); the evaluators allowed the whole headroom V_max − V when a rating was known and 0.2 × the bus when not; the rule docs ([hot-loops](../../topics/rules/power/hot-loops.md), [checkers-power](../../topics/rules/checkers-power.md)) said "warn above 0.2 × V_DS,max (IRP §11)". For 12 V on a 30 V switch that is 13.5 V, 18 V, 2.4 V and 6 V of allowed ring.

What the sources say:
- **No primary source states 0.2 × V_DS,max.** IR AN-1135/1084/978, TI SLPA010/SLPA005, onsemi AN-4162 and Würth were searched; the rule traces only to the LLM-written interface rule packs (`research_notes/.../interface_rule_packs.md:1291`). TI SLPA005's "reduce ringing by up to 20%" is a likely origin of the number.
- **Derating against the absolute maximum is the documented practice:** ECSS-Q-ST-30-11C Rev 1, Table 6-34: V_DS "80 % of rated"; Vishay AN-1005: "a voltage derating is maintained between rated BVDSS and VDD (typically 90 % or less)"; TI SLYT465 keeps a 30 V FET's ring under 20 V and states the goal "to keep the ringing below the absolute maximum rating".
- **Past the rating the part fails:** Vishay AN-1005 (avalanche, "potential device destruction"; parts without an avalanche rating "should not be used" where they see it); TI SLVA494A (the SW pin's positive rating is where the low-side oxide breaks down). Integrated converters often state a short-transient SW rating (TPS563201 21 V for 10 ns, TPS621361 25.5 V for < 10 ns, LMR51430 38 V for < 20 ns), which is the right V_abs for a ring.

Changed 2026-12: the evaluators only warn, above a known V_abs, estimate the ring from the switches' charges where they are known, and price only the part of the peak above the rating ([hot-loops](../../topics/rules/power/hot-loops.md#ring-estimates-compared)). The decision as it was then:

Decision (change): `criteria.overshoot_limits` everywhere, derate 0.85 (between ECSS 80% and Vishay 90%). The evaluate and wideband reports carry `overshoot_over_abs_max` (block when the rating is the part's, warn when it is the prior's) and `overshoot_over_derating` (warn); the place report carries `hot_loop_over_abs_max` when the loop estimate passes the inductance at which the ring reaches V_abs. The commutation cells in the brief now carry the switch's rating from [parts.json](../../../haslam/src/haslam/excite/parts.json) (`excite.V_abs`).

The methods keep their old numbers: `HASLAM_SHARED_OVERSHOOT=1` makes the placer's and the critical router's hot-loop allocation use a known rating (it can loosen a 5 V boost on a 30 V switch from 0.6 nH to the 50 nH cap) and the spectral router price the shared bound. The evaluators and hazards always use the shared criterion.

A/B (`components-overshoot-ab`, 2026-11-22): the 14 boards of 415 scanned (mechanism and sprint suites) where a parts.json rating moves a cell's allocation by more than 5 %, staged place-and-route, seeds 0–1, counted work. With the switch on, the hot loops with a known rating came out 1.39× larger (39 board-seed cells, 27 larger, 10 smaller; all cells 1.25×, board-cluster 95 % CI 1.05–1.53), up to 3× where the allocation reached the 50 nH cap (a 5 V boost on a 28 V switch: 11 → 34 nH). Loops past L_abs: 8 in each arm. Decaps 0.91× (CI 0.81–1.01), clean boards 9 vs 7 of 28, completion unchanged, physics_total 1.04× (17 of 26 higher). **Kept off.** The overshoot criterion is only one reason for a small hot loop: the loop is also the converter's main emitter (loop area × dI/dt, [hot-loops](../../topics/rules/power/hot-loops.md)), and a budget that ends at the 50 nH cap lets the placer give that area away without a measured gain elsewhere. Adopting the rating needs an emission term on the cell first.

**Unnamed input voltage.** A cell whose input rail has no voltage is priced at the 24 V prior. When the switch's rating is known and lower (BQ25306 20 V, 25.5 V parts), that prior put the part past its own rating: its budget hit the 0.45 nH floor and the place report called any loop a block hazard. The prior is now capped at V_abs / 1.25 (`priors.cell_v_in`, the E5 margin read backwards), and `hot_loop_over_abs_max` is a block only when both the rating and the input voltage are the board's; with a prior V_in it warns and asks for the rail's voltage. The evaluators' bus prior (`excite.params.cell`, 3.3–12–48 V) had no such cap: its 48 V corner put 20–25.5 V parts (ADP2384, TPS56C230, BQ25306, TPS621361) past their own rating, the overshoot headroom 0.85·V_abs − V went negative and was floored at 1 mV, and limit u read 10³–10⁴. It is now capped the same way (V_abs / 1.25, every corner).

Kept (PP5): V_in is the bus's nominal voltage and V_abs the next ladder rating ≥ 1.25·V_in. Against the research case (13.2 V on a 20 V part, 1.36 nH by the closed form) this gives 0.78 nH at 12 V: conservative, recorded in [place-terms §1](../../topics/physics/place-terms.md#1-one-currency).

Open: parts.json mixes DC and transient SW ratings (TPS563201 is stored as 19 V, its DC row; its 10 ns row is 21 V). The transient row should be preferred when re-extracting.

## Cable common mode

The evaluator's limit V_lim = 3.8e4/f (Ott 12-7, E = 1.257e-6·f·l·I/r, 1 m, 150 Ω, CISPR 32 B at 10 m) grew without bound. A cable with sinusoidal current cannot radiate more than a resonant dipole: broadside 60·I/r (Balanis, *Antenna Theory* §4.6), doubled by the ground reflection that 12-7 also includes. [fields-emi-budget](../../topics/physics/fields-emi-budget.md) step 5′ already wrote the cap. Decision (change): `criteria.cable_v_lim` in every user (harm, wideband, evaluate, em.spectral, haslam.intent's `emission.cable_E`); `harm.cm` adds the knee harmonic to its candidates. Effect: unchanged to 95 MHz, 7.6 dB looser at 230 MHz.

PP10 (change): the placer's world-node budget was Ott's 5 µA ([tips-cm](https://hott.shielddigitaldesign.com/techtips/tips-cm.html): "less than 5 microamps" for class B on ≥ 1 m cables, no frequency). The placer prices at 100 MHz, where the same chain gives 2.64 µA and 5 µA is ~6 dB over (kicad-happy quotes Ott: "Just 5 microamps … at 100 MHz exceeds FCC Class B"). The budget is now `criteria.cable_i_lim(100 MHz)`. Human boards run 3–4 orders below it, so placements barely move.

## MLCC DC bias and ESR

Before: nominal C and 10 mΩ for every MLCC, against [decoupling-pdn](../../topics/rules/decoupling-pdn.md) PDN-05.

Physics: class-2 loss follows the DC field in the layers (Zednicek, EPCI 2019: "proportional to the DC field (V/mm) … a physically larger case size … reduces V/mm"; Murata FAQ 0005: C0G has "no DC bias characteristic"). A footprint gives the body, not the layer thickness t; at fixed permittivity C/volume ∝ 1/t², so V/t ∝ V·√(C/volume) for a part that fills its body. Model: C(V)/C = 1/(1 + (z/0.011)^1.3), z = V·√(C[F]/vol[mm³]), vol = L·W·min(W, 2.5 mm).

| Part | Model | Vendor point |
|---|---|---|
| 10 µF 0402 at 5 V | 0.20 | ~0.15 (decoupling-pdn.md) |
| 10 µF 0402 at 3.3 V | 0.30 | ~0.4–0.45 [S] |
| 10 µF 0603 at 3.3 / 5 V | 0.52 / 0.39 | ~0.55 / 0.35 [S] |
| 10 µF 0805 at 3.3 V | 0.69 | 0.68–0.88 across 3 vendors (EPCI) [P] |
| 100 nF 0402 at 3.3 / 5 V | 0.90 / 0.83 | ~0.9 / 0.8 [S] |
| 100 nF 0603 at 5 V | 0.93 | ~0.98 [S] |

[S] = typical SimSurfing-style values not re-verified here (Murata, TDK and analog.com pages were unreachable from this host). The vendor spread for one nominal part is ~2× (EPCI), so ±0.15 is the honest error. The rating, when known, is not used in the curve (higher-rated parts of the same C and body do lose less; no source gave a usable law), only to note a part biased past it. An unmarked ceramic ≤ 1 nF is taken as C0G.

ESR at self-resonance falls with C (electrodes in parallel, TDK FAQ 0038): 10 mΩ·(C/1 µF)^-1/2, clamped 2 mΩ–0.5 Ω, which gives 32 mΩ at 100 nF and 3 mΩ at 10 µF (typical vendor curves; no published fit was found). ESL stays the per-size table already in models.py. AMD UG483 quotes 0.9 nH for an 0402 including its fixture, against 0.45 nH part-only.

The same models feed the spectral router's prices (`haslam.em.spectral` builds its circuit from `haslam.excite.models`), so the router's objective changes too; `HASLAM_PART_MODELS=legacy` restores the old models for an A/B. The evaluators keep the new ones.

## Polarized ESL and ESR

Before: 4 nH and 0.3 Ω for every polarized part, radial cans included (the polarized test ran before the through-hole one).

| Body | ESL | ESR (100 kHz) | Source |
|---|---|---|---|
| MnO2 tantalum, case A/B/C/D/E/V | 1.2/1.6/2.4/2.7/2.9/2.5 nH | 3/2/1/0.5/0.5/0.5 Ω | Vishay tantalum FAQ (doc 40110) ESL table; AVX TAJ ESR maxima (A 10 µF 4 Ω … D 47 µF 0.4–1.1 Ω) |
| Polymer chip | the case's | 40 mΩ | Vishay polymer guide (5–200 mΩ), KEMET T520 (25–40 mΩ) |
| SMD aluminium (V-chip) | 4 nH | by diameter: 4 mm 1.35, 6.3 mm 0.36, 10 mm 0.08 Ω | Chemi-Con ("4nH for miniature radial"); Panasonic FK impedance |
| Radial aluminium | < 8 mm 10 nH; 8–12.5 mm 20; 16 mm 26; 18 mm 34 nH | 5 mm 0.3, 6.3 mm 0.13, 8 mm 0.15, 10 mm 0.08 Ω | TDK B41858 ("8…12.5 mm → 20 nH; 16 mm → 26 nH; 18 mm → 34 nH"); Vishay "5 nH to 25 nH"; TDK B41858 / Panasonic FR low-Z series |
| Axial aluminium | 20 nH | 0.3 Ω | Vishay range |
| THT disc / film | 7 nH | — | Bogatin et al. ("a small 0.1 uF disc … as low as 7 nH"); Murata ~10 nH at 10 mm lead; WIMA ~0.8–1 nH/mm |

"A 47 µF electrolytic ~30 nH" (Bogatin) is an upper bound ("as much as"). ESR from tan δ at 120 Hz overstates the 100 kHz value by orders of magnitude and is not used. General-purpose series run above these low-impedance ESRs.

## Part numbers in value fields

A value field of digits only is a value or a part number. Würth's order numbers are digits (`742792625`, a bead), as are body sizes (`0402`, `7343`). Read by the convention of the kind (inductor µH, capacitor pF), `742792625` is 743 H and `865080142007` 0.87 F.

Rule (`haslam.circuit.values.order_number`): a component value is a preferred number, so a whole number is no value when
1. it has more than three significant digits (resistor: and is no 4-digit marking code such as `4992`),
2. it has four digits or more and starts with 0, or
3. it is above 1 GΩ, 1 mF (as pF), 1 H (as µH) or 300 MHz. Rules 2 and 3 alone judge a crystal, whose frequency has any digits.

Groups of digits (`744 777 004`, `744-777-004`) count as one number from 8 digits on; so does a number of that length beside a maker or a package when the field states no value.

Fields of digits only on 14,597 corpus boards (`tools/research/parts/value_fields.py`):

| Parts named | Fields | More than 3 significant digits | What those are |
|---|---|---|---|
| R | 37,006 | 0 | (541 are the body size `0402`, `0603` or `0805`) |
| C | 1,078 | 19 | 8 Würth numbers of 12 digits, 11 body sizes |
| L | 171 | 108 | 107 Würth numbers of 8 to 14 digits, 1 body size |
| FB | 131 | 13 | order numbers of 9 to 11 digits |
| Y | 10 | 10 | 7 are 32768; 3 are order numbers of 9 and 12 digits |

Kind: an L, FB or FL reference on a resistor's or a capacitor's land pattern is an inductor or a bead when the field has six digits in a row (spaces, dots and hyphens between digits not counted) and reads as neither ohms nor farads (`742792662`, `MFB-201209-0011PW`, `MH2029-300Y`; `roles.classify_part`).

What such a part gets, in this order: the value another field states (`Val`: `470n/3.4A`); the parts library's record of the number; the median of the values boards fit in that body, with the 5 % to 95 % range in the question (`haslam.circuit.values.CLASS_VALUES`, `attrs['value_unstated']`). An assumed inductor's winding resistance has the range of K and of L in it: `ln` ranges added as squares.

| Values written with a unit | 5 % | median | 95 % |
|---|---|---|---|
| C 0402 / 0603 | 8 / 15 pF | 100 nF | 10 µF |
| C 0805 / 1206 / 1210 | 22 pF / 100 pF / 100 nF | 1 / 4.7 / 22 µF | 22 / 100 / 100 µF |
| C polarized / leaded | 1 µF / 22 pF | 47 µF / 100 nF | 1 mF / 47 µF |
| L 0402 / 0603 / 0805 | 2 / 2.7 / 9.9 nH | 10 nH / 72 nH / 2.2 µH | 180 nH / 10 µH / 34 µH |
| L larger | 0.47 µH | 4.7 µH | 100 µH |
| Bead at 100 MHz | 16 Ω | 220 Ω | 600 Ω |
| R | 27 Ω | 8.2 kΩ | 560 kΩ |

Other extreme readings in the corpus are the text's own: supercapacitors (0.1 to 400 F), `1000mF` and `100mF` on small capacitors (m written for µ), `400mH` on an RFID coil. The parser does not change them.

## Crystal load capacitance

Before: S = C1/(2(C0 + C_L)²) with C_L fixed at 12.5 pF (32 kHz) and 12 pF (MHz). ST AN2867 (§3.7) recommends C_L ≥ 6 pF, "7 pF is a good compromise" for an LSE; at 7 pF the same C1, C0 give 22 ppm/pF instead of 8.

The board says what C_L it targets: the crystal's value ("12pF", "CL=9pF") or its load caps, C_L = C1·C2/(C1 + C2) + C_s (AN2867), C_s = 3.5 pF (2–5 pF, AN826; AN-1469 ~3.5 pF). `haslam.circuit.structures.crystal_load` puts `C_L_pF` and its basis in the crystal structure. Corpus: see Measurements. Decision: change + A/B. The physics is settled, but a larger S weights crystals up to ~3× against decaps in the placer and the critical router, so `HASLAM_CRYSTAL_CL=board` (the board's C_L, else the corpus prior) is an arm; the default keeps the fixed values. A/B (`components-crystal-ab`, 2026-11-22): 29 boards of the 99 (of 415 scanned) whose S changes > 10 %, 19 where S rises 1.4–3.1× and 10 where it falls to 0.43–0.56×, staged place-and-route, seeds 0–1. Where S rises the routed crystal stray did not tighten (1.07×, CI 0.95–1.20, 49 crystals); where it falls it loosened 1.20× (CI 0.98–1.68), as the lower weight allows. Decaps 1.00–1.05× (CIs include 1); clean 22 vs 21 of 58, completion −0.8 pp. **Undecided:** no placement effect the experiment could see, so the default stays; the physics of S is not in doubt, and the switch is worth re-testing once the crystal term binds (12–16 of 73 crystals are over budget in either arm).

## Crystal ground scheme

Before: each load cap's ground gets its own via into the plane under it (Espressif style); the rule doc asked for a vendor switch (single tie for ST/TI MSP430, stitched for Espressif).

- **Single tie / local island:** ST AN2867 §7.1 ("a dedicated underneath ground plane, distinct from the application PCB ground plane … connected to the nearest microcontroller ground"); TI SLAA322D §3 (guard "connected to AVSS … never … to any other ground"; on 2-layer boards fill the opposite side with clean ground); AVR186 (keep cap grounds clear of USB/RS232/PWM return currents).
- **Stitched to the plane:** TI reversed its own single-tie advice in AM335x errata SPRZ360 advisory 1.0.30 ("this ground connection is a higher impedance connection … makes it easier for electrical noise to couple into the crystal circuit … may produce clock glitches"; connect "directly to the nearest PCB digital ground"); TI AM67 ("Connect all crystal circuit ground connections and ground guard connections directly to the adjacent layer ground plane"); Espressif (complete GND under the crystal, dense stitching); Microchip AN3588 ("through Vias directly"). Hubing (LearnEMC QOTW 2020-08-17): routing returns to a common point "enhances common-impedance coupling".
- **Agreed by both:** short symmetric crystal–C1–C2 loop, cap grounds close together, nothing under the crystal.

Electrically, the island protects the oscillator from foreign return currents in a ground made of traces. Over a solid plane the return current of the oscillator loop flows directly under its own traces, the plane's impedance across a few millimetres is far below a tie trace's, and the errata shows the tie itself admitting noise. Decision: no vendor selector. Over a plane haslam stitches (unchanged). Where no ground plane lies under a load cap's ground pad, haslam adds no via and the critical report raises `crystal_ground_no_plane` (warn) telling the LLM to tie the cap grounds once to the oscillator ground. A rare case remains: a MCU whose datasheet requires an isolated VSS_OSC (e.g. TUSB9261's "must not connect to the PCB ground plane") needs the brief to say so; haslam has no field for it yet.

## Measurements

**Corpus** (`corpus_parts_scan.py` over 14,597 boards, 2026-11-03):
- 3,177 crystals; 2,334 with a load cap on both nets, 351 with C_L in their text. C_L from load caps (+3.5 pF): 32 kHz median 9.5 pF (n 249, p10–p90 6.9–14.5), MHz median 13.5 pF (n 1,494, 8.5–18.5); stated: 32 kHz 12.5 (7–12.5), MHz 18 pF (9–20). Commonest load caps: 32 kHz 12, 22, 10, 18 pF; MHz 22, 18, 10, 27 pF.
- 129,331 MLCCs; 58,500 sit between a named rail and ground. The model's bias factor over the class-2 ones: median 0.90 (p10 0.45); ≥ 1 µF: median 0.64, p25 0.44, p10 0.30. 64 MLCCs whose text states a rating sit on a rail above it.

**Evaluator movement** (human boards from the corpus under their intent-213 operating facts, `haslam.excite.evaluate`, baseline bd67f8e vs this branch; u_hi ratio after/base per observer-source pair):

| Board | Total robust (typical) | Cable CM | Supply | Victim | Overshoot | Hazards |
|---|---|---|---|---|---|---|
| sparkfun micro:bit moto:bit (buck) | 49,503 → 24,404 (5,724 → 1,146) | median ×0.80 (0.41–7.5) | ×0.99 (0.96–1.07) | — | ×1.26 | 0 |
| shazmeenshz ESP32 flight controller (buck) | 174,188 → 106,765 (36,377 → 17,288) | ×0.88 (0.66–2.2) | ×1.03 (0.88–1.50) | ×1.06 (0.71–2.0) | ×1.64 | 1: U6 rings to 35.5 V over a prior 28 V rating (warn; no rating known) |
| gos2022 mb02a1 (no cell; DC open, no total) | — | ×0.64 (0.19–3.5) | ×1.00 (0.12–1.04) | ×1.00 (0.34–9.7) | — | 0 |

Reading: the cable-CM cap (PP2) lowers the dominant CM terms by 12–36% at the median, which is most of the totals' drop. The capacitor priors (PP3/PP4) change single pairs by up to 10× where a 100 nF part's ESR (10 → 32 mΩ) damps a resonance that set a supply or victim peak; medians stay within ±6%. The overshoot criterion tightens u by 1.3–1.6× (the 0.85 derating on the prior rating). The DC and heat bands do not move. `haslam.excite.wideband` was not measured: on these boards it needs 20–25 GB and more than 30 min per arm (moto:bit), past the cheap-job limit; it shares the changed models, criteria and CM line, so it should move the same way. A run of `wideband` on the same three boards, baseline bd67f8e vs this branch, belongs with the A/Bs.

## Sources

- ECSS-Q-ST-30-11C Rev 1, Table 6-34 (FET V_DS 80%); Vishay AN-1005 (doc 90160); TI SLYT465; TI SLVA494A; TI SLPA005; datasheets TPS563201, TPS621361, LMR51430 (abs-max SW rows).
- Ott, EMC Engineering eq. 12-7 via kicad-happy emc-precompliance.md; Ott tips-cm; Balanis, Antenna Theory §4.6.
- Zednicek, EPCI "High CV MLCC DC/AC bias, ageing" (2019); Murata FAQ 0005; TDK FAQ 0038; AMD UG483.
- Vishay tantalum FAQ (40110), polymer guide (40076), aluminium parasitics note (48298); AVX TAJ; KEMET T520; Panasonic FK, FR, SP-Cap EEF-LR; TDK B41858; Chemi-Con characteristics page; Nichicon UWX; WIMA knowledge base; Murata EMI know-how 6-5-3; Bogatin, Smith & Sandler, SIJ 2020.
- ST AN2867 Rev 10 §3.7, §7.1, LSE FAQ; TI SLAA322D §3; Atmel AVR186; Microchip AN3588 §1.9; TI SPRZ360 advisory 1.0.30; TI AM67 datasheet crystal layout; Espressif ESP32-S3 PCB layout guidelines; LearnEMC QOTW 2020-08-17.
