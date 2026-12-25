<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Feasibility check: stop a board that cannot be built under its rules, before placing or routing it

Scope: `haslam.feasibility`: the checks, the report and its stop, the rule-change record the commanding LLM writes, and how the benchmark treats a stopped board. Not here: the hazard contract -> [hazards](hazards.md); the mid-route escape LP -> [routing-infeasibility-certificates](../routing/routing-infeasibility-certificates.md); the fab table -> [dfm-fab-limits](../rules/dfm-fab-limits.md).
Keys: design-rules.json, design rules of a task, --rules original, feasibility, infeasible, haslam.feasibility, feasibility.json, haslam-overrides.json, constraint override, rule mismatch, true-rules, no_board_outline, edge_clearance, pad_spacing_below_clearance, footprint_pads_overlap, input_short, ball_grid_cannot_escape, reference_below_clearance, courtyards_exceed_board, via-in-pad, microvia-in-pad, dog-bone, walled in, constraints_changed, --overrides

## What runs, when

1. `haslam.joint.cli run`, `haslam.route.cli route` and `python -m haslam.elastic` call `haslam.feasibility.gate` first. It reads the board with the pure-Python loader (no KiCad): 0.02–4 s on the reference boards (librem5 mainboard, 1,296 parts, 10 layers: 4.0 s) [M].
2. A finding with severity `block` is a proof under the board's rules and its fab's finest class: no layout does better. The run stops: report `status: "infeasible"`, `feasibility` (the full report), hazards `feasibility_<code>`, exit 2, no output, and `feasibility.json` beside the output path.
3. Otherwise the run goes on; `feasibility` in its report keeps the warnings (estimates, `proof: false`), which never stop a run.
4. `python -m haslam.feasibility check BOARD [--reference HUMAN] [--movable unlocked|none] [-o FILE]`: the report alone; exit 4 when blocked.

## The checks

| Code | Severity | Proof |
|---|---|---|
| `footprint_pads_overlap` | block, data | two pads of different nets of one footprint overlap on a copper layer: an import defect (ohwr tr-pexp PCIE1: 28 pairs, the 28 `shorting_items` KiCad finds) |
| `input_short` | block, electrical | fixed copper of different nets touches: pads of parts the task does not move, tracks and vias of the input |
| `pad_spacing_below_clearance` | block (info when the project does not count `clearance` as an error) | fixed copper of different nets closer than the clearance KiCad's rule resolution requires (`haslam.route.rules`, loosest of its geometric readings). Fixed: one footprint's pads always; another part's only when neither moves (a route task: none move; a placement task: the locked ones) |
| `ball_grid_cannot_escape` | block, manufacturing | below |
| `netclass_via_illegal` | warn, needs a decision (info when the project counts none of the broken checks) | a net class's via (for nets with two or more pads) breaks the board's own via rules as KiCad resolves them for a via of that class: drill below the minimum hole, annular ring `(D − d)/2` below the minimum, drill not inside the pad, or diameter below the minimum. A router that lays the class via as set makes every via of those nets a DRC error (ericmullally power-supply: Default 0.25/0.15 against hole ≥ 0.3 and ring ≥ 0.1; 14 of the board's stored methods, elastic stages and freerouting among them, have annular/drill errors). Not a stop: a legal via exists, and haslam's default flow sizes vias by the board's minimums (its clean runs on that board lay 49 vias of 0.5/0.3, the smallest legal one). Relaxations: `netclass_via` = the smallest legal via from the same rules (diameter max(min via, hole + 2·ring), floored at the fab's finest), or keep the class via and lower the board minimums to it (`via`, with its fab class). `predefined_via_illegal` (info) reports Board Setup's predefined via sizes the rules refuse; the routers do not lay them |
| `reference_below_clearance` | warn, `proof: false` | with `--reference`: where the human layout is closer than the task's clearance, the gaps it uses (marked assumed: the design was drawn to tighter rules) |
| `placed_pads_below_clearance` | warn, `proof: false` | placement tasks: pads of moving parts, where the input places them (a human placement as the start), closer than the clearance, with the clearance that admits them |
| `no_board_outline` | warn, data, needs a decision (info when the project does not count `invalid_outline`) | nothing is drawn on Edge.Cuts: every layout has KiCad's `invalid_outline` error, so the task is defective (acmo0 alim10o). An outline with a gap is not reported: KiCad may bridge it |
| `courtyards_exceed_board` | warn, `proof: false` | placement tasks: the courtyards of one side cover more than the board (parts may overhang) |

Pads without a net are left out (fewer findings than KiCad, never more): on the mc2-plus route input the check finds 173 of KiCad's 185 pad-to-pad violations and no other; on tr-pexp all 103 [M].

### Ball grids (`haslam.feasibility.grids`)

Lattice, rings and `fit` are `haslam.route.escape`'s. With p the pitch, d the smallest ball across the lattice, w the smallest legal width (the rules', else the narrowest class width haslam routes with, never under the fab's finest track), the clearances c resolved per item pair, D/drill the smallest legal through via:

- O = fit(p − d, w, c_tt, c_pt): tracks between two balls. O ≥ 1: nothing is proved here.
- A ball must leave when its net has copper outside the package. With O = 0, a ball at depth ≥ 1 (escape._depths: from the edge and open voids) leaves only by a via, unless a same-net neighbour leaves (the cluster needs one way out). Balls beside an empty lattice site are left out (a via may sit there).
- Site (dog-bone): r_site ≥ D/2 + c_pv, ≥ drill/2 + hole clearance, r_site ≥ w/2 + c_pt for the stub; r_site is measured on the pad shapes. A dog-bone that fits proves nothing here (the route stage's LP certificate counts escapes).
- Pad: g_n ≥ D/2 + c_pv (g_n: a ball's centre to its neighbour's copper).

Proofs: (1) no via fits at a site or in a pad; (2) in-pad vias of neighbouring balls of different nets keep p − D < c_vv (or holes p − drill < hole-to-hole); (3) fit(p − D) = 0 between in-pad through vias and a flood fill of the lattice (cells without a via connect orthogonally, diagonally only where fit(√2 p − D) ≥ 1) leaves a ball walled in on every layer.

Relaxations, each the exact threshold by bisection on whole micrometres and labelled with the cheapest class of the board's fab (`haslam.route.fab`): clearance alone, via alone, track width alone, all of one fab class's limits (cheapest first), and microvia-in-pad (`tool_supported: false`: haslam's routers lay through vias only).

## Reference cases [M]

| Board (route input) | Finding | Binding numbers | Relaxations |
|---|---|---|---|
| librem5 mainboard U101 (621 balls) | `ball_grid_cannot_escape` | 0.65 mm pitch, 0.330 mm balls, O = 0; site room 0.2945 < 0.25 + 0.2; 389 neighbouring pairs need in-pad 0.5 mm vias 0.15 mm apart < 0.2 | none by clearance or via alone; JLCPCB standard class (0.09/0.09, via 0.45/0.2 in pad) removes the proof; microvia 0.3/0.1 in pad B.Cu→In8.Cu (HDI), what the human board does (157 In8→B.Cu microvias) |
| librem5 mainboard | `pad_spacing_below_clearance` | 544 pairs, 512 inside one footprint, gaps from 0.1012 mm, median 0.175 | clearance ≤ 0.101 (JLCPCB standard) |
| mc2-plus rev1 (PADS import) | `pad_spacing_below_clearance`, `ball_grid_cannot_escape` (U1, 0.65 mm pitch, 0.22 mm balls: in-pad 0.5 mm vias clash) | 173 pairs, gaps from 0.0922, median 0.1524, against 0.2 (KiCad's default; the PADS source says PAD_TO_PAD 4 mil = 0.1016) | clearance ≤ 0.092 (JLCPCB standard 0.09) removes both; with it applied the check passes |
| tr-pexp-ftrn-pcie revb | `footprint_pads_overlap` | PCIE1 A/B fingers, 28 pairs | correct the footprint |
| ericmullally power-supply | `netclass_via_illegal` (warn) | Default via 0.25/0.15 mm; rules: hole ≥ 0.3, ring ≥ 0.1 (26 nets) | `netclass_via` Default 0.5/0.3 (JLCPCB standard), or lower the minimums to 0.25/0.15 (JLCPCB advanced, surcharge) |

## The decision loop: a recorded rule change

The tool proposes; the LLM chooses. Its decision is a change of the board's own rules (board facts), never a haslam setting:

```
python -m haslam.feasibility apply BOARD CHANGES.json OUTDIR
```

`CHANGES.json`: `{"changes": [{"rule": "clearance", "value": 0.1, "scope": "all", "reason": ..., "finding": ..., "fab": ..., "fab_class": ..., "fab_cost": ..., "decided_by": ...}, ...]}`. Rules: `clearance`, `edge_clearance`, `track_width`, `via` [D, drill], `microvia`, `hole_clearance`, `hole_to_hole`, `dru` (a `(rule ...)` appended, checked with `dru_check`), and `stackup`/`note` (recorded, `applied: false`). The copy gets the edited `.kicad_pro`/`.kicad_dru` and `haslam-overrides.json`: the source files' sha256, each change with its edits (before, after) and time. Every later check reports them as `constraints_changed`. The original board is never written.

## In the benchmark

- A stopped method writes no board and `feasibility.json`: haslambench records the attempt as `status: "infeasible"` (not `no_output`), keeps the findings with the attempt; it scores as not clean. The CPU saved is the run's whole budget less the check's seconds.
- Recorded rule changes to try on a board live in the results store as task data: `~/haslam-baselines/boards/<id>/overrides/<name>.json` (a change set). `haslamres exp create ... --overrides <name>` runs each board that has that file under it: the job applies it to its copy of the board's project files with the experiment's haslam, the task recipe gains `constraint_override` (its sha256), so the task id differs and the original task stays for comparison; `run.json` records `constraint_override` (name, sha256, changes). Boards without the file run their usual task.
- A task's default rules are the design's own since task spec 13 ([bench/README](../../../bench/README.md#design-rules)): read from the Eagle or Altium source at preparation, or recorded in `~/haslam-baselines/boards/<id>/design-rules.json`. `--overrides` changes come on top of them. `haslamres exp create|sprint --rules original` runs the rules as imported.
- `tools/feasibility/scan.py` checks the prepared task inputs of the whole benchmark (route input with the reference; joint-fixed input) and lists the flagged boards with their relaxations and the stored runs' CPU.

## Rules that are not the design's (`haslam.feasibility.mismatch`, `stated`)

`kicad-cli pcb import` writes no `.kicad_pro`, and some designs are published without theirs, so a task can run under KiCad's defaults (clearance and track 0.2 mm, edge 0.5 mm) that its designer never set. `mismatch.check` compares, per rule, what the task asks, who states it (KiCad project, KiCad 3-5 board setup or `.pro`, the Eagle or Altium source: `stated.read_source`) and what the human copper uses:

| Verdict | Meaning |
|---|---|
| `source_looser` | the source file states a finer rule than the task: mismatch |
| `unstated_default` | no file states the rule, and human copper is finer: mismatch |
| `stated_not_used` | the design states it, but its copper consistently keeps a finer one: mismatch, to be decided |
| `stated_exception`, `mistakes` | a few places break a rule the design states: the rule stays |
| `not_counted` | the project ignores that check, or KiCad's own DRC counts none |

A mismatch is not a proof of infeasibility: measure the board under both rule sets. `mismatch.correction` writes the change set (only loosens; provenance, fab class and cost per change; stricter source rules are listed in its note). `tools/feasibility/scan.py rules` runs it on many boards. Every change has a `basis`: `source`, `human_copper` (no file states the rule) or `human_copper_over_stated`. `mismatch.task_changes` drops the last kind, which overrules a rule the design states; what is left is stored as the board's `design-rules.json` when a value was inferred. (`overrides/true-rules.json`: the full sets of the 2026-12 A/B.) The reading of sources and the writing of changes is `haslam.feasibility.design_rules`, of which haslambench has a copy.

Limits: Eagle states a spacing per kind of copper and KiCad's class has one, so the loosest is taken. KiCad ignores a `.kicad_pro` beside a KiCad 4/5 board file: apply a change set to the prepared task (haslambench converts the format), not to the published file.

## Open questions

- PADS source rules (the `PAD_TO_PAD` of mc2) are not read; Eagle, Altium and KiCad ones are (`stated.read_source`).
- A dog-bone that fits leaves the escape count to the mid-route LP certificate; moving that LP before routing needs a `Space` (KiCad's export), tens of seconds on big boards.
- Microvia, blind and buried vias are proposed but no haslam router lays them.
