# haslam

Physics-first joint placement and routing for KiCad boards. What runs by default: [STATE](../docs/STATE.md)
(generated); the loop: [joint-loop](../docs/topics/architecture/joint-loop.md); the original design against what was
built: [system-design](../docs/topics/architecture/system-design.md).

```bash
python3 -m venv haslam/.venv
haslam/.venv/bin/pip install -e 'haslam[dev]'
haslam/.venv/bin/pytest haslam/tests          # KiCad tests skip without pcbnew
```

Dependencies: numpy, scipy, shapely >= 2, ortools; the `fast` extra adds numba (`bench/scripts/setup.sh --all`
installs `haslam[dev,fast]`). Python >= 3.11.

## Package map (`haslam/src/haslam/`)

| Package | Does | Entry point |
|---|---|---|
| `board` | board model (Contract 1), `.kicad_pcb`/`.kicad_pro`/`.kicad_dru` reader, transforms, pcbnew bridge, `.kicad_dru` checker (`dru_check`), structural diff | `haslam dru-check FILE` |
| `circuit` | comprehension: the physics brief (Contract 2) from names, values, footprints and pin types, never positions: net roles, part roles, structures (commutation cells, decoupling, crystals, chains, victims, heat) | `haslam brief BOARD`; `circuit.brief.build(board)` |
| `intent` | the `haslam.intent/1` file beside a board (`<stem>.haslam_intent.json`): facts applied to the brief (`facts`), terms and tiers scored on an evaluation (`objective`), placement relations (`relations`), sections, units, the physics advisor (`advise`) and its session protocol (`session`) | `python -m haslam.intent catalog\|status\|compare\|relations\|priors`; `python -m haslam.intent.session` |
| `physics` | fast incremental placement terms (`place_terms.Terms`), their kernels and class priors | used by `place` |
| `place` | placement: problem model, clusters, seed, annealer, legalizer, DRC-driven repair, writer (`place.pipeline.place`) | `haslam place IN OUT [--seed N] [--time S] [--intent FILE]` |
| `route` | the KiCad -> Freerouting -> KiCad bridge and its repair, last mile and finish stages; the critical-net (module) router (`critical*`); power copper (`power_copper`); `blocked` diagnosis; effective rules | `python -m haslam.route.cli route\|lastmile\|clear\|finish`; `python -m haslam.route.critical_cli route\|physics`; `python -m haslam.route.power_copper` |
| `feasibility` | checks before the run that no board could pass the rules as given, with the relaxations that would help | `python -m haslam.feasibility check\|apply` |
| `joint` | the loop that integrates placement and routing: feasibility, place, module stage, bridge, DRC and routed-physics recheck, windows of local re-place and rip-up, finishing stage, power copper on the kept board | `python -m haslam.joint.cli run IN OUT --time S --seed N` |
| `em` | field solver on a raster of the board's copper: mesh, quasi-static Z(f) with partial inductance, capacitance, steady heat conduction (`thermal`), physics-priced path search (`route`, `pnr`) | `python -m haslam.em.pnr` (research router, not in the default recipe) |
| `excite` | the functional evaluator: aggressors (commutation cells, IC supply currents) as sources, DC band (`dc`), heat (`heat`), PDN screen (`pdn`), observers; hot-loop quote (`cellquote`) and ranking score (`rankscore`) | `python -m haslam.excite.evaluate BOARD [--intent FILE] -o EVAL.json`; `python -m haslam.excite.cellquote`; `python -m haslam.excite.rankscore` |
| `elastic` | whole-board negotiation of placement and routing (research, not in the default recipe) | `python -m haslam.elastic` |
| `module` | reusable layout modules (`haslam.module/1`): poses and copper of a block, applied to a board | `python -m haslam.module apply` |
| `stage` | synthesis of switching power stages (research, opt-in: `--set stage_modules=DIR\|auto`) | through `joint` |
| `parts` | parts library: records and look-up of what data sheets state | `python -m haslam.parts find\|index\|compare` |
| `sim` | functional evaluation by circuit simulation (ngspice): testbench from the board, ideal vs extracted-copper runs | `python -m haslam.sim.cli testbench\|evaluate\|budgets\|questions` |
| `bus` | bus detection from the netlist and a report-only scorecard of routed buses | library |

Top-level modules: `cli` (the `haslam` command: `place`, `brief`, `dru-check`), `budget` (budgets in counted work,
`HASLAM_BUDGET=work`), `settings` (every run setting and `--set`), `proc` (every external process, under the run's deadline), `drc_items` and `rank` (how a KiCad
DRC report is read and how routed boards are ranked), `hazards` and `board_hazards` (what a returned board would not
do or could not be built with, flagged to the caller), `materials` (shared board material constants).

The default place-and-route recipe is not one haslam command: `tools/haslamres/restart.py` runs `haslam.joint.cli run`
and `haslam.route.cli route|lastmile` attempts in parallel and keeps the best by KiCad DRC
(`tools/research/llm-design/synth/scripts/layout.sh` is the reference invocation).

## `haslam.board`

- `model`: the board model (Contract 1), dataclasses with `to_dict`/`from_dict`.
  Units are mm and degrees in KiCad board coordinates (y down). The footprint uuid is
  the part key (the loader synthesizes a stable one when a file has none or repeats one).
- `kicad_file.load(path)`: pure-Python reader for `.kicad_pcb` (KiCad 10, tolerant of
  5-9), with the sibling `.kicad_pro` and `.kicad_dru`. Old boards get the names KiCad 10
  gives them on load (`legacy_names`: overbar net names, renamed copper layers, NPTH pads
  without numbers). Median 0.05 s per board
  (max 1.1 s for a 17.7 MB file).
- `transform`: `pad_xy`, `pads_xy` (vectorized), `courtyard`; KiCad's rotation and flip
  conventions, verified against pcbnew pad by pad.
- `pcbnew_io`: `extract(path)`, `write_poses(src, dst, {uuid: (x, y, rot, side)})` and
  `verify(path)`, through KiCad's own Python in a subprocess (the writer uses KiCad's plain
  reader and writer, so nothing but poses changes). Set `HASLAM_KICAD_PYTHON`
  (a command, e.g. `/usr/bin/python3`) or `HASLAM_KICAD_WRAP` (a prefix, e.g.
  `apptainer exec ~/kicad.sif`), as for haslambench. One KiCad Python per process
  serves the calls (each in a child forked after `import pcbnew`, so outputs are as with a
  process per call, without its ~1 s start-up); `HASLAM_PCBNEW_WORKER=0` starts one per call.
- `sdiff.diff(a, b)`: structural diff of two board files (objects keyed by uuid).

Footprint frame: pad and courtyard coordinates are stored in the library frame (the
footprint as drawn, front side, 0 degrees). A pose `(x, y, rot, side)` maps a local point
`(lx, ly)` to `(x, y) + R(rot) (lx, s*ly)` with `s = -1` on the back, where
`R(a) (u, v) = (u cos a + v sin a, -u sin a + v cos a)`; a pad's angle is `rot + s*lrot`.

Acceptance against pcbnew on the prepared haslambench tasks:
`haslam/.venv/bin/python haslam/scripts/board_acceptance.py {verify,roundtrip,place,loadtime} --tasks DIR`.

`pcbnew_io` also serves `haslam.route`: `export_dsn` (KiCad's Specctra export plus what it leaves
out, and KiCad's rule engine probed per net and layer), `import_ses`, `edit_routing` (delete,
widen, add, lock and unlock tracks and vias) and `zone_fills` (zones refilled as the DRC does).

## `haslam.route`

The KiCad -> Freerouting -> KiCad bridge: every KiCad constraint reaches the router or is
enforced after import ([freerouting-constraint-bridge](../docs/topics/routing/freerouting-constraint-bridge.md)).

```bash
haslam/.venv/bin/python -m haslam.route.cli route IN.kicad_pcb OUT.kicad_pcb --seed 0 --time 600
haslambench run --adapter haslam-fr --kinds route \
  --command "haslam/.venv/bin/python -m haslam.route.cli route {input} {output} --seed {attempt} --time {timeout}"
```

**Read `blocked` when connections stay open.** The router never relaxes a board's rules. At the
end it diagnoses each connection still open (`haslam.route.blocked`, a few seconds; `--no-blocked`
turns it off) and the JSON report (last stdout line, `--report FILE`) carries a `blocked`
section, with one line per connection in the log (`blocked: ...`). Each connection gets a cause:
`congestion` (a path exists without our other copper: not a rule), `fixed copper` (the input's
own tracks of the nets named), `rule` (a board rule: the value required and the value available,
where, and its source: the `.kicad_pro` net class or board setup, a `.kicad_dru` rule by name, a
footprint, a rule area, a pad's solder-mask opening), `haslam default` (one of haslam's own limits, with
its `HASLAM_<NAME>` / `--set` override when there is one) or `geometry` (walled in by copper even with
every clearance at zero). For example:
`U2.17 CS1: needs a 0.160 mm track at (2.52, -16.60) F.Cu, minimum track width 0.200 mm (.kicad_pro
board setup minimum track width); relax to 0.160 to allow`. The caller decides: change the rule,
move a part, or accept the open connection. Under `tools/haslamres/restart.py` the kept attempt's
report goes to `restarts/report.json` and its `blocked` lines to the wrapper's log.
`python -m haslam.route.blocked ROUTED INPUT [--drc REPORT] [--out FILE]` runs the diagnosis alone.

Locked tracks and vias in the input are kept as they are; zones named `haslam-crit:...` are
obstacles for other nets. `haslam.route.effective.load(board)` gives any other router the same
numbers per net and layer (`track_width`, `via`, `clearance`, `pad_clearance`,
`edge_clearance`, `same_net_via_pitch`). Needs the Freerouting fork `bench/freerouting.ref` pins (found as haslambench finds it)
and kicad-cli.

`haslam` never imports `haslambench` (or research scripts); methods plug into the harness with
`haslambench run --command`.
