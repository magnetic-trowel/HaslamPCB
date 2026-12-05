# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""python -m haslam.elastic IN.kicad_pcb OUT.kicad_pcb [--seed N] [--modules FILE] [--report R.json] [--no-judge]
    [--ground SPEC] [--time S] [--budget-x F] [--metrics] [--stages auto|none|FILE] [--finish negotiate|none]

IN is an unplaced board (footprints, nets, outline, rules). Poses and copper in it are not read, except locked parts.
--ground SPEC selects the ground schemes (haslam.elastic.grounds: 'none', 'auto', or e.g. 'vias,plane=30,local').
--metrics adds the ground metrics of the written board (haslam.elastic.grounds.metrics) to the report.
--stages: converter power stages as rigid modules (haslam.elastic.stages): 'none' (default) as before; 'auto' every
commutation cell haslam.stage synthesizes (env HASLAM_STAGE_SRC, cached); FILE pre-made module specs.
--finish: 'negotiate' closes what the drawer left open by negotiated rip-up and reroute (haslam.elastic.negotiate);
'bridge' keeps the engine's placement and its critical copper (locked) and routes the rest with haslam.route.cli;
'negotiate+bridge' negotiates, then bridges only when KiCad still finds opens, keeping the better board by KiCad
(opens, errors) and then the physics (worst hot-loop nH, track length); 'none' leaves the draw phase's drawing.
"""
from __future__ import annotations

import argparse
import json
import sys
import time

from . import io, loop, physics

DEFAULT_FINISH = "negotiate"   # haslam.elastic.negotiate (finish hook): never worse (keeps the drawing it got)
DEFAULT_GROUND = "auto"   # haslam.elastic.grounds: chosen per board (verified against none on 3 boards x 4 seeds)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m haslam.elastic", description=__doc__.splitlines()[0])
    ap.add_argument("board")
    ap.add_argument("out")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--modules")
    ap.add_argument("--report")
    ap.add_argument("--time", type=float, default=0, help="seconds; 0 = no limit")
    ap.add_argument("--no-judge", action="store_true")
    ap.add_argument("--no-physics", action="store_true",
                    help="leave the placement physics terms (haslam.physics.place_terms) out of the relaxation")
    ap.add_argument("--ground", default=DEFAULT_GROUND, help="ground SPEC (haslam.elastic.grounds); default %(default)s")
    ap.add_argument("--finish", default=DEFAULT_FINISH, choices=("negotiate", "bridge", "negotiate+bridge", "none"),
                    help="finish on the final drawing (haslam.elastic.negotiate); default %(default)s")
    ap.add_argument("--bridge-time", type=float, default=None, help="--finish bridge: route.cli --time (work units)")
    ap.add_argument("--budget-x", type=float, default=1.0, help="multiply the default time budget")
    ap.add_argument("--metrics", action="store_true", help="ground metrics of the written board in the report")
    ap.add_argument("--stages", default="none", help="converter stage modules: none | auto | FILE (haslam.elastic.stages)")
    ap.add_argument("--stage-trials", type=int, default=8, help="--stages auto: knob sets tried per cell")
    ap.add_argument("--no-stage-pick", dest="stage_pick", action="store_false",
                    help="take each stage's first layout and aim its escapes away from its loops only "
                         "(default: choose among its alternatives and aim the escapes by a seed)")
    a = ap.parse_args(argv)
    t_syn = time.time()
    modules, stage_rep = stage_modules(a)
    t_syn = time.time() - t_syn
    design = io.load(a.board, modules=modules)
    if not a.no_physics:
        physics.attach(design)   # sets design.physics, or None with a log line when the terms cannot be built
    budget = None
    if a.budget_x != 1.0:
        parts = sum(len(b.refs) for b in design.bodies) or len(design.bodies)
        budget = a.budget_x * loop.SECONDS_PER_PART * max(parts, 10)
    t0 = time.time()
    plan, drawn, rep = loop.run(design, seed=a.seed, budget=budget,
                                deadline=time.time() + a.time if a.time else None, ground=a.ground,
                                finish=a.finish)
    rep["run_s"] = time.time() - t0
    rep["fill"] = round(sum(b.outline.area for b in design.bodies if b.outline is not None)
                        / max(design.outline.area, 1e-9), 4)      # room: body outlines / board area
    if stage_rep is not None:
        from . import stages
        stage_rep["synth_s"] = t_syn
        stage_rep["placed"] = stages.report(design)
        stage_rep["notes"] = [n for n in design.notes if n.startswith(("stage ", "module "))]
        rep["stages"] = stage_rep
    rep["write"] = io.write(design, drawn, a.out)
    if getattr(design, "physics", None):
        rep["physics"] = design.physics.summary(design)
    j = None
    if not a.no_judge:
        j = io.judge(a.out, design=design)
        rep["judge"] = dict(unconnected=len(j["unconnected"]), counts=j["counts"])
        print(f"KiCad: {len(j['unconnected'])} unconnected, errors {j['counts']}")
    # ---- finish hook: the bridge (haslam.elastic.negotiate.bridge) on the written board ------------------------
    if a.finish in ("bridge", "negotiate+bridge"):
        j = bridge_finish(a, design, plan, drawn, modules, rep, j)
    # ---- end finish hook
    if a.metrics:
        from .grounds import metrics
        rep["metrics"] = metrics.measure(io.load(a.board, modules=modules), a.out, judge=j)
    if a.report:
        with open(a.report, "w") as f:
            json.dump(rep, f, indent=1, default=str)
    return 0


def bridge_finish(a, design, plan, drawn, modules, rep, j):
    """--finish bridge / negotiate+bridge (module docstring). Returns the KiCad judge of the board kept at a.out."""
    import shutil
    from . import negotiate
    from .grounds import metrics as gm
    if a.finish == "negotiate+bridge":
        if j is None:
            j = io.judge(a.out, design=design)
        if not negotiate.rank_key(j)[0]:
            rep["bridge"] = dict(skipped="no opens")
            return j
    t = time.time()
    br = negotiate.bridge(design, plan, drawn, a.out, seed=a.seed,
                          time_s=a.bridge_time or negotiate.BRIDGE_TIME, log=print)
    rep["bridge"] = br
    if not br.get("board"):
        return j
    jb = io.judge(br["board"], design=design)
    if a.finish == "bridge":
        keep = True
    else:
        mine = negotiate.rank_key(j, gm.measure(io.load(a.board, modules=modules), a.out, judge=j))
        theirs = negotiate.rank_key(jb, gm.measure(io.load(a.board, modules=modules), br["board"], judge=jb))
        keep = theirs < mine
        br["rank"] = dict(engine=mine, bridge=theirs)
    br["kept"] = "bridge" if keep else "engine"
    br["seconds_total"] = round(time.time() - t, 1)
    print(f"bridge: kept the {br['kept']} board; KiCad on the bridge board: {len(jb['unconnected'])} unconnected, "
          f"errors {jb['counts']}")
    if keep:
        shutil.copy2(br["board"], a.out)
        rep["judge"] = dict(unconnected=len(jb["unconnected"]), counts=jb["counts"])
        return jb
    return j


def stage_modules(a):
    """(module specs for io.load, stage report or None) from --modules and --stages."""
    if a.stages in (None, "", "none"):
        return a.modules, None          # exactly as before stages existed
    from . import io as _io
    from . import stages
    mods = list(_io._load_modules(a.modules)) if a.modules else None
    if a.stages == "auto":
        specs, rep = stages.synthesize(a.board, trials=a.stage_trials)
    else:
        # a synthesized stage file (stage_synth.py's) is compacted as --stages auto does; a hand-made one is taken as is
        specs = [stages.compact(m) if m.get("ext") == stages.EXT else m for m in stages.load_specs(a.stages)]
        rep = dict(file=a.stages, synth_seconds=sum(m.get("seconds") or 0 for m in specs) or None)
    if specs and getattr(a, "stage_pick", True):
        specs, rep["pick"] = stages.pick(a.board, (mods or []) + specs, seed=a.seed)
        return specs, rep
    return (mods or []) + specs, rep


if __name__ == "__main__":
    sys.exit(main())
