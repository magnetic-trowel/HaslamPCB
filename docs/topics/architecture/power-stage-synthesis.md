# Power-stage synthesis: switching converters as one physics object

Scope: why haslam's switching-converter layouts lose to human ones, and the proposed architecture to beat them (status 2026-11-29: **untested idea**, nothing built under these ids). Not here: what the evaluator measures -> [hot-loop-evaluation](../physics/hot-loop-evaluation.md); hot-loop router fixes R1–R5 -> [haslam-hot-loops](../../research/routing/haslam-hot-loops.md); converter currents -> [converter-currents](../physics/converter-currents.md); objective currency -> [intent-driven-objectives](intent-driven-objectives.md).
Keys: power-stage synthesis, power stage macro, stage ledger, stage objective, stage watts, stage scoreboard, synthesized module, judge picks, PST1, PST2, PST3, PST4, PST5, PST6, PST7, PST8, PST9, port negotiation, stage ports, port price curve, aggressor map, switching converter layout, buck layout, hot loop synthesis, commutation cell synthesis

**Results**
- On the 94 converter boards of control-w48, haslam's own place and route has **2.28× [1.82, 2.88]** the human hot-loop AC loss per board, 2.10× median per cell. 136 of 267 cells are above 2× and 17 cells are open where the human is closed [C] (`~/haslam-baselines/experiments/plx-bulk-pull/VERDICT.md`).
- The scalars experiments are judged by show no gap: `physics_total` median 0.98× human, and haslam reads *better* on Σu (14.5 vs 16.6). `physics_total` omits `loss.loop_ac`, and hard-tier terms are left out of the intent status sum (§1).
- On corpus boards placement is not the main cause: the input-cap span is 0.88× human. The cause is copper: VIN/SW at 0.2 mm where humans draw 0.5 mm or pours, vias on SW in 31/84 cells (human 4/84), half the IC ground vias, foreign tracks under the loop. On brief designs placement fails too: input caps land 21–48 mm away (obd-solar, solar-small).
- Every power line that put power copper down *after* placement died, or is still being fixed, on the same three causes: locked copper walls other nets, the router cannot honour shapes, and the delivered board is chosen without physics ([dead-ends-2611c §7](../../research/dead-ends-2611c.md), [2611d §2](../../research/dead-ends-2611d.md), cells-first rounds 3–4).
- Proposal: synthesize each converter's power stage (part poses + copper polygons + via arrays + return-layer reservation) as one object at placement time. Score it in watts, volts and dBµV/m. Let the evaluator's own solver pick. Hand the rest of the board a macro whose ports are settled with the placer and router by prices, not coordinates (PST9). Pick the delivered board with physics in the key.

## 1. Diagnosis: where the gap comes from

| # | Cause | Evidence [C] | Home |
|---|---|---|---|
| D1 | The default router does not know the hot loop exists: every `hotloop_*` switch is 0; Freerouting lays it at net-class width; `power_copper` never widens SW, adds no pours below 5 A, one ground via per cap | `route/constraints.py` hotloop settings; `route/power_copper.py`; under-width share bridge 0.44, staged 0.64 vs human floor 0.06 | [haslam-hot-loops](../../research/routing/haslam-hot-loops.md), `width-metric-human/VERDICT.md` |
| D2 | Copper is placed after the parts, so good copper must displace routing that already exists or will exist → walls, opens, lost connections | cells-first r3: −18 % L, but kestrel 0 → 15 gate nets walled; module-rails opens +15.6 %; net-exempt keep-outs opens 1,051 → 1,459 | [dead-ends-2611c](../../research/dead-ends-2611c.md), [dead-ends-2611d](../../research/dead-ends-2611d.md) |
| D3 | The delivered board is ranked without physics: `rank.board_rank` = (illegal, not clean, unconnected, new DRC errors); the joint `accept` uses closed-form physics only on exact ties | `haslam/src/haslam/rank.py:21`; `joint/scorecard.py` | [joint-loop](joint-loop.md) |
| D4 | The placer's loop term is unitless and priced only against overshoot: L_max from t_sw² and a 100 pF class C_oss, independent of I and f_sw; a 5 A / 2 MHz cell weighs the same as a 0.3 A / 500 kHz one; divided by the count of all structures; log tail above 3× budget; budget capped at 50 nH, so moving obd-solar C306 from 30 mm to the pin changed cost by 0.0009 | `physics/priors.py:hot_loop_budget`, `place/anneal.py:572` | [place-terms](../physics/place-terms.md) |
| D5 | Four estimators disagree with the evaluator: the router closed form reads 1.85× the window solve and orders 75 % of pairs alike; the placer closed forms rank cells at Spearman 0.51–0.54 | RC1–RC4 | [quick-physics-design](../../research/physics/quick-physics-design.md) |
| D6 | The scoreboard hides the gap: `physics_total` omits `loss.loop_ac`; hard tiers (T-OS, T-TJ) are excluded from status sums; human runs carry October evaluators only | the vendor EVM stage cut overshoot 2.3–5× yet the status sum moved +3 % / −5 % | `power-module/VERDICT.md`, `plx-bulk-pull/VERDICT.md` |
| D7 | Device physics are priors: no Q_rr, Q_oss(V), package L, R_g, dead time; t_sw jumps 2 → 5 ns at 24 V; ½LI²f is about 2× below EPC's measured 0.4 W/nH | `circuit/structures.py:_excite`, `excite/params.py` | [hot-loop-evaluation §6](../physics/hot-loop-evaluation.md) |
| D8 | Missing structures: SW copper modelled as pads only; inductor pose follows HPWL (median 1.24× human distance, above 2× in 28/92); no output loop, gate/bootstrap loop or common-source inductance; cap bodies lumped, so orientation is invisible | `physics/build.py:_node_of`; geometry pass §4 | [hot-loop-evaluation §5](../physics/hot-loop-evaluation.md) |

Humans avoid D1–D2 by drawing the power stage first, as copper shapes with the parts, and routing everything else around it. They avoid D4–D7 by design intent: they know which loop matters and why. PowerSynth (modules) and Belloumi et al. 2021 (GA placement + Dijkstra routing of a buck, Q3D + LISN per candidate) work the same way: they search the stage as one object scored in physical units (§9).

## 2. Principle

1. **The power stage is a field problem, solved first and as one object.** Its unknowns are part poses, copper polygons on every layer it uses, via arrays, and the region of the reference layer it reserves. Its answer is a macro with ports.
2. **The judge picks.** Every choice that is kept (stage candidate, delivered board) is decided by the evaluator's own solver, the 0.0625 mm window solve of `haslam.excite.hotloop`. Fast models only propose and prune. This retires D5 by construction: no fast estimator ever decides.
3. **One currency.** Stage quality is reported and optimized as watts of layout-caused loss, volts of overshoot against the part's rating, and dB of margin to an emission limit. It is never "budget utilisation".
4. **Space is reserved at placement time, never taken afterwards.** The stage's copper and keep regions are part of the macro the placer places, so the routability estimators and the router see them from the start (D2).

## 3. PST1 Stage ledger: operating point and device facts

- **PST1** Stage ledger: one record per commutation cell, read by synthesis, placer, router, evaluator and report alike. It replaces the three edge-time defaults (1.5 ns placer, 2/5 ns `structures`, 10 ns `sources._cell`).

| Field | Source, in order | Interval when unknown |
|---|---|---|
| V_in, V_out, I_out, f_sw, topology, CCM/DCM | intent facts (`intent/facts.py` CELL_KEYS) → schematic + `SWITCHER_TABLE` | today's `excite/params.py` intervals |
| C_oss(V) or Q_oss, C_rss, C_iss, R_g, Q_rr, V_sd, R_ds(on)(T) | datasheet facts (haslamsynth datasheet pipeline) → `parts/board/` (extend keys) | class interval, flagged in the report |
| Package/internal loop L, Kelvin pin present, SW pins, PGND pins | datasheet + footprint | 0.1–0.5 nH (QFN/flip-chip), 1–5 nH (SO-8 / leaded) |
| t_r, t_f | datasheet; else from Q_gd·R_drive; else interval | 1–10 ns integrated, 5–30 ns discrete Si, 0.5–3 ns GaN |
| V_abs (hard limit) | datasheet abs-max of the SW pin | smallest standard ≥ 1.25·V_in |
| Inductor: L, DCR, shield class (open / semi / shielded), start-winding pin | datasheet + footprint dot | semi-shielded, unknown dot |
| Environment: cables, chassis distance, emission limit (CISPR 32 B / 25 class) | intent `environment` | CISPR 32 B at 3 m, no cable |

Rule: an objective computed from an interval is optimized at CVaR20 over the interval, as `haslam.intent` already does. A stage is never optimized at a point prior silently.

## 4. PST2 Stage objective in physical units

- **PST2** Stage objective: lexicographic (hard, limit, cost), as in [intent-driven-objectives](intent-driven-objectives.md), with these terms per cell:

| Term | Formula | Tier (default) |
|---|---|---|
| Overshoot | V_pk = V_in + I_off·√(L_loop/C_oss,eff)·ζ-factor, with the ring damped by R_loop(f_r); f_r = 1/(2π√(L_loop·C_oss,eff)) | hard: V_pk ≤ V_abs; limit: V_pk ≤ 0.85·V_abs |
| Copper conduction | Σ I_rms,dc²·R_dc(T) + Σₙ \|cₙ\|²/2·R_loop(n·f_sw) + ΔI²/12·R_ac,L-path (existing `loss.copper`, `loss.loop_ac`, `loss.copper_ac`) | cost, W |
| Layout switching loss | P_Lloop = k_dev·½·L_loop·I_off²·f_sw, with k_dev from the device class (prior 2.0 [1.0, 2.5] calibrated to EPC WP009/WP010, 0.4 W/nH at 20 A / 1 MHz); with full device facts, the Ren–Xu–Lee piecewise model with L_d, L_s | cost, W |
| Common-source loss | P_Lcs = V·I·f_sw·Δt, Δt ≈ L_cs·(di/dt)/(V_drv − V_pl)·(C_iss·R_g) bound; zero when the gate return is Kelvin | cost, W; discrete FETs only |
| SW-node charge | ½·C_sw,gnd·V_in²·f_sw (existing `loss.swnode`) | cost, W |
| Radiated, differential | E(f) = 1.316·10⁻¹⁴·f²·\|m(f)\|/r, m = moment of the *solved* loop currents including plane return currents (flat loops cancel with their image; standing loops do not), at f_r and the trapezoid harmonics | limit: margin to the stated limit, dB |
| Radiated / conducted, common mode | I_cm = C_sw→world·dV/dt; E = 1.257·10⁻⁶·f·ℓ_cable·I_cm/r when cables are declared | limit, dB; reported only without cables |
| Near-field victims | V = M·di/dt + C·dV/dt into FB, sense, input-filter loop (existing coupling term, with SW copper as copper, not pads) | limit, mV |
| Thermal | T_j, T_L from `em/thermal.py` with the stage copper as spreader | hard: T_j ≤ T_j,max |
| Area | mm² of stage footprint | cost, rate from the board's area pressure (PST5) |

Default exchange rates (`neutral/1` extension): 1 mW_eq per mW of stage loss; EMI is a limit, not unpriced. Today EMI carries no weight by default ([intent-driven-objectives](intent-driven-objectives.md)), yet human loop loss on corpus boards is only 0.008–14 mW on 20 of 21 boards, so "the stakes on corpus boards are overshoot and EMI, not watts" ([haslam-hot-loops](../../research/routing/haslam-hot-loops.md)). A watts-only default would not reproduce why humans lay converters out the way they do.

## 5. PST3 Stage synthesis

- **PST3** Stage synthesis: for each cell, generate candidate stages, prune with fast models, and pick with the evaluator's window solve.

**Variables.** Poses (x, y, θ, side) of the cell members: HF and bulk input caps, switches or controller IC, inductor, output caps, bootstrap C/R, gate R, snubber. Copper polygons per net (VIN, PGND, SW, VOUT, BST) per layer. Via arrays (sites, count). A reserved region on the reference layer(s) under the loop.

**Physics families (general, not part templates).** Each is a rule for where the return flows, instantiated from the footprints' pinouts:

| Family | Return path | When valid | Physics [published] |
|---|---|---|---|
| F1 lateral + image return | L1 loop, solid L2 directly under it, thin L1–L2 | ≥ 4 layers, or 2 layers with a bottom pour reserved under the loop | ~5× lower L than no plane (Horowitz 2021: 4.71 → 0.81 nH) |
| F2 L2-return "optimal" | caps beside HS drain, return on L2 under the loop, interleaved SW/GND vias | ≥ 4 layers | −65 % vs best conventional (EPC WP010) |
| F3 mirrored split | input caps split symmetrically about the IC's VIN/PGND pins | the pinout is symmetric (dual VIN/PGND) | field cancellation; vendor −6 to −20 dB; X7 |
| F4 vertical | caps on the opposite side under the switches | two-sided assembly allowed | thickness-sensitive (+80 % 31 → 62 mil); standing-loop radiation worse (Bhargava 2011) |

**Copper rule per net, derived from the objective, not habit.** VIN/PGND plates widen to the terminals' span (saturates at W ≈ a + l, [pdn-and-commutation](../physics/pdn-and-commutation.md)); SW copper takes the PW2 width optimum w* = √((a·μ0·h + g·ρ/t)/(b·ε/h)), so it is short and just wide enough; spreading copper for heat goes on PGND/VIN, never SW; the inductor's start-winding pin goes to SW when the dot is known (Würth ANP047).

**Search: poses and copper are one move.** No pose is ever scored with assumed copper. Today's placer prices assumed strips at terminal width, the router then lays different copper, and the placement margin is lost (ρ 0.02–0.18, [haslam-physics-terms](../../research/placement/haslam-physics-terms.md)). Inside a stage, every pose candidate gets its own synthesized copper (`haslam.stage.copper`, deterministic, seconds) before it is ranked.
1. Enumerate the discrete choices from the pinout, per physics family: IC rotation (D4); each HF input cap turned so its rail pad faces the IC's VIN pin and its ground pad the PGND pin, abutting at clearance, on one or both sides (F3); inductor beside the SW pin, start winding to SW; output caps on the inductor's far side, their ground facing the input caps' ground (shared return); bulk caps behind the HF caps. That is typically 10²–10³ combinations.
2. Legalize each with the existing CP-SAT cell micro-placer (`place/clusters.py`), the parts outside the stage held as obstacles.
3. Synthesize each legal pose's copper: pours, SW corridor, via array, return reservation.
4. Rank by a copper-aware fast quote on that synthesized copper (`excite/cellquote.py`, orders 36/43 L pairs like the evaluator). The placer closed forms rank cells at Spearman 0.51–0.54 and are used only to discard illegal or absurd poses. Keep the top K (K = 8–16).
5. Local refinement on the top K: move or turn one member, re-synthesize, re-quote; accept improvements.
6. Score the survivors with the evaluator's 0.0625 mm window solve, plus electrostatic C_sw and thermal. The non-dominated set over (PST2 cost, area) is the result, and the judge's numbers are stored with it.

**Output.** `haslam.module/1` JSON (format on branch `module/power-stage`: anchor frame, slots, copper outlines, locked vias), extended with ports (§6) and with each Pareto member's footprint. The module is generated from footprints, pinouts and the PST1 ledger, so it is general code: no vendor layout or part-specific copper enters the repo; such layouts stay local as references.

**Calibration target.** The local, not committed, TPS552892 module extracted from the TI EVM (kept on the host, outside the repo) is the first yardstick: the synthesizer must reach the EVM stage's evaluator numbers on that part, with the EVM used only as a reference and never as input.

## 6. PST4 Stage macro and ports: integration without walls

- **PST4** Stage macro: the placer places each synthesized stage as one rigid body chosen from its Pareto members. That is the existing macro-alternative mechanism in `place/clusters.py`, with alternatives now carrying copper.

| Element | Contract |
|---|---|
| Footprint | union of member courtyards and stage copper on each layer, plus the reserved return region on the reference layer; routability estimators count it as blocked |
| Ports | VIN feed, VOUT, PGND tie, FB tap (at the output cap, Kelvin), EN/PG/control pins, and gate nets for external FETs: each a boundary *range* with a price curve, layer set and width, settled with the placer and router by PST9 (§7) |
| Through-nets | the macro declares channels (layer, width) where foreign nets may cross: never on the reference layer under the loop, never over SW |
| Held copper | stage tracks, zones and vias are fixed wiring for every later stage: bridge, last mile, finish, `power_copper`, joint windows. This is the open item of `module/power-stage` round 1, where 4-layer routed tracks crossed locked vias (`keep_input_locks` fixes the joint loop only) |
| Area pressure | when a dense board cannot fit any member, the placer takes the smallest member and the report states the stage cost it paid; it never drops to unsynthesized copper silently |

**What the hold checks** (opt-in: `stage_modules`; `haslam.stage.integrate.hold`, `haslam.module.plan`):
- Every board the hold writes keeps the project beside it, so `front` and `conflicts` read the same clearances.
- A module's coordinates and layer names are both in the anchor's front-side-up frame, which the file states (`frame`). For a back-side anchor `module.plan` mirrors the whole layer stack, inner layers included. A back-side export that does not state its frame (files older than 2026-12-25) is refused with a log line: its copper could be on the far side from its parts.
- A thermal pad's paste openings have no copper: the module's own vias under them stay.
- A held part's pads are checked against its neighbours' pads in their real shape, at the clearance and tolerance of the placer (`haslam.place.exact.PadClearance`: `.kicad_dru` rules for parts, areas and nets, also those that lower the clearance; hole clearance for an unplated hole without copper), not only courtyard against courtyard.
- A held pad that held pours of other nets seal in on every layer it could leave on gets a lane: class track width plus clearance on each side, along the way that crosses the least held copper. The net's track is held along it. Without it the pin stays open and the run falls back to the board without the stage.
- No lane is cut for a through-hole pad with an open layer, nor for a pour that one of the module's own vias joins to its plane or to an open layer. Lanes go round the module's vias; a via is dropped only for a pad with no other way out.
- A pin that can leave without crossing held copper gets no lane, but the lanes of the other nets keep clear of its way. A net still without a way out is named in the plan (`sealed`), in the hold's report and in its log line. Not covered: a net whose held pour is in separate pieces counts as free when one piece is.

Because the region is reserved before routing, the failure that ended cells-first round 3 (cells laid after placement walled in kestrel's gate nets) cannot occur in that form. Another can replace it: the board does not fit. That is measured as a placement legality and area problem, upstream of routing, where it is visible.

The rest of the converter's wiring (VIN from the connector, VOUT to loads) stays with the router and the active width/neck line (`gfix-route-width`, `width-beyond-class`).

## 7. PST9 Port negotiation between stage, placer and router

- **PST9** Port negotiation: the stage, the placer and the router settle where each port leaves the stage by exchanging menus, demands and prices attached to ports and nets, never coordinates or copper. This follows [audit-2611b](../../research/audit-2611b.md#one-way-stage-boundaries) ("prices and bounds between stages"; parts move a median 11 % of the board diagonal between attempts, so coordinate feedback goes stale).

**Separability.** Stage cost C_int(v, π) depends on the variant v and its port placement π (each port's position along the boundary, and its layer). It does not depend on where the stage sits or how it is turned: the 8 rotations and mirrors are free for C_int. The exception is a pose that changes the planes under the stage (a split, a board edge, a foreign keep-out), which the placer reports as a plane-continuity flag. Board cost C_ext depends on the pose and on π. So total = C_int(v, π) + C_ext(pose, π): two subproblems coupled only through π, which is a master/sub-problem split (Benders-style cuts flow from stage to placer).

**What each port carries.**

| Port role | Board's want (in C_ext) | Stage's price (in C_int) |
|---|---|---|
| power in (VIN feed, upstream bulk cap) | I²R and drop of the feed to the source at the width the router reaches; the input bulk loop's L (the second, slower loop) | moving the feed past the HF caps costs nothing; moving it between HF caps and the IC is forbidden (it would put the feed inside the hot loop) |
| power out (VOUT) | I²R and drop to the loads, weighted by each load's current | the output plate grows; priced in mW by the fast model |
| return (PGND tie) | where the stage's ripple and DC return enter the plane, relative to source, loads and victims' ground regions: plane-solved foreign current density under each victim | none inside the stage; the tie must sit on the stage side facing the source–load current path |
| sense (FB, remote sense) | sense point at the output cap or at the load (intent states which); the sense route's exposure to the stage's aggressor map | divider and FB pin stay on the quiet side; the sense port may move only along the quiet-side boundary |
| control (EN, PG, MODE, SS/COMP parts) | route length and congestion only | small parts stay inside as quiet satellites; the ports slide freely on the quiet side |
| gate (external drivers) | driver position | gate and return as a stacked pair ending at the FET's Kelvin pin; L_g budget from ¼·R_G²·C_GS |
| channel (foreign net crossing) | the detour the foreign net saves | allowed layers and widths; never on the reference layer under the loop or over SW; price = PST2 cost increase |

**Messages per round.**

| From → to | Content |
|---|---|
| stage → placer | menu: variants v with footprint, port ranges and price curves c_p(s) (mW_eq per mm of boundary travel, from the fast models, judge-confirmed at the endpoints), C_int, channel offers, and an **aggressor map**: the mV a unit victim loop or node would pick up at each position around the stage (M·di/dt + C·dV/dt), so the placer prices victims near the stage without re-solving |
| placer → stage | per port: the pins it connects to, their currents and priority; the marginal board price ∂C_ext/∂s along the boundary; victim positions; the area envelope available at the chosen pose |
| router → stage, placer | per port: realized route (length, width reached against the width required, vias, opens); a congestion price on the port's approach region (PathFinder history cost, as in `joint/engine`); channel requests from blocked foreign nets |
| stage → all | re-synthesis only when a demand falls outside the menu's coverage: a new variant warm-started from the nearest one; otherwise the placer chooses among existing variants and poses |

**Loop.**
1. Round 0 (one-shot): synthesize the menu from the netlist and intent alone (loads, source, remote sense). The placer runs with the stage as a macro whose variants and poses it chooses. The router routes.
2. Rounds 1…N: router and placer prices go back, damped like PathFinder's present/history costs, and the stage updates its menu. The placer then re-chooses variant, pose and ports with the other parts held unless the price change exceeds a threshold, so a round moves few things (the joint lesson: refine a converged start; 38 % of joint windows died as illegal placements when moves were large).
3. Accept a round only if the PST5 board key improves under the judge; keep the best board seen. Stop when port assignments repeat for 2 rounds or a round fails to improve.

**Cascades and shared parts.** A stage feeding another stage has a port on both sides, and both sides' price curves enter one C_ext. Bulk caps shared by two converters belong to the upstream port's region, not to either stage.

**What the LLM supplies.** Intent facts only: which loads draw how much, where the source is, whether sense is remote, which nets are victims. It never supplies port coordinates.

## 8. PST5 Physics in the delivered-board key

- **PST5** Physics-aware board rank: key = (illegal, hard-physics violations, not clean, unconnected, stage cost in mW_eq, new DRC errors).
  - Hard-physics violations (V_pk > V_abs, T_j > T_j,max) rank a board below a clean one with a softer violation.
  - Among boards equal on the routing fields, the evaluator's PST2 cost decides, not the closed form.
  - This extends the unmerged `plx/rank-score` (verdict better: worst rail −10.3 mΩ, routing unchanged), which ranks only equal-KiCad attempts.
- Joint `accept` and the restart portfolio use the same key.

## 9. PST6 Converter scoreboard

- **PST6** Converter scoreboard: per cell and per board, the PST2 terms (W, V, dB, °C) for haslam and human under **one evaluator**. Human runs are re-measured with the current harness (`haslamres`, #191). Open cells rank worst. `loss.loop_ac` is included, and hard tiers are reported, never dropped from sums.
  - Gate for the scoreboard itself: it must reproduce the measured gap (about 2× loop AC loss on control-w48) before any arm is judged by it.
- Suites:
  - S1: the 94 converter boards of control-w48, as place + route tasks. Route-only tasks keep the human placement and hide placement faults.
  - S2: the ten-board buck test set (aravind7s-adp2384, feastorg-slice-temp, larus-breeze vario, shiogw, canhat, hasanberkdasar buck, murex buck, buildacubesat bq25306, qubik bmps, balthazar psu v3).
  - S3: brief designs (obd-solar, solar-small).
  - The usual routing guards on the sprint suites apply.

## 10. PST7 Staged plan with kill criteria

- **PST7** Staged plan: phases P0–P5, each decided by a gate registered before it runs.

| Phase | Builds | Decides | Kill / gate (pre-register before running) |
|---|---|---|---|
| P0 | PST6 scoreboard; PST1 ledger read by placer and evaluator | whether we can see the problem | must show human better than haslam on S1, ratio within the CI of 2.28× |
| P1 | cap bodies as bars in the evaluator (E3, today rejected) | orientation and alternation become visible to the judge | cap-body L vs FastHenry on fixtures ≤ 10 %; re-score S2 and report rank changes |
| P2 | PST3 offline: replace only the stage region of the **human** board with the synthesized stage, rest untouched (generalized bq25306 what-if); the human's external copper ends are fixed ports, so no negotiation runs | whether synthesis beats humans where routing noise cannot interfere | adopt to P3 if PST2 cost ≤ human on ≥ 70 % of S1 cells, median ≤ 0.8×, no overshoot worse, stage area ≤ 1.5× human; kill if median > 1.0× |
| P2b | on the same human boards, price curves c_p(s): stage cost of sliding each port along its boundary range | how much port freedom the stage really has, and so how much PST9 can matter | report only: share of ports whose curve stays within 5 % of C_int over ≥ 50 % of the boundary range |
| P3 | PST4 macro in placer + held-copper contract + PST5 rank; two arms: round 0 only and PST9 negotiated, at the same counted work | end-to-end gain, and whether negotiation earns its CPU | per-cell PST2 cost median ≤ 1.0× human on S1 (from 2.1×); opens and cp1 not worse than control beyond the sprint CI; no lost connection inside stages; negotiation is adopted only if it beats round 0 on the PST5 key beyond seed noise, else round 0 ships and PST9 is recorded undecided or dead |
| P4 | PST1 from datasheets for every cell in S1/S3; CVaR over intervals | robustness to missing facts | decisions stable (same Pareto pick) on ≥ 80 % of cells between point facts and intervals |
| P5 | measurement: buck from P3 vs the human layout vs the vendor EVM, built at JLC defaults: efficiency curve, SW overshoot (tip-and-barrel probe), conducted EMI (LISN), near-field scan; folds into VAL-1 | whether the physics is right at all | predicted ranking of the three boards must match measured on efficiency and overshoot; otherwise recalibrate k_dev and the EMI chain before further optimization |

P2 is the cheapest decisive experiment: no router, no placement, one evaluator, about a minute of window solve per candidate.

## 11. PST8 Relation to active lines

- **PST8** Active-line map: PST3–PST5 subsume, without overruling, these live lines. None of them is a dead end. Each keeps its own verdict.

| Line | Relation |
|---|---|
| cells-first / cells-robust4 (portfolio P4) | same goal; PST4 moves the cell's copper from after placement to the macro the placer places |
| `module/power-stage` round 2 | tests the held-module mechanism PST4 needs; its result decides the held-copper contract |
| plx recognition by function (`plx/cell-gaps`) | prerequisite: PST3 synthesizes only recognized cells (+261 cells on 177 boards) |
| `plx/rank-score`, `plx/bulk-physics` | PST5 generalizes rank-score; bulk caps join PST3 as cell members |
| width / neck line | owns the non-stage power nets; their routes to stage ports report width reached vs required into PST9 |
| inverting cells, hotloop-ab H arm, R3 pours | inverting topology is a PST3 family once its gates pass; R3/R4 become PST3 copper rules |

## Open questions

- k_dev per device class: one measured slope (EPC, GaN, 20 A) against an assumed Si/integrated ratio. P5 is the only source of truth.
- Integrated converters (most of S1) hide the switches: package L and internal C_oss come from intervals. How much does the Pareto pick move across them (P4)?
- Dense boards: how often does no stage member fit, and what does the smallest member cost?
- Standing vs flat loop radiation in the evaluator: is the plane-image moment from the window solve adequate for f_r of 50–300 MHz, given the quasi-static limit at 300 MHz?
- PST9 convergence: do damped port prices settle in a few rounds, or oscillate between variants on boards where two converters compete for one edge?
- Conducted EMI needs an input-filter and LISN model that does not exist (`excite/wideband.py` stops at radiated + cable CM).

## Sources

- Repo: [haslam-hot-loops](../../research/routing/haslam-hot-loops.md), [hot-loop-evaluation](../physics/hot-loop-evaluation.md), [hot-loop-evaluation-runs](../../research/physics/hot-loop-evaluation-runs.md), [quick-physics-design](../../research/physics/quick-physics-design.md), [dead-ends-2611b §3](../../research/dead-ends-2611b.md) (strips quote), [pdn-and-commutation](../physics/pdn-and-commutation.md), [power-copper](../physics/power-copper.md), [place-terms](../physics/place-terms.md), [intent-driven-objectives](intent-driven-objectives.md); host: `~/haslam-baselines/experiments/{plx-bulk-pull,power-module,width-metric-human,cells-robust4}/`, `bench/results/2026-11-24-hotloop-sw-round3.md`.
- Reusch, Strydom, "Understanding the effect of PCB layout on circuit performance in a high-frequency gallium-nitride-based point of load converter", IEEE TPEL 29(4), 2014; EPC WP010, WP009 (https://epc-co.com).
- Horowitz, Pallo, Coday, Pilawa-Podgurski, commutation-loop inductance modelling and measurement, APEC 2021 (https://escholarship.org/uc/item/79p4j2rv).
- TI SNVA803 (Hegarty 2019), improve high-current DC/DC regulator performance by optimizing hot-loop layout (https://ti.com/lit/pdf/SNVA803); TI SLYP679 (CM noise).
- ADI Analog Dialogue RAQ-207 (Zhang, hot-loop ESR/ESL); ADI Silent Switcher; ADI AN-136; Würth ANP047 (inductor radiation, winding orientation).
- Bhargava, Pommerenke et al., IEEE TEMC 53(3):806–813, 2011 (six buck layouts, loop orientation vs far field).
- Belloumi et al., IEEE Access 2021, doi 10.1109/ACCESS.2021.3124935 (GA + Dijkstra buck layout with conducted EMI per candidate).
- PowerSynth (U. Arkansas, https://e3da.csce.uark.edu): Al Razi et al., IEEE TPEL 2021; PowerSynth 2 (https://par.nsf.gov/servlets/purl/10595462).
- Ren, Xu, Zhou, Lee, "Analytical loss model of power MOSFET", IEEE TPEL 21(2), 2006.
- Ott, *Electromagnetic Compatibility Engineering*, Wiley 2009 (loop and CM radiation formulas).
