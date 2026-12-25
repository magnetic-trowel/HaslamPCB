<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Physics-first ideas: board-level power distribution (PD)

Scope: getting DC and low-frequency current from sources (connectors, regulators, batteries, converter cells) to loads across
the whole board, in placement and routing, with separate variants for 2-layer and 4+-layer boards. The converter cell's own
hot loop is out of scope here; this doc consumes the cell as a block with ports. Not here: hot-loop and cell geometry ->
[pdn-and-commutation](../../topics/physics/pdn-and-commutation.md); copper physics ->
[power-copper](../../topics/physics/power-copper.md); existing ideas PW1-PW52 -> [power](power.md); width history ->
[power-net-track-width](../../research/routing/power-net-track-width.md).
Keys: PD, power distribution, rail copper demand, Σ I·d², rail stiffness I/V, P/V², point of load, track vs plane scaling,
ln(d/r), drop-limited vs heat-limited, crossover length ℓ*, rail-aware placement, cell port orientation, power corridor,
plane assignment, plane partition, split plane, multi-label graph cut, power pair, coplanar pair, pseudo-plane, gridded
ground, two-layer variant, four-layer variant, width as a priced resource, joint-loop power verdict

Status: ideas and derivations of 2026-12-03, saved 2026-12-25. Nothing here is tested unless tagged [C] or listed below.
Recomputed on 2026-12-25: the closed forms of §1.1, §1.3 and §1.4 (they agree, except the return crossover over 0.2 mm
prepreg, corrected in §1.4). **Not rechecked:** the corpus survey of §0 (a regex count over a sample), the Y-tree
optimization of §1.2 and every statement about outside papers and tools.

## Status at HEAD (2026-12-25)

| Id | State | Code / evidence |
|---|---|---|
| PD1 | built, on by default (#219), with u linear in distance instead of the quadratic spend below: the quadratic one went flat for stiff rails (`pdist-pd1`) | `physics/distribution.py`; result and its cost in opens: [haslam-physics-terms](../../research/placement/haslam-physics-terms.md) |
| PD2 | partly: a rail whose zone spans its source and loads is left out; a partial pour carries the hops that land on it (#262); no log-distance price | same file, `TransportComp.pours` |
| PD5 | partly: routed module physics breaks ties after errors and opens; rail drop and heat are reported, not weighed | `joint/scorecard.py`, [physics-coverage](../../research/physics-coverage-2612.md) |
| PD7 | related: escape boxes and channels exist, off, without the stiffness gate | `place/power_room.py`, [unbuilt](../../research/unbuilt-2612.md) |
| PD12 | only the ground half: inner layers next to the outer ones become ground; no ranking of rails for a sheet | `route/ref_planes.py` |
| PD18 | the evaluator solves copper loss and temperature to a fixed point; not in the layout loop | `excite/heat.py` |

For the other ids a keyword search of `haslam/src` found no implementation; the search was short, so check before building.

## 0. Why distribution is the next bottleneck: what the record says

1. **Power copper loses every fight for room.** It costs completion when it is locked first (dead-ends-2611d §1, §2), when it
   gets routing priority (§17), or when it is widened during routing (§16). Widened after routing (power_copper,
   zones_neck), it cannot reach the trunk because the trunk is boxed in (power-net-track-width W5.2). The common cause:
   rail width and room are decided after the copper exists. Nobody prices them before then.
2. **The placer had no distribution term** (2026-12-03; PD1 is now built, see the status table). Place terms (a)-(f) cover commutation loops, the power path, decaps, coupling,
   crystals, heat and the world ([place-terms §1](../../topics/physics/place-terms.md#1-one-currency)). Nothing priced how far a
   rail's loads are from their source. The joint loop ranks and accepts windows with no width or drop term (W4.2).
3. **Routability estimators were a dead end** ([haslam-routability-estimators](../../research/placement/haslam-routability-estimators.md)):
   RUDY-style demand ranks routability near chance, and local escape geometry dominates. Any idea below that "reserves
   room" therefore has to be local (pin escapes, corridors with an exact path) or judged by the router (the joint loop). It
   cannot be a box-spread demand map.
4. **What humans do** [C, regex survey of 400 random boards per layer count from the local corpus; net-name heuristics for
   ground and power; zones counted, fills not checked; sample includes unfinished boards]:

| Layers | Ground pour on both outer sides | Ground on one side | No ground zone | A power rail as a zone | Inner ground | Inner power | Inner layer split across ≥ 2 rails |
|---|---|---|---|---|---|---|---|
| 2 (80 % of corpus) | 38 % | 15 % | 47 % | 15 % | - | - | - |
| 4 (16 %) | outer ground 51 % | | | outer 28 % | 56 % | 38 % | 16 % |
| 6 (2 %) | outer ground 39 % | | | outer 34 % | 44 % | 39 % | 27 % |

   Mean track width on 2-layer boards: signals 0.32 mm, power-named nets 0.53 mm, ground 0.39 mm [C]. The 2-layer case is
   most of the corpus, and half of those boards have no ground pour at all. A 2-layer variant is therefore not an edge case.

## 1. The physics that separates the variants

### 1.1 Track vs sheet: the one scaling that decides everything

| Conductor | R between source and load | Copper area | What length costs |
|---|---|---|---|
| Track, width w, length d | R_s·d/w | d·w | **Linear** in R; area to hold a drop ΔV is R_s·I·d²/ΔV, **quadratic** |
| Sheet (pour or plane), contacts of radius r | ≈ (R_s/π)·ln(d/r) | the layer, already allocated | **Logarithmic**; the contacts (r, via fields, entry necks) dominate |

R_s = 0.49 mΩ/□ (1 oz). Example [C]: two 1 mm contacts 30 mm apart. A 1 mm track gives 14.7 mΩ; an unbroken sheet gives
0.53 mΩ. On tracks, **placement (distance)** is the lever. On sheets, the levers are **contacts, via fields, cuts and which
rail gets the sheet**. This is the physical reason a 2-layer variant and a plane variant should differ. On a 2-layer board
with a pour, the pour behaves like a sheet only while nothing cuts it.

### 1.2 Minimum rail copper: Σ I·d² (PD1's basis)

Consider a rail with source s and loads j (current I_j). Each load path has length d_j and the drop budget is ΔV. The
smallest track area that meets every load's drop is

`A_min = (R_s/ΔV) · Σ_j I_j · d_j²`

This minimum is reached by separate paths (constant current density per path). [C, SLSQP on Y-trees]: a shared trunk gives
exactly A_min when branches are equal and 4-7 % more when they are unequal. It never gives less. Corollaries:
1. **Topology is nearly free and distance is not.** Merging into a trunk costs no copper (and saves clearances), so the
   router may pick whatever tree fits the channels. A detour costs copper quadratically.
2. **Correction to a common claim:** "minimise worst drop with a √I-weighted Steiner tree (Gilbert α = ½)" assumes one
   drop constraint on one path under a total-area budget. With a budget per load it does not hold (the Lagrange multipliers
   scale with the downstream load count, which makes w ∝ I). Do not build a branched-transport router for rails.
3. **Loss at fixed area** is `P = R_s·(Σ_e ℓ_e·I_e)²/A`. That is linear transport, with the same conclusion.
4. **Loads that vary make the optimum a mesh.** Boyd, Vandenberghe and El Gamal (ISPD 2001) minimise
   `Tr(Γ·G(w)⁻¹) + μ·Σ l_k w_k` over branch widths, with Γ = E[I·Iᵀ]. The problem is convex and solved globally. Every used
   branch carries the same RMS current density √(μ/ρ), so μ = ρJ² enforces a heat or electromigration limit directly. With
   correlated or switching loads the optimal topology is meshed (area 75 vs 100 for the best tree in their example). Use
   this, not a tree search, when sizing a pour or rail grid on the tiled board graph.

With ΔV = p·V (p = drop share, 2 % default, `excite.dc.DROP_SHARE`): `A_min = R_s·Σ I_j d_j²/(p·V)`. The weight of a load is
**I/V**, the rail's stiffness. In power terms it is **P/V²**.

### 1.3 Drop-limited vs heat-limited: crossover length

Heat sets a width w_th(I) that does not depend on length (IPC-2221 external at 10 K as a proxy; the physics fin verdict in
[W11](../../research/routing/power-net-track-width.md#w11-physics-verdict-for-the-width-gate) is the judge). Drop sets
w_d = R_s·I·d/(p·V). The crossover is `ℓ* = w_th·p·V/(R_s·I)` [C, p = 2 %, 1 oz]:

| Rail | w_th | ℓ* | w_d at 50 mm | A at 50 mm |
|---|---|---|---|---|
| 12 V, 2 A | 0.78 mm | 191 mm | 0.20 mm | 10 mm² |
| 5 V, 2 A | 0.78 mm | 80 mm | 0.49 mm | 24 mm² |
| 3.3 V, 1 A | 0.30 mm | 40 mm | 0.37 mm | 19 mm² |
| 1.8 V, 2 A | 0.78 mm | 29 mm | 1.36 mm | 68 mm² |
| 1.0 V, 5 A | 2.77 mm | 23 mm | 6.12 mm | 306 mm² |

1. **High-voltage rails are heat-limited.** Their width is fixed by current, so they are free to wander: route them like
   signals at a fixed width.
2. **Low-voltage, high-current rails are drop-limited.** Every millimetre of distance costs copper quadratically, so
   placement must keep them short, or they belong on a sheet.
3. **Most corpus rails** (< 0.5 A, ≥ 3.3 V) need less than the minimum width over any board-sized distance. Their gain is
   nil, so gate every PD mechanism on stiffness. This also explains why the corpus shows no gap while haslamsynth designs do
   (W8).
4. **Converters:** a 12 V → 1 V, 10 A buck has an output side that is (12/1)² = 144× stiffer per unit power than its input
   side [C]. The regulator belongs at its load, and its input is routed long. This is "point of load" derived rather than
   assumed.

### 1.4 AC: what the rail looks like above the crossover

- **Return crossover.** Return current spreads by R below `f_c ≈ R_s/(2π·μ0·h·ln(ℓ/h))` and follows the trace above it. That is
  ~9-11 kHz on a 1.6 mm 2-layer board and ~50-56 kHz over 0.2 mm prepreg for ℓ = 50-100 mm [C] (the research report gave 60-100 kHz for the latter; Hubing 2007 gives "a few kHz to
  ~100 kHz"). The DC solve must use every parallel ground path; HF and EMI use the nearest-layer return (PW21).
- **Rail inductance.** A 1 mm × 50 mm rail over the far-side pour of a 1.6 mm 2-layer board is ~100 nH; over a 0.2 mm plane
  it is ~13 nH [C, wide-strip μ0·h·ℓ/w]. Against a 3.3 V, 5 %, 0.5 A step (Z_t = 0.33 Ω), ωL reaches Z_t at **~0.5 MHz on
  2-layer** and ~4 MHz on 4-layer [C]. Above that frequency, each load cluster runs on its own local capacitance. On
  2-layer boards a cluster's bulk capacitor is therefore a distribution part, not only a decap.
- **Power–ground pair on 2-layer.** Coplanar pair L′ (conformal map): 0.52 nH/mm at w = 1 mm, s = 0.2 mm; 0.37 at w = 5 mm.
  A stacked pair over 1.6 mm FR4 gives 1.0 nH/mm at w = 2 mm and 0.40 at 5 mm. Over 0.2 mm it gives 0.05 at 5 mm (research
  report [derived]). On 2-layer boards **a same-layer ground beside the rail, at a tight gap, does as well as the far-side
  pour**; widening a stacked pair helps only as 1/w. This is the physics behind Ott's and Johnson's "run power and ground
  adjacent" and the 38 % of boards that pour ground on both sides.
- **Plane duality.** In a plane pair, DC spreading R and spreading L share one geometry factor: `R = (R_s/π)ln(d/r)` and
  `L = (μ0·h/π)ln(d/r)`. One Laplace solve on the plane mask, scaled by R_s or jωμ0h, gives both, below the first cavity
  mode (~700 MHz at 100 mm). This is the same operator as PW8/PW37.

### 1.5 Heat

Fin decay length `L_c = √(k_Cu·t·h_d/k_d)`: ~3 mm with a plane 0.2 mm below and ~30 mm on a bare 2-layer track (convection
only) [derived, research report]. A trace near a plane is cooled by that plane: Brooks & Adam measured a 2.8 A, 20 mil,
1 oz trace rising 40 °C on an outer layer and 32 °C mid-board. On 2-layer boards, pads and vias cool a track for tens of mm,
so a neck between two pads is cheap (W11's 0.4 mm neck numbers). On multilayer boards a neck heats locally and the plane
carries the heat away.

## 2. Ideas common to every variant

- **PD1** Rail copper demand as a placement term (*sharp, S*). Add a place term (g) "distribution". Spend:
  `A_k = R_s·Σ_j I_j·d_j²/(p·V_k)` per rail and per ground return, with d_j = the detour-stretched source-to-load distance
  (§2a's `1 + c√ℓ`). Allocation: the larger of the minimum-width area `Σ d_j·w_min` and the heat width. The term is
  quadratic, so the anneal gets a smooth spring toward the source; it has a closed-form gradient and is cheap. **Gate:**
  only rails whose ℓ* (§1.3) is under the board diagonal, so most corpus rails see nothing. Currents come from
  `net_current.py`'s tiers (W11.2); low-confidence tiers get the place term's confidence factor. Test: on haslamsynth
  designs with stated currents plus corpus boards with medium-confidence currents, routed drop and heat verdicts and
  `share_neck` against control. Guards: HPWL, hot-loop terms, opens.
- **PD2** Rail-sheet sources: plane and pour-aware d (*new, S*). For a rail with a same-net zone, swap PD1's spend for the
  log form `(R_s/π)·[ln(d/r_s)+ln(d/r_l)]/2`. That is near-flat: the placer stops pulling loads that are already on a sheet,
  which avoids over-constraining multilayer boards. Cuts and via fields enter through PD12. For source placement
  (regulators, connectors, bulk capacitors) on a sheet, use the Green's function `(R_s/2π)·ln r` with 1-3 image sources
  for the board edges, as in Bairamkulov & Friedman, TCAD 43(2) 2024 (on-chip regulators: < 1 % error, ~10³× faster than
  SPICE, worst drop −8 to −88 %). It is exact for a solid plane and a lower bound for a 2-layer pour.
- **PD3** Converter cells as rail terminals with orientation freedom (*new, S*). The new switching module emits each cell
  as a block with ports (VIN, VOUT, PGND, current, voltage). Ask it for 2-8 pose variants (rotation, mirror, and where its
  topology allows it, which side VIN enters and VOUT leaves) with the cell physics of each. The board placer picks the
  variant that minimises the cell's own terms plus PD1 on its input and output rails. The P/V² weighting (§1.3.4) makes the
  output port face the loads and the input port take the long side. This is the interface the new module needs from the
  board level.
- **PD4** Load clusters and cluster bulk capacitance (*combo, S*). Group a rail's loads by proximity once the placement
  is stable. Above the ωL = Z_t frequency of the rail feeding a cluster (§1.4), the cluster needs its own capacitance
  C ≥ ΔI/(2π·f_x·ΔV) (f_x is that crossover frequency). Assign bulk capacitors to clusters in N8 style; when a cluster
  lacks one, raise a hazard for the design LLM. On 2-layer boards f_x is ~0.5 MHz, so this binds; on plane boards it
  rarely does.
- **PD5** Power verdict in the joint loop and restart ranking (*sharp, S*). Make the W11 physics verdict (drop, fin
  heat, current density on routed copper, at i_max with margin) a tie-break term in `joint/scorecard.py` acceptance and
  `rank.board_rank` after (errors, unconnected). The estimator-dead-end lesson says the router should judge routability;
  here the routed physics judges distribution. Cheap, because the solve already exists (`width_check`). Test: obd-solar and
  haslamsynth designs, too-narrow mm and drop. Guard: opens unchanged.
- **PD6** Width as a priced resource in the last stages (*new, M*). Reopens dead-ends-2611d §16 under its own "reopen if"
  (widening priced against what it blocks). In the grid router's rip-up (last mile, retweak), a power segment's width is a
  variable. Narrowing by Δw costs the adjoint drop and heat sensitivity of that segment (PW39), converted to the
  placement currency (mm of wire per % of budget). A signal that needs the room bids its own rip-up cost. Negotiated
  congestion (PathFinder history cost) then settles who gets the channel. Only the haslam grid router can do this, not the
  Freerouting fork, so run it on the stages it owns (critical rails, last mile, finish). Test: obd-solar trunk too-narrow
  mm at zero opens cost. Nearest prior art: Tseng et al. (Y.-W. Chang group, DAC 2024 late-breaking, abstract only). It
  shares the routing space among rails by current and voltage demand where they overlap, uses a resistance-aware A* that
  detours rails out of the overlap, and reports −49 % metal against the earlier rail router. Rails there compete only
  with other rails; here they also compete with signals.
- **PD7** Corridors with an exact path, not demand maps (*sharp, S*). Generalises `power_room.channels` (escape boxes and
  channels that worked on obd_u301, W4.4). Gate it with PD1's stiffness so only drop-limited rails reserve a corridor. Set
  the corridor width from w_d of the planned path, not from the class. Reserve it as a *placement* keep-out, never as
  locked copper (dead ends §1-2). Test: power_width_bench arms with stiffness gating, then sprint.

## 3. Two-layer variant (V2)

Physics regime: tracks dominate (§1.1). One layer is the ground and return reference (HF return follows above ~10 kHz),
inductance is high (~0.4-1 nH/mm per rail), and heat spreads far. The design question is which layer carries ground, and
how much damage each crossing does to it.

- **PD8** Layer roles from one decision (*sharp, S*). Choose a ground side (the bottom by default; the side with fewer SMD
  pads when parts sit on both). Power rails and signals go on the other side. Cross-unders on the ground side are priced,
  not banned. The existing ground-side cost (`ground-side-ab`, +8.4 points cov_opp, candidate) is the routing half of this.
  This adds the placement half: PD1's spend for ground returns that cross the ground side is the cut-damage below.
- **PD9** Cut damage priced as ΔL and ΔR (*combo, S*). A cut of length ℓ across return flow adds `ΔL ≈ (μ0·ℓ/2π)·ln(ℓ/g)`
  (a 10 mm cut with a 0.3 mm gap is ~7 nH, the same as 10-20 mm of extra microstrip) [derived]. A cut parallel to the flow
  costs ~0, and two short cuts beat one long one. The DC part is the pour-damage map `σ|∇v|²` (pjc2, worked on the physics
  objective). Price each cross-under in the router by both terms, with the HF flow taken from the signals that reference
  the pour (current-weighted, as FE10). This replaces "short jumps only", for which no source gives a number.
- **PD10** Power pair routing for boards without a ground pour (*new, M*). 47 % of 2-layer corpus boards have no ground
  zone. On those boards, route each stiff rail and its ground return as a pair: coplanar at a tight gap (§1.4), or the
  return directly under the rail on the other side. Size both from one drop budget (`critical_rails` already splits it 1 %
  and 1 %), and tie the pair with vias every ≤ λ/20 of the highest frequency the loads draw, which makes a "pseudo-plane".
  This is PW20/PW51 made into a rail primitive. Test: rail loop L by PEEC, drop, and cable CM against independent routing.
- **PD11** Top-side rail pours from leftover space (*combo, M*). After signals are routed (P1: topology → shape → fill),
  split the free area on the rail side among the stiff rails. Use a multi-label partition whose data term is each rail's
  conductance gain (`σ|∇v|²` of its own solve), not perimeter: the MBO minimal partition failed because perimeter is the
  wrong objective. Add a connectivity constraint per rail and a pairwise term for neighbouring the same-layer ground
  (lower L′, §1.4). Keep necks at small lands (selective neck). Test: drop and heat verdicts plus tombstone warnings
  against zones_neck. Prior art to start from:
  - **SPROUT** (Bairamkulov et al., TCAD 41(7) 2022). Tiles the free space into a conductance graph, grows the shape by a
    node-current metric (`I = B·L⁻¹·E`, terminal pairs weighted by current) up to an area budget, refines by moving low-|I|
    tiles to crowded ones, and anneals by dilate/erode. Came within 3-11 % of the hand-drawn layout's DC R on industrial
    rails.
  - **Liang et al.** (TCAD 45(1) 2026, open access). For several nets on one layer: IR-drop-weighted region growing, then a
    non-cooperative game in which the worst net takes cells from a donor until Nash equilibrium, with Jacobi solves and a
    disjoint-set legaliser. More than 3× faster than SPROUT with balancing.

  Neither paper has a heat limit or prices damage to signal returns; this idea adds both.

## 4. Multilayer variant (V4+, planes)

Physics regime: sheets dominate. Distance costs ln(d/r); the cost sits at contacts, via fields, splits and cavities. Heat
is local (~3 mm). The design question is which rail gets which sheet area, and where the boundaries go.

- **PD12** Plane assignment by physics benefit (*new, S*). Rank rails by the copper a sheet saves them:
  `B_k = A_k(tracks, PD1) − A_k(sheet)`. Add the AC term for rails whose loads draw fast steps, plus the load count
  (spread-out loads favour a sheet). Ground always gets the layer next to the outer signal layers. Only the top 1-3 rails
  get inner power area; the rest become outer pours or tracks. This replaces name rules, and no published ranking exists
  (research report). Check: on 4-layer corpus boards with an inner power layer, does B_k pick the rails the human put
  there?
- **PD13** Plane partition as a multi-label graph cut (*new, M*; makes R7 and FE10 buildable). On a ~0.5 mm grid of each
  power layer, each cell gets a rail label (or none):
  - Data term: −ΔG_k, the conductance gain from the rail's Laplace solve (damage maps; layer-coupled as pjc2).
  - Pairwise term: a boundary between labels costs the HF return-path penalty of the signals on adjacent layers that
    reference this plane and cross the boundary (ΔL·I per FE10, from the planned or routed signal copper), plus a small
    smoothness term.
  - Constraints: connectivity per label (each rail's region holds its source and loads), a ≥ 0.5 mm gap (Olney: 20 mil,
    10 mil at low voltage), via fields charged at the antipad multiplier (power-copper §3).

  Solve by α-expansion (fast, good for metric pairwise terms), then repair connectivity. Baseline to beat: Liang 2026's
  game (PD11), which balances IR drop but ignores signal crossings. Do not use the geometric split patents
  (US 6,846,992 contour, US 7,124,390 wireframe), the island-minimising GA+MLP (Liao et al., arXiv 2210.16314, probably
  behind Allegro X AI's plane generation), or minimal partitions (pour-models): none of them has an electrical objective. Iterate with the router: route the
  signals, re-cut, re-route only the signals whose reference changed. Test: per rail, IR drop and spreading L vs the
  human's split on the 62 + 90 corpus boards that split inner layers. Guard: signal return-crossing count (the cov_opp
  analogue).
- **PD14** Placement that makes partitions easy (*new, S*). For rails sharing one plane layer, add a place term for the
  overlap of the rails' load hulls (in mm²), weighted by the rails' B_k. Loads of one rail cluster into a "voltage island",
  so PD13 can give each rail a convex region. This is the multilayer analogue of PD1; distance alone matters little on a
  sheet.
- **PD15** Via contact design: count for DC, perimeter for AC (*sharp, S*). At each sheet contact (regulator output, load
  pins, BGA field), size vias from both terms. Spreading `(R_s/2π)ln(R_out/r_cluster)` caps what extra vias buy (a tight
  N-cluster acts like one big via). Spread vias along the current front, not in a blob. Barrels share DC as 1/N (PW32).
  Charge any field with D/p > 0.8 as a 4×+ sheet neck (PW12). This is where multilayer drop actually sits. Evidence:
  - A via is less than one plane square, so current divides by the plane squares in series to each via: the nearest vias
    carry most of it (Siemens, 2023).
  - With N vias around a sink, R_tot saturates at R_plane/2 (Joo et al., TSIPI 2024).
  - A radial via array at the VRM cut IR drop ~50 % (Zhang & Tan, EMC Magazine 2015).

  Place vias greedily by the adjoint ∂R/∂g_via on the layer-coupled graph.
- **PD16** Stackup-aware defaults when the stackup is unknown (*sharp, S*). JLC 4-layer: L1-L2 is ~0.21 mm and the core
  L2-L3 is ~1.07 mm (verify against JLC's current table). An L2/L3 power-ground pair is ~1.3 nH/□ with ~23 pF/in²: a DC
  distributor, not a decoupling capacitor. Put ground on L2; L3 power is for DC drop; decaps carry the AC. Don't credit
  plane capacitance on that stackup.

## 5. High-current variant (any layer count, rails ≥ ~5 A or drop-limited ℓ* < ~20 mm)

- **PD17** Parallel layers plus stitching for high current (*combo, M*). Pour one rail on several layers in parallel,
  stitched by via arrays whose count comes from the coupled solve (layer-coupled damage maps; Peaceman vias, PW13). Shapes
  come from topology optimisation where it pays (≥ 5 A, ~15 % at equal area, copper-shape-synthesis). Size entries first
  (PW9: 31-43 % of loss sits within 3-5 mm of the pads).
- **PD18** Electro-thermal check in the loop (*sharp, S*). Run the W11 fin and sheet heat with R(T) (PW49), because
  necks above ~20 K run away. Applies to every variant; it matters most here.

## 5a. Where the field stands (2026-12)

- No published method does DC-drop- or loop-inductance-aware *PCB component placement*. The nearest analogues are
  on-chip regulator and pad placement (Bairamkulov 2024; Zhong & Wong ASP-DAC 2007). PD1-PD3 and PD14 have no direct
  precedent.
- Commercial tools generate pours (Quilter: by net name, with placement nudged for copper continuity; Allegro X AI:
  planes on chosen layers; DeepPCB: "plane area maximisation") and analyse them (Sigrity PowerDC, Altium/Keysight Power
  Analyzer, Zuken Design Force). None publicly claims IR-drop- or heat-optimised synthesis. The academic plane and pour
  synthesisers (SPROUT, Liang 2026, Tseng 2024) are ahead of those claims, and all of them run after placement.
- Electro-thermal coupling: Xia et al. (EMC+SIPI 2023) put `R(T) = R0(1 + 0.00393·ΔT)` in a fixed-point loop. Joule power
  came out 9 % above the electrical-only solve and converged in a few iterations. That supports PD18 at small cost.
- Decap selection and placement on plane boards: GA (Juang et al. 2021) and deep RL (KAIST: pointer network,
  transformer, DevFormer) over a cavity or BEM Z-model. These assume plane pairs. On 2-layer boards the mounting-loop L
  dominates; that is the existing term (b).

## 6. Order to build and test

| Step | Ideas | Why first | Needs |
|---|---|---|---|
| 1 | PD5 | Uses existing solves; makes every later arm measurable inside the loop | W11 verdict on main |
| 2 | PD1 + PD3 | The missing placement physics; cheap; PD3 is the interface the new switching module needs | currents (W11.2 tiers), the cell module's ports |
| 3 | PD8/PD9 (2-layer), PD12 (4-layer) | Layer roles decide which later mechanisms apply | ground-side cost, pjc2 maps |
| 4 | PD7, PD10, PD11 | Room and copper for the stiff rails | step 2's gating |
| 5 | PD13/PD14, PD15 | Plane boards' real levers | step 3 |
| 6 | PD6, PD17 | Heaviest work | the grid router's stages |

Evaluation: one evaluator for every arm. Use W11's physics verdict (drop, heat, density) per rail, plus copper loss, cov_opp
(return coverage), cable CM, and opens and DRC as guards. Run the sprint suites with a stiffness-gated board list (boards
where some rail has ℓ* under the diagonal), and keep the general suites as the neutrality guard
([neutrality-ab](../../topics/verification/neutrality-ab.md)).

## Open questions

1. Does PD12's B_k reproduce the human's choice of inner power rails?
2. Does α-expansion with crossing costs (PD13) beat the human split on drop at equal signal crossings?

## Sources

- Research report for this doc (web, 2026-12-03): Ott, *EMC Engineering* (2009) §10.5.3 via All About Circuits (gridded
  ground ~1000 → 100 mV, −7 dB); Hubing, EMCS07-05 and LearnEMC 2019 (return crossover; one ground); Olney 2020, "Split planes
  reprise" (I-Connect007); Intel stackup guide and AMD UG583 (plane L = μ0·h, 32 pH/mil); Brooks & Adam, Signal Integrity
  Journal 2019 and 2020 (via and internal-trace temperatures); Guenin, Electronics Cooling 2015 (trace fin models); Cong &
  Leung, IEEE TCAD 14(3) 1995 (optimal wiresizing); Tan & Shi DAC 1999 (P/G sizing by sequential LP); TI SPRACP4A (stitching
  across splits).
- Algorithms report (web, 2026-12-03): Bairamkulov et al., SPROUT, IEEE TCAD 41(7) 2022
  (hajim.rochester.edu/ece/sites/friedman/papers/TCAD_SPROUT_22.pdf); Liang, Zhuang, Chao, Yu, Ho, IEEE TCAD 45(1) 2026
  (cse.cuhk.edu.hk/~byu/papers/J157-TCAD2026-PowerPlane.pdf); Boyd, Vandenberghe, El Gamal, ISPD 2001; Wu et al., ICCAD 2001
  (adjoint area minimisation); Bairamkulov & Friedman, IEEE TCAD 43(2) 2024; Tseng et al., DAC 2024 LBR; Liao et al.,
  arXiv 2210.16314; Joo et al., IEEE TSIPI 2024; Zhang & Tan, IEEE EMC Magazine 4(4) 2015; Xia et al., EMC+SIPI 2023;
  Juang et al., EMC/SI/PI 2021; IBM US 10,785,867 and US 10,546,089; Quilter blog "power pours" 2025.
- Repo: [place-terms](../../topics/physics/place-terms.md), [power-copper](../../topics/physics/power-copper.md),
  [pour-models](../../research/joint/pour-models.md), [power-net-track-width](../../research/routing/power-net-track-width.md),
  [dead-ends-2611d](../../research/dead-ends-2611d.md), `haslam/src/haslam/route/critical_rails.py`,
  `haslam/src/haslam/place/power_room.py`.
