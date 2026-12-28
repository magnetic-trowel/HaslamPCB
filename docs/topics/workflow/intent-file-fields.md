<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# The board intent file, field by field: who in haslam reads it

Scope: every field haslamsynth writes into a design's intent, and every field of `haslam.intent/1`, with the haslam code that reads it. Rule: a field goes into the intent only if haslam uses it, correctly. Audit of 2026-11-24, haslam branch `intent-relations` and haslamsynth branch `haslamsynth-relations`; the gaps it found are fixed on haslam branch `intent-wiring` (A7). Not here: what the fields mean -> [intent-driven-objectives](../architecture/intent-driven-objectives.md); where the file sits and how stages use it -> [brief-to-board F](brief-to-board.md#f-the-board-intent-file); the relations' placer terms -> [llm-relations](../placement/llm-relations.md), [relations-unified](../placement/relations-unified.md).
Keys: haslam_intent.json, board outline shrink, may shrink, haslam.intent/1, intent.yaml, pcb-intent/0.2, intent audit, unused fields, relations, facts, terms, knobs, environment, cables, producer, G14, requested, relations category, fact value forms, lo typ hi interval, facts.interval, core source, core_I_A, core_t_s, core_f_Hz, core: false, class priors, haslam.intent priors

Stages: **P** placer (`haslam.place`, the joint loop's place step and windows); **R** default router (`haslam.route.critical`, `critical_cli`); **PNR** `haslam.em.pnr` (not in the default recipe); **E** evaluator (`haslam.excite.evaluate`/`wideband`, `haslam.intent status`). Paths are under `haslam/src/haslam/`.

## A1. Before: two files, one unread

| File | Written by | Read by |
|---|---|---|
| `intent.yaml` (`pcb-intent/0.2`: board spec, domains, barriers, net classes, components, relations, compiled constraints) | `haslamsynth/emit/intent.py` | nobody: no code in haslam, haslamsynth's scripts or the run scripts loaded it. Its board spec, barriers and net classes duplicate `board.json`, `.kicad_dru` and `.kicad_pro`; its relations reached no placer |
| `<slug>.haslam_intent.json` (`haslam.intent/1`) | `haslamsynth/haslam_intent.py` | brief, evaluator, pnr, router (tables below) |

Effect on solar-small: the design's `d.place.near` relations and the inferred decoupling nears never reached haslam. The LTC3130 FB divider sat 20-31 mm from U101, the TPS62933's 14-22 mm from U301, U302's VDD cap C312 27-86 mm from U302 on every seed; moving C312 to U302 alone cut T-FB3 396 → 59 mV [M] (`tools/research/llm-design/designs/solar-small/RESULTS-fb.md`).

## A2. Top level and environment

| Field | Readers | Decision |
|---|---|---|
| `schema` | `intent/objective.py:load` (rejects others), `intent/facts.py:facts_of`, `em/pnr.py:main` | kept |
| `generation` | `intent/objective.py:evaluate` → status `observedGeneration` (E) | kept (the commander's revision counter, reported) |
| `currency` | `intent/objective.py:evaluate` (E), `intent/route.py:Policy` (PNR) | kept |
| `defaults` | `objective._defaults`, `objective.evaluate` (E), `route.Policy` (PNR) | kept |
| `producer` {tool, design, revision} | nobody | **removed** (the board's title block carries them) |
| `environment.ambient_C` | nobody (heat reads `facts.requirements.thermal.T_amb_C`) | **removed** (duplicate) |
| `environment.enclosure` | nobody | **removed** with `d.haslam.enclosure` |
| `environment.cables[].connector, length_m` | `objective._emission` → `emission.cable_E`; `objective._questions` (E) | kept |
| `environment.cables[].shield, why` | nobody | **removed** (`why` stays in design.py, required by `d.haslam.cable`) |
| `knobs.stage.via_in_pad` | `haslam.stage.options.via_in_pad` → power-stage synthesis (`stage.copper`, `stage.cells`, `stage.poses`) | new: `"warn"` (default: vias in SMD pads allowed, each reported as a warning), `"allow"`, `"forbid"` (no stage via in a pad, no pad on a via; the fab then needs no filled/capped vias). Write `forbid` when the design's fab process has no via-in-pad |
| `board` {outline `fixed`\|`shrink`, min_size, fixed_width, fixed_height, aspect, margin, keep_edges, edge_parts, max_fill, why} | `elastic/outline.py:policy` (`python -m haslam.elastic --outline auto`; `--outline shrink` uses the limits whatever `outline` says, `fixed` ignores the section) | new (2026-12-05); the designer allows the engine to shrink the outline toward the parts when empty space lengthens power and sensitive nets. What moves with an edge and how the size is chosen: the module docstring |
| `knobs` | `route.Policy` reads `route.area_cost`, `route.width.min_mm/max_mm` (PNR); `route.width.*` also narrow the critical router's per-net width limits (R, `intent/uses.py:width_knobs` in `critical_space.width_limits`; the board's rules win) | written only when the design sets one (solar-small: none). `route.area_cost` is PNR-only: the critical router sizes by IPC-2221 and the drop budget, with no area price |
| `sections` | `objective.evaluate`, `pnr.__init__` via `sections.apply` | not written by haslamsynth |
| `relations` (new) | `circuit/brief.py:build` (`intent/relations.py:for_brief`) → `place/relations.py:from_brief` → `Bundle.rules` → `place/anneal.py`, `place/engine.py` (P, joint windows `joint/replace.py`); oracle `Bundle.status` (`python -m haslam.intent relations`) | **wired** ([relations-unified](../placement/relations-unified.md)) |
| `relations[].category` | `place/relations.py:Bundle.full_weight` (`safety` keeps full weight against physics), `Bundle.hazards` (`safety` blocks unmet) | kept; haslamsynth writes it for `region`/`keep_away` given `category=` and for `thermal_isolate` (A5) |
| `relations[].requested` (bool) | `place/relations.py:Bundle.full_weight`: an explicit request of the user's keeps full weight against physics, label-term pulls included ([rule](../placement/llm-relations.md#physics-against-relations-who-keeps-full-weight)) | new; write it only for a relation the user asked for specifically; haslamsynth writes it for `requested=True` / `req=` relations and hot-loop nears (A5) |

## A3. Terms

| Field | Readers | Decision |
|---|---|---|
| `id`, `tier`, `obs`, `where`, `max`/`min`, `rate`, `agg`, `combine` | `objective.load` (validates), `objective.evaluate` (E); `route.Policy`, `pair_terms`, `dc_hard`, `dc_cost` (PNR) | kept |
| `why` / `source` | required by `objective.load`; status rows; `source` absent marks a row `assumed` | kept (haslam requires it) |

Every term is scored by E; that is its use. A design stage takes a term only where it already prices the same quantity with its own physics (`intent/uses.py`, applied in `circuit/brief.py:build` for P and `route/critical.py:intent_opts` for R; the brief's and the place report's `intent_use` list every term and knob with its readers, or why it has none):

| Term kind (limit or hard, with `max`) | Stage | How |
|---|---|---|
| `pickup.peak`, where `net` / `to_part` | P | the victim structure's noise budget `budget.V_mV` (tightest term; `physics/build.py:_victim`) |
| `heat.track`, where `net` / `rail` / none | R | the IPC-2221 rise of those nets' critical copper (`critical_modules.dT_max(ctx, net)`) |
| `drop.rail`, where `net` / `rail` / none | R | that rail's drop budget, max / V (`critical_rails.drop_share(ctx, net, v)`) |

A stated `requirements.dT_max_K` / `drop_share` still applies where it is the tighter. Scored only (E), and why: a `pickup.peak` scoped to an aggressor or section (the placer's victim term sums every aggressor), or on a net with no victim structure; `supply.peak` (the placer's decap budget is a target impedance at a class current); `overshoot.peak` (P and R size hot loops from the facts' rating, `parts.v_sw_max_V`); `loss.*` (no loss price in P or R; the hot-loop term already shortens the loop the loop losses scale with); `temp.junction`, `temp.rise`, `cable_cm.v`, `emission.cable_E` (need the board's heat or field solve, or the declared cables). `report` and `ignore` terms bind no stage.

`haslam.intent status` and `compare` without `--intent` score the board's own intent file (as the evaluator and the brief read it), else neutral/1; the status names which (`status["intent"]`).

## A4. Facts

| Field | Readers | Decision |
|---|---|---|
| `nets.V_V` | `facts.apply` → brief `volts` (P `physics/build.py`, R `critical_modules`, E `excite/params.py`); `excite/dc.py:plan`; a cell's (and power path's) switched voltage `excite.V` on that bus, over a name- or divider-read value (`facts._cell_bus_volts`, the replaced value in `brief.facts.applied`) | kept; **fixed**: a name-read cell V used to win |
| `nets.range_V` | `facts.apply` → `volts_belief.interval` → `excite/params.py:cell` (E, PNR) | kept |
| `nets.source` | `facts.apply` (role rail; P `place/pipeline.py:_net_roles`, R `critical_rails`, `critical_recheck`), `dc.plan` | kept |
| `nets.from`, `nets.kind`, `nets.eta` | `excite/dc.py:plan` (E, PNR) | kept; `kind` is `linear`, `switching` or `external` (a connector that brings the rail in: a connector with no ground pad between the rail and another one an on-board converter feeds is otherwise a series link from that rail, [evaluator-dc-heat-fixes](../../research/physics/evaluator-dc-heat-fixes.md)) |
| `nets.I_A` | `facts.apply` → a linear regulator's pass current for its loss (P, branch `facts-everywhere`); nothing else | **removed** from haslamsynth's `d.haslam.net` |
| `nets.why` | `facts.apply` → `volts_belief.lineage` and the applied record | kept |
| `cells.<id>` of a controller with several channels | `circuit/cellid.py:entry` (P, R, E, PNR); intent terms and sections read names the same way | an id with its channel (`cell:buck:U1@L2`) speaks for that channel; the shared `cell:buck:U1` for every channel, which the evaluation notes and `brief.facts.shared` say. The channel's own fact wins; a current stated in one form (`I_A`, `I_switch_A`, `I_out_A`) replaces the shared one's other forms, `V_in_V` or `V_out_V` its `V_V` |
| `cells.V_V, I_A, f_sw_Hz, vin, vout` | `excite/params.py:cell` (E, PNR); `facts.apply` → `excite` (P, R) | kept |
| `cells.I_out_A, V_in_V, V_out_V, eta, I_switch_A` (written by `intent_from_spec.py`) | `physics/converter.py:from_intent` → `excite/params.py:cell` (E, PNR), `critical_modules._intent_converter` (R); `facts._cell_current` → `excite.I` and `facts._loss` (cell `eta`, `V_out_V`) (P) | kept; **fixed** (`fix/facts-cell-keys`): `check_facts` refused them, so every compiled facts set failed; P ignored them |
| `cells.V_max_V` (branch `dc-signed`, stored sets only) | read as `cells.v_sw_max_V` by `facts.normalize` (via `facts_of`); the rename is listed in `brief.facts.deprecated` | deprecated; refused when it disagrees with a stated `v_sw_max_V` |
| `parts.f_sw_Hz`, `parts.t_i_s` | the controller's: `facts.apply` onto the part's cells (P); `params.cell_facts` → `params.cell` (E, PNR) and `critical_modules._intent_cell` (R). A `t_i_s` on a converter's external main switch FET: `params.cell` (E, PNR), over the controller's; the switching loss then counts it for both current edges and adds the voltage's time from the gate charge | kept; **fixed** (`facts-everywhere`): E and R read `cells.<id>` only |
| `parts.v_sw_max_V` (and `cells.<id>.v_sw_max_V`) | `facts.apply` → `excite.V_abs` → `physics/build.py:_commutation` (P hazards and, as `V_abs_source: intent`, the P and R hot-loop budgets, `priors.budget_v_abs`; a part-table rating sets the budget only under `HASLAM_SHARED_OVERSHOOT=1`, kept off by components-overshoot-ab); `excite/params.py:rating` → ledger `V_max_V` (on `parts.<ref>`: that part's rating, the controller's or an external switch FET's; the lowest of the parts on the switch node counts) → overshoot bounds, hazards and the observation's reference (E, PNR) | kept; **fixed**: E rated the switch from the part table or the 1.25 x V prior; the budgets ignored it (`facts-everywhere`) |
| `parts.<ref>.pins.<pin name>` (`f_c_Hz`, `V_th_rise_V`, `t_blank_s`, ...: [victim-pickup §2](../physics/victim-pickup.md)) | `excite/receivers.py` (E, PNR); `facts.apply` → the brief part's `pins` → `physics/victims.py` (P coupling) | **fixed**: `check_facts` refused the documented form |
| `cells.why`, `parts.why` | nobody (dropped by `facts.apply`) | **wired**: `facts.apply` records the reason on every applied value (`brief["facts"]["applied"][].why`, read by `preflight.py` and people) |
| `requirements.thermal.T_amb_C` | `excite/heat.py:params` (E) | kept |

Not emitted, read by haslam: `parts.DCR_ohm` (an inductor's winding, above 0 ohm, over its value text and the size estimate; a part that is no inductor in the circuit, such as a ferrite bead, keeps its own model and the evaluation's assumptions say so), `parts.mpn` (in place of every part number the board's value, footprint name and fields hold, for every reader that looks a part up or matches its name, from the recognition of the circuit to a stage's default load; the board's ratings, value and body stay; its kind is that of the number's record, else what the number's name says, else the board's, which is told; a number without a record is told among the assumptions, and the record of the part the board names is not used for it; the board's own number changes nothing. Three programs read the board file alone and know no stated number: the simulation's designs `sim/design.py`, the bus detector `bus/detect.py` and the antenna rules `place/antenna.py`), `parts.rated_A`, `parts.technology` (a polarized capacitor: `electrolytic`, `polymer`, `hybrid`; an inductor: `magnetic core`, `no magnetic core`; a MOSFET: `silicon`, `SiC`, `GaN`; over the board's words, a contradiction being told among the assumptions, but not over a record; an error for a part of another kind, and `SiC` or `GaN` for a P-channel MOSFET) (what an unidentified part is; `facts.name_parts` → `excite/models.py`, `evaluate.part_texts`; in every program under `haslam/src` that builds the physics circuit, not in the scripts of `tools/research`), `parts.theta_jc_bot_C_W`, `psi_jb_C_W`, `theta_jb_C_W` (a part's junction-to-pads R_jp, first given wins; theta_JA is never read), `R_on_ohm` (a discrete FET's R_DS(on) at 25 C, a number or `[lo, typ, hi]`; unstated: the library record, else a class prior ×0.5..2, [external-fet-power-path](../../research/physics/external-fet-power-path.md#3-the-evaluator)), `R_on_tc_per_K` (a switch's R_DS(on) temperature slope), `V_f_V` (a rectifying diode's forward drop), `I_sustained_A`, `body_mm2` (`excite/heat.py`), `parts.I_A` (`dc.plan`: the part's own supply draw; no longer taken for a controller's cell current, `facts-everywhere`), `requirements.dT_max_K`, `drop_share` (`critical.intent_opts`, R via `critical_cli` only), `cells.t_i_s`.

Connector exports (a connector with a pad on a fed rail and a ground pad; E, `excite/dc.py:plan`): `parts.<ref>.I_A` is the current it carries off the board, `I_sustained_A` its typical draw for the heat band. On several rails, `I_A` is split by the rails' supply pads; `parts.<ref>.I_A_by_rail` (`{rail net: value}`, each a number, `[lo, hi]` or `[lo, typ, hi]`) states a rail's current on its own, and `I_sustained_A_by_rail` its typical draw (rails it does not name share `I_A` / `I_sustained_A` by supply pads; checked by `facts.check_facts`, read by `dc.plan` and `heat.sustained_A`). Example: `"J7": {"I_A_by_rail": {"5V": [0.03, 0.06, 0.12], "3V3": [0.02, 0.04, 0.08]}}`. Unstated, it is 1 % of the connector's class rating (`dc.EXPORT_SHARE`; DC band 0.1 % .. 10 % of the rating, heat band 1 %), never dropped, so a board whose only loads are exports keeps its DC band. What an assumed load may draw (`dc.load_currents`): what the stated loads leave of its source's rating, and at most V_in / 2R behind a series part of resistance R that feeds its rail (the current at which a load there takes the most power; the R of a fuse, ferrite, resistor or inductor: `parts.<ref>.R_on_ohm`, an inductor's also `DCR_ohm`; a stated one replaces the part's in the circuit (`excite/models.py:build`), so its current share, drop and loss follow it). A rating that is only assumed cuts no stated load; stated loads above it drop it, and the DC notes say so. The evaluation asks for each one:

| Channel | Content |
|---|---|
| `evaluate` → `questions[]`, entries with `kind: "export_current"` (`dc.export_questions`) | `ref`, `rail`, `rating_A`, `assumed_A`, `band_A`, `field` (`parts.<ref>.I_A`), `also` (`parts.<ref>.I_sustained_A`), `might_differ` (the export is its rail's only load; rating >= 3 A; a cell-fed rail), `priority` (`high` when any), `ask` |
| `haslam.intent status` → `questions[]` | `Q-export-<ref>-<rail>` with the fields above and a number-or-[lo, hi] `schema`, ahead of the other priors (16 by name, high priority first; the rest in `Q-export-more`) |
| evaluation notes | `DC: connector exports the facts do not state, assumed at 1 % of their rating: J2@3V3 10 mA, ...` |

Non-blocking: tiers and completeness are the same whether a question is answered. The answer goes into the intent file as `parts.<ref>.I_A` (0 when only signals or nothing draw from it). Measured: [rule B'](../../research/physics/export-current-one-percent.md).

Converter stage loads (a commutation cell, buck / boost / inverting / 4-switch; E, `excite/loads.py`). State the stage's load as `nets.<rail>.I_A` (the output rail's whole current) or per load (`parts.<ref>.I_A`, `I_A_by_rail.<rail>`). Unstated (no `cells.<id>.I_out_A`, `I_A` or `I_switch_A`, no stated load on the rail or below it), the evaluator assumes I_out = f × R:

| | Value | Source |
|---|---|---|
| R | min over the stage's current-carrying parts, each as the output current it allows: controller I_out max (part table, else `SWITCHER_TABLE` in `circuit/part_limits.py`), inductor rating ("x A" in its value, else sqrt(40 K / (R_th DCR)), R_th = 176 K/W × a^-0.577), external switch I_D, rectifier I_F, output power connector's class rating | datasheet library; [inductor rating fit](../../../tools/research/power/inductor_rating_fit.py) |
| f | 0.6 when the output rail has a power or USB connector on it (the output leaves the board), else 0.1 (on-board MCU and peripherals) | `loads.FRACTION`, role from the brief's connector subtypes |
| band | f R / 3 .. min(3 f R, R) | |

The AC band's cell current is that load through the topology; the DC band scales the rail's unstated loads (and those of the rails it feeds) to it, or puts it through the power connector. The evaluation says so:

| Where | What |
|---|---|
| `evaluate` → `questions[]`, `kind: "assumed_load"` (`dc.assumed_load_questions`) | `cell`, `rail`, `role`, `role_basis`, `assumed_A`, `band_A`, `fraction`, `rating_A`, `ratings[]`, `basis` (e.g. `0.6 x min(inductor L1 1.04 A est. from DCR and size, controller U1 3 A, connector J2 3 A); output +3.3V leaves the board through J2 (power connector)`), `field` (`nets.<rail>.I_A`), `also`, `loads[]`, `ask` |
| `haslam.intent status` → `questions[]` | `Q-load-<cell>`, first |
| `haslam.intent advise` | `facts.question` entry `facts.load:<cell>`, needs `nets.<rail>.I_A` |
| evaluation notes | `DC: +3V3: cell:buck:U5 at an assumed load 0.143 A = ... (state nets.+3V3.I_A)` |

A processor's own supply current without a datasheet value (`dc.COMPUTE_A`, the whole part split over its rails by supply pads): MCU (≤ 144 pins, also CPLDs and small FPGAs) 19 mA (1.5 .. 244), processor or SoC (> 144 pins) 264 mA (57 .. 1220), from the datasheet library's active supply currents ([fit](../../../tools/research/power/ic_supply_prior.py)); the part table's `I_supply_A` (library MCUs and modules) wins.

## A4a. Fact values: one parser

A fact's value is a number, `[lo, hi]` or `[lo, typ, hi]`. Every reader goes through `haslam.intent.facts.interval(v, what) → (typ, lo, hi)`:

| Form | typ | lo, hi |
|---|---|---|
| `x` | x | x, x |
| `[a, b]` | √(lo·hi); (lo + hi)/2 when lo ≤ 0 | sorted a, b |
| `[lo, typ, hi]` | the stated typ (lo ≤ typ ≤ hi, else FactsError) | lo, hi |

Anything else (a bool, a string, NaN, another length) raises `FactsError` naming the field; `check_facts` lets a part's boolean flags (`cff_required`, `core`) through. Readers: `excite/beliefs.intent_value`, `physics/converter._iv`, `excite/dc` (`parts.I_A`, `nets.eta`), `excite/heat` (`I_sustained_A`, heat-sink values), `intent/advise` (`f_c_Hz`, `cout_min_eff_F`). Fixed (bme280-array F35, F40): `converter._iv` read `[lo, typ, hi]` as `[lo, hi]` (a stated 60 µA cell current scored 0.354 mA) and `dc.plan` raised ValueError on a 3-element `parts.<ref>.I_A`. `route/critical_modules.py` reads a cell's typical value through `facts.typical` and sizes copper for the stated interval's top (`excite.interval.I`).

## A4b. Core sources: `parts.<ref>.core*`

An IC with a clocked core (`excite/sources.clocked`: a processor, an FPGA, a radio; a synchronous memory, a converter, a USB bridge, a CAN controller or a PHY whose pins, crystal or part number show a clock; an isolator with a DC/DC converter inside; a PHY that shows nothing and is no line driver, noted as assumed), an IC whose facts give a core, and a clocked module get one transient "core" source per supply rail (`excite/sources.add_all`): a current step I with edge t and repetition f, priced by `supply.peak` and the pickup observers. Its ledger parameters (`excite/params.py:generic`, subject `core:<ref>:<rail>`) read:

| Parameter | Fact (value form A4a) | Without the fact |
|---|---|---|
| — | `parts.<ref>.core: false` | the part has no core source: `add_all` skips it and notes it in `assumptions`. Gates, analog switches, level shifters, I²C switches and port expanders, reset supervisors, serial and static memories and line transceivers have none without it. The clock that reaches a serial or quad memory is a `clk:` source whatever role its net has; `core: true` or any `core_*` value gives a part one |
| `I_A` | `parts.<ref>.core_I_A`: the core's current step on each supply rail | class value I₀ (`sources.DYNAMIC`: 10 mA generic, 50 mA MCU, `MODULE_I` 50 mA) x/3 .. x3 |
| `t_i_s` | `parts.<ref>.core_t_s`: the step's edge | class t₀ /2 .. x3 |
| `f_sw_Hz` | `parts.<ref>.core_f_Hz`: the step's repetition (core clock) | class 50 MHz (`CORE_F`) /2 .. x2; the oscillator of an isolator with a converter inside where its record states it |

A stated supply draw `parts.<ref>.I_A` (an average) does not bound the core's current step: a clocked core's edge currents are far above its mean draw, so a cap by `I_A` (tried in 6379503) understated supply noise on every board that states `I_A`, and was removed. Only `core_I_A` (with `core_t_s`, `core_f_Hz`) or `core: false` replace the class value; the parameter's `basis` names the fact (source `intent`) or the class value (source `prior`).

Parts whose supply draw, core source or cell current rests on a class prior: `python -m haslam.intent priors BOARD [--intent F] [--json]` (`haslam.excite.prior_parts.parts_on_priors`; the same ledger the evaluator builds, no field solve), one line per part with the fact key that would replace the prior.

Measured on bme280-array (routed board A1 s0, `evaluate --no-cells`; F48), the TCA9548A U4's core source and its worst `supply.peak` on +1V8 (the first row is from before `clocked`: an I²C switch now has no core source without a fact):

| U4 facts | core I (source) | `supply.peak` from core:U4 | worst `supply.peak` of the board | U4 T_j |
|---|---|---|---|---|
| none (supply draw: 30 mA class prior) | 10 mA (prior) | 244.5 mV | 244.5 mV (U4 from core:U4) | 62.2 °C |
| `I_A` and `core_I_A` [1, 10, 100] µA, `core_t_s` [5, 20] ns, `core_f_Hz` 100 kHz | 10 µA (intent) | 0.033 mV | 19.3 mV | 60.0 °C |
| `I_A` and `core: false` | no source | — | 19.3 mV | 60.0 °C |

The same evaluation reads the cells' stated `I_A` [10 µA, 60 µA, 12.5 mA] at 60 µA (0.354 mA before A4a) and runs with a 3-element `parts.U4.I_A` (ValueError before A4a).

## A5. Placement relations (`d.place`)

| haslamsynth relation | Written as (haslam's unified vocabulary, `haslam_intent.HaslamIntent.relations`) | Why not, when not |
|---|---|---|
| `near(a, b, strength, within_mm=)` | `near`, `mag` the strength (tight / close / loose) or `"<within_mm> mm"` (a datasheet distance, pad to pad) | a block, domain or net as a side: haslam relates parts and pads |
| `far(a, b, strength)` | `keep_away` (`mag`) | same |
| `group(block, strength)` | `group` of the block's parts on the board | fewer than two parts on the board |
| `edge(part, side)` | `on_edge`, `edge:north/south/east/west`, `any` as `edge:nearest`; no strength, so haslam pins the part, facing out | a pin rather than a part |
| `region(block or members, where)` | `region`: a side as that edge's band, a corner as its cell, centre as `region:c`, `area:NAME` (a named rule area of `d.board`) as given | another `where` |
| `side(part, side)` | `side` | — |
| `array`, `align` (`axis` x or y) | `row` (`array`'s pitch `equal` / `any` kept) | fewer than two parts, or no axis |
| inferred decoupling (`placement.infer_decaps`) | `near` tight, `source: auto` | an explicit relation on the same pair wins |
| inferred block groups (`source: auto`) | — | **dropped**: a schematic sheet is not a placement want |
| `hot_loop(pins)` | one `near` per other part of the loop to the first (IC) pin, `mag: tight`, `requested: true` (obd-solar FRICTION.md #54) | fewer than two members on the board |
| `thermal_isolate(sources, victims, ...)` | the `region` and `keep_away` rows it stands for (`haslam_intent.expand_thermal`), `category: thermal` | — |
| `separate` | — | in the `.kicad_dru` barrier rules |
| `keepout`, `keepout_around` | — | board rule areas (`board.json`), obstacles to haslam |
| `fixed` | — | positions come from `board.json` `fixed` |
| `thermal` | — | a fact (`d.haslam.part`), not a relation |
| `orient`, `pins_toward`, `symmetric`, `custom` | — | no haslam spelling or placer term yet (`haslam_intent.UNUSED` gives each reason) |

Every written relation carries `why` (the design's note) and `source` (`design` or `auto`). `region` and `keep_away` rows carry the design's `level=` as `strength`, `requested=True` and `category=`; `near(..., requested=True)` and hot-loop nears carry `requested`. A row without `requested` or a `safety` category weighs as weak where the place terms price its parts ([who keeps full weight](../placement/llm-relations.md#physics-against-relations-who-keeps-full-weight)). Relations are checked at build as haslam measures them (`layout.check_relations`): a row whose sides are all fixed is dropped (an error when the fixed parts break it); a datasheet distance the footprints cannot meet is `haslam_intent.relation_infeasible` (error).

Every relation not written comes back as a build finding `haslam_intent.relation_unused` (warning) with its reason. Over the four other LLM-authored designs (leadacid-balancer, liion-balancer, prius-solar-mppt, rpi-mains-relay) haslamsynth now writes near 555 (most inferred decoupling), keep_away 39, group 32, edge 25; the largest unwritten groups are separate 90, hot_loop 80, thermal 80, region 61, pins_toward 52, keepout 44, and 50 custom kinds (204 rows) [M, haslamsynth build 2026-11-24].

## A6. Retired

`intent.yaml` is no longer written (`build.py` deletes a stale copy); `emit/intent.py` is gone. G14 in [brief-to-board](brief-to-board.md#g-gaps-and-improvements-in-order-of-value).

## A7. Wiring fixes (haslam branch `intent-wiring`)

| Gap | Fix | Check on solar-small (A0 s1) |
|---|---|---|
| status without `--intent` scored neutral/1 | `intent/__main__.py:resolve_intent`: --intent, else the board's file | unit test (own file = explicit --intent); solar-small re-evaluation queued |
| E ignored `v_sw_max_V` | `excite/params.py:switch_rating`, `observe.rate_overshoot` (source `intent`, the fact's why) | was 24/18/18 V (prior) in the stored evaluation; re-evaluation queued |
| a cell's name-read V beat `nets.V_V` | `facts._cell_bus_volts`, `_path_volts` | cells priced at the facts' 18 V and 13.5 V by P (`V_in`), R and E (solar-small's rails carry no voltage in their names, so its values did not change) |
| P and R read no terms or knobs | `intent/uses.py` (A3 table), `intent_use` in the brief and the place report | T-FB → `victim:feedback:U101:9` 5 mV (prior 10), T-FB3 → `victim:feedback:U301:8` 16 mV; T-RUN: no victim on /CHG/RUN |

Boards without an intent file run none of this: their briefs, router options and evaluations are unchanged.

Branch `facts-everywhere` (off `intent-wiring`): a stated `v_sw_max_V` always sets the hot-loop budgets; converter and regulator losses (brief `P_W`, heat sources) are re-sized after `facts.apply` from the applied cell V/I, the output rail's `V_V` and `eta`, a linear's rails and `nets.<vout>.I_A` (the law in the brief's `parts.<uuid>.P_W_model`, the basis and replaced value in `brief.facts.applied`); `parts.I_A` stays the part's own draw. Open, found by the same survey: `nets.range_V` without `V_V` sets no volts; a cell's `t_sw_ns` class default is not re-derived when the facts change its bus V; rails that inherit volts through a series part keep the pre-facts reading; the critical router ignores `parts.I_A` and `nets.eta` (it reads `requirements.thermal.T_amb_C` through `critical.intent_opts` at HEAD, else `critical_physics.T_AMB_MAX_C` 50 C); `place/heat.py` and `route/power_copper.py` read `HASLAM_OPERATING` (`power_copper` falls back to the board's intent file for losses); overshoot budgets price the typical V and t_sw, not the interval's worst corner.

Resolved: the relations of `haslam.intent/1` existed twice (main's `haslam place --intent` with `mag`, and `intent-relations`' with `within_mm` and `edge`); [relations-unified](../placement/relations-unified.md) keeps one vocabulary and reads the other spelling for a transition.
