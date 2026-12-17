<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Power-stage connectivity, permissions and copper refinement

Scope: what a synthesized power stage must preserve (pads, exits, via permissions), the package review that grants
via-in-pad exceptions, the frozen load definition, exit and DC sizing, the closed-loop copper refinement and the final
audit on the delivered board. Not here: the stage thermal scene and its requests ->
[thermal-opportunities](thermal-opportunities.md); post-route operating brackets -> [operating-limits](operating-limits.md);
exploration policies -> [stage-exploration](stage-exploration.md); the synthesis pipeline ->
[power-stage-synthesis](power-stage-synthesis.md).
Keys: via_in_pad, knobs.stage.via_in_pad, knobs.stage.exposed_pads, assembly.exposed_pads, haslam.stage.assembly,
questions, validate, permissions, check_board, enclosed_returns, exposed.contacts, stage_evidence, exposed_pad,
package_questions, assembly_review, stage_synth.py, --method, --feedback-steps, --thermal-opportunities,
--placement-context, --resume-stage, --improve-outputs, demand.define, provenance.assumed,
operating.json, load_definition, loop_quote, quote_W, dc_screen.screen, width_feedback, _current_width, feedback.compare,
feedback.proposals, feedback.stress, fine_check, stage_feedback.py, final_audit, stages.final, connected_after_refill,
capacity_verified, launch.terminal_faces, wave.nearest

## Stage acceptance invariants

A stage is a proposal until the delivered board passes these checks. A violation is a functional failure.

1. **Source contract** (`interface.Contract`): footprint and pad identifiers, numbers, multiplicities and nets survive
   placement and flips. Required external nets = member nets ∩ nets on non-members.
2. **Complete export**: an exported module needs clean KiCad DRC, a physical path from every required pad to its port,
   and the exact source group, member references and exit-net multiset. The importer rejects partial membership.
3. **Via permission**: a via the stage adds in a solderable land follows the policy below (`assembly.check_board`);
   under `forbid` only [the package review](#package-review-before-layout) grants exceptions.
4. **Pad goals** (`launch.terminal_faces`): an SMD primitive fully covered by a larger same-number, same-net primitive
   is dropped as a routing goal only; it stays for collisions and final pad checks.
5. **Capacity**: `capacity_verified` is always `false`; DC, via and thermal screens are estimates.

## Via-in-pad permission

| Setting | `options.via_in_pad` | `assembly.permissions` |
|---|---|---|
| nothing set | `warn` (default) | `True`: allowed, reported |
| `knobs.stage.via_in_pad`, else the project's `HASLAM_STAGE_VIA_IN_PAD` text variable / `HASLAM_SET stage_via_in_pad`, else the environment | that value (`allow`, `warn` or `forbid`) | `True` for `allow`/`warn`, `False` for `forbid` |
| `exposed_pads` present, `via_in_pad` absent or `allow` | `forbid` | dict of validated `allow` return pads only |
| `exposed_pads` present, `via_in_pad` set to anything else | `forbid` | `False` |

1. Only vias a stage adds are judged: a via present in the source board (same net and drill, centre within 1e-3 mm,
   `assembly.added_vias`) is the designer's and never counted, and `max_new`/`min_new` count added vias only.
2. In a pad means: under `warn`/`allow` the via centre lies inside the pad; under `forbid` the drill touches the pad
   (a drill whose edge reaches the land wicks solder).
3. Per-pad approvals are honoured everywhere the stage places vias (`copper.synthesize`, `thermal_vias`,
   `escape.channels`, `interface.Contract`).

## Package review before layout

```sh
python -m haslam.stage.assembly board.kicad_pcb > package-review.json
```

`assembly.questions(board, brief)` lists converter controllers and switches plus footprints matching
`QFN|DFN|CSP|W?SON|PowerPAD|ThermalVias|<n>EP`, with lands, `return_nets` and drill evidence from
`exposed.contacts`. The same packet appears as `assembly_review` in `tools/research/physics/board_summary.py` and
`stage_synth.py` output. `haslamsynth` emits `package_questions` for unreviewed exposed pads; record a decision with
`d.haslam.exposed_pad(ref, pad, net, decision="forbid" | "allow", **evidence)`.
`tools/research/physics/intent_from_spec.py` validates `assembly.exposed_pads` from the board spec and writes
`knobs.stage.exposed_pads`.

Evidence to read: the exact ordering code's PDF pin table, bottom view, land pattern, stencil, thermal and layout pages
(document, revision, PDF pages); the fabricator's and assembler's approved process.

```json
{"assembly":{"exposed_pads":[
  {"ref":"U1","value":"DEMO","lib_id":"Example:QFN","pad":"25","net":"PGND","decision":"forbid"}
]}}
```

`decision: "allow"` (only on an unambiguous converter return pad, SMD, no drill) needs every field:

| Field | Value |
|---|---|
| `role`, `vendor_vias` | `return`; `permitted` or `required` |
| `pdf`, `revision`, `pages` | non-empty strings; list of positive integer PDF pages |
| `drill_mm`, `diameter_mm` | `0 < drill < diameter`; vias must match both within 1 µm |
| `min_new`, `max_new` | integers `0 ≤ min ≤ max`, `max ≥ 1`; `required` needs `min_new > 0` or embedded holes |
| `treatment` | `open`, `tented_top`, `tented_bottom`, `plugged`, `filled_capped` |
| `mask_paste`, `fab_source`, `assembly_source` | non-empty, not `unknown`/`tbd`/`n/a` |

Rules (`assembly.validate`, `violations`):

1. Ref, pad, net, `lib_id` and `value` must match the board; a duplicate or ambiguous review is an error, and any
   error disables the whole list.
2. A via counts against a land when its drill circle touches the land; it must lie fully inside, match the net and
   geometry, and stay within `max_new`. Fewer than `min_new` is `insufficient`.
3. Holes already in the footprint are existing geometry and grant no further drilling.
4. Treatment and stencil fields are recorded for assembly review; the router writes no stencil, fab note or via fill.
5. A switching or floating exposed pad follows its own datasheet; never copy neighbouring ground pours into it.

`exposed.enclosed_returns` (in `assembly_review.parts[].enclosed_returns`) flags a return land whose package alone
leaves no zero-width escape and no off-land via centre at the board's minimum via; moving other parts cannot fix it
(`authorizes_new_holes: false`).

## Synthesis entry point

`tools/research/elastic/stage_synth.py BOARD OUT.json [--work DIR]`:

| Flag | Default | Effect |
|---|---|---|
| `--method auto\|wire\|pour\|both` | `auto` | `auto`: pour search, then routed (`wire.route`) alternates from the first trial and the initial placement until one covers the whole group; `wire`: routed only; `pour`: pours only; `both`: compare all. `--resume-stage` and `--no-lanes` force `pour` |
| `--feedback-steps N` | 6 | refinement edits per complete interface; 0 = capacity repair and selection only |
| `--improve-outputs` | off | compatibility flag: sets `feedback_steps ≥ 1` |
| `--thermal-opportunities` | off | finite-probe thermal requests ([thermal-opportunities](thermal-opportunities.md)) |
| `--placement-context FILE` | none | `{ref: [x, y, rot, side]}` rough poses; sets exit approach preferences |
| `--deadline-s S` | none | no converter or cell starts after S; running solves finish |
| `--exploration FILE` | greedy | search config ([stage-exploration](stage-exploration.md)) |

Routing uses `wave.nearest`, a Numba multilayer Dijkstra that minimizes travel plus terminal cost; KiCad clearance
failures feed pair distances back (`wire.clearance_feedback`).

## Load definition

`demand.define(board, facts, *, replace_evaluation=False, brief=None)` freezes output currents once on the source
circuit:

1. Preserved: any stated `I_out_A`, `I_switch_A` or `I_A` (`source="preserved"`).
2. From the rail: `nets[out].I_A` when stated (`source="rail"`).
3. Otherwise the brief's own estimate, `excite.loads.stage_default` (the role's share of the weakest output-equivalent
   rating, with its interval; a motor leg takes the ledger's I_out record), written as `I_out_A` (its typical) and
   recorded in `provenance.assumed["cells.<id>.I_out_A"]` with interval, source and basis. Nothing is hashed: the
   same circuit always gets the same load.
4. The DC plan holds an assumed load as its default load, with its interval, basis and ask (`excite.params.cell`
   reads `provenance.assumed`); a stated downstream load takes priority over it.
5. `replace_evaluation=True` replaces only generated `stated load for evaluation:` loads; `redistribute` rescales
   generated rail shares when one output feeds the rail and deletes them otherwise.

`stage_synth.py` writes the result to `WORK/operating.json` (`haslam.intent/1` with `facts`) and the per-cell records
to `OUT.json["load_definition"]`. Give a known output current as
`{"facts":{"cells":{"cell:buck:U1":{"I_out_A":1.2,"why":"..."}}}}`; leave unknown values absent.

## Exit widths and DC screen

| Quantity | Formula / code |
|---|---|
| lane width on a layer | `escape.lane_width = max(net-class width, track_width(I, dT=DT_MAX_K, t_mm, internal))`; unknown thickness = 35 µm |
| sizing current at a port | `max(current_A, design_current_A)`; the two are carried separately, never added |
| DC sheet | `dc_screen.screen(..., pitch=0.25)` solves each rail at `pitch` and `pitch/2`; `rise_delta_K`, `loss_delta_W` = mesh difference |
| width correction | `dc_screen.width_feedback`: `w_new = w · √((rise_K + rise_delta_K)/DT_MAX_K)`, rounded up to 1 µm, then re-solve |
| loop quote | `cells.loop_quote = ½·L·I²·f + I²·R/4` (`I` = switch current if known); `None` without a closed loop |

Repeated pad numbers without a split raise `Unsupported`; no DC excitation is distinct from a verified unloaded rail.
The loop quote and the DC sheet loss overlap; never add them. `cellquote` marks an integrated inductor without an
exposed switch with `scope = "external_input_loop"`.

Exported `ports` are relative to the anchor; `escapes` holds diagnostic absolute coordinates of the candidate. On a
walled refill the exit is searched again from same-net copper on all layers; the width floor of the old exit stays.

## Closed-loop copper refinement

`feedback.search` (driven by `stage_feedback.refine`) edits each complete, nominally screened interface before the
final capacity gate, in normal synthesis and with `--resume-stage`.

Path stress (`feedback.stress`) = `max(rise_K/DT_MAX_K, max_via_util², (full_output_width/port_width)²)` over the
nominal rows of `phase_stress`, `output_stress` and `dc_screen`.

Proposal order (`feedback.proposals`), with `requests` = thermal requests (survey order with opportunities, else by gain):

1. Overloaded nets: `launch` with the first request, `flare`, `crossing`, `reopen`, `flare ×1.18`, `launch`,
   `reopen` with a request, per-net `launch`, `launch ×1.35`.
2. `grow ×1.6` of non-switch output nets with the first request, `spread` of the first request, `grow ×1.6` alone,
   `spread` of each further request.
3. `grow ×1.25` of any non-switch net whose loss exceeds its mesh band.

Each edit works on a new board copy: refill, DRC, identity, via permissions, landing widths and access, then DC, loop
and thermal re-solves. `feedback.compare(before, after)` rejects with one reason:

| Reason | Condition |
|---|---|
| `lost path`, `changed loop set`, `changed boundary`, `changed load` | screened set, quotes, port currents or loads differ |
| `new overload`, `lost width`, `barrel regression` | new over-limit path, lost full-output width, via util above `max(1, before)` |
| `rise_K regression`, `loss_W regression` | worse by more than the sum of both mesh bands |
| `loop regression` | `quote_W`, `L_nH` or `R_mohm` increases |
| `lost heat coverage`, `changed packages`, `new hot package`, `hotter package` | thermal coverage or package set worsens |
| `junction_C`/`peak_rise_K`/`excess_K`/`total_W regression` | any increase |
| `within resolution` | no gain beyond mesh band, 0.05 K peak or 1e-5 W |

`feedback.fine_check` repeats a provisional winner on matched finer thermal grids; a sign change rejects it. The
module's `feedback.baseline`, `feedback.steps` and `feedback.cooling` record measurements and rejection reasons.

Replay on saved designs (one-based sorted project index, zero-based group index):

```sh
python tools/research/elastic/stage_feedback.py ROOT OUT 2-1 21-6 --steps 6 --jobs 2 [--thermal-opportunities]
```

`ROOT/*/stage.json` with its `stage.work`; writes `OUT/<project>-<group>/candidate.json`. With a `groups` table the
group index refers to it, else to successful modules.

## Final audit on the delivered board

`haslam.elastic.stages.final_audit(design, path)` runs after the last Elastic writer and is stored as
`report["stages"]["final"]`:

1. KiCad judge (opens, errors, invalid items) and `assembly.check_board` against the source permissions.
2. Per stage: pads unchanged, every required net connected from the transformed port to remote pads, lane tracks
   ending at the port on the port's layer with width ≥ `max(w_mm, lane width at the sizing current)`.
3. If clean: a routed-board thermal screen (`thermal.evaluate`, `requests=False`) at `demand.define` loads.

| Status | Meaning |
|---|---|
| `connected_after_refill` | all checks pass; ampacity, thermal and fabrication still need review |
| `incomplete` | an invariant failed |
| `provisional` | final judge skipped |
| `unverified` | the audit raised; `error` holds the reason |
| `isolated_refill` (module `verification`) | isolated check passed; the board may still obstruct it |

`unknown_current` lists ports without a DC-plan current; `warnings_by_type` keeps KiCad warning counts apart from the
error gate; `unauthorized_vias` counts permission violations.

## Research scripts

| Script | Use |
|---|---|
| `stage_blockage.py ASSEMBLED FULL OUT [--attempt trial-3]` | per-pad launch screen CSV for failed channel attempts |
| `stage_negotiate.py ASSEMBLED FULL OUT CASE GROUP` | negotiated repair of one blocked group on saved poses |
| `stage_render.py BEFORE AFTER OUT.png` | front-side before/after render of a blocked pad's route (reads `BEFORE.channels.json`) |
| `stage_campaign.sh synth\|runs RUNS [SEEDS]` | `haslam.elastic --stages none` against `--stages auto` through `haslamq`; `stage_table.py RUNS` tabulates |
