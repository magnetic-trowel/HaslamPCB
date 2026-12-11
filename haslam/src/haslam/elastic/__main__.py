# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""python -m haslam.elastic IN.kicad_pcb OUT.kicad_pcb [--seed N] [--modules FILE] [--report R.json] [--no-judge]
    [--ground SPEC] [--time S] [--budget-x F] [--metrics] [--stages auto|none|FILE] [--finish negotiate|none]
    [--outline fixed|shrink|auto] [--fanout-checkpoint off|end|early]

IN is an unplaced board (footprints, nets, outline, rules). Poses and copper in it are not read, except locked parts.
--ground SPEC selects the ground schemes (haslam.elastic.grounds: 'none', 'auto', or e.g. 'vias,plane=30,local').
--metrics adds the ground metrics of the written board (haslam.elastic.grounds.metrics) to the report.
--stages: converter power stages as rigid modules (haslam.elastic.stages): 'auto' (default) every commutation cell
haslam.stage synthesizes (this checkout's, or env HASLAM_STAGE_SRC's; cached; when it fails the run goes on as 'none'); 'none' no stage modules;
FILE pre-made module specs.
--finish: 'negotiate' closes what the drawer left open by negotiated rip-up and reroute (haslam.elastic.negotiate);
'bridge' keeps the engine's placement and its critical copper (locked) and routes the rest with haslam.route.cli;
'negotiate+bridge' negotiates, then, only when KiCad still finds opens, first closes the opens with the engine's
whole drawing locked ('close' bridge) and only if that still falls short re-routes the non-critical copper (full
bridge), keeping the best board by negotiate.rank_key (integrity problems, opens, errors, then the plane price's
physics, track length);
'none' leaves the draw phase's drawing.
--fanout-checkpoint: 'end' enables fanout and neckdown in the finishing bridge. 'early' also runs one disposable
probe during planning and feeds actionable blocked exits and placement violations into elastic's next relaxation.
Both modes score candidates with placement physics. 'early' also scores unresolved probe gaps.
The probe shares the planning budget. 'off' (default) uses the regular bridge and selection.
--outline: 'fixed' (default) keeps the board outline; 'shrink' may shrink it toward the parts when that shortens the
physics (haslam.elastic.outline: tried sizes, scored by physics and routability); 'auto' follows the intent's
`board.outline`. A shrunk board is written beside OUT (OUT_STEM.outline/WxH/) and becomes the run's input.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter

from . import io, loop, physics

# the elastic stages' needs (haslam.budget.NEEDS rows: coef, feature, exponent, q), fitted 2026-12-07 on 44 runs (22
# sprint boards with joint tasks, 14-131 footprints, seeds 0-1) at 4x the provisional needs (3 s per footprint in all):
# the trend from the runs whose stage stopped by itself (plan: fits / drawable / patience; draw: drawn / patience;
# finish: closed / settled), q its 95th percentile with every run that stopped on the clock counted as at least the
# largest natural one. Censored: the clock stopped plan in 24 of 44 runs, draw in 32, finish in 24, so these are lower
# bounds of the natural needs (the stages rarely converge on these boards)
ELASTIC_NEEDS = {
    "el_plan": (0.222, "footprints", 1.548, 5.35),      # natural 20
    "el_draw": (0.04418, "footprints", 1.432, 30.0),    # natural 12
    "el_finish": (2.954, "footprints", 0.466, 14.5),    # natural 9
}


# the staged flow's route needs (budget-alloc-a2 fits, branch budget/alloc 1b48a96): the bridge runs the same router
ROUTE_NEEDS = {
    "router": (0.009213, "pads", 1.878, 4.013),
    "repair": (0.01135, "pads", 1.870, 4.742),
}


def _board_size(path):
    """Pads and footprints counted in the .kicad_pcb's text (haslam.budget.board_size where it exists)."""
    from haslam import budget as B
    if hasattr(B, "board_size"):
        return B.board_size(path)
    import re
    text = open(path, errors="replace").read()
    return dict(pads=len(re.findall(r"\(pad\s", text)), footprints=len(re.findall(r"\(footprint\s", text)))


def _stage_need(stage, size):
    """Nominal seconds of `stage` (coef x size[feature]^exponent x q): haslam.budget.stage_need where it exists (the
    rows registered there), else these rows."""
    from haslam import budget as B
    rows = dict(ROUTE_NEEDS, **ELASTIC_NEEDS)
    if hasattr(B, "stage_need"):
        for k, row in rows.items():
            if k not in B.NEEDS:
                B.register_need(k, *row)
        return B.stage_need(stage, size)
    coef, feat, exp_, q = rows[stage]
    return coef * max(1.0, float(size.get(feat) or 0.0)) ** exp_ * q


def need_plan(board, finish="negotiate+bridge", x=1.0):
    """Stage budgets of split "need" for the board at `board` (haslam.budget.stage_need), each times x, and their sum:
    plan, draw, finish (negotiate), and per bridge try the staged flow's route need (router + repair: the bridge is
    the same route.cli). The seed has no budget (it is one quadratic placement and a relax) and is not in the sum."""
    size = _board_size(board)
    need = _stage_need
    out = dict(size=size, x=x, plan=x * need("el_plan", size), draw=x * need("el_draw", size),
               finish=x * need("el_finish", size) if finish in ("negotiate", "negotiate+bridge") else 0.0,
               bridge=x * (need("router", size) + need("repair", size)))
    tries = 2 if finish == "negotiate+bridge" else 1 if finish == "bridge" else 0
    out["total_s"] = out["plan"] + out["draw"] + out["finish"] + tries * out["bridge"]
    return out


# stage modules on by default: every converter cell haslam.stage synthesizes is held as a rigid module (env
# haslam.stage of this checkout, or of HASLAM_STAGE_SRC; when the synthesis fails the run goes on as 'none'). A cell that is not held is
# placed as with 'none': with no module held the board is loaded exactly as 'none' loads it, and a module that shares
# members with a cell the synthesis dropped is not used (stages.whole_cells)
DEFAULT_STAGES = "auto"
DEFAULT_FINISH = "negotiate+bridge"   # haslam.elastic.negotiate (finish hook): negotiate, the bridge only when opens remain
DEFAULT_GROUND = "auto"   # haslam.elastic.grounds: chosen per board (verified against none on 3 boards x 4 seeds)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m haslam.elastic", description=__doc__.splitlines()[0])
    ap.add_argument("board")
    ap.add_argument("out")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--modules")
    ap.add_argument("--report")
    ap.add_argument("--time", type=float, default=0,
                    help="the run's whole budget in seconds on haslam.budget's clock (counted work under "
                         "HASLAM_BUDGET=work): seed, plan, draw, finish and bridge share it; 0 = loop.SECONDS_PER_PART "
                         "per part")
    ap.add_argument("--no-judge", action="store_true")
    ap.add_argument("--no-physics", action="store_true",
                    help="leave the placement physics terms (haslam.physics.place_terms) out of the relaxation")
    ap.add_argument("--ground", default=DEFAULT_GROUND, help="ground SPEC (haslam.elastic.grounds); default %(default)s")
    ap.add_argument("--finish", default=DEFAULT_FINISH, choices=("negotiate", "bridge", "negotiate+bridge", "none"),
                    help="finish on the final drawing (haslam.elastic.negotiate); default %(default)s")
    ap.add_argument("--bridge-time", type=float, default=None, help="--finish bridge: route.cli --time (work units)")
    ap.add_argument("--fanout-checkpoint", choices=("off", "end", "early"), default="off",
                    help="end: enable fanout and neckdown in the finishing bridge; early: also probe once during "
                         "placement and feed blocked exits back into relaxation (charged to the planning budget)")
    ap.add_argument("--budget-x", type=float, default=1.0, help="multiply the budget (--time or its default)")
    ap.add_argument("--metrics", action="store_true", help="ground metrics of the written board in the report")
    ap.add_argument("--stages", default=DEFAULT_STAGES,
                    help="converter stage modules: auto (default) | none | FILE (haslam.elastic.stages); auto synthesizes "
                         "with this checkout's haslam.stage (or HASLAM_STAGE_SRC's); when that fails the run goes on as none")
    ap.add_argument("--stage-trials", type=int, default=8, help="--stages auto: knob sets tried per cell")
    ap.add_argument("--no-stage-pick", dest="stage_pick", action="store_false",
                    help="take each stage's first layout and aim its escapes away from its loops only "
                         "(default: choose among its alternatives and aim the escapes by a seed)")
    ap.add_argument("--outline", default="auto", choices=("fixed", "shrink", "auto"),
                    help="board outline: keep it, shrink it, or as the intent's board.outline says (haslam.elastic."
                         "outline); default %(default)s")
    a = ap.parse_args(argv)
    if a.fanout_checkpoint != "off" and a.finish not in ("bridge", "negotiate+bridge"):
        ap.error("--fanout-checkpoint requires a bridge finishing mode")
    from . import resume
    R = resume.install(resume.Resumer(sys.argv[1:] if argv is None else argv, a.board))
    saved = R.load()
    if saved is None:
        R.status(False)                     # stage synthesis, outline, load: no safe point yet
        ctx = _prepare(a)
    else:
        ctx = saved["main"]
        _restore_files(ctx)
    R.context = ctx
    a.board, modules, stage_rep, t_syn = ctx["board"], ctx["modules"], ctx["stage_rep"], ctx["t_syn"]
    outline_rep, design, plan_needs, T = ctx["outline_rep"], ctx["design"], ctx["plan_needs"], ctx["T"]
    # wall seconds of the run so far (the report's run_s goes on across pauses)
    t0 = time.time() - (saved["loop"].wall if saved and saved.get("loop") is not None else ctx.get("loop_wall", 0.0))
    checkpoint = None
    if a.fanout_checkpoint == "early":
        from . import fanout
        checkpoint = fanout.checkpoint(a.out, a.seed)
    if ctx.get("loop_out") is None:
        plan, drawn, rep = loop.run(design, seed=a.seed, budget=T, ground=a.ground, finish=a.finish,
                                    needs={k: plan_needs[k] for k in ("plan", "draw", "finish")},
                                    checkpoint=checkpoint, score_candidates=a.fanout_checkpoint != "off",
                                    state=None if saved is None else saved["loop"])
        ctx["loop_out"], ctx["loop_wall"] = (plan, drawn, rep), time.time() - t0
        R.point("write", lambda: None)      # the last safe point: what follows writes files and runs KiCad
    plan, drawn, rep = ctx["loop_out"]
    R.status(False)
    rep["run_s"] = time.time() - t0
    if a.fanout_checkpoint != "off":
        rep.setdefault("fanout_checkpoint", {})["mode"] = a.fanout_checkpoint
    rep["budget_s"] = T
    rep["need_plan"] = {k: (round(v, 1) if isinstance(v, float) else v) for k, v in plan_needs.items()}
    a._bridge_s = plan_needs["bridge"]
    if outline_rep is not None:                       # outline hook
        rep["outline"] = outline_rep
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
        rep["judge"] = _judge_brief(j)
        print(f"KiCad: {len(j['unconnected'])} unconnected, errors {j['counts']}, integrity problems "
              f"{len(j.get('invalid') or [])}")
        for p in (j.get("invalid") or [])[:5]:
            print(f"  invalid: {p['code']}: {p['message']}")
    # ---- finish hook: the bridge (haslam.elastic.negotiate.bridge) on the written board ------------------------
    if a.finish in ("bridge", "negotiate+bridge"):
        j = bridge_finish(a, design, plan, drawn, modules, rep, j)
    if a.finish != "none":
        from . import negotiate
        rep["plane_audit"] = _brief(_audit(negotiate, design, a.out))     # the delivered board, plane price
    # ---- end finish hook
    if a.metrics:
        from .grounds import metrics
        rep["metrics"] = metrics.measure(io.load(a.board, modules=modules), a.out, judge=j)
    if a.report:
        with open(a.report, "w") as f:
            json.dump(rep, f, indent=1, default=str)
    # one line for a harness that keeps only the log: the run's own ranking key of what it delivered (integrity
    # problems as the benchmark's scorer would find them, KiCad opens, KiCad errors, its place-terms physics total),
    # what each stage spent and why it stopped
    jd = rep.get("judge") or {}
    phys = (rep.get("physics") or {}).get("total")
    print("[elastic.summary] " + json.dumps(dict(
        rank=[jd.get("invalid"), jd.get("unconnected"), sum((jd.get("counts") or {}).values()) if jd else None, phys],
        stage_s={k: round(v, 1) for k, v in (rep.get("stage_s") or {}).items()}, stops=rep.get("stops"),
        need_plan=rep.get("need_plan"), bridge=(rep.get("bridge") or {}).get("kept") or (rep.get("bridge") or {}).get(
            "skipped"), seconds=round(rep.get("run_s") or 0.0, 1)), default=str), flush=True)
    R.done()
    return 0


def _judge_brief(j):
    """The report's judge: opens, error counts by type, integrity problems (io.integrity) by code."""
    return dict(unconnected=len(j["unconnected"]), counts=j["counts"], invalid=len(j.get("invalid") or []),
                invalid_codes=dict(Counter(p["code"] for p in j.get("invalid") or [])))



def _prepare(a):
    """Stage synthesis, outline, load and the budget: the run's context before the loop (resume.py saves it with
    the loop's state; a shrunk outline's files are kept in it, since they live beside OUT)."""
    t_syn = time.time()
    try:
        modules, stage_rep = stage_modules(a)
    except Exception as e:      # noqa: BLE001 - a stage synthesis that fails leaves the run without stage modules
        print(f"stages: synthesis failed, running without stage modules: {type(e).__name__}: {str(e)[-300:]}")
        modules, stage_rep = a.modules, dict(error=f"{type(e).__name__}: {str(e)[-300:]}")
    t_syn = time.time() - t_syn
    # ---- outline hook (haslam.elastic.outline): a shrunk board becomes the input of everything below ----------
    outline_rep = None
    files = {}
    if a.outline != "fixed":
        from pathlib import Path
        from . import outline
        mode, opts = outline.policy(a.board, cli=a.outline)
        if mode == "shrink":
            odir = Path(a.out).with_suffix(".outline")
            a.board, outline_rep = outline.choose(a.board, opts, odir, seed=a.seed,
                                                  ground=a.ground, modules=modules)
            files = {str(f): f.read_bytes() for f in odir.rglob("*") if f.is_file()} if odir.is_dir() else {}
        else:
            outline_rep = dict(mode="fixed", source=opts["source"])
    # ---- end outline hook
    design = io.load(a.board, modules=modules)
    if not a.no_physics:
        physics.attach(design)   # sets design.physics, or None with a log line when the terms cannot be built
    # ---- the budget: split "need" (haslam.budget.stage_need): each stage's budget from the board's size, scaled by
    # --budget-x (the one knob); --time only raises it (the run grows to its stages' needs, a longer --time is kept,
    # as the staged flow's joint.loop.need_plan). No stage gets what another left; an overrun extends the run.
    from haslam import budget as clock
    plan_needs = need_plan(a.board, finish=a.finish, x=a.budget_x)
    if a.time and a.time > plan_needs["total_s"]:
        plan_needs = need_plan(a.board, finish=a.finish, x=a.budget_x * a.time / plan_needs["total_s"])
    T = plan_needs["total_s"]
    clock.start_run(T)
    if stage_rep is not None:
        # the stage synthesis ran in its own process before the clock: its seconds (as it recorded them, the same
        # whether this run made or reused its cache) are charged to the run, as the bridge's router's are
        clock.charge("child_s", float(stage_rep.get("synth_seconds") or 0.0) or t_syn)
    return dict(board=a.board, modules=modules, stage_rep=stage_rep, t_syn=t_syn, outline_rep=outline_rep,
                design=design, plan_needs=plan_needs, T=T, files=files, loop_out=None)


def _restore_files(ctx):
    """Write back the files the run made before its loop (a shrunk outline's boards), which a requeued job's fresh
    work directory no longer has."""
    import os
    for f, b in (ctx.get("files") or {}).items():
        os.makedirs(os.path.dirname(f), exist_ok=True)
        with open(f, "wb") as fh:
            fh.write(b)

def bridge_finish(a, design, plan, drawn, modules, rep, j):
    """--finish bridge / negotiate+bridge (module docstring). Returns the KiCad judge of the board kept at a.out.

    negotiate+bridge: when KiCad still finds opens, first the 'close' bridge (the engine's
    whole drawing locked: the router only closes what is open, so the plane pays only for the closures), then, if
    that still fails the specification, the full bridge (critical copper locked, the rest routed again, without the
    plane price). The board kept is the best by negotiate.rank_key: opens, errors, then the physics in the plane
    price's currency; the kept board's audit hazards are reported."""
    import shutil
    from . import negotiate
    from .grounds import metrics as gm
    if j is None:
        j = io.judge(a.out, design=design)
    au_e = _audit(negotiate, design, a.out)
    m_e = gm.measure(io.load(a.board, modules=modules), a.out, judge=j)
    mine = negotiate.rank_key(j, m_e, au_e)
    fanout = a.fanout_checkpoint != "off"
    if a.finish == "negotiate+bridge" and not any(mine[1:3] if fanout else mine[1:2]):
        rep["bridge"] = dict(skipped="no opens")
        return j
    t = time.time()
    cands = [dict(name="engine", board=a.out, judge=j, audit=au_e, rank=mine)]
    tries = (("full", False),) if a.finish == "bridge" else (("close", True), ("full", False))
    out = dict(tries={})
    for tag, keep_all in tries:
        # each try its own budget: the route's need for this board (split "need"), whatever the stages before took
        br = negotiate.bridge(design, plan, drawn, a.out, seed=a.seed,
                              time_s=a.bridge_time or getattr(a, "_bridge_s", None) or negotiate.BRIDGE_TIME,
                              log=print, keep_all=keep_all, tag="bridge" if tag == "full" else tag, fanout=fanout)
        out["tries"][tag] = br
        if not br.get("board"):
            continue
        jb = io.judge(br["board"], design=design)
        au = _audit(negotiate, design, br["board"])
        mb = gm.measure(io.load(a.board, modules=modules), br["board"], judge=jb)
        rk = negotiate.rank_key(jb, mb, au)
        br["rank"], br["audit"] = rk, _brief(au)
        print(f"bridge {tag}: KiCad {len(jb['unconnected'])} unconnected, errors {jb['counts']}, hazards "
              f"{len(au.get('hazards') or [])}, rank {rk}")
        cands.append(dict(name=tag, board=br["board"], judge=jb, audit=au, rank=rk))
        if not any(rk[1:3] if fanout else rk[1:2]):
            break                       # meets the specification: the full re-route is not needed
    best = cands[-1] if a.finish == "bridge" and len(cands) > 1 else min(cands, key=lambda c: c["rank"])
    out.update(kept=best["name"], rank={c["name"]: c["rank"] for c in cands},
               key="integrity problems, opens, errors, plane spend + hot loops (mm), track mm",
               seconds_total=round(time.time() - t, 1), board=best["board"] if best["name"] != "engine" else None)
    out["audit"] = {c["name"]: _brief(c["audit"]) for c in cands}
    rep["bridge"] = out
    if best["audit"].get("hazards"):
        rep.setdefault("hazards", []).extend(best["audit"]["hazards"])
        print(f"finish: HAZARD: {len(best['audit']['hazards'])} slot(s) break a victim's return budget: "
              + "; ".join(h["message"] for h in best["audit"]["hazards"][:3]))
    print(f"finish: kept the {best['name']} board, rank {best['rank']}")
    if best["name"] == "engine":
        return j
    eng = a.out[:-len(".kicad_pcb")] + ".engine.kicad_pcb" if a.out.endswith(".kicad_pcb") else a.out + ".engine"
    shutil.copy2(a.out, eng)           # the engine's own board, kept beside for comparison
    out["engine_board"] = eng
    shutil.copy2(best["board"], a.out)
    rep["judge"] = _judge_brief(best["judge"])
    return best["judge"]


def _audit(negotiate, design, path):
    try:
        return negotiate.plane_audit(design, path)
    except Exception as e:      # an audit, never a failure
        return dict(error=f"{type(e).__name__}: {e}")


def _brief(au):
    """An audit without its full slot list (the five longest slots kept)."""
    out = {k: v for k, v in au.items() if k != "slots"}
    out["slots"] = sorted(au.get("slots") or [], key=lambda s_: -s_["l_mm"])[:5]
    return out


def stage_modules(a):
    """(module specs for io.load, stage report or None) from --modules and --stages."""
    if a.stages in (None, "", "none"):
        return a.modules, None          # exactly as before stages existed
    from . import io as _io
    from . import stages
    mods = list(_io._load_modules(a.modules)) if a.modules else None
    if a.stages == "auto":
        specs, rep = stages.synthesize(a.board, trials=a.stage_trials)
        specs, rep["not_held"] = stages.whole_cells(specs, rep)
    else:
        # a synthesized stage file (stage_synth.py's) is compacted as --stages auto does; a hand-made one is taken as is
        specs = [stages.compact(m) if m.get("ext") == stages.EXT else m for m in stages.load_specs(a.stages)]
        rep = dict(file=a.stages, synth_seconds=sum(m.get("seconds") or 0 for m in specs) or None)
    if not specs:
        return a.modules, rep           # no stage held: the board exactly as with --stages none
    if getattr(a, "stage_pick", True):
        specs, rep["pick"] = stages.pick(a.board, (mods or []) + specs, seed=a.seed)
        return specs, rep
    return (mods or []) + specs, rep


if __name__ == "__main__":
    sys.exit(main())
