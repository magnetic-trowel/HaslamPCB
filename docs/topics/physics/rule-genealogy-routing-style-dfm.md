# Rule genealogy: routing style, geometry, vias, pours, DFM, placement method

Scope: origin, governing physics, verdict and replacement budget for rules R01–R46. Not here: one-line derivations -> [derivation-audit-table](derivation-audit-table.md); codes -> [legend](rule-genealogy-power-analog-thermal.md#legend); corner and copper physics -> [power-copper](power-copper.md).
Keys: R01-R46, 45° routing, octilinear, any-angle, Manhattan, 90° corners, acid traps, teardrops, thermal reliefs, ground fill, pours, via aspect ratio, annular ring, tombstoning, V-score, placement order, overloaded proxies, style channel

**Results**
- Routing *style* (45°, Manhattan layer bias, few turns, teardrops, thermal reliefs, acute-angle bans) is mostly **manufacturing legacy, tool limitation and human cognition**. Manhattan costs 27% mean path length over any-angle [C] (octilinear: R02). Keep 45° for editability; allow non-45° only where physics or mechanics pays: RF bends (Douville–James miter), flex bends, HV edges, power pours with pulse current.
- DC corner cost: rounded bend 0.50 squares, inner fillet 0.24 [C] (sharp: R01). Real corner effects: RF on thick substrates, inner-corner current crowding (pulse/fusing), possibly kV ESD.
- "Short", "wide", "no vias", "keep away" are **overloaded proxies** for 2–5 basis quantities each; never let the LLM emit one without the quantity it means (RG10). "Wide" lowers L only with a close return (L ∝ h/w); off-plane 16× wider lowers L ~48% [C].
- Pour/fill rules change sign with layer count: 2-layer → stitched return pour mandatory (it *is* the return plane; [two-layer boards](../rules/si-fundamentals.md#two-layer-boards-the-return-path)); multilayer with planes → fill harmless beyond ~2h, pointless or harmful closer; fill only if s ≥ 2h and every island stitched below λ/10 at f_max (RG20) [C]; multilayer without planes → the inner ground fill becomes the return plane, as on 2-layer (R28: physics −17% to −21% on plane-free boards, no added unconnected or errors).
- Placement-method rules (template first, critical first, freeze) are cognition and sequential-tool workarounds that order work by **budget dominance**; derive the order from budget sensitivity instead (RG37).

[C] = [rg_proxies.py](../../../tools/research/physics/rg_proxies.py), [rg_corners.py](../../../tools/research/physics/rg_corners.py), [rg_fill_and_decaps.py](../../../tools/research/physics/rg_fill_and_decaps.py). Split every layout score into physics (gates), manufacturing (yield margin) and style (Cg/Tl conventions) channels ([what-good-looks-like](../workflow/what-good-looks-like.md)); R02, R11, R40, R44 go to style and never block physics.

## Geometry and routing style ([what-good-looks-like](../workflow/what-good-looks-like.md), [myths-and-contested](../rules/myths-and-contested.md))

| ID | Rule | Orig | Physics (basis: equation; binds when) | Verdict | Replacement [cost] |
|---|---|---|---|---|---|
| R01 | No 90° corners | Hb (MECL 1971) + Mf (etch era) | **Z**: corner −20 dB at ~3/h GHz·mm; **R**: corner = 0.56 □ [C corners] | X for digital below ~10 GHz on thin dielectrics; see S46 for RF | corner Γ only for RF/≥10 Gb/s classes [CF] |
| R02 | Route at 45° everywhere | Tl+Cg+Mf | **Cog**: path +5.5% mean, +8.2% max vs any-angle [C §O] | R as convention; physics-neutral | style channel [GE] |
| R03 | Curves / any-angle routing | Cg cost | **Cog**: ≤8% shorter than 45°; no L or Z benefit at board scale | M: real benefit for RF bends, flex strain, HV edges; costs editability | allow per net class (RF, flex, HV) [GE] |
| R04 | No acute angles (acid traps) | Mf legacy | **Fab**: etch pockets with immersion etchants; modern spray etch mostly fixed [S] | C except <0.1 mm features and flex | fab DFM pocket check [GE] |
| R05 | Short and direct | Sp | **L**, **R**, **Z** (delay, loss), **M**, **Cm** all scale with length | M: A when "short" leaves the plane or crosses a slot ("longer over plane beats short off-plane") | evaluate each quantity [mixed] |
| R06 | Minimise vias | Sp | via **L** 0.1–1.3 nH [C §D], stub **Res**, plane perforation, **Fab** cost | M: vias *help* decap mounting, thermal and current paths | per-via budgets per class [CF/FW] |
| R07 | Constant width, no necking | Ph+Mf | **Z** step Γ=(Z2−Z1)/(Z2+Z1); neck shorter than ~t_r/6 is invisible | C at low speed; R for RF | Γ·(neck delay/t_r) [CF] |
| R08 | Width by net class (signal 0.15–0.25 mm, power wider) | Sp+Cg | **Z** for controlled nets; **R**/**Th** for current | M | width from Z0 target or I/IR budget [CF] |
| R09 | Wide = low inductance | Sp | **L**: off-plane strip 20 mm: 21.8→11.4 nH for 0.25→4 mm; over plane L′ ∝ h/w for w ≫ h [C §B] | M: A off-plane, R over a close plane | L estimate [CF] |
| R10 | Route over the plane even if longer | Ph | **L** ∝ h | R | [CF] |
| R11 | Layer direction bias (H/V per layer, Manhattan) | Tl (router channels) + Ph | broadside **M**/**Cm** only between adjacent signal layers without a plane between | R for routability; physics only for S19 | overlap-length coupling check [2D] |
| R12 | Neat parallel bus routing | Cg | **M**/**Cm** grow with parallel length (Olney) | A | coupled-length budget [CF] |
| R13 | Length-tune with serpentines | Ph | **Z**, **M**: delay match vs self-coupling and loss | R when timing-limited | see S25 [2D/SP] |
| R14 | Keep traces off board edge (≥2h) and copper ≥0.2 mm from routed edge | Ph+Mf | edge fringing → **Vcm**; routing tolerance ±0.2 mm | R | k·h + fab tolerance [2D/LU] |

## Vias and fan-out ([dfm-fab-limits](../rules/dfm-fab-limits.md), [placement-methodology](../rules/placement-methodology.md))

| ID | Rule | Orig | Physics | Verdict | Replacement [cost] |
|---|---|---|---|---|---|
| R15 | No vias in hot loop / RF line / ESD path / crystal lines | Ph | **L** (hot loop, ESD), **Z** (RF), **Cm** (crystal) | R; one slogan, four quantities | per-class budget (nH, Γ, fF) [CF/PEEC] |
| R16 | One via per power pad, never shared (Feranec) | Ph | **L**/**M**: shared via carries two pins' current | R for BGA power | per-pin nH [PEEC] |
| R17 | Dog-bone ≥0.8 mm pitch; via-in-pad below | Mf+Ph | **Fab** escape geometry; **L** lower with VIP | R | [GE] |
| R18 | Teardrops | Mf+Ph | **Fab**, **Mech**: drill breakout margin at trace junction; stress at neck (flex, cycling) | C on rigid boards with ≥0.15 mm traces and normal rings; R for HDI and flex | breakout probability from drill σ and ring [GE] |
| R19 | Annular ring ≥ fab minimum | Mf | **Fab**: drill position tolerance | R | [LU] |
| R20 | Via aspect ratio ≤10 (or 8) | Mf | plating throw → barrel thickness (**Th**, **R**, reliability) | R | [LU] |
| R21 | Tent/plug policy; no open via in pad | Mf | **Fab**: solder wicking, voids | R | [LU] |
| R22 | Merged antipads form slots | Ph | **L** detour (Ott: separate holes ≈ no slot) | R | void-polygon slot length [GE] |
| R23 | Remove non-functional pads | Ph+Mf | **Z**/**Res**: pad capacitance on stubs; also drill wear | R ≥ ~5 Gb/s | [FW/LU] |
| R24 | KiCad stitching default max(2 mm, 2× via) | Tl | **Res** | C for most boards | pitch from the isolation target (S37) [CF] |

## Pours, planes and reliefs

| ID | Rule | Orig | Physics | Verdict | Replacement [cost] |
|---|---|---|---|---|---|
| R25 | Thermal reliefs on plane connections | Mf (hand/wave soldering) | **Th** 4 spokes 0.25×0.5 mm ≈37 K/W; adds ~50–90 pH and 0.25 mΩ [C §I]; in reflow the pad follows the plane either way (audit D7) | M: needed for hand/wave/TH; no physical basis in reflow, which contradicts vendor 0201/0402 balance guidance and needs an assembly test; harmful on sub-nH loops and >~3 A pads | per-pad process heat balance vs ΔL, ΔR [TN] |
| R26 | Direct-connect thermal and power pads | Ph | **Th**, **R**, **L** | R | same check [TN] |
| R27 | Pour all unused copper (2-layer) | Ph | **L**: the pour becomes the return plane if stitched | R on 2-layer when stitched and continuous | return-path map [2D] |
| R28 | Ground fill on multilayer | Hb | **Z** −1.2% at 2h (S18); floating islands **Res**; with no plane the inner fill *is* the return: physics −17% routed, −21% joint-fixed on plane-free boards (plane-free-fill30) | X as default next to a plane; R on a plane-free multilayer board | s/h ≥ 2 and stitched islands [2D/CF]; ground fill of both inner layers after routing when the plane choice picks none [CF] |
| R29 | No floating or isolated copper | Ph+Mf | **Res**, **Cm** re-radiation; copper balance | R | island detect + stitch or delete [GE] |
| R30 | Hatched vs solid planes | Hb+Mech | **Z** if hatch pitch ≳ h; flex stiffness | M: hatched for flex; solid for rigid | hatch pitch vs h [2D] |
| R31 | Copper balance, thieving | Mf | plating uniformity, warp (**Mech**) | R | density map [GE] |
| R32 | Plane necks; length:width ≤3:1 | Ph | **L**, **R** constriction | R | current solve [2D/PEEC] |
| R33 | Pour clearance > track clearance; no slivers or <45° pour angles | Mf | **Fab**: slivers lift; etch | R | [GE] |
| R34 | Big pours for power ("closer to a pour than a trace") | Ph | **R** ∝ 1/w; **L** ∝ h/w only with a close return; **Th** within fin length | R for quiet nets; A on switching nodes (**Cm**) | pour-shape objective R+ωL+Th s.t. Cm caps [2D/PEEC/TN] |
| R35 | Round inside corners of power pours | Ph | **R**: rounding saves ≤0.07–0.3 □ per corner; removes crowding peak (~3× at sharp inner corner, singular) [C corners] | M: negligible for steady current; R for pulse/fusing hot spots | sheet-current solve [2D] |

## DFM, assembly and placement method

| ID | Rule | Orig | Physics | Verdict | Replacement [cost] |
|---|---|---|---|---|---|
| R36 | DRC at fab absolute; router at recommended + margin | Mf | **Fab** yield vs margin | R | yield-aware margin [LU] |
| R37 | Courtyard 0.25 mm (IPC-7351 B) | Mf | **Fab**: placement tolerance, rework | R (often turned off) | [LU] |
| R38 | Symmetric pad copper on 0201/0402 (tombstones) | Mf+Ph | **Th**: pad heat-up mismatch → wetting-time difference → surface-tension torque | R | pad thermal-mass ratio [TN] |
| R39 | MLCCs 3–5 mm from V-score, parallel to edge | Ph+Mf | **Mech**: depanel flex strain cracks MLCCs | R | strain map [FEM/CF] |
| R40 | Polarized parts one orientation, 0/90° | Cg+Mf | **Cog**: none (inspection, placement error) | R as style | style channel [GE] |
| R41 | Single-sided SMT if it fits | Mf | **Fab**: cost | R | [LU] |
| R42 | Fiducials; test points 1 mm from parts | Mf | **Fab** | R | [GE] |
| R43 | Placement order mechanical → anchors → templates → decaps → flow; route critical first and freeze | Cg+Tl | **Cog**: orders work by budget dominance; sequential tools cannot co-optimise | R given sequential tools | order by budget sensitivity (RG37) [—] |
| R44 | Schematic-flow placement, readability | Cg | **Cog**: correlates with short nets | neutral | style channel [—] |
| R45 | Mounting-hole keep-outs; no high speed near holes | Ph+Mf | screw head clearance; chassis currents (**Vcm**) | R | [GE] |
| R46 | Generic "keep sensitive nets ≥1–3 mm from Y" (magnetics, SW, clocks, heat) | Sp | **M**, **Cm**, **Th**, **Ins**: coupling falls as 1/(1+(d/h)²) for traces over a plane, ~1/d³ for a magnetic dipole, slowly for heat | M: C near quiet parts, A near large open-flux magnetics or 2-layer boards | distance solved from M(d), Cm(d), ΔT(d) curves and the victim budget (RG53) [CF/PEEC] |

## Open questions
- **R05 vs R10/R13:** short vs over-plane vs length-matched; each optimises a different quantity (L vs Z-delay).
- **R25 vs R26:** solderability (Fab/Th of the joint) vs loop L and IR; decide reliefs per pad from the declared assembly process and the pad's loop budget (RG28), not globally.
- **R34:** a big pour lowers R, L and Th on quiet nets, but raises Cm on switching nodes (P07). Pour shape is a multi-objective problem, not a style choice; see [power-copper](power-copper.md) and [copper-shape-synthesis](copper-shape-synthesis.md).
- **Unverified:** teardrop and acid-trap evidence is vendor/forum level [S]; no controlled study of reliefs in reflow was found. The DC bend numbers are 2-D sheet solutions (no thickness or skin effect); the classic 0.559-square corner value matches our 0.562.

## Sources
- research notes: [expert_workflow_and_checklists.md § Q1, Q6](../../../research_notes/LLM%20driven%20PCB%20placement%20and%20routing/expert_workflow_and_checklists.md); [practitioner_discussions.md § Q3–Q5](../../../research_notes/LLM%20driven%20PCB%20placement%20and%20routing/practitioner_discussions.md); [rules_power_rf_analog_dfm.md § 6, 7](../../../research_notes/LLM%20driven%20PCB%20placement%20and%20routing/rules_power_rf_analog_dfm.md)
- Checklist items: [checklist-full-thermal-routing-assembly-test](../verification/checklist-full-thermal-routing-assembly-test.md), [checklist-full-process-dfm-stackup](../verification/checklist-full-process-dfm-stackup.md)
- Acid traps: https://www.eevblog.com/forum/eda/acid-traps-310805/msg3983057 [S]; https://resources.pcb.cadence.com/blog/are-acid-traps-still-a-problem-for-pcbs [S]
- Thermal reliefs and reflow: https://resources.altium.com/p/how-to-design-circuit-boards-with-thermal-relief-pads [V]; https://jlcpcb.com/blog/thermal-relief-pad-design [V]
- Teardrops: https://sierraconnect.protoexpress.com/t/use-of-teardrops-in-pcb-design/2781 [S]
- 45° history: https://resources.altium.com/p/pcb-routing-angle-myths-45-degree-angle-versus-90-degree-angle [S]

See also: [looks-right-metrics](../verification/looks-right-metrics.md)
