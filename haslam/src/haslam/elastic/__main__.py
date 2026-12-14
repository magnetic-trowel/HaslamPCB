# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""python -m haslam.elastic IN.kicad_pcb OUT.kicad_pcb [--seed N] [--modules FILE] [--report R.json] [--no-judge]
    [--ground SPEC] [--time S] [--budget-x F] [--metrics] [--stages auto|none|FILE] [--finish negotiate|none]
    [--outline fixed|shrink|auto] [--fanout-checkpoint off|end|early]

IN is an unplaced board (footprints, nets, outline, rules). Poses and copper in it are not read, except locked parts.
--optimization FILE applies a PowerCopper policy during placement, routing and final copper selection.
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
import os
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


def planned_total(board, stages="auto", finish="negotiate+bridge", x=1.0, time_s=0.0):
    """The run's planned total (seconds of haslam.budget's clock) and its parts: the stage synthesis' own need
    (stages.synth_need, --stages auto only) plus the placement and routing stages' needs (need_plan). --time (time_s)
    is a minimum of the total: when the needs sum to less, the placement and routing stages are scaled up to it; they
    never get less than their need, whatever the synthesis takes (it has its own budget)."""
    synth = 0.0
    if stages == "auto":
        from . import stages as st
        synth = st.synth_need(board, x=x)
    plan = need_plan(board, finish=finish, x=x)
    if time_s and time_s > synth + plan["total_s"]:
        plan = need_plan(board, finish=finish, x=x * (time_s - synth) / plan["total_s"])
    return dict(synth=synth, plan=plan, total_s=synth + plan["total_s"])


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
    started = time.monotonic()
    ap = argparse.ArgumentParser(prog="python -m haslam.elastic", description=__doc__.splitlines()[0])
    ap.add_argument("board")
    ap.add_argument("out")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--modules")
    ap.add_argument("--report")
    ap.add_argument("--optimization", help="PowerCopper JSON limits and objective for planning and finishing")
    ap.add_argument("--time", type=float, default=0,
                    help="minimum planned total on haslam.budget's clock (the stage synthesis' need included: "
                         "planned_total). Zero uses the board-size estimate. Use --budget-x to scale that estimate. "
                         "Overruns extend wall time.")
    ap.add_argument("--no-judge", action="store_true")
    ap.add_argument("--planned-heat", choices=("off", "on"), default=None,
                    help="add heat sources from the intent's DC plan to the physics terms (default off, or "
                         "$HASLAM_PLANNED_HEAT); set in the environment so stage synthesis and pick trials see it")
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
    ap.add_argument("--operating-request", help="optional JSON export scenario for the final operating limits report")
    ap.add_argument("--metrics", action="store_true", help="ground metrics of the written board in the report")
    ap.add_argument("--stages", default=DEFAULT_STAGES,
                    help="converter stage modules: auto (default) | none | FILE (haslam.elastic.stages); auto synthesizes "
                         "with this checkout's haslam.stage (or HASLAM_STAGE_SRC's); when that fails the run goes on as none")
    ap.add_argument("--legacy-stages", dest="stage_portfolio", action="store_false",
                    help="comparison only: skip paired search and portfolio host options")
    ap.add_argument("--stage-trials", type=int, default=8, help="--stages auto: knob sets tried per cell")
    ap.add_argument("--no-stage-pick", dest="stage_pick", action="store_false",
                    help="take each stage's first layout and aim its escapes away from its loops only "
                         "(default: choose among its alternatives and aim the escapes by a seed)")
    ap.add_argument("--print-plan", action="store_true",
                    help="print the planned total (JSON: stage synthesis need, placement and routing needs) and exit "
                         "(layout.sh sizes the attempts of an elastic primary by it)")
    ap.add_argument("--outline", default="auto", choices=("fixed", "shrink", "auto"),
                    help="board outline: keep it, shrink it, or as the intent's board.outline says (haslam.elastic."
                         "outline); default %(default)s")
    a = ap.parse_args(argv)
    if a.fanout_checkpoint != "off" and a.finish not in ("bridge", "negotiate+bridge"):
        ap.error("--fanout-checkpoint requires a bridge finishing mode")
    heat = os.environ.get("HASLAM_PLANNED_HEAT")
    try:
        if a.planned_heat is not None:
            os.environ["HASLAM_PLANNED_HEAT"] = a.planned_heat
        if a.print_plan:
            p = planned_total(a.board, stages=a.stages, finish=a.finish, x=a.budget_x, time_s=a.time)
            print(json.dumps(dict(total_s=round(p["total_s"], 1), synth_s=round(p["synth"], 1),
                                  plan={k: (round(v, 1) if isinstance(v, float) else v) for k, v in p["plan"].items()})))
            return 0
        if a.time and a.outline == "fixed":
            estimate = planned_total(a.board, stages=a.stages, finish=a.finish, x=a.budget_x)["total_s"]
            if estimate > a.time:
                print(f"Planned budget {estimate:.1f}s exceeds the {a.time:g}s minimum. "
                      f"Use --budget-x {a.budget_x*a.time/estimate:.6g} to target that duration.", flush=True)
        a._started = started
        if not a.stage_portfolio or a.stages in ("", "none"):
            return _run(a)
        # the stage options act on held stage modules only (io.load, plan._bonded_groups, relax.legal): a run that
        # holds none loads and plans exactly as --stages none
        from .stages import portfolio_environment
        with portfolio_environment():
            return _run(a)
    finally:
        if heat is None:
            os.environ.pop("HASLAM_PLANNED_HEAT", None)
        else:
            os.environ["HASLAM_PLANNED_HEAT"] = heat


def _run(a):
    started = last = a._started
    phases = {}

    def mark(phase):
        nonlocal last
        now = time.monotonic()
        phases[phase] = now - last
        last = now

    mark("startup")
    from haslam import budget as clock
    electrical, electrical_error = None, None
    if a.stage_portfolio and a.stages == "auto":
        from haslam.stage import electrical_request
        electrical, electrical_error = read_electrical(a.board)
    # the stage synthesis and the pick have budgets of their own (stages.synth_need; the pick a fixed number of
    # trials): they run before the run's clock limits start (start_run's after_s below), so they never shorten the
    # placement and routing stages
    synth_need = None
    t_syn = time.time()
    try:
        if a.stages == "auto":
            from . import stages as _st
            synth_need = _st.synth_need(a.board, x=a.budget_x)
        with clock.span("elastic.stage_synth"):
            modules, stage_rep = stage_modules(a, deadline_s=synth_need)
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
    if a.stage_portfolio and a.stages == "auto":
        if electrical_error is not None:
            stage_rep["electrical"] = dict(state="invalid_request", error=electrical_error, verified=False)
        elif electrical is None:
            stage_rep["electrical"] = dict(state="missing_request", verified=False)
        else:
            modules, decision = electrical_request.choose(a, modules, electrical)
            # a frontier comes back as one stage spec whose variants are its members: the pick below chooses
            # among them in the board (stage_pick stays on; choose() refuses without it)
            stage_rep["electrical"] = decision
    initial_poses = {}
    pick_s = 0.0
    if modules and stage_rep is not None and not stage_rep.get("error") and a.stage_pick:
        from . import stages

        start_pick = time.time()
        try:
            with clock.span("elastic.stage_pick"):
                modules, stage_rep["pick"] = stages.pick(a.board, modules, seed=a.seed, ground=a.ground,
                                                        use_physics=not a.no_physics, initial_poses=initial_poses)
        except Exception as e:      # noqa: BLE001 - a failed pick leaves each stage at its first layout, no hints
            stage_rep["pick_error"] = f"{type(e).__name__}: {e}"
            initial_poses.clear()
        pick_s = time.time() - start_pick
        stage_rep["pick_s"] = pick_s
    design = io.load(a.board, modules=modules, optimization=a.optimization)
    if not a.no_physics:
        physics.attach(design)   # sets design.physics, or None with a log line when the terms cannot be built
    # ---- the budget: split "need" (haslam.budget.stage_need): each stage's budget from the board's size, scaled by
    # --budget-x (the one knob); --time only raises it (the run grows to its stages' needs, a longer --time is kept,
    # as the staged flow's joint.loop.need_plan). No stage gets what another left; an overrun extends the run.
    # --time is a minimum of the planned total, the synthesis' need included (planned_total)
    pre = float(synth_need or 0.0)
    plan_needs = need_plan(a.board, finish=a.finish, x=a.budget_x)
    if a.time and a.time > pre + plan_needs["total_s"]:
        plan_needs = need_plan(a.board, finish=a.finish, x=a.budget_x * (a.time - pre) / plan_needs["total_s"])
    T = plan_needs["total_s"]
    # the wall limits (ceiling, hard deadline) of T start after what ran before: synthesis, pick, outline, load
    clock.start_run(T, after_s=clock.clock().wall())
    if stage_rep is not None and stage_rep.get("synth_charged_s") is not None:
        # the synthesis ran in its own process on its own clock: its counted work (as it recorded it, the same whether
        # this run made or reused its cache) is charged to the run's ledger, as the bridge's router's is. The pick ran
        # here and charged its own work
        clock.charge("child_s", float(stage_rep["synth_charged_s"]))
    mark("load_and_physics")
    t0 = time.time()
    checkpoint = None
    if a.fanout_checkpoint == "early":
        from . import fanout
        checkpoint = fanout.checkpoint(a.out, a.seed)
    plan, drawn, rep = loop.run(design, seed=a.seed, budget=T, ground=a.ground, finish=a.finish,
                                needs={k: plan_needs[k] for k in ("plan", "draw", "finish")},
                                initial_poses=initial_poses,
                                checkpoint=checkpoint, score_candidates=a.fanout_checkpoint != "off")
    rep["run_s"] = time.time() - t0
    mark("loop")
    if a.fanout_checkpoint != "off":
        rep.setdefault("fanout_checkpoint", {})["mode"] = a.fanout_checkpoint
    rep["budget_s"] = T
    rep["need_plan"] = {k: (round(v, 1) if isinstance(v, float) else v) for k, v in plan_needs.items()}
    if synth_need is not None:
        rep["need_plan"]["synth"] = round(synth_need, 1)
        rep["need_plan"]["planned_total_s"] = round(synth_need + T, 1)
    a._bridge_s = plan_needs["bridge"]
    if outline_rep is not None:                       # outline hook
        rep["outline"] = outline_rep
    rep["fill"] = round(sum(b.outline.area for b in design.bodies if b.outline is not None)
                        / max(design.outline.area, 1e-9), 4)      # room: body outlines / board area
    if stage_rep is not None:
        from . import stages
        if a.stage_portfolio:
            stage_rep["portfolio"] = "auto" if a.stages == "auto" else "import"
        stage_rep["synth_s"] = t_syn
        stage_rep["placed"] = stages.report(design)
        stage_rep["rejected_interfaces"] = design.stage_rejections
        stage_rep["notes"] = [n for n in design.notes if n.startswith(("stage ", "module "))]
        rep["stages"] = stage_rep
    if os.environ.get("HASLAM_STAGE_ASSEMBLY") == "1" and any(getattr(b, "stage", None) is not None
                                                             for b in design.bodies):
        rep["placement_violations"] = len(loop.illegal(design))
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
        mark("plane_audit")
    # ---- end finish hook
    if a.metrics and "metrics" not in rep:
        from .grounds import metrics
        rep["metrics"] = metrics.measure(io.load(a.board, modules=modules, optimization=a.optimization), a.out, judge=j)
        mark("metrics")
    if stage_rep is not None and stages.stage_bodies(design):
        # The bridge and power pass can both replace copper after the first judge.
        stage_rep["final"] = dict(status="provisional")
        if not a.no_judge:
            try:
                stage_rep["final"] = stages.final_audit(design, a.out)
            except Exception as exc:
                stage_rep["final"] = dict(status="unverified", error=f"{type(exc).__name__}: {exc}")
        mark("stage_audit")
    # Read the delivered refill only after bridge, power and final stage audits.
    from haslam.intent.facts import sidecar
    from haslam.stage.operating_limits import run as operating_limits
    rep["operating_limits"] = operating_limits(a.out, intent=sidecar(a.board), host=rep,
                                               request=a.operating_request)
    print("[elastic.operating_limits] " + json.dumps(rep["operating_limits"]), flush=True)
    if electrical is not None:
        electrical_request.confirm(stage_rep["electrical"], rep, a.out, modules)
    mark("operating_limits")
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


def read_electrical(board):
    """(the board's electrical stage request or None, None) from haslam.stage.electrical_request.read, or (None, the
    error) when the request (knobs.stage.electrical, the intent JSON) cannot be read: the run then goes on with the
    normal host picker and reports the request as invalid."""
    from haslam.stage import electrical_request
    try:
        return electrical_request.read(board), None
    except Exception as e:      # noqa: BLE001 - a malformed request never aborts the run
        error = f"{type(e).__name__}: {e}"
        print(f"stages: electrical request unreadable, using the normal host picker: {error}")
        return None, error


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
    if a.finish == "negotiate+bridge" and not any(mine[1:3] if fanout else mine[1:2]):
        reuse_engine()
        rep["bridge"] = dict(skipped="no opens")
        return j
    t = time.time()
    cands = [dict(name="engine", board=a.out, judge=j, audit=au_e, rank=mine)]
    from haslam.route import electrical, repair
    gate = electrical.Gate(a.board, getattr(design, "power_policy", None))
    seconds = a.bridge_time or getattr(a, "_bridge_s", None) or negotiate.BRIDGE_TIME
    tries = ["full"] if a.finish == "bridge" else ["close"] + (["lastmile"] if getattr(a, "lastmile", False) else []) + ["full"]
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
                                  tag="bridge" if tag == "full" else tag, fanout=fanout)
        out["tries"][tag] = br
        if not br.get("board"):
            continue
        try:
            jb = io.judge(br["board"], design=design)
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
        # meets the specification (opens, and errors only with fanout): the full re-route is not needed;
        # sheet solves are delayed until a candidate could win
        if not any(rk[1:3] if fanout else rk[1:2]) and accepted(cands[-1]):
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


def stage_modules(a, deadline_s=None):
    """(module specs for io.load, stage report or None) from --modules and --stages. deadline_s: the synthesis'
    budget (--stages auto; stages.synth_need when None)."""
    if a.stages in (None, "", "none"):
        return a.modules, None          # exactly as before stages existed
    from . import io as _io
    from . import stages
    mods = list(_io._load_modules(a.modules)) if a.modules else None
    if a.stages == "auto":
        opts = {"portfolio": getattr(a, "stage_portfolio", True)}
        specs, rep = stages.synthesize(a.board, trials=a.stage_trials, seed=a.seed,
                                       use_physics=not a.no_physics, deadline_s=deadline_s, **opts)
        specs, rep["not_held"] = stages.whole_cells(specs, rep)
    else:
        # a synthesized stage file (stage_synth.py's) is compacted as --stages auto does; a hand-made one is taken as is
        specs = [stages.compact(m) if m.get("ext") == stages.EXT else m for m in stages.load_specs(a.stages)]
        rep = dict(file=a.stages, synth_seconds=sum(m.get("seconds") or 0 for m in specs) or None)
    if not specs:
        return mods, rep
    return (mods or []) + specs, rep


if __name__ == "__main__":
    sys.exit(main())
