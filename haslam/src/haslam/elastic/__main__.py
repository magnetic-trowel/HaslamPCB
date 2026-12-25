# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""python -m haslam.elastic IN.kicad_pcb OUT.kicad_pcb [--seed N] [--modules FILE] [--report R.json] [--no-judge]
    [--ground SPEC] [--time S] [--budget-x F] [--metrics] [--stages auto|none|FILE] [--finish negotiate|none]
    [--outline fixed|shrink|auto] [--fanout-checkpoint off|end|early]

IN is an unplaced board (footprints, nets, outline, rules). Poses and copper in it are not read, except locked parts.
--optimization FILE applies a PowerCopper policy during placement, routing and final copper selection.
KiCad's errors come back twice: those among placed parts through the placer's repair (`drc_feedback`), those of tracks
and vias through the finishing bridge.
--ground SPEC selects the ground schemes (haslam.elastic.grounds: 'none', 'auto', or e.g. 'vias,plane=30,local').
--metrics adds the ground metrics of the written board (haslam.elastic.grounds.metrics) to the report.
--stages: converter power stages as rigid modules (haslam.elastic.stages): 'auto' (default) every commutation cell
haslam.stage synthesizes (this checkout's, or env HASLAM_STAGE_SRC's; cached; when it fails the run goes on as 'none'); 'none' no stage modules;
FILE pre-made module specs.
--finish: 'negotiate' closes what the drawer left open by negotiated rip-up and reroute (haslam.elastic.negotiate);
'bridge' keeps the engine's placement and its critical copper (locked) and routes the rest with haslam.route.cli;
'negotiate+bridge' negotiates, then, only when KiCad still finds opens, first closes the opens with the engine's
whole drawing locked ('close' bridge), with --lastmile trying local repair for 1-4 remaining opens, and only if
that still falls short re-routes the non-critical copper (full bridge), keeping the best board by negotiate.rank_key
(integrity problems, opens, errors, then the plane price's physics, track length);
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
    # Keep elapsed wall time separate from the solver's counted-work clock.
    started = last = time.monotonic()
    phases = {}

    def mark(phase):
        nonlocal last
        now = time.monotonic()
        phases[phase] = now - last
        last = now

    ap = argparse.ArgumentParser(prog="python -m haslam.elastic", description=__doc__.splitlines()[0])
    ap.add_argument("board")
    ap.add_argument("out")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--modules")
    ap.add_argument("--report")
    ap.add_argument("--optimization", help="PowerCopper JSON limits and objective for planning and finishing")
    ap.add_argument("--time", type=float, default=0,
                    help="minimum planned budget on haslam.budget's clock. Zero uses the board-size estimate. "
                         "Use --budget-x to scale that estimate. Synthesis and overruns can extend wall time.")
    ap.add_argument("--no-judge", action="store_true")
    ap.add_argument("--no-physics", action="store_true",
                    help="leave the placement physics terms (haslam.physics.place_terms) out of the relaxation")
    ap.add_argument("--ground", default=DEFAULT_GROUND, help="ground SPEC (haslam.elastic.grounds); default %(default)s")
    ap.add_argument("--finish", default=DEFAULT_FINISH, choices=("negotiate", "bridge", "negotiate+bridge", "none"),
                    help="finish on the final drawing (haslam.elastic.negotiate); default %(default)s")
    ap.add_argument("--bridge-time", type=float, default=None, help="--finish bridge: route.cli --time (work units)")
    ap.add_argument("--lastmile", action="store_true",
                    help="negotiate+bridge: between close and full, a last-mile closure (<= 90 s) on a board with 1-4 "
                         "opens and no errors (opt-in until A/B tested)")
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
    if a.time and a.outline == "fixed":
        estimate = need_plan(a.board, finish=a.finish, x=a.budget_x)["total_s"]
        if estimate > a.time:
            print(f"Planned budget {estimate:.1f}s exceeds the {a.time:g}s minimum. "
                  f"Use --budget-x {a.budget_x*a.time/estimate:.6g} to target that duration.", flush=True)
    # the early feasibility check (haslam.feasibility, seconds): a board that cannot be built under its own rules is
    # not placed or routed; the report is its findings with the relaxations that remove them
    from haslam.feasibility import gate
    stop, feas = gate(a.board, a.out, movable="unlocked", log=print)
    if stop is not None:
        import json as _json
        from haslam.hazards import finalize
        text = _json.dumps(finalize(stop), default=str)
        if a.report:
            with open(a.report, "w") as f:
                f.write(text + "\n")
        print(text, flush=True)
        return 2
    mark("startup")
    t_syn = time.time()
    try:
        modules, stage_rep = stage_modules(a)
    except Exception as e:      # noqa: BLE001 - a stage synthesis that fails leaves the run without stage modules
        print(f"stages: synthesis failed, running without stage modules: {type(e).__name__}: {str(e)[-300:]}")
        modules, stage_rep = a.modules, dict(error=f"{type(e).__name__}: {str(e)[-300:]}")
    t_syn = time.time() - t_syn
    mark("modules")
    # ---- outline hook (haslam.elastic.outline): a shrunk board becomes the input of everything below ----------
    outline_rep = None
    if a.outline != "fixed":
        from pathlib import Path
        from . import outline
        mode, opts = outline.policy(a.board, cli=a.outline)
        if mode == "shrink":
            a.board, outline_rep = outline.choose(a.board, opts, Path(a.out).with_suffix(".outline"), seed=a.seed,
                                                  ground=a.ground, modules=modules, optimization=a.optimization)
        else:
            outline_rep = dict(mode="fixed", source=opts["source"])
    mark("outline")
    # ---- end outline hook
    design = io.load(a.board, modules=modules, optimization=a.optimization)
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
    mark("load_and_physics")
    t0 = time.time()
    checkpoint = None
    if a.fanout_checkpoint == "early":
        from . import fanout
        checkpoint = fanout.checkpoint(a.out, a.seed)
    plan, drawn, rep = loop.run(design, seed=a.seed, budget=T, ground=a.ground, finish=a.finish,
                                needs={k: plan_needs[k] for k in ("plan", "draw", "finish")},
                                checkpoint=checkpoint, score_candidates=a.fanout_checkpoint != "off")
    rep["run_s"] = time.time() - t0
    mark("loop")
    if a.fanout_checkpoint != "off":
        rep.setdefault("fanout_checkpoint", {})["mode"] = a.fanout_checkpoint
    rep["budget_s"] = T
    rep["need_plan"] = {k: (round(v, 1) if isinstance(v, float) else v) for k, v in plan_needs.items()}
    a._bridge_s, a._need_draw = plan_needs["bridge"], plan_needs["draw"]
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
    mark("write")
    j = None
    if not a.no_judge:
        j = io.judge(a.out, design=design)
        rep["judge"] = _judge_brief(j)
        print(f"KiCad: {len(j['unconnected'])} unconnected, errors {j['counts']}, integrity problems "
              f"{len(j.get('invalid') or [])}")
        for p in (j.get("invalid") or [])[:5]:
            print(f"  invalid: {p['code']}: {p['message']}")
    mark("judge")
    if j is not None and j["errors"]:
        plan, drawn, j = drc_feedback(a, design, plan, drawn, rep, j, plan_needs["finish"])
    mark("drc_feedback")
    # ---- finish hook: the bridge (haslam.elastic.negotiate.bridge) on the written board ------------------------
    if a.finish in ("bridge", "negotiate+bridge"):
        j = bridge_finish(a, design, plan, drawn, modules, rep, j)
        mark("bridge")
    if a.optimization:
        from . import power
        start = time.time()
        rep["power"], j = power.finish(a.out, design, None if a.no_judge else j)
        rep["stage_s"]["power"] = time.time() - start
        if j is not None:
            rep["judge"] = dict(unconnected=len(j["unconnected"]), counts=j["counts"])
        unmet = [n for n, r in rep["power"]["nets"].items() if r["status"] != "pass"]
        print(f"Power {rep['power']['objective']} accepted={rep['power']['accepted']} unmet={unmet}")
        mark("power")
    if a.finish != "none" and "plane_audit" not in rep:
        from . import negotiate
        rep["plane_audit"] = _brief(_audit(negotiate, design, a.out))     # the delivered board, plane price
    # ---- end finish hook
        mark("plane_audit")
    if a.metrics and "metrics" not in rep:
        from .grounds import metrics
        rep["metrics"] = metrics.measure(io.load(a.board, modules=modules, optimization=a.optimization), a.out, judge=j)
        mark("metrics")
    # what the run did over KiCad's own definitions (haslam.settings.notice: e.g. a net class via the board's rules
    # refuse, laid at the legal size), among the report's hazards as the joint and route commands report them
    from haslam import settings as S
    for n in S.notices():
        have = rep.setdefault("hazards", [])
        if n not in have:
            have.append(n)
            print(f"notice: {n['code']}: {n['message']}")
    rep["wall_by_phase_s"] = phases
    rep["wall_s"] = last - started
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
            "skipped"), seconds=round(rep["wall_s"], 1), loop_s=round(rep["run_s"], 1)), default=str), flush=True)
    return 0


def _return_failures(audit):
    return {v["net"] for h in audit.get("hazards", []) for v in h.get("victims", [])}


def _last_mile(close, seed, seconds):
    """Keep the bridge artifacts intact. A failed trial must leave full routing available."""
    from pathlib import Path
    from haslam.route import bridge, drc
    start = time.monotonic()
    result = dict(input=close["input"], budget_s=seconds)
    try:
        path = drc.stage_board(close["board"], close["input"], Path(close["input"]).parent / "lastmile")
        report = bridge.last_mile_only(close["input"], close["board"], path, seed=seed, time_s=seconds)
        result["final"] = report.get("final")
        if report.get("final") and report["final"]["unconnected"] < close["rank"][1]:
            result["board"] = str(path)
    except Exception as exc:
        result["error"] = f"{type(exc).__name__}: {exc}"
    result["seconds"] = round(time.monotonic() - start, 2)
    return result


def _judge_brief(j):
    """The report's judge: opens, error counts by type, integrity problems (io.integrity) by code."""
    return dict(unconnected=len(j["unconnected"]), counts=j["counts"], invalid=len(j.get("invalid") or []),
                invalid_codes=dict(Counter(p["code"] for p in j.get("invalid") or [])))


def _wiring_errors(j):
    """KiCad's errors another routing of the same placement could clear: those that name a track or a via, and thermal
    spokes that copper around the pad starved."""
    from haslam.drc_items import item_kind
    return [e for e in j["errors"]
            if e["type"] == "starved_thermal" or any(item_kind(d) in ("track", "via") for d in e["items"])]


def _placement_errors(j):
    """KiCad's errors among the placed parts, the ones the placer's repair answers to."""
    from haslam.drc_items import PLACER_TYPES
    wiring = [id(e) for e in _wiring_errors(j)]
    return [e for e in j["errors"] if e["type"] in PLACER_TYPES and id(e) not in wiring]


def drc_feedback(a, design, plan, drawn, rep, j, finish_s):
    """KiCad's errors among the placed parts, answered in the engine: the placer's repair takes them as constraints
    (haslam.elastic.settle), the plan follows warm, the board is drawn, finished and written again. Repeats while KiCad
    counts fewer of them each time. Returns (plan, drawn, judge) of the board left at a.out."""
    from . import settle
    rounds = []
    while _placement_errors(j):
        before = loop.poses(design)
        r = settle.settle(design, finish_s or a._need_draw, report=j["report"], seed=a.seed, log=print)
        rounds.append(r)
        if not r["moved"]:
            break
        plan2, drawn2 = loop.redraw(design, plan, a.seed)
        if a.finish in ("negotiate", "negotiate+bridge"):
            from . import negotiate
            drawn2 = negotiate.finish(design, plan2, drawn2, finish_s, log=print)
        if getattr(design, "ground_finish", None) is not None:
            design.ground_finish(design, drawn2)
        write = io.write(design, drawn2, a.out)
        j2 = io.judge(a.out, design=design)
        r["kicad"].update(errors_after=len(j2["errors"]), unconnected_after=len(j2["unconnected"]))
        print(f"KiCad feedback: placement errors {len(_placement_errors(j))} -> {len(_placement_errors(j2))}, errors "
              f"{len(j['errors'])} -> {len(j2['errors'])}, unconnected {len(j['unconnected'])} -> {len(j2['unconnected'])}")
        if len(_placement_errors(j2)) >= len(_placement_errors(j)):
            loop.restore(design, before)
            io.write(design, drawn, a.out)
            r["reverted"] = True
            break
        plan, drawn, j = plan2, drawn2, j2
        rep["write"], rep["judge"] = write, _judge_brief(j)
    if rounds:
        rep["drc_feedback"] = rounds
    return plan, drawn, j


def bridge_finish(a, design, plan, drawn, modules, rep, j):
    """--finish bridge / negotiate+bridge (module docstring). Returns the KiCad judge of the board kept at a.out.

    negotiate+bridge: when KiCad still finds opens or errors a router could clear, first the 'close' bridge (the engine's
    whole drawing locked: the router only closes what is open, so the plane pays only for the closures; only with
    opens, it cannot clear an error of locked copper), then, if
    that still fails the specification, the full bridge (critical copper locked, the rest routed again, without the
    plane price). The board kept is the best by negotiate.rank_key: opens, errors, then the physics in the plane
    price's currency; the kept board's audit hazards are reported."""
    import shutil
    import subprocess
    from . import negotiate
    from .grounds import metrics as gm
    if j is None:
        j = io.judge(a.out, design=design)
    au_e = _audit(negotiate, design, a.out)
    m_e = gm.measure(io.load(a.board, modules=modules, optimization=a.optimization), a.out, judge=j)
    mine = negotiate.rank_key(j, m_e, au_e)
    # The engine board is already at the destination. When it wins, its
    # audit and ground solve are final unless the power pass changes copper.
    def reuse_engine():
        if not a.optimization:
            if "error" not in au_e:
                rep["plane_audit"] = _brief(au_e)
            if getattr(a, "metrics", False) and not any(k.endswith("_error") for k in m_e):
                rep["metrics"] = m_e

    fanout = a.fanout_checkpoint != "off"
    if a.finish == "negotiate+bridge" and not mine[1] and not _wiring_errors(j):
        reuse_engine()
        rep["bridge"] = dict(skipped="no opens, no wiring errors")
        return j
    t = time.time()
    cands = [dict(name="engine", board=a.out, judge=j, audit=au_e, rank=mine)]
    from haslam.route import electrical, repair
    gate = electrical.Gate(a.board, getattr(design, "power_policy", None))
    seconds = a.bridge_time or getattr(a, "_bridge_s", None) or negotiate.BRIDGE_TIME
    # each bridge board is judged by KiCad's DRC after it: that DRC has its own need (haslam.route.drc.wall_need_s,
    # from the engine board, which the bridge boards share parts, zones and rules with, and the wall this run's DRCs
    # of it took), kept from the hard deadline
    from haslam.route import drc as _drc
    judge_need = _drc.wall_need_s(a.out)
    tries = ["full"] if a.finish == "bridge" or not mine[1] else ["close"] + (["lastmile"] if getattr(a, "lastmile", False) else []) + ["full"]
    out = dict(tries={})

    def accepted(c):
        if c["name"] == "engine":
            return True
        trial = out["tries"][c["name"]]
        if "electrical" not in trial:
            trial["electrical"] = gate.check(a.out, c["board"])
        return trial["electrical"]["accepted"]

    for tag in tries:
        if tag == "lastmile":
            close = out["tries"]["close"]
            # Close may introduce opens. Its locked input is a private
            # copy of the engine drawing, suitable for a closure-only retry.
            limit = min(seconds, 90.)
            if not close.get("input") or limit <= repair.LAST_MILE_MIN_S + 5:
                continue
            sources = [c for c in cands if not c["rank"][0] and not c["rank"][2] and 0 < c["rank"][1] <= 4
                       and "error" not in c["audit"]]
            if not sources:
                continue
            source = min(sources, key=lambda c: c["rank"])
            board = close["input"] if source["name"] == "engine" else source["board"]
            br = _last_mile(dict(input=close["input"], board=board, rank=source["rank"]), a.seed, limit)
            br["source"] = source["name"]
        else:
            br = negotiate.bridge(design, plan, drawn, a.out, seed=a.seed, time_s=seconds,
                                  log=print, keep_all=tag == "close",
                                  tag="bridge" if tag == "full" else tag, fanout=fanout, reserve_s=judge_need)
        out["tries"][tag] = br
        if not br.get("board"):
            continue
        try:
            jb = io.judge(br["board"], design=design)
        except (_drc.DrcError, subprocess.TimeoutExpired) as exc:
            # a judge DRC that still ran out of time costs this candidate, never the run: the board kept stays the
            # best one judged (the engine's at least), and the report says this one is unjudged
            br["unjudged"] = f"{type(exc).__name__}: {exc}"[:300]
            print(f"bridge {tag}: unjudged ({br['unjudged']}); not a candidate")
            continue
        try:
            au = _audit(negotiate, design, br["board"])
            mb = gm.measure(io.load(a.board, modules=modules, optimization=a.optimization), br["board"], judge=jb)
        except Exception as exc:
            if tag != "lastmile":
                raise
            br["error"] = f"Last-mile verification failed: {exc}"
            continue
        rk = negotiate.rank_key(jb, mb, au)
        br["rank"], br["audit"] = rk, _brief(au)
        print(f"bridge {tag}: KiCad {len(jb['unconnected'])} unconnected, errors {jb['counts']}, hazards "
              f"{len(au.get('hazards') or [])}, rank {rk}")
        if tag == "lastmile":
            # A closure can cut a previously healthy net's reference plane.
            br["new_return_failures"] = sorted(_return_failures(au) - _return_failures(source["audit"]))
            if rk[0] or rk[2] or au.get("error") or rk[1] >= source["rank"][1] or br["new_return_failures"]:
                continue
        cands.append(dict(name=tag, board=br["board"], judge=jb, audit=au, rank=rk))
        # meets the specification (no opens, no error another routing could clear): the full re-route is not
        # needed; sheet solves are delayed until a candidate could win
        if not rk[1] and not _wiring_errors(jb) and accepted(cands[-1]):
            break
    ranked = reversed(cands) if a.finish == "bridge" else sorted(cands, key=lambda c: c["rank"])
    best = next(c for c in ranked if accepted(c))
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
        reuse_engine()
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
