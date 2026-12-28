# Switching-converter hot loops: membership, measured loop inductance, plane proximity

Scope: canonical home for switching-converter hot-loop rules shared by every topology doc in this folder: membership, loop inductance vs area and plane distance, vertical vs lateral loops, area tiers, estimator. Not here: per-topology numbers -> topology docs (table below); checker implementation -> [../checkers-power.md](../checkers-power.md).
Keys: hot loop, loop inductance, nH, di/dt, overshoot, CIN_HF, vertical loop, lateral loop, plane distance, image plane, AN-139, SNVA803, EPC WP010, simulated or measured, loop inductance anchor, SLYT682, SNVA731, INTVCC loop, loop area tiers, PWR_HOT

## Hot-loop rules (all topologies)
1. Hot loop = branches whose current steps 0 → I at each switching edge. Every source ranks it first: make it smallest, place it first, CIN on the IC's layer (hard, integrated converters), solid plane on the next layer (a vertical loop closes through it).
2. Membership follows from topology (table below): code derives it from the netlist; the LLM only confirms the topology from the datasheet. Detector: topology classifier ([../checkers-power.md](../checkers-power.md)) → member list → ordered pad polygon.
3. Score loop inductance, not mm. Estimator inputs: area, L1→L2 dielectric, via count. No open source gives a measured nH for a dimensioned converter loop, so absolute nH is uncalibrated ([what each source measured](#what-each-source-measured)): SNVA803 and EPC fix the order of magnitude and the ranking of layouts, AN-139 (10 × 10 cm test loop; 187 vs 13 nH) the plane-distance trend. Report nH, overshoot = L_est × di/dt (warn if >0.2 × V_DS,max, IRP §11), and EPC-style efficiency impact.
4. Via count and next-layer GND coverage (loop hull + 1 mm) are scored through the estimate, not gated, so vertical loops (vias to the first inner plane, SNVA803/EPC) stay legal. Area tiers are soft; never treat a mm number as DRC. No primary source gives a pass/fail loop area.
5. Second priority: the INTVCC/driver loop.
6. Stackup: ≥4 layers with L1–L2 dielectric ≤0.127 mm under power stages (soft, strong); prefer vertical loops on multilayer boards when there is room.
7. Exception: supplies ≥100 W may need an isolated return (Hubing; Open questions).

## Hot-loop principle
- AN-139 calls the loop carrying fully switched AC current the "hot loop" and the dominant EMI source. The on- and off-cycle loops are not the ones to optimise. CIN sources all the AC currents, and they end at COUT ([AN-139 mirror](https://theengineer.markallengroup.com/production/content/uploads/2015/01/an139f.pdf) [P]).
- After the hot loop, the order is: small SW copper → inductor next to SW → COUT → FB by Kelvin connection at COUT, away from SW and L → one quiet AGND tie.
- Physics: V = L·di/dt. At more than 5 A/ns, 2 nH gives 10 V of overshoot ([TI SLYT682](https://www.ti.com/lit/pdf/slyt682) [P]). 1 nH × 1 A/ns = 1 V.
- Overshoot criterion where a loop is designed (placer, router prices, stage search, `haslam.physics.criteria`): report nH, overshoot = L_est × di/dt and EPC-style efficiency impact; the switch-node peak V_in + overshoot ≤ 0.85 × V_abs. The evaluators' price is the next point. Their finding is a **warning above V_abs itself, never a block** (hazard `overshoot_over_abs_max`), because no estimate of the ring has been confirmed on a board yet; the place report still blocks a loop whose estimate passes a known V_abs. V_abs is the switch's rating (its SW-pin transient rating when the datasheet gives one) or a prior one ladder step above 1.25 × V_in. The 0.85 sits between ECSS-Q-ST-30-11C's 80% V_DS derating and Vishay AN-1005's "typically 90% or less"; TI SLYT465 keeps a 30 V FET under 20 V. The older "warn if > 0.2 × V_DS,max (IRP §11)" has no primary source and is not used ([component-priors](../../../research/physics/component-priors.md#overshoot)).
- Ring estimate of the evaluators ([Ring estimates compared](#ring-estimates-compared), `haslam.parts.ring`): from the output capacitances, the recovery charge and the gate drive where the records of both MOSFETs and of the driver give them, else L·I/t, which reads low and says so. The observation's `ring` names the form, its inputs, what is missing, the typical and the top share of the rating, and whether the bus and the rating are assumed. An assumed rating or bus gives no finding: with an assumed bus one is made only if it holds at the lowest voltage of the assumed range, and otherwise a note names the fact to state.
- Price of the evaluators (`harm.price`, `harm.rating_u`): the part of the peak above V_abs. With u = (bus + ring) / V_abs, a peak up to the rating (u ≤ 1) costs nothing and is reported as the share it uses; above it the price is φ(u) − φ(1) = (u − 1) + 4(u − 1)², the slope and barrier φ gives every limit exceeded. The unit is the rating itself. The ring is the estimate above.
  - The rating's source is in the observation's `ring` and in its reference: recorded, stated or assumed. An assumed one is a multiple of the bus, so that at each corner the switch stands the bus it is on: typically the next standard rating from 1.25 ×, over 1.2 to 6 × (10-90 % of the 70 converter cells on 62 corpus boards whose rating is on record and whose bus the board states).
  - A bus beyond the rating is the parts' fault. Above the rating the price counts at most the ring. A known bus there is a block; an assumed one stays a note with the whole share.
  - Between 85 and 100 % the note says "near the limit".
  - The adverse corner of a cell is steered by the share, which moves where the price does not (`haslam.excite.beliefs.corners`: `limit`). Where another pair of the cell costs more at another corner, the corner of the higher total is taken.
  - Stored evaluations: an overshoot observation with `u_scale: rating` has u on this scale, and the stage's limit is `overshoot.rating`. Without it u is the ring over the headroom to 85 % of the rating, priced as before and never compared with the new one.
  - Limits: the ring is the peak at the package's terminals, the die sees more; the larger ring of both switches is held against the lower rating; the switch node's undershoot is not judged.
- A known bus at or above a known V_abs, before any ring, is a statement about the parts (hazard `bus_over_rating`, a block). The evaluation's `bus_limits` give the highest bus voltage at which this layout's estimated peak stays within V_abs, at the typical point and at the worst corner.

## Hot-loop membership by topology
[I] (derived from circuit analysis; consistent with AN-139 and [TI SNVA731](https://www.ti.com/lit/an/snva731/snva731.pdf) [P]):

| Topology | Hot loop (place first, tightest) | Not hot (continuous current) | Notes / doc |
|---|---|---|---|
| Buck | CIN_HF+ → HS switch / VIN pin → SW → LS switch or diode / PGND → CIN_HF− | L, COUT | Integrated parts: CIN_HF + PVIN + PGND. CIN_HF is the smallest-package ceramic. [buck.md](buck.md) |
| Boost | LS switch (SW→PGND) → rectifier / HS (SW→VOUT) → COUT_HF → PGND | L, CIN | SNVA731: "the most critical PCB feature". [boost.md](boost.md) |
| Inverting buck-boost | CIN, switch, rectifier and COUT in one series loop | L | Both caps are hot. [buck-boost-sepic.md](buck-boost-sepic.md) |
| 4-switch buck-boost | Input half-bridge + CIN; output half-bridge + COUT | L | One HF cap per half-bridge. |
| SEPIC / Ćuk | Switch → coupling cap → rectifier → COUT → GND → switch | L1, L2, CIN | Inference only. |
| Flyback | Primary, clamp, secondary and bias loops | Output LC post-filter | [flyback-offline.md](flyback-offline.md) |
| Half-bridge gate | Driver OUT → gate → Kelvin source → return; C_BOOT ↔ HB/HS | — | [gate-drive-bootstrap.md](gate-drive-bootstrap.md) |
| LDO | No switching loop | — | Thermal dominates. [ldo.md](ldo.md) |

## Measured loop inductance vs plane distance
AN-139 Table 1, a 10 × 10 cm loop at 27 MHz [P], VERIFIED by VR:

| Configuration | Plane distance | L | Factor vs 0.12 mm |
|---|---|---|---|
| Single-layer open loop | — | 187 nH | 14.4× |
| Inner-copper shorted loop | — | 141 nH | 10.85× |
| Solid plate | 1.5 mm | 42 nH | 3.23× |
| Rectangle, no overlap | 1.5 mm | 53 nH | 4.08× |
| Thin plane | 0.5 mm | 23 nH | 1.77× |
| Thin plane | 0.27 mm | 21 nH | 1.61× |
| Paper-thin insulation (text says 0.13 mm) | 0.12 mm | 13 nH | 1.0× |

- Method: the loop resonates with C = 400 pF and L = 1/((2πf)²C); the table's f column runs 18.4 MHz (open loop) to 69 MHz (0.12 mm), and every printed L follows from its f within 0.5 nH. The note's text says "27 MHz"; no row is at 27 MHz. Trace width, loop drawing and the capacitor's own inductance are not given [P].
- Against our image-plane law: fails with a 3 mm trace (every row 35–334 % high); the four plane rows fit within 14 % with a 13.5–16 mm equivalent trace and a 10 nH fixture term, which leaves two degrees of freedom. The table fixes the shape L − L0 ∝ h, not the magnitude ([anchors-2611](../../../research/physics/anchors-2611.md#check-1-result-an-139)).
- On the same test loop, a next-layer plane on a ≥4-layer board has ">3× less" inductance than a 1.5 mm 2-layer board and ">14× less" than a single-layer board. The mechanism is mirror eddy currents in the plane.
- [Kueck Pt 2](https://www.analog.com/media/en/technical-documentation/technical-articles/Kueck_Layout_power_supply_part_2.pdf) recommends ≥4 layers, because a 2-layer board's shield sits more than 1 mm away.

## Second hot loop
 The INTVCC/driver decoupling loop carries about 20 dB less RF energy than the input-cap loop. Make it small and shield it with a solid next-layer plane (AN-139 p.6; [Kueck Pt 1](https://www.analog.com/media/en/technical-documentation/technical-articles/kueck_layout_power_supply_part_1.pdf)) [P].

## What each source measured
Primary texts re-read 2026-12-24.

| Source | Measured | Not measured |
|---|---|---|
| EPC WP010 | Efficiency, power loss and switch-node overshoot of prototype boards; "around 2 nH" for its Si MOSFET board, method not stated | Loop inductance against board thickness and inner-layer distance (Fig. 7: "were simulated"), so the 65 % and 80 % figures below; how the nH axis of the efficiency and overshoot plots was obtained is not stated |
| TI SNVA803 | Switch-node waveforms | "greater than 1 nH" and "less than 500 pH": no method, model or fixture given |
| AN-139 Table 1 | L of a 10 × 10 cm loop by resonance ([below](#measured-loop-inductance-vs-plane-distance)) | A converter loop; trace width and fixture inductance not given |

Agreement of our model with the EPC curves is model against model; agreement with SNVA803 is a check against two bounds of unknown origin.

## Lateral vs vertical loops
- **TI SNVA803** (LM5146-Q1, [PDF](https://www.ti.com/lit/pdf/snva803)) [P]:
  - A lateral loop of about 20 mm² is stated as >1 nH, even over an L2 image plane.
  - A vertical loop using L2 as the return has an area of 2 mm² and is stated as <500 pH; about 4 V less overshoot (measured).
  - Four 10 nF 0402/0603 caps at the HS drain, grounded to L2 through multiple 12 mil (0.3 mm) vias.
  - SW polygon = inductor pad + minimum FET connection; SW and BST routed on one layer.
- **EPC** ([WP010](https://epc-co.com/epc/Portals/0/epc/documents/papers/Optimizing%20PCB%20Layout%20with%20eGaN%20FETs.pdf); [slides](https://epc-co.com/epc/Portals/0/epc/documents/presentations/High-Performance%20Layout%20Techniques%20to%20Maximize%20GaN%20Device%20Performance.pdf)) [P]:
  - Raising loop inductance from 0.4 to 2.9 nH costs more than 4% efficiency (1 MHz, 12→1.2 V; efficiency measured).
  - Overshoot is 100% of V_in at 1.6 nH vs 30% at 0.4 nH (overshoot measured).
  - The "internal vertical" layout, called "optimal", uses the first inner layer as the return. It gives about 65% lower inductance than the best conventional loop (simulated), and +0.8% / +1% full-load efficiency over the vertical and lateral loops.
  - A vertical loop's inductance rises by up to 80% when board thickness doubles from 31 to 62 mil (simulated).
  - Lateral loops depend on shield distance: 4, 12 and 26 mil were tested, and 4 mil was best.
  - Benchmark loops: Si MOSFET about 2 nH ("measured", method not stated), eGaN about 1 nH.
- **DTU** ([IAS 2020](https://orbit.dtu.dk/files/236953218/IAS_accepted_PCB_for_GaN_2020.pdf)) [S] prefers vertical loops on multilayer boards, but notes they are harder to characterise (via effects).
- **TI SLYT682** [P]: use a minimum-thickness shield dielectric (for example a 5-mil core) and avoid vias in the hot loop, so noise current stays on the top layer.

## Ring estimates compared

Estimated over simulated peak above the bus, for 760 transients of half bridges of discrete MOSFETs with their makers' models (12, 24 and 48 V; 2026-12-26) [C]. The simulation stands for the switch, not for a board: no measured ring of a board with a known loop has been compared.

| Estimate | Median | 10–90 % | Within a factor of 2 |
|---|---|---|---|
| L·I/t, t the class range | 0.07 | 0.01–0.54 | 11 % |
| L·I/t, t from the MOSFET's gate charge and its driver | 0.39 | 0.10–1.00 | 39 % |
| charges (`haslam.parts.ring`) | 1.45 | 0.54–3.37 | 57 % |

- The charge form's median is 1.24 at 12 V, 1.76 at 24 V and 1.03 at 48 V, where its 10–90 % spread is widest (0.28–8.5).
- L·I/t misses what drives the ring at turn-on: the other switch's output charge and its body diode's recovery current. The ring can exceed the bus voltage: [TI SLYT465](https://www.ti.com/lit/pdf/slyt465) measures a peak of 18 V at the node on an 8 V bus [P].
- Switches inside a converter were not part of the comparison. Their records give no charges, so L·I/t stands for them.

## Loop-area thresholds

| Threshold | Value | Evidence |
|---|---|---|
| Order of magnitude | 20 mm² lateral → >1 nH; 2 mm² vertical → <0.5 nH | SNVA803 [P], stated without a method |
| Tiers (IRP §8) | ≤2 mm² excellent, ≤10 mm² acceptable, >20 mm² poor (IRP calls it `fail`; a soft score, not a reject) | [I] |
| Blog target | <10 mm² | [embeddedhardwaredesign](https://embeddedhardwaredesign.com/dc-dc-buck-converter-pcb-layout-design-guidelines/) [V] |
| Boost target | <1 cm² | [Firgelli calculator](https://www.firgelliauto.com/blogs/engineering-calculators/boost-converter-calculator) [V] |
| `max_mm2: 15` | YAML example in RPA | Unsourced |

## Edge rate
 LearnEMC: transition times longer than about 1% of the switching period noticeably reduce efficiency [P]. Slowing edges (for example a series bootstrap resistor) trades efficiency for EMI ([Richtek AN045](https://www.richtek.com/Design%20Support/Technical%20Document/AN045)) [S].

## Open questions
- **Hubing** ([LearnEMC](https://learnemc.com/not-so-good-emc-design-guidelines)) [P]: the "one layer over an adjacent plane" advice "can be misleading … supplies generating 100 Watts or more may require an isolated return". This needs a power-level context switch.
- **No primary loop-area limit.** EPC's 0.4 vs 1.6 nH and AN-139's 13 vs 187 nH are performance data, not limits (VR §3).
- Estimator uncalibrated: no published case gives both the loop's dimensions and a measured nH (a 2025 GaN loop, [Electronics 14:2935](https://www.mdpi.com/2079-9292/14/15/2935), measures 3.02 / 2.60 / 2.34 nH by VNA but prints no dimensions [S]); a coupon or a dimensioned eval board would settle it.

## Sources
- [rules_power_rf_analog_dfm.md § 1, § 20](../../../../research_notes/LLM%20driven%20PCB%20placement%20and%20routing/rules_power_rf_analog_dfm.md); [verification_rules.md § 1B, § 2, § 3](../../../../research_notes/LLM%20driven%20PCB%20placement%20and%20routing/verification_rules.md); [interface_rule_packs.md § 8](../../../../research_notes/LLM%20driven%20PCB%20placement%20and%20routing/interface_rule_packs.md)
- primary: AN-139, SNVA803, EPC WP010, SLYT682, SNVA731 (linked above)

See also: [buck.md](buck.md), [boost.md](boost.md), [../checkers-power.md](../checkers-power.md), [../decoupling-pdn.md](../decoupling-pdn.md)
