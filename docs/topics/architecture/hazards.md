<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Hazards: what haslam tells the commanding LLM about the board it hands back

Scope: the `hazards` / `hazard_summary` contract of every haslam JSON report: codes, severities (block, warn, info), the forced-safety DRC recheck, static project hazards and the size caps. Not here: placement severity ladder -> [haslam-exact-legality](../../research/placement/haslam-exact-legality.md); the tool envelope -> [mcp-tool-surface-spec](../kicad/mcp-tool-surface-spec.md).
Keys: hazards, `hazard_summary`, `blocked`, `--fail-on`, exit 4, `exit_status`, block hazard, warn, info, `--recheck`, forced-safety recheck, `ignored_checks`, severity downgrade, `dru_rejected`, fab minimums, IPC-2221B clearance, `body_overlap`, `body_relaxed`, `severity_fallback`, `connector_off_edge`, `relation_conflict`, `relation_unmet`, `haslam.route.blocked`

**Results**
- **Every JSON report the LLM reads ends with `hazards` and `hazard_summary`** (`haslam place`, `haslam.route.cli`, `haslam.route.critical_cli`, `haslam.joint.cli`, `haslam brief`, `haslam.excite.evaluate`, `haslam.sim`). `hazard_summary.blocked` is true when the board would not work or cannot be built as drawn [M].
- **The project's own DRC severities can hide a short.** KiCad does not run a check set to `ignore` at all (nothing in `violations`, even with `--severity-all`; only a line in `ignored_checks`) [M]. haslam therefore rechecks every board it writes with the safety checks forced on, on a scratch copy; the board, its project and the benchmark's scoring are untouched [M].
- **Static project hazards need no KiCad:** checks the project downgrades, custom rules that waive their own severity, a `.kicad_dru` KiCad drops, design minimums below every mainstream fab, and net classes whose clearance is below IPC-2221B for the net's inferred voltage [I].
- **Risk signals haslam already wrote are gathered** (current-capped rails, BGA escape certificates, unchecked final cards, modules over their physics allocation) instead of staying buried in sub-reports [M].
- **Compact by contract:** at most 40 entries and 8 per code, objects capped at 12 per entry, with counts of what was cut; a block entry is never dropped for space ([agent-tooling-reliability-patterns.md](../ux/agent-tooling-reliability-patterns.md) item 8) [I].

## Key facts

### The entry and the summary (`haslam/src/haslam/hazards.py`)

```json
{"code": "drc_shorting_items", "severity": "block", "category": "electrical",
 "message": "2 x copper of two different nets touches (a short) (the project sets this check to ignore, ...).",
 "objects": ["R2", "N2", "N1"],
 "evidence": {"count": 2, "project_severity": "ignore", "hidden_by_project": true,
              "example": "Items shorting two nets", "at_mm": [[120.8, 105.0]]},
 "fix": "move or re-route the items so the nets are separated"}
```

- `severity`: `block` (the board would not work, or cannot be built as drawn), `warn` (buildable, a risk the caller must weigh), `info`.
- `category`: electrical, manufacturing, assembly, thermal, safety, data.
- `code` is stable snake case; `objects` are refs, nets, rules or check keys; `evidence` carries the numbers and the source of the limit; `fix` is the concrete action or relaxation.
- Optional: `source` (the sub-report path it came from), `sources` (when deduped from several), `objects_more` (objects cut).
- `hazard_summary`: `{block, warn, info, blocked, total, shown, omitted: {code: n}, objects_truncated, block_codes: {code: n}}`.
- Code that relaxes, skips, caps, assumes or ignores something appends a plain dict to the report it already writes (`rep.setdefault("hazards", []).append(...)` or `hazards.add`). `finalize` at the CLI hoists nested lists, derives flags, dedupes by (code, objects) keeping the most severe, sorts, caps and writes the summary as the last two keys.

### Which report emits what

| Command | Hazards from |
|---|---|
| `haslam place` | static project hazards; `edge_ringing_risk`/`edge_si_review` (estimated lengths); recheck of OUTPUT (opens and dangling copper left out: a placement is not routed); `body_overlap`/`body_relaxed`; `connector_off_edge`; `placement_physics_over_budget`; `relation_*` (`--intent`); `pdn_*` (the PDN screen, report `pdn`); writer checks; `dru_rejected` |
| `haslam.route.cli route`, `lastmile` | static; recheck of OUTPUT; BGA `escape_infeasible`; else the bridge's final DRC counts |
| `haslam.route.cli finish` (and a portfolio's kept finish) | the finish parts' own: `land_enlarged_by_track`; power copper's `tht_pad_necked` (info: THT pads necked, with the `HASLAM_THT_WIDE` setting that keeps them wide) `tht_pad_kept_wide` (info: left wide for want of a DC plan or over the loss budget, with `HASLAM_THT_NARROW`) and `tht_pad_heatsunk` (warn: the current needs more than a relief) ([haslam-power-copper](../../research/routing/haslam-power-copper.md)); `finish_*` |
| `haslam.route.critical_cli route` | static; recheck; `copper_below_ipc_width`, `rail_left_narrow`, `vias_below_current` (heat of the copper drawn, [critical-net-routing](../routing/critical-net-routing.md)); `class_max_below_ipc` module flags; `crystal_ground_no_plane`; the plan's `land_enlarged_by_track` (a two-terminal land in series with a rail whose current needs more than the land, `constraints.PadRule`) |
| `haslam.route.critical_cli physics` | `physics_over_budget` (u > 1), `physics_unmeasured`; `pdn_*` with the routed decap loops (`_pdn`); static |
| `haslam.joint.cli run`, `haslam.route.cli route`, `python -m haslam.elastic` (first) | `feasibility_*` from the early feasibility check; a block stops the run with status `infeasible` ([feasibility-check](feasibility-check.md)) |
| `haslam.joint.cli run` | static; recheck; everything nested in iterations; `check_not_run` and `physics_over_budget` of the final card; KiCad's writer checks of every pose write, once per code (`kicad_format_upgraded`, ...) |
| `haslam brief` | static project hazards with the brief's net voltages (route and joint reports have no brief at hand, so `hv_clearance_below_ipc`, `capacitor_over_voltage` and `value_guessed` come from `haslam brief` and `haslam place`) |
| `haslam.excite.evaluate -o`, `haslam.sim evaluate` | harms over their limit (`physics_over_budget`); failed or incomplete simulated requirements (`sim_fail`, `sim_incomplete`: warn), marginal ones (`sim_marginal`: info) |

### The recheck (`haslam/src/haslam/board_hazards.py`)

- **Why it is needed.** Of 2,454 qualified boards, 184 downgrade `courtyards_overlap`, 96 `copper_edge_clearance`, 49 `clearance` and 7 `shorting_items` (divergence register B1). Over the 7,226 project files of the whole corpus, `ignore` / `warning`: `shorting_items` 11 / 6, `clearance` 72 / 58, `copper_edge_clearance` 169 / 69, `hole_clearance` 96 / 66, `annular_width` 53 / 25, `courtyards_overlap` 318 / 202, `unconnected_items` 7 / 5 [M]. haslam's DRC loops and the scorer take severities from the board's project, so on those boards a short, an edge violation or a clearance violation counts as clean [M].
- **What KiCad 10.0.7 emits** (measured on a two-resistor board, `haslam/tests/test_board_hazards.py`): a check set to `ignore` reports none of its violations under `--severity-all`; it is listed in `ignored_checks`. A check set to `warning` reports at warning severity. With `shorting_items` ignored, the short shows up as two `clearance` violations of 0.0 mm; with `clearance` ignored too, it is invisible [M].
- **What it finds.** On the Freerouting 2.5.0 outputs of 12 corpus boards whose projects ignore `shorting_items`, `clearance` or `copper_edge_clearance`, the recheck found violations the project hid on 9: rt08-programboard 199 shorts and 236 clearance violations, perci-detonator-trigger 12 shorts and 34 clearance, gmwm-analysis-board 16 shorts, gy-pcm5102a 16 copper-to-edge, roza-reflow-master (0 errors by its own severities) 10 clearance and 28 hole clearance. Recheck 1.5–5.6 s per board, the same as the plain DRC [M].
- **Mechanism** (KiCad 10.0 `drc_engine.cpp` `RunTests`): an ignored check gets an error limit of 0, and `ReportViolation` drops every violation past its limit; other checks stop at `ERROR_LIMIT` (clearance and opens at the extended limit), so a count can be a floor [P].
- **How.** One `kicad-cli pcb drc` (haslam's wrapper `haslam.route.drc.run`, as the scorer runs it: zones refilled, all severities, uncapped opens) on a scratch copy whose `.kicad_pro` has each check below raised to at least its required severity. Every violation of those checks becomes one hazard per check type, with count, objects (refs and nets parsed from the item descriptions), up to 3 locations, and `hidden_by_project` when the project's severity would have hidden it [M].
- **When.** `--recheck auto` (default) runs it if kicad-cli is found and at least 20 s of the command's `--time` is left; it never takes routing time. If skipped, `recheck_skipped` says so: `warn` when the project downgrades a safety check, `info` otherwise (haslam's own final DRC then ran at the right severities, and its counts become hazards). `--recheck on` runs it regardless of time; `off` never. `haslam place --drc off` implies off [I].
- **Cost.** One extra DRC of the output, the same as haslam's own DRC of it: 1.7, 2.7 and 28.7 s against 2.2, 2.7 and 26.6 s for the plain DRC, on Freerouting outputs at the median, 90th and 99th percentile of the scorer's time per board (8.9, 16.5 and 81 s over 14,541 boards; the slowest board took 1,091 s to score) [M]. Within `--time` this fits on most boards; on the biggest ones `auto` usually skips it, so ordering a big board calls for `--recheck on`.

- **Exit status** (`--fail-on none|block|warn`, every command that takes `--recheck`; `board_hazards.exit_status`). Default `none`: hazards are reported only and change no exit status. `block`: a command that would exit 0 exits 4 when `hazard_summary.block` > 0; `warn`: also when `warn` > 0. A non-zero code (place 3, route 2) is kept. For callers that read only the status (scripts, a pipeline stage) [I].

### The check classes (`DRC_CHECKS`)

| Severity | Checks | Why |
|---|---|---|
| block, electrical | `shorting_items`, `tracks_crossing`, `unconnected_items`, `clearance` | a short or an open is a different circuit. A clearance violation is below the designer's own rule, which encodes both the fab's capability and voltage isolation; haslam cannot tell which, so it blocks [I] |
| block, safety | `creepage` | KiCad 10's native creepage constraint only exists when the designer wrote one ([isolation-creepage.md](../rules/isolation-creepage.md)) |
| block, manufacturing | `copper_edge_clearance`, `hole_clearance`, `annular_width`, `drill_out_of_range`, `microvia_drill_out_of_range`, `via_diameter`, `track_width`, `invalid_outline` | below the board's own minimums or uncuttable: fabs need copper 0.2–0.4 mm from routed edges, annular rings of 0.1–0.25 mm ([dfm-fab-limits.md](../rules/dfm-fab-limits.md)) |
| warn | `hole_to_hole`, `holes_co_located`, `connection_width`, `zones_intersect`, `items_not_allowed`, `starved_thermal`, `solder_mask_bridge`, `courtyards_overlap`, `copper_sliver`, length/skew/diff-pair rules, `too_many_vias`, `assertion_failure`, `track_on_post_machined_layer`, `silk_over_copper`, `silk_edge_clearance` | buildable, but assembly, yield or signal risk. KiCad itself ships hole-to-hole, connection width and the silk checks as warnings |
| info | `isolated_copper`, `via_dangling`, `track_dangling`, `silk_overlap`, `text_height`, `text_thickness`, `pth_inside_courtyard`, `npth_inside_courtyard` | cosmetic or harmless; the two courtyard-hole checks are ignored by 6,519 of the corpus's 7,226 projects (KiCad 6–9's default), and a part-to-part conflict also shows as `courtyards_overlap` |

- Forced severity: error for the block class; KiCad's shipped default for the rest (`warning` where KiCad ships `warning` or `ignore`). KiCad's defaults are from `BOARD_DESIGN_SETTINGS` (`pcbnew/board_design_settings.cpp` @10.0) [P].
- Left out: library checks (environment-dependent, as the scorer), schematic parity (not run without `--schematic-parity`), `missing_courtyard` (KiCad ignores it by default; the placer's relaxed parts are reported instead).

### Static project hazards

| Code | Severity | Trigger |
|---|---|---|
| `drc_check_downgraded` | warn (block class), info (warn class) | the project runs a check of the table below its required severity |
| `dru_rule_downgraded` | warn | a custom rule with `(severity ignore|warning|exclusion)` |
| `dru_rejected` | warn | `haslam.board.dru_check.rejection` (`haslam dru-check`): KiCad drops the whole file on any error |
| `stackup_assumed` | warn (3+ copper layers), info (2) | `haslam.excite.evaluate`: the board states no stackup, so the field solve assumed one ([physics-set-coverage](../physics/physics-set-coverage.md)) |
| `below_fab_floor` | warn | board minimum, net-class or custom-rule clearance/width/drill/annular/edge/hole-to-hole below the smallest absolute limit of JLCPCB, PCBWay and OSH Park: 0.09 mm space and width, 0.15 mm drill, 0.10 mm annular, 0.2 mm edge, 0.127 mm hole-to-hole ([dfm-fab-limits.md](../rules/dfm-fab-limits.md)) |
| `hv_clearance_below_ipc` | warn, safety | a net haslam.circuit puts above 30 V whose class clearance is below IPC-2221B Table 6-1 B2 (external, uncoated) for its voltage to the lowest net; a custom clearance rule naming the net or class at that value clears it (register RC10) |
| `load_current_unstated` | warn, safety | nets that carry a load's current and are no rail (a relay contact, fuse or shunt to a terminal, a transistor switching a connector: `haslam.circuit.load_paths`, the brief's `nets.<net>.carries`), and the design does not state the current and the parts state none, or one whose meaning is unsure (the highest is then taken): their width is an estimate. State `facts.nets.<net>.I_A` and `V_V` |
| `load_clearance_unproven` | warn, safety | such a net ends at a contact or fuse rated above 30 V, its working voltage is not known, and its class clearance is below IPC-2221B B2 at that rating. haslam chooses no mains distance itself |
| `load_voltage_unknown` | warn, safety | such a net ends at a relay contact or fuse whose rated voltage no text states. A relay's coil voltage, in words or in its part number, is never taken for its contacts'. State `facts.nets.<net>.V_V` |
| `load_check_failed`, `load_width_check_failed` | warn, safety | the check above stopped on an error, so nothing is known about the board's load nets |
| `load_net_narrow` | warn, safety | `board_hazards.finish` on every routed board, whoever drew the copper: more than 0.1 mm of such a net's track, outside its pads and its own zones' outlines, is narrower than IPC-2221 asks for its current; evidence: narrowest and needed width, and whether the current is assumed |
| `capacitor_over_voltage` | block (warn when the rail voltage is only inferred), electrical | the brief's `summary.caps_over_rating`: a capacitor from a rail to ground whose stated rating (`Voltage` field, else the value) is below the rail's nominal voltage; evidence: rated V, rail V and its source. 64 such MLCCs in the corpus ([component-priors](../../research/physics/component-priors.md)) |
| `value_guessed` | warn, data | the brief's `summary.ambiguous_values`: a part value the text does not settle, read by a guess. (a) Notation: one separator and exactly three digits after a non-zero start (`4,700pF`, `1.000k`) is a decimal in one notation and thousands in the other; a point is read as a decimal point, a comma as a thousands comma. (b) Unit: a bare number is read by the part's convention: capacitor `100` 100 pF, `4.7` 4.7 µF, `104` 100 nF (a code when the plain number is no preferred value); inductor µH; resistor `103` 10 kΩ (a code when the plain number is no E96 value); crystal Hz from 1000 up, MHz below. The hazard states the reading taken, why, and the other reading; fix: confirm, or write `4n7`, `4700pF`, `100pF`. Not raised where the text or the part settles it: two separators, repeated groups, a zero before the separator, one or two digits after a comma, a standard crystal frequency (`32,768kHz`, bare `12`), a resistor's plain ohms, a capacitor's `0.1` |
| `edge_ringing_risk` / `edge_si_review` | warn / info, electrical | `board_hazards.finish` on every written board (`haslam.circuit.edges.long_net_hazards`): the delay from a net's driver to its farthest load (routed copper, else Manhattan between pads; microstrip or stripline t_pd from the stackup) is over t_r/2 (rings unterminated) or t_r/6 (review). t_r is the driver family's fastest edge (an MCU pin's reset default, with a note that a pin firmware sets fast needs review), marked assumed with its source; nets of interfaces with their own termination rules are left to those ([net-role-classification](../llm/net-role-classification.md#fast-nets-built)) |
| `return_path_void` / `return_via_missing` / `return_reference_change` | info or warn, electrical | `board_hazards.finish` on a routed board with a zone that has a net (`haslam.physics.return_path`, KiCad refill): a stretch of a net over no reference copper, a layer change with no return via of the same reference within `return_within_mm`, a layer change between different reference nets; dV/V = L_x/(Z0 t_r) ≥ 0.01 info, ≥ 0.05 warn, uncalibrated ([physics-critics §7](../physics/physics-critics.md#7-package-critic-haslamphysicsreturn_path)). `return_path_failed` / `return_path_skipped` (info, data) when it could not run |

- IPC-2221B B2: 0.1 mm to 30 V, 0.6 mm to 100 V, 1.25 mm to 300 V, 2.5 mm to 500 V, then 0.005 mm/V ([isolation-creepage.md](../rules/isolation-creepage.md); EMA reproduction of Table 6-1) [S]. It is functional spacing only; mains and touchable circuits need the safety standard's creepage and clearance, which the message says.
- Net voltages are inferred (`haslam.circuit` brief `volts`), so the hazard is a warning, never a block, and its evidence names the source.

### Flags gathered from existing reports (`hazards.derive`)

| Code | Severity | From |
|---|---|---|
| `copper_below_ipc_width`, `rail_left_narrow` | block / warn / info, thermal | copper narrower than its IPC width (the `rail_max_mm` cap, or a hop left to the bridge at the class width): block past 130 °C from 50 °C at the expected current, warn past 105 °C (nearby parts rated 85–105 °C), info within 1.2× and below 105 °C |
| `class_max_below_ipc` | warn, thermal | net class maximum below the IPC-2221 width for the current |
| `escape_infeasible` | block, electrical | `escape.certificate`: balls no routing can escape under the rules, with the relaxations that suffice ([bga-routing-ranked-ideas.md](../routing/bga-routing-ranked-ideas.md)) |
| `escape_blocked_by_own_via` | warn, data | `escape.own_via` (emitted by `escape.run`, not derived): no escape obstruction with the smallest via the rules allow, but one with the net class's via haslam routes with; the fix is the net class's via, not a rule ([certificates](../routing/routing-infeasibility-certificates.md#in-haslam-the-ball-grid-certificate-haslamrouteescapecertificate)) |
| `body_overlap` / `body_relaxed` | block / info, assembly | `Problem.relaxed_body_hazards`, per part `relax_bodies` freed (`escalate` by default: only when legalization fails; `off`, `auto`), on the final poses: block when its body overlaps another part ([haslam-exact-legality](../../research/placement/haslam-exact-legality.md)) |
| `severity_fallback` | info / warn, assembly | `haslam place` severity ladder (`strict_then_level_c`, the default): drawn courtyards did not fit, so level_c (courtyards 0.15 mm in) was kept, or strict was skipped because drawn courtyards overfill the board: info, objects the parts whose drawn courtyards share margin; warn when courtyard overlaps remain. Info when level_c was tried and strict kept; warn when no time was left to try it ([haslam-exact-legality](../../research/placement/haslam-exact-legality.md)) |
| `check_not_run` | warn, data | the joint loop's final card `checked` has `false` (values reported `null`) |
| `physics_over_budget` | warn | a module's routed u > 1 (the critical recheck flags u crossing 1, [critical-net-routing.md](../routing/critical-net-routing.md)) |
| `placement_physics_over_budget` | warn | a structure of the placement scorecard (`haslam place`, unrouted) with util > 1; evidence `u_before_kicad_repair` when the KiCad repair loop pushed it over. Left out when the report carries routed physics |
| `outline_incomplete` | block, manufacturing | `haslam place`: staged footprints carry Edge.Cuts, the outline is open |
| `pdn_impedance_over_target` | warn / info, electrical | `haslam.excite.pdn` (in `haslam place`'s report and `haslam.route.critical_cli physics`): a rail's lumped \|Z(f)\| over its target in 100 kHz–100 MHz. The load current is a prior, so never block; warn only past 3× Z_t with the supply's stand-in halved, doubled and damped to Z_t, on a decoupled rail and not at the inductive band top (the decap term's budget), else info. A rail whose finding only the regulator stand-in makes (it meets 1.57× Z_t with the supply damped) is not a hazard: it stays in the report's `pdn.rails[].finding` as `supply_stand_in` (user decision 2026-11-22) ([decoupling-pdn](../rules/decoupling-pdn.md#pdn-screener-haslamexcitepdn)) |
| `pdn_rogue_wave_risk` / `pdn_cavity_mode_clock` | info, electrical | the same screen: ≥ 2 anti-resonances with Q > 2 above Z_t/2; a plane pair's cavity mode within ±10 % of a stated clock's odd harmonic (n ≤ 7) |
| `placement_illegal` | block, assembly | `haslam place` `legal: false` (exit 3): overlaps or outline violations remain |
| `relation_conflict` / `relation_unmet` / `relation_check_failed` | warn / warn (required) or info (soft) / warn; block only with `category: safety` | `haslam place --intent`: a relation the pre-checks prove unmeetable, or one tied with place terms and unmet; a relation the oracle finds unmet on the written board; `fix` is the first relaxation ([llm-relations](../placement/llm-relations.md#status-conflicts-and-hazards)) |
| `rules_not_modelled`, `rule_errors` | warn, data | the bridge's plan: custom-rule functions the router does not model, rules it could not evaluate |
| `hard_term_violated` / `hard_term_unchecked` / `noise_prediction_capped` | block / warn / warn (info when no hard term is on it) | `haslam.em.pnr --intent` (`haslam.intent.route.Policy.hazards`): a hard term the field solve finds violated; one the router did not compute; a supply-noise prediction beyond half its rail, priced at the evaluator's cap ([intent-driven-objectives-build](intent-driven-objectives-build.md)), whose hard terms are unverified rather than violated |

## Recommendations for our system
- Treat `hazard_summary.blocked` as the gate: a blocked board is not a deliverable, whatever `status` says. The `fix` field is the next command or relaxation to try.
- New relaxations anywhere in haslam add a hazard where they happen; `finalize` does the rest. Keep codes stable; add rows to the tables above.
- Run with `--recheck on` when the board will be ordered; `auto` keeps benchmark timing unchanged.

## Conflicts and open questions
- **Errors the input already had** (a fixed via below the board's drill minimum, say) come back as hazards too; the report does not yet say which findings the input board already carried (that needs a DRC of the input).
- **Clearance as block** follows the user's rule (never hand back a board that might not work). A designer who lowered `clearance` to warning on purpose (e.g. a known footprint conflict) will see a block; the evidence says `hidden_by_project`, so the LLM can confirm with them.
- **The scorer is unchanged.** A fixed-severity scoring profile (register B1, [dev-eval-plan.md](../verification/dev-eval-plan.md) H12) is a separate scoring decision; the recheck only reports.
- **Exclusions** (`excluded: true` violations the designer waived in KiCad) are not reported as hazards.
- **Placement.** The placer still drops constraints that a project downgrades (register P2); the place recheck reports what that let through.

## Sources
- KiCad 10.0 `pcbnew/board_design_settings.cpp` (default severities) [P]; `pcbnew/drc/drc_item.cpp` (check keys, via [drc-report-and-repair-loop.md](../kicad/drc-report-and-repair-loop.md)) [P].
- Measured: `haslam/tests/test_board_hazards.py::test_ignored_short_is_a_block_hazard` on KiCad 10.0.7 [M].
- IPC-2221B Table 6-1 via [EMA](https://www.ema-eda.com/ema-resources/blog/pcb-clearance-and-creepage-distance-table/) [S]; fab limits from [dfm-fab-limits.md](../rules/dfm-fab-limits.md) [P].
- research notes: [verification_kicad_and_tools.md § 2.9](../../../research_notes/LLM%20driven%20PCB%20placement%20and%20routing/verification_kicad_and_tools.md) (DRC report schema, "name every waived or ignored check").

See also: [drc-report-and-repair-loop.md](../kicad/drc-report-and-repair-loop.md), [mcp-tool-surface-spec.md](../kicad/mcp-tool-surface-spec.md), [joint-loop.md](joint-loop.md), [haslam-place.md](../placement/haslam-place.md), [isolation-creepage.md](../rules/isolation-creepage.md)
