# High-current paths: trace and via ampacity, copper weight, busbars

Scope: canonical home for trace width / IR drop, via ampacity, copper weight vs fab minimums, busbars, HC rule IDs. Not here: thermal copper sizing -> [../thermal.md](../thermal.md); fab limits -> [../dfm-fab-limits.md](../dfm-fab-limits.md).
Keys: high current, ampacity, IPC-2221, IPC-2152, trace width, IR drop, via current, via ampacity, plating, copper weight, inner track width, inner ampacity, heavy copper, oz, busbar, press-fit, PowerBusbar, track_width, HC-01, PDN-07

## High-current checks to emit
1. Per-net I_max from regulator ratings and datasheets (LLM extraction); width and via counts computed (code); KiCad `track_width` constraints per net class from I_max and copper weight.
2. Size with IPC-2221 or IPC-2152, whichever asks for the wider track (IPC-2152 on outer layers above about 1.25 A at 10 K, 1 oz; `HASLAM_TRACK_HEAT`, [anchors-2611](../../../research/physics/anchors-2611.md#check-3-result-track-heating)); inner tracks with IPC-2221's inner width, the wider; plus an explicit IR-drop check; graph-based narrowest cross-section over tracks and zones.
3. Vias where current enters or leaves pads, not scattered: ≥ceil(I/I_via), default I_via from the conservative TI SLVA959 / IPC-2152 table (~0.8 A per 12 mil via); sources disagree 2.6× (log the conflict).
4. Copper weight is a stackup decision: heavier copper raises fab minimum track/space and can break fine-pitch footprints; surface it early ([../dfm-fab-limits.md](../dfm-fab-limits.md)).
5. Tens to hundreds of amps: press-fit busbars; the 100–200 µΩ transitions and the PCB layout around them are the limits.

## Trace width
- IPC-2221: I = k·ΔT^0.44·A^0.725 (A in mil², k = 0.048 external, 0.024 internal). For 1 A, 10 °C, 1 oz external: A = 16.3 mil² → 11.8 mil = **0.30 mm** (VR arithmetic VERIFIED). 5 A, same conditions: **2.77 mm** [C]. Blogs quoting 20 mil are wrong.
- **Inner tracks are sized by IPC-2221's inner width; evaluators read their rise (`heat.track`) by IPC-2152's inner fit.** IPC-2221 halves the outer current for inner layers; nobody measured that. IPC-2152 measured inner tracks and found them slightly cooler than outer ones, so the width is probably 1.4–4× wider than needed. It is kept because the narrower one is not proven for the copper haslam builds on. Source of the fit: Brooks and Adam, ["Trace Currents and Temperatures Revisited"](https://mathscinotes.com/wp-content/uploads/2016/06/pcbtempr.pdf), 2015, Table 3-1 and Appendix 6 (opened 2026-12-24): ΔT = K·I^a·W^b·Th^−1.52 per copper weight. Code: `haslam/src/haslam/physics/ipc2152.py`. Widths in mm at 10 K [C]:

  | Inner copper | Law | 1 A | 3 A | 5 A |
  |---|---|---|---|---|
  | 35 µm | IPC-2221 inner (used) | 0.78 | 3.56 | 7.19 |
  | 35 µm | IPC-2152 conservative chart, SMPS.us fit | 0.29 | 2.10 | 5.30 |
  | 35 µm | IPC-2152 inner fit | 0.25 | 1.67 | 4.04 |
  | 15.2 µm (JLCPCB's default) | IPC-2221 inner (used) | 1.80 | 8.19 | 16.6 |
  | 15.2 µm | IPC-2152 conservative chart, SMPS.us fit | 0.66 | 4.83 | 12.2 |
  | 15.2 µm | IPC-2152 inner fit | 0.53 | 3.92 | 9.9 |

  - **2 oz: confirmed.** The paper reproduces IPC-2152's own 2 oz inner chart (Figure A-28); points read off it agree with the fit within 15 %.
  - **1 and 0.5 oz: one pair of authors only.** Their digitized data agree with the fit within 15 % at 1 oz. At 0.5 oz the fit is up to 16 % cool on the narrowest tracks and up to 40 % hot on wide ones. The charts themselves were not seen. KiCad's calculator uses the same coefficients, so it is no second source.
  - **Second fit, other author:** SMPS.us's fit of IPC-2152's conservative chart for inner and outer tracks ([Altium's calculator](https://resources.altium.com/p/using-ipc-2152-calculator-designing-standards)) asks for 1.1–1.3× the inner fit's width.
  - **Heat solver, no plane, at the fit's 10 K width, 0.5–5 A:** 4.5–8.5 K on a 1.6 mm board, 6–11 K on 0.8 mm. So no margin is left on a thin board, before any neighbouring hot track. At IPC-2221's width the 0.8 mm board gives 2–5 K.
  - A plane 0.2 mm away cools an inner track 2.4–2.7× in the solver: a model result with no measurement behind it.
  - **To narrow the design width:** read IPC-2152's 0.5 and 1 oz inner charts (Appendix A) and its board-thickness figures, or measure a coupon with JLCPCB's 0.5 oz inner copper at 0.8 and 1.6 mm.
- IPC-2152 is chart-based. It corrects for copper weight, board thickness and plane proximity, usually allows more current, and shows internal traces near planes are not as derated as IPC-2221 implied. A plane within about 0.5–1 mm acts as a heatsink ([semiconductor.tools](https://semiconductor.tools/blogs/07-ipc-2221-vs-ipc-2152)) [S].
- **Wide tracks run hotter by IPC-2152 than by IPC-2221.** Brooks and Adam's fit of the IPC-2152 data, ΔT = 215.3·I²·W^−1.15·Th^−1 (mils; [PCD&F 2015](https://pcdandf.com/pcdesign/index.php/editorial/menu-features/10122-thermal-management-1506)) [P], is what KiCad's track-width calculator now uses ([source](https://gitlab.com/kicad/code/kicad/-/raw/master/common/track_width_calculations.cpp)) [P]. It has no plane, so it is the conservative case. A plane on the far side of a 63 mil board halved the rise in their test.

  | 3 mm track, rise (K) | 5 A | 8 A | 10 A | 12 A | 15 A |
  |---|---|---|---|---|---|
  | 1 oz, IPC-2221 / IPC-2152 | 9 / 16 | 25 / 41 | 42 / 65 | 64 / 93 | 106 / 145 |
  | 2 oz, IPC-2221 / IPC-2152 | 3 / 8 | 8 / 21 | 13 / 32 | 20 / 47 | 34 / 73 |

  IPC-2152 width at 10 K, 1 oz: 4.6 mm at 5 A, 15 mm at 10 A (IPC-2221: 2.8 and 7.2) [C].
- Rohm conservative design values: **>1 mm per A (1 oz), >0.7 mm per A (2 oz)**; 2 A → 0.53 mm for a 20 °C rise ([Rohm](https://fscdn.rohm.com/en/products/databook/applinote/ic/power/switching_regulator/converter_pcb_layout_appli-e.pdf)) [P].
- IR drop: ΔV = I·R, R = ρL/(w·t), ρ_Cu ≈ 1.72e-8 Ω·m, 1 oz ≈ 35 µm.
- [TI SLAA896](https://www.ti.com/lit/pdf/slaa896) (FR-4, 1 oz, 62 mil board) [P], width → DC R / current:

  | Width | DC resistance | Current |
  |---|---|---|
  | 30 mil | 9.68 mΩ/in | 3.18 A |
  | 40 mil | 7.08 mΩ/in | 3.63 A |
  | 50 mil | 5.58 mΩ/in | 4.32 A |
  | 80 mil | 3.41 mΩ/in | 5.55 A |

## Via ampacity

| Source | 8 mil | 10 mil | 12 mil | 16 mil | Other |
|---|---|---|---|---|---|
| TI SLVA959 (IPC-2152, 1 oz, 10 °C) [P] | 0.55 A | 0.81 A | **0.84 A** | 1.1 A | 6 mil 0.2 A |
| TI SLAA896 (epoxy-filled; R / L / I) [P] | — | 1.3 mΩ / 1.32 nH / 2.01 A | 1.1 / 1.26 / **2.21 A** | — | 4 mil 2.9/1.61/1.4; 6 mil 2.1/1.48/1.53; 18 mil 0.7/1.14/2.72 |
| Calculators [S] | — | — | 0.3 mm ≈1.9 A (25 µm plating), 1.6 A (20 µm) | — | others say 0.8–1.0 A; ~1.1 mΩ per via in 1.6 mm board |

- Plating thickness matters more than drill size.
- SLYT614 / SLVA773: ≥1 via per amp [P]. SLVA959: "Minimize the number of layer jumps in the high current path." The trace feeding a via largely sets its temperature: measured vias ran cooler than their traces ([Brooks and Adam 2019](https://signalintegrityjournal.com/articles/1459-vias-are-cooler-than-we-think) [S]), so the table is conservative.
- **SLVA959's table is IPC-2221's internal curve (k = 0.024) on the barrel cross-section π(d+t)t at t ≈ 20 µm** [C]: that gives 0.62 / 0.72 / 0.80 / 0.98 A at 8 / 10 / 12 / 16 mil, within 13 % of the table. Its 6 mil row (0.2 A) fits none. The calculators' 1.6–1.9 A is the external curve (k = 0.048) on the same area, as KiCad's via calculator does ([source](https://gitlab.com/kicad/code/kicad/-/raw/master/pcb_calculator/calculator_panels/panel_via_size.cpp)) [P].
- **IPC-2152: "the cross-sectional area of a via should have at least the same cross-sectional area as the conductor"**, with several vias when one is too small (quoted by [Brooks and Adam 2019](https://signalintegrityjournal.com/articles/1459-vias-are-cooler-than-we-think)) [P]. Their measurement: one 10 mil via under 4.75–8.55 A stayed within 4 °C of its trace, because the trace sets the via's temperature. Both rules are therefore conservative for a via's own heating.
- Plating: IPC-6012 class 2 asks a 20 µm average hole wall, class 3 25 µm ([JLCPCB summary](https://jlcpcb.com/blog/ipc-6012-standards)) [S]. A fab may plate less at points (class 2 thin spots 18 µm).

## Copper weight
- JLCPCB min track/space by weight (1 oz 0.10 mm … 4.5 oz 0.30 mm; >2 oz 2-layer only; ML outer 1–2 oz) -> [../dfm-fab-limits.md](../dfm-fab-limits.md#jlcpcb-detail).
- TI SNVA419 [P]: ≥1 oz for all DC-DC designs, 2 oz above 3 W, 4 oz above 6 W dissipation.

## Busbars
- Würth ICS PowerBusbar ([overview](https://www.powerelement.com/media_content/pdf1/product-overview-powerbusbar-pcb-en.pdf)) [P]:
  - Busbar, press-fit Powerelements and PCB pressed in one operation, no extra fixing. Order: Powerelement → PCB → busbar.
  - Replaces thick-copper PCBs or inlays.
  - Capacity "must be considered in the context of the overall system". PCB to IPC-A-600 + Würth press-fit spec.
- Würth datasheet [S]: busbar 1.0–1.5 mm; PCB ≤2.0 mm FR-4; press-in force 60–350 N per pin, retention 60–80%; press-fit transition 100–200 µΩ. The limit is usually the PCB layout or the external connection.
- Laminated (overlapping, opposite-current) DC-link conductors cancel fields and cut inductance ([AtlasPCB](https://www.atlaspcb.com/blog/heavy-copper-pcb-design-power-electronics-bus-bar/)) [V].

## High-current rule IDs
RPA §14 [I].

| ID | Rule | Numeric | Check | Sev |
|---|---|---|---|---|
| HC-01 | Each high-current net gets I_max; minimum width per layer + IR drop | ~0.30 mm at 1 A (IPC-2221, scale non-linearly) | Narrowest cross-section along every path (track/zone graph) | S2 |
| HC-02 | ≥ceil(I/I_via) vias at the pad where current enters or leaves | I_via default 0.8 A (12 mil, 1 oz, 10 °C) | Count vias within r of each pad | S2 |
| HC-03 | Heavy-copper layer vs fine-pitch footprints | ≥2 oz → ≥0.15–0.16 mm space | Pad gaps vs fab min-space for the weight | S1 |
| HC-04 | Supply/return overlapped on adjacent layers or side by side | Minimise enclosed area | Loop-area metric for supply+/return pairs | S2 |
| HC-05 | Busbar/press-fit keep-outs; no sensitive nets under busbars; transitions are hot spots | 100–200 µΩ per transition | Rule areas from busbar footprints | S2 |
| HC-06 | Kelvin shunts with pads not shared with the power path | [current-sense-kelvin.md](current-sense-kelvin.md) | Tap inside the pad | S1 |
| PDN-07 | Size power traces and pours with IPC + IR drop | as above | Per-net minimum width vs regulator rating | S2 |

## How haslam applies these
- **Track width.** The critical router sizes current-carrying copper at IPC-2221 (10 K, or the intent's `dT_max_K`). Its 3 mm cap (`rail_max_mm`) binds above ~5.3 A on 1 oz, and no haslam stage then adds a pour (the power-copper pass also stops at 3 mm). So copper narrower than its IPC width, a capped track or a branch left to the general router at the class width, reports a hazard: its rise by IPC-2221 and IPC-2152, `warn`, or `block` when even the expected current (without the 3× E5 margin) takes it from 50 °C past FR-4's 130 °C, `warn` past 105 °C (aluminium electrolytics and many connectors are rated 85–105 °C), or `info` within 1.2× of the IPC width and below 105 °C ([critical-net-routing](../../routing/critical-net-routing.md)).
- **Vias.** Count = max(⌈I / I_via⌉, the equal cross-section count), I_via the SLVA959 fit above for the via's drill at 20 µm plating (`critical_physics.vias_needed`): 2 vias for 1 A and 5 for 4 A at 0.3 mm, 13 for 10 A. Overrides: `via_A` (1.0 is TI's one per amp), `via_plating_mm`. Too few placed is a hazard.
- **One plating everywhere:** 20 µm and π(d+t)t in the router, the DC and heat evaluators (`haslam.materials`).

## Open questions
- **SLAA896 vs SLVA959:** 2.21 A vs 0.84 A at 12 mil. SLVA959 matches the internal curve and SLAA896 the external one on the same barrel (above); neither states its assumptions.
- **IPC-2152 chart values** were not verified (paywalled), and calculators disagree. The 0.5 and 1 oz inner charts are the ones that matter for JLCPCB boards (Trace width, above). The cooling by a nearby plane needs a measurement: a fabricated coupon with the same inner track over and away from a plane.
- **Not read:** copper-inlay and coin rules, and the Würth press-fit hole spec.
- Read for the 2026-11 via and cap decisions: TI SLVA959B §3.1, KiCad `track_width_calculations.cpp` and `panel_via_size.cpp`, Brooks and Adam (PCD&F 2015; SI Journal 2019).

## Sources
- [rules_power_rf_analog_dfm.md § 2, § 11, § 14](../../../../research_notes/LLM%20driven%20PCB%20placement%20and%20routing/rules_power_rf_analog_dfm.md); [verification_rules.md § 1B](../../../../research_notes/LLM%20driven%20PCB%20placement%20and%20routing/verification_rules.md)

See also: [../thermal.md](../thermal.md), [../decoupling-pdn.md](../decoupling-pdn.md), [../dfm-fab-limits.md](../dfm-fab-limits.md)
