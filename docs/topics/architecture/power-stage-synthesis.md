# Power-stage synthesis: switching converters as one physics object

Scope: why haslam's switching-converter layouts lose to human ones, and the stage line that treats a converter's power stage as one object: principle, ledger, objective, synthesis, macro, ports, rank. Not here: library, primitives, search and emission (PST10–PST18) -> [power-stage-human-parity](power-stage-human-parity.md); what the evaluator measures -> [hot-loop-evaluation](../physics/hot-loop-evaluation.md); hot-loop router fixes R1–R5 -> [haslam-hot-loops](../../research/routing/haslam-hot-loops.md); converter currents -> [converter-currents](../physics/converter-currents.md); objective currency -> [intent-driven-objectives](intent-driven-objectives.md).
Keys: power-stage synthesis, power stage macro, stage ledger, stage objective, stage watts, stage scoreboard, synthesized module, judge picks, PST1, PST2, PST3, PST4, PST5, PST6, PST7, PST8, PST9, port negotiation, stage ports, port price curve, stage_modules, haslam.stage, switching converter layout, buck layout, hot loop synthesis, commutation cell synthesis

Original design, with the parts not built: [design of 2026-11-29](power-stage-design-2611.md).

Status at HEAD (2026-12-25): built as opt-in research code in `haslam/src/haslam/stage/` and `tools/research/power/`; the default flow never calls it. `haslam.joint.cli run --set stage_modules=DIR` holds stages from a folder, `stage_modules=auto` builds the menu inside the run. The line is still being worked on: no adopt or drop verdict exists, and its interim results stay with its experiments, not here. Never done: hardware measurement (P5).

**Results**
- On the 94 converter boards of control-w48, haslam's own place and route has **2.28× [1.82, 2.88]** the human hot-loop AC loss per board, 2.10× median per cell. 136 of 267 cells are above 2× and 17 cells are open where the human is closed [C] (`~/haslam-baselines/experiments/plx-bulk-pull/VERDICT.md`).
- The scalars experiments were judged by showed no gap: `physics_total` median 0.98× human, and haslam read *better* on Σu (14.5 vs 16.6). `physics_total` omits `loss.loop_ac`, and hard-tier terms are left out of the intent status sum (§1).
- On corpus boards placement is not the main cause: the input-cap span is 0.88× human. The cause is copper: VIN/SW at 0.2 mm where humans draw 0.5 mm or pours, vias on SW in 31/84 cells (human 4/84), half the IC ground vias, foreign tracks under the loop. On brief designs placement failed too: input caps landed 21–48 mm away (obd-solar, solar-small).
- Lines that put power copper down *after* placement had failed on three causes: locked copper walls other nets, the router cannot honour shapes, and the delivered board is chosen without physics ([dead-ends-2611c §7](../../research/dead-ends-2611c.md), [2611d §2](../../research/dead-ends-2611d.md)).

## 1. Diagnosis: where the gap comes from

Measured 2026-11-29 on control-w48, before the code of §3–§8 existed. Changed since: power copper pours every loaded rail by a DC plan ([haslam-power-copper](../../research/routing/haslam-power-copper.md)), so the 5 A limit in D1 is gone; D7 has device facts in the stage ledger, for the stage line only. The `hotloop_*` settings of D1 are still 0 and D3 still holds for the default flow.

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

Humans avoid D1–D2 by drawing the power stage first, as copper shapes with the parts, and routing everything else around it. PowerSynth (modules) and Belloumi et al. 2021 (GA placement + Dijkstra routing of a buck, Q3D + LISN per candidate) also search the stage as one object scored in physical units.

## 2. Principle

1. **The power stage is a field problem, solved first and as one object.** Its unknowns are part poses, copper polygons on every layer it uses, via arrays, and the region of the reference layer it reserves. Its answer is a macro with ports.
2. **The judge picks.** Every kept stage is judged by the evaluator's own window solve (`haslam.excite.hotloop`). Fast models only propose and prune.
3. **Physical units.** Watts of layout-caused loss; each limit as a ratio u to its bound. Never "budget utilisation".
4. **Space is reserved at placement time, never taken afterwards** (D2).

## 3. PST1 Stage ledger: operating point and device facts

- **PST1** Stage ledger: one record per commutation cell. Built (`stage/ledger.py`): each fact is a value, an interval, a source and a citation. Sources in order: intent, datasheet, part table, schematic inference, class prior (flagged). It covers V_in, V_out, currents, f_sw, edge time, SW maximum, efficiency, R_on, C_oss, package L and V_ref. `to_intent_cells` hands it to the evaluator as intent facts, without the class priors.
- Built differently: only the stage tools read it. The placer and the default evaluator still take their edge times and currents from their own estimates ([brief-assumptions](brief-assumptions.md)). Q_rr, R_g, inductor shield class and the environment record of the plan are not in it.

## 4. PST2 Stage objective in physical units

- **PST2** Stage objective: the terms below per cell. Built (`stage/terms.py`): cost = `loss.loop` + `loss.loop_ac` + `loss.copper_ac` + `loss.swnode` + the board's `loss.copper` + the parts' extra loss from heating (`loss.part_temp`); limits = overshoot, junction temperature, pickup, supply noise, radiated loop, cable common mode. K_dev is 2.0 [1.0, 2.5], still unmeasured.
- Built differently: the plan's lexicographic order (hard, limit, cost) is replaced by a vector. Watts and each limit's u are separate objectives, a value over 1 is a cost and not a rejection, and only dominance removes a candidate (`stage/front.py`). There is no exchange rate between watts and limits. The tier column is the original plan.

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

The common-source term and the piecewise loss model are not built. Human loop loss on corpus boards is only 0.008–14 mW on 20 of 21 boards, so "the stakes on corpus boards are overshoot and EMI, not watts" ([haslam-hot-loops](../../research/routing/haslam-hot-loops.md)): watts alone do not explain human converter layouts.

## 5. PST3 Stage synthesis

- **PST3** Stage synthesis: for each cell, generate candidate stages, prune with fast models, and pick with the evaluator's window solve. Built: `stage/copper.py` draws the copper of given poses, `stage/poses.py` and `stage/cells.py` propose poses, `tools/research/power/search.py` searches (PST15).

**Physics families** the design started from. Each is a rule for where the return flows. The code has no family switch: `cells.py` and `copper.py` expose knobs (split input caps, directions, gaps, widths) that reach some of them.

| Family | Return path | When valid | Physics [published] |
|---|---|---|---|
| F1 lateral + image return | L1 loop, solid L2 directly under it, thin L1–L2 | ≥ 4 layers, or 2 layers with a bottom pour reserved under the loop | ~5× lower L than no plane (Horowitz 2021: 4.71 → 0.81 nH) |
| F2 L2-return "optimal" | caps beside HS drain, return on L2 under the loop, interleaved SW/GND vias | ≥ 4 layers | −65 % vs best conventional (EPC WP010, simulated) |
| F3 mirrored split | input caps split symmetrically about the IC's VIN/PGND pins | the pinout is symmetric (dual VIN/PGND) | field cancellation; vendor −6 to −20 dB; X7 |
| F4 vertical | caps on the opposite side under the switches | two-sided assembly allowed | thickness-sensitive (+80 % 31 → 62 mil); standing-loop radiation worse (Bhargava 2011) |

**Copper rule per net, derived from the objective, not habit.** VIN/PGND plates widen to the terminals' span (saturates at W ≈ a + l, [pdn-and-commutation](../physics/pdn-and-commutation.md)); SW copper takes the PW2 width optimum w* = √((a·μ0·h + g·ρ/t)/(b·ε/h)), so it is short and just wide enough; spreading copper for heat goes on PGND/VIN, never SW; the inductor's start-winding pin goes to SW when the dot is known (Würth ANP047).

**No pose is scored with assumed copper.** The default placer prices assumed strips at terminal width, the router then lays different copper, and the placement margin is lost (ρ 0.02–0.18, [haslam-physics-terms](../../research/placement/haslam-physics-terms.md)). In the stage search every pose gets its own synthesized copper before it is judged. A pad-to-pad pose score was tried and dropped ([human-parity § Dropped](power-stage-human-parity.md#6-dropped-inside-this-line)).

**Steps** (`search.py`): knobs → member poses → copper → KiCad DRC on the written board → area account → full evaluator. By default the stage is searched alone, without the board around it (`stage/alone.py`), so no layout information leaks in. The plan's enumeration of 10²–10³ discrete combinations was replaced by this knob search.

**Output.** `haslam.module/1` JSON (`stage/macro.py`, `haslam.module`): anchor frame, one slot per member, copper outlines, vias. No vendor layout or part-specific copper enters the repo; such layouts stay local as references.

## 6. PST4 Stage macro and ports: integration without walls

- **PST4** Stage macro: the placer places each synthesized stage as one rigid body, with its copper held for every later step. Built (`stage/macro.py`, `stage/integrate.py`, called from `joint/stages.py`).

| Element | As built |
|---|---|
| Menu | several variants per cell from the search's non-dominated set (lowest watts, least area, knee) |
| Hold | parts snapped to the module's poses and locked, vias locked, zones named `haslam-pst:<cell>:<role>` that the router treats as hard obstacles for other nets |
| No fit | the cell is left to the default flow and the report says why; if no stage is held, the run delivers the default result |
| Soft copper | heat-spreading zones are written after routing; before that, the grid router can pay for crossing them (`stage_soft_price`). Freerouting cannot see this price |
| Escapes | `stage/escape.py` checks that the controller's small-signal pins can still leave through the held copper |
| Choice | variant, pose and feed copper chosen on objective vectors; with `stage_judge=K`, K candidates are held, placed around and judged by the evaluator |

Not built: declared channels for foreign nets through the stage.

## 7. PST9 Port negotiation between stage, placer and router

- **PST9** Port negotiation: the stage, the placer and the router settle where each port leaves the stage by exchanging prices attached to ports and nets, never coordinates or copper ([audit-2611b](../../research/audit-2611b.md#one-way-stage-boundaries)).

Stage cost depends on the variant and its port positions π, not on where the stage sits or how it is turned, unless the planes under it change. Board cost depends on the pose and π. The two are coupled only through π.

**Built** (`stage/ports.py`, `integrate.port_round`): for VIN, VOUT and GND, each round picks the boundary position with the least internal price (I²R through the stage pour) plus damped external price (I²R of the feed outside, scaled by the detour the router made last time). Rounds stop when the choice repeats or at `stage_port_rounds`; they share the route's time budget. Congestion is reported in mm² of displaced routing, not converted to watts. The best round is delivered.

**Not built:** the aggressor map for victims near the stage, price curves for sense, control and gate ports, channel requests, re-synthesis on demand, and moving the stage or its variant between rounds.

## 8. PST5 Physics in the delivered-board key

- **PST5** Physics-aware board rank: built as an option, `haslam.rank.physics_board_rank` = (illegal, hard-physics violations, not clean, unconnected, open hot loops, stage watts, new DRC errors), fed by `stage/rankstage.py`. The stage line uses it as a tie-break by default (`stage_rank`), and `tools/haslamres/restart.py --rank-score` takes the same score among attempts of equal KiCad rank. The default `board_rank` and the joint loop's `accept` are unchanged ([joint-loop](joint-loop.md#acceptance)).

## 9. PST6 Converter scoreboard

- **PST6** Converter scoreboard: per cell and per board, the PST2 terms for haslam and human under one evaluator. Built: `tools/research/power/stage_scoreboard.py`; it reads each board's stored KiCad DRC report, so open cells show as open. Suites named in the experiments: S1 = the 94 converter boards of control-w48; S2 = ten buck boards; S3 = the brief designs obd-solar and solar-small.

## 10. PST7 Staged plan with kill criteria

- **PST7** Staged plan: phases P0–P5. Its kill gates and its control (control-w48) are superseded: comparisons keep the non-dominated set over all metrics against current main ([experiment-tiers](../verification/experiment-tiers.md)).

| Phase | Content | State |
|---|---|---|
| P0 | scoreboard and ledger | built and run |
| P1 | cap bodies as bars in the evaluator | not built: [hot-loop-evaluation §5](../physics/hot-loop-evaluation.md#5-capacitor-bodies-not-modelled-and-why) says why |
| P2 | synthesize the stage on the human board, rest untouched | built (`p2_stage.py`, later `search.py --context human`) |
| P3 | macro, held copper and rank in place-and-route | built and run; no verdict |
| P4 | datasheet facts for every cell | ledger built; stability of the pick over intervals: no recorded result found |
| P5 | build and measure three bucks | not done |

- **PST8** Active-line map: listed how this line related to the lines live in 2026-11 (cells-first, `module/power-stage`, recognition by function, rank-score, width). Historical.

## Open questions

- k_dev per device class: one measured slope (EPC, GaN, 20 A) against an assumed Si/integrated ratio. Only hardware settles it.
- Integrated converters (most of S1) hide the switches: package L and internal C_oss come from intervals. How much does the pick move across them?
- Standing vs flat loop radiation: is the plane-image moment from the window solve adequate for f_r of 50–300 MHz, given the quasi-static limit?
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
