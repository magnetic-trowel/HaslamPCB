# Stackup selection

Scope: stackup choice: Ott objectives, Hartley/Hubing prohibitions, candidate library, impedance rules of thumb, pair width and gap from the stackup, fibre weave, reference stacks, selection algorithm. Not here: return-path physics -> [si-fundamentals.md](si-fundamentals.md); fab stack limits -> [dfm-fab-limits.md](dfm-fab-limits.md); contested stripline -> [myths-and-contested.md](myths-and-contested.md).
Keys: stackup, stack-up, layer count, plane, reference plane, Ott objectives, Hartley, S/P/G/S, G/S/G/P/S/G, 6-layer, 8-layer, microstrip, stripline, Z0, 150 ps/in, fibre weave, glass weave, 1080, 2116, 7628, JLCPCB Dk, backdrill, controlled impedance, pair width, pair gap, pair_geometry, line2d, boundary element, solder mask, etch factor, DIFF90R, unstated stackup, assumed stackup, no requirement stackup, KiCad default stackup, 1.51 mm
Tags: [P] primary, [S] snippet, [I] inference; VR statuses as in [si-fundamentals.md](si-fundamentals.md).

## Ott stackup objectives
Four factors: layer count, number and type of planes, layer order, spacing. Five objectives (numbered; the candidate library cites them):
1. every signal layer adjacent to a plane;
2. signals close to their planes;
3. power and ground (P/G) tightly coupled;
4. high-speed (HS) signals buried between planes;
5. multiple ground planes.

Eight layers is the minimum meeting all five with >2 routing layers; Ott's 6-layer G/S/G/P/S/G meets all five with only two [I]. Layers beyond eight are for routing only. Choose the stackup before placement: it fixes each layer's reference plane, which vias change reference, stub lengths, width and gap per layer. Expert disagreements (common 6-layer; stripline for HS pairs) are **warnings with a selector**, not rejections.

## Ott stackup rules of thumb
Source: [Part 1](https://hott.shielddigitaldesign.com/techtips/pcb-stack-up-1.html) [P].
- **Layer count.** It is driven by signal count and cost, frequency, Class A or B, enclosure, and the team's EMC expertise.
- **Rules of thumb.**
  - A 4-layer board radiates 15 dB less than a 2-layer board [VERIFIED].
  - Go multilayer above 10–15 MHz.
  - Plane-pair capacitance is inadequate below about 500 MHz, so on 4- and 6-layer boards favour tight signal-to-plane coupling over P/G coupling.
  - There is "very little EMC advantage" above 8 layers [VR].
  - Keep the stack symmetric to avoid warp.
- **Signal-class assignment.** Assign clocks, buses, HS and low-frequency (LF) signals to specific layer pairs.

## Hartley prohibitions
Source: [Altium](https://resources.altium.com/p/pc-board-stack-up-best-practices-with-rick-hartley) [P]. Never two signal layers on one plane; never stacked power planes with no ground nearby.
- **S/P/G/S at 1.6 mm.** The planes are about 1 mm apart, and every L1→L4 via is a P↔G reference change. It is acceptable only if the planes are no more than about 10 mil apart.
- **S/P/S/S/G/S.** "Even worse than the four layer."
- **Two or three power planes adjacent with no ground nearby.** "A very serious problem."
- **His own earlier recommendations.** He has disowned his older paper "Board Stack-up to Control EMI".

## Hubing on stackup guidelines
Source: [LearnEMC](https://learnemc.com/not-so-good-emc-design-guidelines) [P; VERIFIED].
- No stackup guideline fits more than a small subset of boards.
- Assigning a whole layer to one circuit type is generally a bad idea.
- "Two ground planes above 25 MHz" is outdated.

## Candidate library
Source: Ott [P], annotated with Hartley; VR verified Figs. 3b, 6, 9 and 11.

| L | Stack (top→bottom) | Objectives met | Notes |
|---|---|---|---|
| 4 | S/G/P/S; signal–plane <0.010", core >0.040" | 1, 2 | 0.005" spacing gives ≥10 dB less loop radiation; crosstalk ∝ h². Hartley: avoid at 1.6 mm with fast edges |
| 4 | G/(S+P)/(S+P)/G; power as a wide-trace grid, grounds stitched around the periphery | 1, 2, 4, 5 | Ott: "best … four-layer" [VR FOUND]. Pads cut up the outer grounds |
| 4 | G/S/S/P | — | Shields the inner signals; rework is hard |
| 4 | (S+P)/G/G/(S+P) | 1, 2, 5 | Rework-friendly |
| 4 | S/S/G/S | 1 (L2 only) | Hartley's "worst": L1 and L2 share one plane |
| 6 | S/S/G/P/S/S | — | Ott: "NOT to use" |
| 6 | LF/G/HF/HF/P/LF | 1, 2, 4 | The most common stack. Ott: fine with careful decoupling. Hartley: "even worse". **Warn with rationale; do not reject** |
| 6 | H1/G/V1/H2/P/V2 (5/5/40/5/5 mil) | 1, 2 | Orthogonal pairs share a plane |
| 6 | G/S/G/P/S/G | all | Only two routing layers |
| 8 | LF/P/G/HF/HF/G/P/LF | all | GND–GND via at each L4↔L5 change |
| 8 | G/H1/G/V1/H2/P/V2/G (10/5/5/20/5/5/10 mil) | all | — |
| 8 | H1/G/V1/G/P/H2/G/V2 (6/6/15/6/15/6/6 mil) | 1, 2, 3, 5 | Tight P/G core; one of Ott's favourites |
| 8 | Six routing layers | — | "Definitely not recommended": use 10 layers |
| 10 | LF/G/HS/HS/P/G/HS/HS/G-or-P/LF | all | Clocks on one HS pair and buses on the other |

## Other stackup inputs
- **LearnEMC** ([P](https://learnemc.com/other-good-emc-design-guidelines); [P](https://learnemc.com/pcb-layout))
  - If ≥3 power pins share a voltage, use a plane pair <0.25 mm apart, with HF decaps on the side nearest that pair.
  - Put power planes on one layer and never overlap them (balanced ±12 V excepted).
  - The gap between power planes must be ≥ the plane-to-ground spacing. VR adds ≥3 mm ("Maybe").
- **TI SPRAAR7J** ([P](https://www.ti.com/lit/pdf/spraar7))
  - At least six layers.
  - Adjacent signal layers at 90°.
  - HS pairs on the top or bottom layer over GND: "**TI does not recommend stripline**".
  - Split planes are allowed, but traces must not cross the splits.
  - Planes that do not reference each other must never overlap.
- **Ott's impedance rules of thumb (FR-4)** ([P](https://hott.shielddigitaldesign.com/techtips/rulesofthumb.html))
  - Microstrip Z0 is 60–70 Ω at w/h = 1 and 40–50 Ω at w/h = 2.
  - Stripline ≈ 0.6× microstrip; asymmetric stripline ≈ 0.75×.
  - Delay is 150 ps/in (microstrip) and 180 ps/in (stripline).
  - Dk is 4.0–5.0 (typically 4.5), and Z0 ∝ 1/√εr.
  - u-blox: 50 Ω microstrip width ≈ 2× the dielectric thickness [VR].
- **Johnson, crosstalk vs h.** Moving from 6 to 4 mil to the plane cut crosstalk by about 35% ([P](https://www.sigcon.com/Pubs/news/3_20.htm)). Before resorting to clock modulation, he prefers planes, small h, thin packages, slow edges, and differential or low-swing clocks.
- **Fibre weave.**
  - TI: rotate the image or the routing by 10–35°, or zig-zag. Prefer tight weaves (1080 and 2116 over 7628).
  - NXP: route long traces off-axis.
  - Sources: [SPRAAR7J p.3–5](https://www.ti.com/lit/pdf/spraar7); [NXP AN10373](https://community.nxp.com/pwmxy87654/attachments/pwmxy87654/powerquicc/2284/2/philips_PCIe_pcb_routing_guide.pdf) [P].
- **Reference stacks.**
  - HDMI retimers: L1–L2 of 5–10 mil on 4- and 6-layer boards ([TMDS181](https://www.ti.com/lit/ds/symlink/tmds181.pdf) [P]).
  - Espressif 4-layer: L2 is complete GND, L3 carries power plus a few signals [VR].
  - OSH Park 4-layer: FR408HR, L1–L2 7.87 mil, 39 mil core.
  - JLCPCB Dk (4.5 2L, 4.4 7628, 4.1 3313, 4.16 2116), impedance ±10% (±5% on request), backdrill 4–32 layers ≥0.8 mm -> [dfm-fab-limits.md](dfm-fab-limits.md#jlcpcb-detail).
- **Stubs and stackup.** Decide the stub strategy (backdrill, near-outer layers, blind/buried vias) before defining the stackup ([Telian](https://www.signalintegrityjournal.com/articles/2962-fixing-the-problem-of-stubs) [P]).

## A board that states no stackup
haslam reads such a board as the build JLCPCB makes when an order asks for none ("No requirement Stackup", 1.6 mm, 1 oz outer, 0.5 oz inner; [jlcpcb.com/impedance](https://jlcpcb.com/impedance), read 2026-12-24) [P], marked `assumed` (`haslam/src/haslam/board/stackup.py`; hazard `stackup_assumed` in the field evaluator):

| Layers | Dielectrics, top to bottom (mm) | Basis |
|---|---|---|
| 2 | what the thickness leaves (1.51) | [P] |
| 4 | 0.2104 (7628) / 1.065 core / 0.2104 | [P] |
| 6 | 0.0994 (3313) / 0.55 core / 0.1088 (2116) / 0.55 core / 0.0994 | [P] |
| 4 and 6, other thickness | same prepregs, the cores take the difference | [I] |
| 8 and more | the 6-layer pattern repeated | [I]: the page's text gives no 8-layer build |

- KiCad's own default splits the thickness evenly (0.48 mm to the first plane at 1.6 mm, 4 layers). Every loop over an inner plane then reads too tall.
- A file can also carry that default as if stated. It counts as unstated when all dielectrics are equal at permittivity 4.5 and are either the even split of the stated thickness or of 1.6 mm, or 1.51 mm each (inner layers added to a 2-layer board; KiCad calls the 4-layer result 4.69 mm thick). Any other stackup stands.
- Copper is judged apart. If any layer's copper differs from KiCad's 35 µm, the file's copper thicknesses all stand (`cu_source` `file`), also over default dielectrics (`source` `assumed`); the cores then give up what the extra copper takes. Copper at 35 µm on every layer over default dielectrics is unstated: 35 µm outer, 15.2 µm inner.
- These values change physics numbers for the router and the evaluator alike: scores made before and after the change are not comparable on multilayer boards without a stated stackup.

## Stackup selection algorithm
[I] synthesis; no primary source gives a scoring function. Ship the candidate library plus this 8-step scorer.
1. Estimate the routing layers needed from pin density and BGA escape. If ≥6, go to 10 layers.
2. Decide whether objective 4 is needed, based on edge rates, emission class and enclosure.
3. Enumerate the library candidates for that layer count.
4. Reject candidates with:
   - a signal layer not adjacent to a plane (an Ott red flag);
   - two fast layers on one plane;
   - adjacent power planes with no ground.
5. Score the survivors:
   - start from the objectives met;
   - subtract a penalty for forced P↔G changes;
   - subtract plane-pair separation if ≥3 power pins share a rail.
6. Minimise h, subject to a manufacturable width at the target Z0. Take up the remaining thickness in the core and keep the stack symmetric.
7. Pair orthogonal layers that reference the same plane.
8. Field-solve the width and gap per layer, then emit per-layer net classes and per-layer delay into the KiCad 10 tuning profile.

9. Store each layer's reference plane and the via spans that change reference; return-path, via-stub and crosstalk checkers consume them ([checkers-si-emi.md](checkers-si-emi.md)).
10. Store fab stack options (cores, prepregs) as data (only the default builds above so far).

## Pair width and gap from the stackup
`haslam.physics.pair_geometry` turns an impedance target and the board's stackup into a width and gap; `haslam.physics.line2d` solves the cross-section (2-D electrostatic boundary elements, no fitted constant). haslamsynth writes the result as a net class; `static_hazards` reports it for any other board ([hazards](../architecture/hazards.md#static-project-hazards)). The router does not read it as an impedance: it sees only the class's width and clearance.

- **Target:** a class named for an impedance (`USB_85R`, `DIFF100`), else the interface's Zdiff and window (`haslam.circuit.roles.ZDIFF`). Neither: no target, nothing emitted.
- **Cross-section:** the stated stackup, else JLCPCB's build, marked assumed. Solder mask 1.2 mil on the laminate, 0.6 mil on copper, εr 3.8; the track's top 0.7 mil narrower than its base (JLCPCB impedance calculator guide [P]). On a 90 Ω pair over 7628, mask is −2.5 % and etch +2.5 %.
- **Gap:** the clearance the class already holds, which gives the narrowest pair. Where the narrowest allowed track is still below the target there, the gap widens until it is met (100 Ω on JLCPCB's 6-layer build at 0.15 mm clearance: 0.127 mm tracks, 0.2 mm gap). Refused only when no gap is enough.
- **Reference:** one net's copper on an inner layer, under the pair's whole length, from zone outlines less higher-priority zones and pour keep-outs. Tested under the pair's tracks; unrouted, between its pins (marked assumed when the plane does not cover the board); parts not placed, over the whole board. Copper under part of the way, or not known to be under all of it, gives a reason and no width. haslamsynth places nothing yet, so a layer shared by two nets or poured in a rectangle is no plane for it. No zone and no track on any inner layer: the planes the default flow makes (`haslam.route.ref_planes`), marked assumed. The outline is not the fill: tracks and vias on the plane layer cut it unseen here.
- **Pads:** the width must leave the pair's own surface-mount pads along their long side, clear of the pads beside and of the partner's track (pads on the layer the pair runs on); else a reason and no class (a plane only on In2 of a 4-layer board asks for 0.5 mm, which 0.5 mm pitch pads cannot take). A board can still neck the pair at the pins by hand.
- **Layer:** the one that carries most of the pair's tracks, else the outer layer of its pins.
- **Precedence:** a stated width, gap or net class is kept and judged, never replaced.
- **Example:** 4 layers, 0.2104 mm of 7628 (εr 4.4), 1 oz, gap 0.15 mm, 90 Ω: width about 0.24 mm.

Solver error, zero-thickness cases against closed forms, the rest against other solvers [M 2026-12-25]:

| Case | Reference | Difference |
|---|---|---|
| Stripline, single and coupled | Cohn, exact | ≤ 0.25 % |
| Microstrip, single | Hammerstad–Jensen | 0.2–0.4 % |
| Microstrip, coupled | Kirschning–Jansen | ≤ 1.5 %, falling to 0.3 % with finer panels |
| Masked pairs on JLCPCB stacks, one single line | [indieRF](https://www.indierf.com/notes/usb-90-ohm-differential-pair-width) field solver | ≤ 0.1 % |
| Masked, coplanar, inner stripline, 2-layer | finite elements (`fe_field2d`, extrapolated) | ≤ 0.6 % |

Closed forms with a flat mask read 3–7 % high on the same pairs (indieRF). `haslam.em.static` at its 0.1 mm raster reads about 11 % high and has no copper thickness, so it is not a reference here.

The stack is less certain than the solver: JLCPCB's guide is quoted with 7.1 mil for outer 7628 where its stack drawings give 0.2104 mm (8.3 mil), 3 % of the impedance; and ±20 % finished width without ordered impedance control moves a 90 Ω pair on 7628 to 76–104 Ω.

**Two layers, 1.6 mm:** no width is emitted. With ground poured beside the pair 0.29–0.37 mm at a 0.15 mm gap does solve to 90 Ω (0.50 mm without the pour), but only over an unbroken pour on the far side, which the other tracks cut, and ±20 % of width moves it to 70–108 Ω. The finding states the length from which the mismatch matters, t_r/(2·delay), with t_r from `haslam.circuit.edges`: 43 mm at t_r 0.5 ns, 26 mm at 0.3 ns.

**What human boards do** (census of 2400 tagged routed corpus boards, 1200 with inner layers and 1200 with two; 1678 have a high-speed pair) [M 2026-12-25]:

| Boards | Pairs with no width/gap rule | Drawn copper inside the interface's window |
|---|---|---|
| Inner layers, stackup stated (529 with pairs, 4819 pairs) | 2741 (57 %); 260 more keep KiCad's default pair | 276 of 498 boards on every pair, 117 on none; USB 2.0 75 %, USB3 88 %, PCIe 82 %, MIPI 66 % of pairs |
| Inner layers, stackup assumed (381 with pairs, 1788 pairs) | 1130 (63 %); 37 more keep KiCad's default pair | 129 of 346 boards on every pair, 159 on none; USB 2.0 52 %, median 1.11× the target |
| Two layers (768 with pairs, 1085 pairs) | 814 (75 %); 32 more keep KiCad's default pair | 73 of 644 boards on every pair, 550 on none; USB 2.0 14 %, 83 % too high, median 1.32× the target |

Two-layer pairs are measured where a pour lies under them, so the figures flatter the board. USB 2.0 pairs there are 17 mm long at the median; 83 % of 863 are shorter than the 43 mm (t_r 0.5 ns) from which the mismatch acts, 68 % shorter than the 26 mm at 0.3 ns.

Width and gap stated by the pair's own class are inside the window for 74 % of 1137 pairs that run on an outer layer over the plane next to it, stackup stated (60 % of 129 when assumed). An assumed stackup can itself be the miss.

**Against the class width the pairs have now** (192 of the multilayer boards, 148 with target pairs) [M 2026-12-25]: of 242 pairs with a derived width and no stated one, the derived width is wider for 120, narrower for 36 and within 2 % for 86; median 1.01×, 90th percentile 1.72×. This is what the hazard proposes, on 64 boards; no board's routed width changes, since only haslamsynth writes the class.

## Open questions
- **Common 6-layer (LF/G/HF/HF/P/LF).** Ott says it is acceptable with careful decoupling; Hartley says it is "even worse". The selector should be plane separation and edge rate.
- **HS pairs: microstrip vs stripline.** TI says no stripline; Ott says bury HS signals (objective 4); TI SNLA426 and Efinix prefer coupled stripline at PCIe Gen4–5. TI does not explain its motive (possibly via stubs). VR: CONTESTED, so this needs a context switch.
- **Perimeter stitching.** Ott stitches the G/S/S/G periphery; LearnEMC warns this creates a cavity. See [emc-placement.md](emc-placement.md).
- Hartley's fix for the 6-layer stack is not in the transcript; no quantitative stackup scoring function exists.

## Sources
- [rules_highspeed_emi.md § 2](../../../research_notes/LLM%20driven%20PCB%20placement%20and%20routing/rules_highspeed_emi.md); [verification_rules.md § 1A, 2](../../../research_notes/LLM%20driven%20PCB%20placement%20and%20routing/verification_rules.md); [interface_rule_packs.md § 10](../../../research_notes/LLM%20driven%20PCB%20placement%20and%20routing/interface_rule_packs.md)
- Ott stack-up parts 1–6: https://hott.shielddigitaldesign.com/techtips/pcb-stack-up-1.html (through `-6.html`)

- See also [diff-pairs.md](diff-pairs.md).
