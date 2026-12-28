# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Command line of the joint placement and routing loop.

    python -m haslam.joint.cli run INPUT OUTPUT [--time S] [--seed N] [--max-iters N]
                                [--no-modules] [--no-physics] [--start PLACED]
                                [--workdir DIR] [--keep] [--report FILE] [--set KEY=VALUE ...]
                                [--physics-fidelity fast|exact|multi] [--physics-k K]
                                [--route-parallel P]

INPUT is a place task's board (.kicad_pcb with its project files beside it); OUTPUT is the
input with every unlocked footprint placed and the board routed. The JSON report (per
iteration: unrouted, DRC errors, physics, window, accepted) is the last line of stdout and
goes to --report FILE; progress goes to stderr. As a haslambench method:

    haslambench run --kinds joint --adapter haslam-joint \\
      --command "<venv>/bin/python -m haslam.joint.cli run {input} {output} --seed {attempt} --time {timeout}"

`--max-iters 0 --no-modules` is the staged baseline (haslam place, then the bridge, then the finishing stage in the
time left; `--no-finish` stops after the bridge, as the staged baseline did before budget-alloc-a2);
the run makes several independent starts, each with its own --time, and delivers the best finished board
(haslam.joint.starts; the report's "starts"); `--set starts=1` makes one;
`--start PLACED` starts from a placed board instead of running the placer.
`--physics-fidelity exact` makes the routed physics (recheck, board_physics, and so the
accept rule's module values) PEEC (haslam.physics.exact); `multi` uses closed forms to search
and PEEC on each decision's top K and on finished boards; the default `fast` changes nothing.
The report ends with "hazards" and "hazard_summary" (haslam.hazards), including a recheck of
OUTPUT with the safety checks forced on (--recheck, haslam.board_hazards). Exit status: 0 when
an output was written, 2 otherwise. The report's status: "ok"; "partial"
when a stage raised after OUTPUT was written (the iterations so far, `output_exists`, `error`);
"error" (nothing written, or a --set key haslam.settings refuses: unknown, ambiguous or of the wrong
type); "no_output". --set KEY=VALUE: a setting of the run (haslam.settings: `limits.KEY` or a bare limit,
`bridge.KEY`, `loop.KEY`, `stages.KEY`, ...), read by every module that owns it; where it overrides a KiCad
value (a project HASLAM_* variable, a net class width) the report says so (setting_overrides_kicad_*).
"""
from __future__ import annotations

from haslam.budget import start_run as _start_run
from haslam.budget import now as clock_now
import argparse
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path


def _log(msg):
    print(f"[haslam.joint {time.strftime('%H:%M:%S')}] {msg}", file=sys.stderr, flush=True)


def run(a):
    from .loop import JointLoop
    from .stages import HaslamStages
    out = Path(a.output).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    own = a.workdir is None
    wd = Path(a.workdir) if a.workdir else Path(tempfile.mkdtemp(prefix="haslam-joint-", dir=out.parent))
    # --set: the run's settings (haslam.settings), checked against the modules that declare them (the loop, the stages,
    # the limits, bridge, finish, ...) and read by each of them, whichever options dict reaches it
    from haslam import settings as S
    opts = {}
    try:
        S.use(a.set)
    except S.SettingError as e:
        # a typo would otherwise be ignored silently and the run would not be what was asked
        rep = dict(status="error", error=str(e))
        text = json.dumps(rep)
        if a.report:
            Path(a.report).write_text(text + "\n")
        print(text, flush=True)
        return 2
    # the early feasibility check (haslam.feasibility, seconds): a board that cannot be built under its own rules is
    # not placed or routed; the findings, with the relaxations that remove them, are the report
    from haslam.feasibility import gate
    stop, feas = gate(a.input, out, movable="unlocked", log=_log)
    if stop is not None:
        return _stopped(a, stop, wd if own else None)
    stage_menu = None
    q = {k.rsplit(".", 1)[-1]: v for k, v in S.current().items()}
    if q.get("stage_modules") == "auto":
        # the stage-module menu built here (haslam.stage.menu) with a budget of its own (menu.need_s, fitted on searches
        # that ran to their end): the run's stages keep their whole --time, so the run's total is the menu's time
        # plus --time, and the run's wall limits start after the menu (main)
        from haslam import budget as B
        from haslam.stage import menu as SM
        root, stage_menu = SM.build(a.input, wd / "stage_menu", seed=int(q.get("stage_menu_seed") or 0),
                                    trials=int(q.get("stage_menu_trials") or 16), budget_s=SM.need_s(a.input), log=_log)
        S.use([f"stage_modules={root}"])
        if a.time:
            _start_run(_run_budget(a), after_s=B.clock().wall())
    sopts = dict(opts, keep=a.keep, no_physics=a.no_physics, no_modules=a.no_modules, budget_s=a.time)
    sopts.setdefault("route_parallel", a.route_parallel)
    # The finishing stage runs in the staged baseline too (--max-iters 0): without it the run stopped after the first
    # route at a median 0.57 of its budget (control-w48, 280 runs), and of the stages measured with more budget
    # (budget-alloc-a2, 77 boards x 2 seeds against the run without it) the finish bought the most per CPU-hour:
    # -0.85 open connections per run [-1.24, -0.49] for +0.05 CPU-h, against -1.20 for +0.13 from twice the budget.
    lopts = dict(opts, max_iters=a.max_iters, modules=not a.no_modules)
    lopts.setdefault("finish", not a.no_finish)
    lopts = S.merge("loop", {}, lopts)        # what the loop will read (a --set finish=... included)
    # The first route keeps the bridge's last mile (on since c9c49d6), loop or not. It used to be off
    # when a finishing stage followed, to leave time for windows; loop-window-bench (J14, 69 boards,
    # natural budget) found it on gives 7 % fewer open connections (36 boards fewer, 23 more,
    # p 0.020) at the same CPU: windows start from a board with fewer opens. --set first_last_mile=0
    # restores the old behaviour.
    if lopts["finish"]:
        # the bridge's "blocked" diagnosis is for the final board (loop: rep["final"]["blocked"])
        sopts.setdefault("first_blocked", False)
    rep = dict(status="error")
    t0 = clock_now()
    pre = _mtime(out)
    loop = stages = None
    fallback = None
    from .stages import DeliverDefault
    try:
        stages = HaslamStages(a.input, wd, opts=sopts, log=_log)
        loop = JointLoop(stages, opts={k: v for k, v in lopts.items() if k in _loop_keys()}, log=_log)
        rep = loop.run(out, time_s=a.time, seed=a.seed, start=a.start)
        rep["status"] = "ok" if out.exists() else "no_output"
        if getattr(stages, "stage_report", None):
            # the M3 stage report at the report's top level (tools/research/power/m3_compare.py --stage-report reads
            # stage.summary: held and dropped cells); it is also in the placement's info
            rep["stage"] = stages.stage_report
        if out.exists():
            _relations(rep, stages, out)
        from haslam.route.constraints import setting
        if out.exists() and int(setting("connector_edge", a.input, opts)) >= 1:
            _edge_hazards(rep, a.input, out)
        if out.exists():
            _antenna_hazards(rep, a.input, out)
    except DeliverDefault as e:
        fallback = dict(why=e.why, stage=e.stage_report)
        rep = dict(status="error")
    except Exception as e:
        import traceback
        traceback.print_exc()
        # a board already written (the loop saves its incumbent as it goes) is a result: report
        # "partial" with the iterations so far, not a bare error
        written = out.exists() and _mtime(out) != pre
        rep = dict(getattr(loop, "rep", None) or {})
        rep.update(status="partial" if written else "error", error=f"{type(e).__name__}: {e}",
                   output_exists=written)
    finally:
        rep["physics_fidelity"] = dict(mode=a.physics_fidelity, k=a.physics_k)
        rep["feasibility"] = feas
        if hasattr(stages, "place_hazards"):
            # errors of locked parts only, left out of legality (haslam.place.pipeline.locked_input_errors)
            rep.setdefault("hazards", []).extend(stages.place_hazards())
        if hasattr(stages, "writer_hazards"):
            # KiCad's writer checks of every pose write (haslam.board.pcbnew_io.write_hazards)
            rep.setdefault("hazards", []).extend(stages.writer_hazards())
        if own and not a.keep:
            shutil.rmtree(wd, ignore_errors=True)
        else:
            rep["workdir"] = str(wd)
    stage = fallback["stage"] if fallback else rep.get("stage")
    if stage is not None and stage_menu is not None:
        stage["menu"] = stage_menu
    if stage is not None:
        # M3: a stage run is never delivered worse than the default flow where that can be known. No stage held: the
        # default flow's own result. A held board KiCad does not find clean
        # (any unconnected item or error, on whatever net: an open net the default flow routes is the hold's
        # failure): the default flow is run too and delivered if KiCad finds it cleaner.
        held_chk = ((rep.get("finish") or {}).get("stage_check") or {}) if not fallback else None
        dirty = held_chk is not None and (held_chk.get("unconnected") or held_chk.get("errors") or held_chk.get("error"))
        if fallback or dirty:
            alt = _default_flow(a, out, wd)
            take = bool(fallback)
            if alt.get("ok") and not fallback:
                take = cleaner(alt["check"], held_chk)
            stage["default_flow"] = dict(why=(fallback or {}).get("why") or "the held board is not clean",
                                         held_check=held_chk, default_check=alt.get("check"), error=alt.get("error"),
                                         delivered="default flow" if take and alt.get("ok") else "held")
            # Replacing the report with the cleaner fallback must not erase
            # evidence that the specialist's host router ran out of time.
            if rep.get("iterations"):
                initial = rep["iterations"][0]
                stage["default_flow"]["held_initial"] = dict(
                    place_s=initial.get("place_s"), route=(initial.get("stages") or {}).get("route"))
            if take and alt.get("ok"):
                shutil.copy2(alt["output"], out)
                sm = dict(stage.get("summary") or {})
                if sm.get("held"):
                    sm["not_held"] = dict(sm.get("not_held") or {}, **{
                        c: dict(why=["held, but the default flow's board is cleaner"]) for c in (sm.get("chosen") or {})})
                sm.update(held=0, delivered="default flow")
                stage["summary"] = sm
                rep = dict(alt["report"], stage=stage)
                _log(f"stage: {stage['default_flow']['why']}: the default flow's own result is delivered")
            elif fallback:
                rep.update(status="error", error=f"stage fallback: the default flow did not run: {alt.get('error')}", stage=stage)
            if alt.get("ok"):
                Path(alt["output"]).unlink(missing_ok=True)
    # what the run did over KiCad's own values because a setting said so (haslam.settings.notice)
    rep.setdefault("hazards", []).extend(S.notices())
    if out.exists() and rep.get("status") in ("ok", "partial"):
        # last, on the delivered board: silkscreen artwork into the room parts and copper leave (nothing else moves)
        from haslam.board import drawings
        rel = getattr(stages, "relations", None)
        drawings.finish(rep, out, a.input, placed=rel.named() if rel is not None else (), log=_log)
        _recount(rep, out, a.input)
    from haslam.board_hazards import finish
    finish(rep, str(out), a.input, kind="joint", mode=a.recheck, deadline=t0 + float(a.time), log=_log)
    from haslam.budget import clock
    rep["budget"] = clock().report()   # the counted-work ledger in both modes (a record: restart.py keeps it per attempt)
    text = json.dumps(rep, default=str)
    if a.report:
        Path(a.report).write_text(text + "\n")
    print(text, flush=True)
    return 0 if rep.get("status") in ("ok", "partial") else 2


def _recount(rep, out, input_path):
    """The final card's errors counted again on the board with its artwork settled. The loop judged it before: where the
    board makes silkscreen findings errors, what artwork of the input lay on then is still in the count, and starts are
    compared by it (haslam.joint.starts). Only a card with such errors on a board whose artwork moved is judged again; a
    failed check leaves it as it was."""
    f, d = rep.get("final"), rep.get("drawings") or {}
    if not isinstance(f, dict) or not any(k.startswith("silk_") for k in f.get("errors_by_type") or {}) \
            or not (d.get("placed") or d.get("crowded")):
        return
    from haslam.route import drc as D

    from .starts import _drc
    try:
        with tempfile.TemporaryDirectory(prefix="haslam-recount-", dir=Path(out).parent) as t:
            s = D.summary(_drc(out, input_path, Path(t) / "drc"))
    except Exception as e:  # noqa: BLE001 - the loop's own count stands
        _log(f"drawings: errors not counted again ({type(e).__name__}: {e})")
        return
    if s["errors"] != f.get("errors"):
        _log(f"drawings: {f.get('errors')} -> {s['errors']} errors with the artwork settled")
    f.update(errors=s["errors"], errors_by_type=s["by_type"])


def _stopped(a, rep, wd=None):
    """Write the report of a run the feasibility check stopped (haslam.feasibility.gate); exit 2 (no output)."""
    if wd is not None:
        shutil.rmtree(wd, ignore_errors=True)
    from haslam.hazards import finalize
    rep = finalize(rep)
    from haslam.budget import clock
    rep["budget"] = clock().report()
    text = json.dumps(rep, default=str)
    if a.report:
        Path(a.report).write_text(text + "\n")
    print(text, flush=True)
    return 2


def _default_flow(a, out, wd):
    """This run again as the default flow: the same command without any stage or pull setting, in a process of its own
    (its own full budget, its own work directory), written beside the output. dict(ok, output, report, check: KiCad's
    verdict on it as on a stage run's delivered board, error). The default flow is deterministic, so this is the board
    the run would have delivered had no stage setting been given."""
    import subprocess
    import sys
    # A previous interrupted run or a user's board can occupy the old
    # deterministic sibling paths. Never read, replace or unlink those files.
    from uuid import uuid4
    stem = out.stem + ".default-" + uuid4().hex
    alt_out = out.with_name(stem + out.suffix)
    alt_rep = out.with_name(stem + ".report.json")
    alt_wd = Path(wd) / "default_flow"
    args = default_argv(list(getattr(a, "argv", None) or []), a.output, alt_out, alt_rep, alt_wd)
    if args is None:
        return dict(ok=False, error="the output path was not found among the run's arguments")
    try:
        # the settings reach a child through the environment too (haslam.settings.use): the stage ones are left out
        import os
        from haslam import settings as S
        env = dict(os.environ)
        env[S.ENV] = json.dumps(default_settings(S.current()), sort_keys=True)
        from .starts import CHILD
        env[CHILD] = "1"            # one start: the flow this run fell back from had one
        r = subprocess.run([sys.executable, "-m", "haslam.joint.cli", *args], capture_output=True, text=True, env=env)
        if r.returncode:
            raise RuntimeError(f"default flow exited {r.returncode}: {(r.stderr or '')[-300:]}")
        rep = json.loads(alt_rep.read_text())
    except Exception as e:  # noqa: BLE001 - reported by the caller
        alt_out.unlink(missing_ok=True)
        return dict(ok=False, error=f"{type(e).__name__}: {e}")
    finally:
        alt_rep.unlink(missing_ok=True)
    if not alt_out.exists():
        return dict(ok=False, error=f"no output (exit {r.returncode}): {(r.stderr or '')[-300:]}", report=rep)
    chk = kicad_check(alt_out, a.input, alt_wd / "check")
    if chk.get("error") and isinstance(rep.get("final"), dict) and rep["final"].get("unconnected") is not None:
        # this process is past its own wall deadline by the time the default flow's process ends (a DRC then gets
        # 0.01 s and fails); a failed check counted as the worst board and delivered an unclean held board by default.
        # The default flow's own run judged its board with KiCad: its final counts stand in
        fin = rep["final"]
        chk = dict(unconnected=fin.get("unconnected"), errors=fin.get("errors"),
                   errors_by_type=fin.get("errors_by_type") or {}, source="the default flow's own final check",
                   check_error=chk["error"])
    return dict(ok=True, output=str(alt_out), report=rep, check=chk)


def default_settings(run):
    """The run's --set overrides ({qualified key: value}) as the default flow's: every stage_ option and power_pull
    left out (default_argv does the same to the arguments; haslam.settings passes them to children by environment)."""
    return {k: v for k, v in run.items()
            if not (k.rsplit(".", 1)[-1].startswith("stage_") or k.rsplit(".", 1)[-1] == "power_pull")}


def default_argv(argv, output, alt_out, alt_rep, alt_wd):
    """The run's own arguments as the default flow's: every --set of a stage_ option or of power_pull left out, the
    output, report and work directory replaced. None when `output` is not among them."""
    args, i, seen_out = [], 0, False
    while i < len(argv):
        t = argv[i]
        if t.startswith("--set=") or (t == "--set" and i + 1 < len(argv)):
            # Match default_settings for qualified keys as well. Otherwise an
            # unclean stage recursively launches itself as its own control.
            n = 2 if t == "--set" else 1
            item = argv[i+1] if n==2 else t[len("--set="):]
            key = item.split("=",1)[0].strip()
            if default_settings({key:True}):
                args.extend(argv[i:i+n])
            i += n
            continue
        if t.startswith(("--report=", "--workdir=")):
            i += 1
            continue
        if t in ("--report", "--workdir") and i + 1 < len(argv):
            i += 2
            continue
        if t == "--keep":
            i += 1
            continue
        if not seen_out and t == output:
            args.append(str(alt_out))
            seen_out = True
        else:
            args.append(t)
        i += 1
    if not seen_out:
        return None
    return args + ["--report", str(alt_rep), "--workdir", str(alt_wd), "--keep"]


def cleaner(default_check, held_check):
    """Whether KiCad finds the default flow's board cleaner than the held one: fewer unconnected items, then fewer
    errors (a check that failed counts as the worst)."""
    key = lambda c: (c.get("unconnected", 1 << 30), c.get("errors", 1 << 30)) if not c.get("error") else (1 << 30, 1 << 30)
    return key(default_check or {"error": "none"}) < key(held_check or {"error": "none"})


def kicad_check(board, input_path, workdir):
    """KiCad's verdict on a board as the benchmark judges it (kicad-cli DRC with zone refill, the input's project rules
    beside a copy): dict(unconnected, errors, errors_by_type), or dict(error)."""
    from haslam.route import drc as D
    from .stages import _project
    d = Path(workdir)
    d.mkdir(parents=True, exist_ok=True)
    b = d / "delivered.kicad_pcb"
    shutil.copy2(board, b)
    _project(input_path, b)
    try:
        rep = D.run(str(b), str(d / "drc.json"), cache=False)
    except Exception as e:  # noqa: BLE001 - a check: reported
        return dict(error=f"{type(e).__name__}: {e}")
    errs = {}
    for v in rep.get("violations") or []:
        if v.get("severity") == "error":
            errs[v["type"]] = errs.get(v["type"], 0) + 1
    return dict(unconnected=len(rep.get("unconnected_items") or []), errors=sum(errs.values()), errors_by_type=errs)


def _relations(rep, stages, out):
    """The intent's relations measured on the written board, as `haslam place` reports them (F24): the
    report's "relations" (rows, summary, conflicts), their hazards, and one log line."""
    if getattr(stages, "relations_error", None):
        rep.setdefault("hazards", []).append(dict(
            code="relation_check_failed", severity="warn", category="data",
            message=f"the board's intent file relations were not applied: {stages.relations_error}",
            objects=[], fix="fix the names in the intent file (the message lists what exists)"))
    try:
        st = stages.relations_status(out)
    except Exception as e:      # noqa: BLE001 - a report section; never lose the board
        rep.setdefault("hazards", []).append(dict(
            code="relation_check_failed", severity="warn", category="data",
            message=f"the relations could not be measured on the written board ({type(e).__name__}: {e})",
            objects=[], fix="report it; the board itself is written"))
        return
    if st is None:
        return
    rep.setdefault("hazards", []).extend(st.pop("hazards"))
    rep["relations"] = st
    sm = st["summary"]
    _log(f"relations: {sm['met']} of {sm['n']} met; unmet {sm['unmet'][:8]}; conflicts {sm['conflicts'][:8]}")


def _mtime(p):
    try:
        return Path(p).stat().st_mtime_ns
    except OSError:
        return None


def _edge_hazards(rep, input_path, out):
    """connector_off_edge for each user-facing connector the run moved off the board edge
    (haslam.place.edge_check; parts locked in the input are the user's and not judged)."""
    try:
        from haslam.board.kicad_file import load
        from haslam.place import edge_check
        moved = {fp.uuid for fp in load(input_path).footprints if not fp.locked}
        hz = edge_check.hazards(load(out), moved=moved)
    except Exception as e:      # noqa: BLE001 - a check must not cost the result
        hz = [dict(code="edge_check_failed", severity="info", category="data",
                   message=f"the connector edge check failed ({type(e).__name__}: {e})", objects=[])]
    if hz:
        rep.setdefault("hazards", []).extend(hz)


def _antenna_hazards(rep, input_path, out):
    """antenna_space_changed for each part carrying an antenna whose free space the run filled with parts the
    input kept out of it (haslam.place.antenna): the antenna must be re-simulated in openEMS."""
    try:
        from haslam.board.kicad_file import load
        from haslam.place import antenna
        res = load(out)
        poses = {fp.uuid: (fp.x, fp.y, fp.rot, fp.side) for fp in res.footprints}
        hz = antenna.hazards(load(input_path), poses)
    except Exception as e:      # noqa: BLE001 - a check must not cost the result
        hz = [dict(code="antenna_check_failed", severity="info", category="data",
                   message=f"the antenna free-space check failed ({type(e).__name__}: {e})", objects=[])]
    if hz:
        rep.setdefault("hazards", []).extend(hz)


def _loop_keys():
    from .loop import DEFAULTS
    return set(DEFAULTS) | {"modules"}


def _run_budget(a):
    """The run's budget for its wall limits (haslam.budget.start_run): --time, plus the kept board's power-copper
    pass's own need when it runs (loop final_power_copper; stages.power_copper_need), and that of its power-alone
    retry, the second router's (second_router), the
    two tries of heavy copper first (final_heavy_first, run only on a board with burnt tracks) and the link repair's
    (final_link_repair), which come after the loop's --time and are not taken from it."""
    from haslam import settings as S
    from .loop import DEFAULTS
    t = float(a.time)
    # read the loop's setting with --set applied, then put the run's settings back: run() calls this after the
    # stage menu replaced stage_modules=auto by the menu's folder, which re-applying --set would undo
    before = os.environ.get(S.ENV)
    try:
        S.use(a.set)
        o = S.merge("loop", DEFAULTS, {})
        on, links = o.get("final_power_copper"), o.get("final_link_repair")
    except S.SettingError:
        return t                    # run() reports the bad key
    finally:
        if before is None:
            os.environ.pop(S.ENV, None)
        else:
            os.environ[S.ENV] = before
    from haslam.route.link_repair import need as link_repair_need

    from .stages import power_copper_need
    try:
        if o.get("second_router"):      # the first route's budget again (loop.py)
            t += float(o["route_share"]) * float(a.time)
        if o.get("final_heavy_first"):  # the first route's budget and the power copper for each of two tries (loop.py)
            t += 2 * (float(o["route_share"]) * float(a.time) + (power_copper_need(a.input) if on else 0.0))
        if on:      # the copper parts as one candidate, and the power part alone when that one is not kept (loop.py)
            t += power_copper_need(a.input) + power_copper_need(a.input, ["power"])
        if links:
            t += link_repair_need(a.input)
    except OSError:
        return float(a.time)
    return t


def _starts(a):
    """How many starts the run makes (haslam.joint.starts.count); one with a setting run() refuses, so it reports it."""
    from haslam import settings as S
    from . import starts
    before = os.environ.get(S.ENV)
    try:
        S.use(a.set)
        return starts.count(a, S.current()) if a.time else (1, 1)
    except (S.SettingError, TypeError, ValueError):
        return 1, 1
    finally:
        if before is None:
            os.environ.pop(S.ENV, None)
        else:
            os.environ[S.ENV] = before


def _menu_auto(sets):
    """--set stage_modules=auto among `sets` (the menu is built before the run's clock starts)."""
    for kv in sets or ():
        k, _, v = str(kv).partition("=")
        if k.rsplit(".", 1)[-1].strip() == "stage_modules" and v.strip().strip('"\'') == "auto":
            return True
    return False


def main(argv=None):
    ap = argparse.ArgumentParser(prog="haslam.joint.cli", description="joint placement and routing")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="place, route, and repair locally until nothing improves")
    r.add_argument("input")
    r.add_argument("output")
    r.add_argument("--time", type=float, default=900.0, help="wall seconds for everything")
    r.add_argument("--seed", type=int, default=0)
    r.add_argument("--max-iters", type=int, default=None,
                   help="repair iterations at most (default: as many as the time allows; 0: staged pipeline only)")
    r.add_argument("--no-modules", action="store_true", help="no module stage (haslam place, then the bridge)")
    r.add_argument("--no-physics", action="store_true", help="placer without physics terms (ablation)")
    r.add_argument("--route-parallel", type=int, default=1, metavar="P",
                   help="P > 1: the finishing stage is haslam.route.portfolio with P parallel restarts "
                        "(critical_cli --last-mile-soft, then the bridge), and a window left open gets "
                        "2 more differently seeded route_open runs at once (default 1: neither)")
    r.add_argument("--no-finish", action="store_true",
                   help="no finishing stage (the full bridge over the whole board in a reserved share of the time)")
    r.add_argument("--start", help="a placed board to start from instead of running the placer")
    r.add_argument("--workdir")
    r.add_argument("--keep", action="store_true", help="keep the work directory")
    r.add_argument("--report")
    from haslam.board_hazards import add_arguments as recheck_args
    recheck_args(r)
    r.add_argument("--set", action="append", metavar="KEY=VALUE",
                   help="loop or stage option, JSON values (loop.DEFAULTS, stages.STAGE_KEYS, "
                        "haslam.route.constraints.DEFAULTS, bridge.KEY; unknown keys are an error). "
                        "margin is the loop's window margin; replace_margin the re-placement's")
    from haslam.physics import exact as EX
    EX.add_cli_args(r)                      # --physics-fidelity fast | exact | multi, --physics-k
    a = ap.parse_args(argv)
    import sys as _sys
    a.argv = list(argv) if argv is not None else list(_sys.argv[1:])
    n, most = _starts(a)
    if most > 1:
        # each start is this command again, with its own budget; this process only waits, judges and delivers
        from . import starts
        _start_run(float(a.time))
        rep = starts.run(a, n, _log, most)
        text = json.dumps(rep, default=str)
        if a.report:
            Path(a.report).write_text(text + "\n")
        print(text, flush=True)
        return 0 if rep.get("status") in ("ok", "partial") else 2
    if getattr(a, "time", None) and not _menu_auto(a.set):
        _start_run(_run_budget(a))      # with stage_modules=auto: after the menu (run)
    EX.configure(a.physics_fidelity, a.physics_k)
    from haslam.cli import _numba_cache
    _numba_cache()
    # every uuid the run's own writers draw (haslam.route.critical_write.new_uuid) comes from a generator seeded by
    # the input and the run's options, not from the OS: KiCad saves items in uuid order and the stages read them back
    # in file order, so random uuids made the same input and seed give a different board from run to run
    from haslam.route.critical_write import seeded_uuids, uuid_seed
    import hashlib

    def digest(p):
        # a missing file is run()'s to report (a bad --set first, with rc 2 and the error report), not a traceback here
        return hashlib.sha256(Path(p).read_bytes()).hexdigest() if p and Path(p).is_file() else None
    key = uuid_seed("haslam.joint.cli run", digest(a.input), a.seed,
                    a.max_iters, a.no_modules, a.no_physics, a.route_parallel, a.no_finish, a.time, sorted(a.set or []),
                    digest(a.start))
    with seeded_uuids(key):
        return run(a)


if __name__ == "__main__":
    sys.exit(main())
