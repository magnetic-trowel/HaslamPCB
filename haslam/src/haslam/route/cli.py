# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Command line of the KiCad -> Freerouting -> KiCad bridge.

    python -m haslam.route.cli route INPUT OUTPUT [--seed N] [--time S] [--workdir DIR] [--keep]
                                               [--no-repair] [--fanout | --fanout-first] [--no-thermal]
                                               [--passes N] [--rounds N|auto] [--router-share F|auto]
                                               [--planes cost|keep|strict|allow] [--pad-shapes kicad|outside]
                                               [--[no-]last-mile] [--[no-]blocked] [--[no-]finish] [--report FILE]
    python -m haslam.route.cli lastmile INPUT BOARD OUTPUT [--seed N] [--time S] [--workdir DIR] [--keep]
                                               [--set KEY=VALUE] [--report FILE]
    python -m haslam.route.cli clear INPUT BOARD OUTPUT [--time S] [--set KEY=VALUE] [--report FILE]
    python -m haslam.route.cli finish INPUT BOARD OUTPUT [--time S] [--parts tails,taut,power] [--input-drc FILE]
                                               [--set KEY=VALUE] [--report FILE]

INPUT is a .kicad_pcb with its project files (.kicad_pro, .kicad_dru) beside it; OUTPUT is
written as soon as a routed board exists (haslambench scores only the board). The JSON report
goes to the last line of stdout and to --report FILE. As a haslambench method or probe:

    haslambench run --adapter haslam-fr --kinds route \\
      --command "<venv>/bin/python -m haslam.route.cli route {input} {output} --seed {attempt} --time {timeout}"

When connections stay open, the report's "blocked" section says why, per connection: congestion
(a path exists without our other copper), the input's own copper, or the board rule that makes
it impossible, with the value required and the value available, where, and the rule's source
(.kicad_pro net class or board setup, .kicad_dru rule, footprint, rule area) or the haslam default
and its override (HASLAM_<NAME> text variable, --set: haslam.settings, checked, and reported where it overrides
a KiCad value). The router never relaxes a rule itself;
"blocked" is for the caller to decide (change the rule, move a part, or accept). The same
lines go to the log as "blocked: ...". `python -m haslam.route.blocked ROUTED INPUT` runs the
diagnosis alone on any routed board.

`lastmile` is the post-route stage alone (bridge.last_mile_only): BOARD, routed from the task
INPUT, gets the last mile with INPUT's rules; OUTPUT is BOARD or a round KiCad's DRC finds better.

`route` ends with stage 7, finish (haslam.route.finish), when time is left (on by default; --no-finish
turns it off). Routing gets its time first: finish runs on what the repair rounds and the last mile
leave, and a `finish_part_skipped` hazard says when that was too little. In a restart portfolio's
attempts (HASLAM_FINISH_KEPT=1, set by tools/haslamres/restart.py --finish and haslam.route.portfolio) it is
deferred: the wrapper finishes the board it keeps, once.

`finish` is stage 7 alone (haslam.route.finish): BOARD gets rule D tails, taut arcs and power copper
behind one journaled KiCad DRC gate with INPUT's rules; OUTPUT is never worse than BOARD, and the
command never runs past --time (finish.safety_margin). --set takes finish options (zone_above_a,
drc_budget, ...); --input-drc a DRC report of BOARD to reuse.

The report ends with "hazards" and "hazard_summary" (haslam.hazards): among them a recheck of
OUTPUT with the safety checks forced on whatever the project's severities say (--recheck,
haslam.board_hazards). Exit status: 0 when a routed board was written, 2 otherwise; with --fail-on block|warn,
4 instead of 0 when the report's hazards hold one at that severity.
"""
from haslam.budget import start_run as _start_run
from haslam.budget import now as clock_now
import argparse
import json
import os
import sys
import time


# the router keeps its own budget (--time); the recheck may run this much past it (a haslambench
# --command method gets the attempt's timeout as --time, and the board is written by then)
RECHECK_GRACE_S = 0.0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="haslam.route.cli")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("route", help="route a board through Freerouting with KiCad's rules")
    r.add_argument("input")
    r.add_argument("output")
    r.add_argument("--seed", type=int, default=0, help="0: KiCad's item order; others: a permuted order")
    r.add_argument("--time", type=float, default=600.0, help="total budget in seconds")
    r.add_argument("--workdir", help="keep intermediate files here (DSN, SES, DRC reports)")
    r.add_argument("--keep", action="store_true", help="keep the temporary work directory")
    r.add_argument("--no-repair", action="store_true")
    r.add_argument("--fanout", action="store_true", help="enable Freerouting's fanout pre-pass (narrows tracks)")
    r.add_argument("--fanout-first", action="store_true",
                   help="fanout for the first route only; repair rounds re-route without it")
    r.add_argument("--no-thermal", action="store_true", help="no thermal-spoke corridors in the repair loop")
    r.add_argument("--thermal-all", action="store_true", help="spoke corridors for every thermal pad up front")
    r.add_argument("--passes", type=int, default=0)
    r.add_argument("--rounds", default="5",
                   help="repair rounds at most, or 'auto' (until two rounds in a row are not better, or the time)")
    r.add_argument("--router-share", default="0.6",
                   help="share of the budget for the first routing, or 'auto' (0.6 up to 1,500 s, then all but"
                        " 600 s: the router stops by itself and the repair rounds get the rest)")
    r.add_argument("--planes", default="cost", choices=("cost", "keep", "strict", "allow"),
                   help="inner plane layers: traces there cost plane_cost x (cost), none (strict), none unless a repair"
                        " round has open connections (keep), or KiCad's layer types (allow)")
    r.add_argument("--pad-shapes", default="kicad", choices=("kicad", "outside"),
                   help="pin polygons in the DSN: KiCad's (arc chords inside the pad) or ones that contain the pad")
    r.add_argument("--last-mile", action=argparse.BooleanOptionalAction, default=True,
                   help="after the repair rounds, join what is still open with the grid router "
                        "(haslam.route.lastmile; default on, --no-last-mile turns it off)")
    r.add_argument("--blocked", action=argparse.BooleanOptionalAction, default=True,
                   help="at the end, diagnose the connections still open: the report's \"blocked\" names the "
                        "board rule (or haslam default) that makes each impossible (haslam.route.blocked)")
    r.add_argument("--finish", action=argparse.BooleanOptionalAction, default=None,
                   help="at the end, when time is left: the finish stage (rule D tails, taut arcs, power copper, "
                        "one journaled DRC gate; haslam.route.finish). Default on; off (deferred) in a restart "
                        "portfolio's attempts (HASLAM_FINISH_KEPT=1), whose wrapper finishes the kept board once; "
                        "--no-finish turns it off")
    r.add_argument("--neckdown", action=argparse.BooleanOptionalAction, default=False,
                   help="Freerouting's neck-down at pins, floored at the board's legal minimum width")
    r.add_argument("--set", action="append", default=[], metavar="KEY=VALUE",
                   help="override one of haslam's own defaults (e.g. ignored_clearance_floor=0.08); a "
                        "HASLAM_<KEY> text variable in the KiCad project overrides this in turn")
    r.add_argument("--report")
    from haslam.board_hazards import add_arguments as recheck_args
    recheck_args(r)
    m = sub.add_parser("lastmile", help="the last mile alone on a routed board (with the task input's rules)")
    m.add_argument("input")
    m.add_argument("board")
    m.add_argument("output")
    m.add_argument("--seed", type=int, default=0)
    m.add_argument("--time", type=float, default=120.0)
    m.add_argument("--workdir")
    m.add_argument("--keep", action="store_true")
    m.add_argument("--set", action="append", default=[], metavar="KEY=VALUE")
    m.add_argument("--report")
    recheck_args(m)
    c = sub.add_parser("clear", help="clear the hot loops' returns of foreign copper on a routed board "
                                     "(haslam.route.hotloop.clear, design D)")
    c.add_argument("input")
    c.add_argument("board")
    c.add_argument("output")
    c.add_argument("--time", type=float, default=600.0)
    c.add_argument("--workdir")
    c.add_argument("--set", action="append", default=[], metavar="KEY=VALUE")
    c.add_argument("--report")
    recheck_args(c)
    f = sub.add_parser("finish", help="the finish stage alone on a routed board (with the task input's rules)")
    f.add_argument("input")
    f.add_argument("board")
    f.add_argument("output")
    f.add_argument("--time", type=float, default=600.0)
    f.add_argument("--parts", default="tails,taut,power", help="comma list of tails, taut, power, trim, balance, return_vias")
    f.add_argument("--input-drc", help="KiCad DRC JSON of BOARD with INPUT's rules (the gate reuses it)")
    f.add_argument("--drc-s", type=float, help="seconds one DRC of BOARD takes (for the estimates)")
    f.add_argument("--workdir")
    f.add_argument("--set", action="append", default=[], metavar="KEY=VALUE")
    f.add_argument("--report")
    recheck_args(f)
    a = ap.parse_args(argv)
    if getattr(a, "time", None):
        _start_run(float(a.time))
    from haslam.route import bridge
    if a.cmd == "finish":
        from haslam.route import finish

        def run_finish(opts):
            rep = finish.run(a.board, a.output, project=a.input, opts=opts, workdir=a.workdir, time_s=a.time,
                             base_report=a.input_drc or None, drc_s=a.drc_s)
            rep["status"] = "finished"
            return rep
        return _finish(a, run_finish, dict(parts=tuple(p for p in a.parts.split(",") if p)))
    if a.cmd == "clear":
        def run_clear(opts):
            import tempfile
            from haslam import proc
            from haslam.route import hotloop
            from pathlib import Path
            proc.publish(a.board, a.output)
            wd = Path(a.workdir or tempfile.mkdtemp(prefix="haslam-clear-", dir=str(Path(a.output).parent)))
            rep = hotloop.clear(a.input, a.output, wd, opts=dict(opts, hotloop_clear=1),
                                deadline=clock_now() + a.time - 10)
            rep["status"] = "finished"
            return rep
        return _finish(a, run_clear, {})
    if a.cmd == "lastmile":
        return _finish(a, lambda opts: bridge.last_mile_only(a.input, a.board, a.output, time_s=a.time, seed=a.seed,
                                                             workdir=a.workdir, opts=opts),
                       dict(keep=a.keep))
    opts = dict(repair=not a.no_repair, fanout=True if a.fanout else ("first" if a.fanout_first else False),
                thermal_repair=not a.no_thermal,
                passes=a.passes, rounds=a.rounds if a.rounds == "auto" else int(a.rounds), keep=a.keep,
                planes=a.planes, pad_shapes=a.pad_shapes,
                router_share=a.router_share if a.router_share == "auto" else float(a.router_share),
                last_mile=a.last_mile, neckdown=a.neckdown, blocked=a.blocked, finish=finish_default(a.finish))
    if a.finish is None and not opts["finish"]:
        opts["finish_deferred"] = True
    if a.thermal_all:
        opts["thermal_pads"] = "all"
    def run_route(o):
        # the early feasibility check (haslam.feasibility): a board that cannot be built under its own rules is not
        # routed; nothing moves in a routing task
        from haslam.feasibility import gate
        stop, feas = gate(a.input, a.output, movable="none",
                          log=lambda m: print(f"[haslam.route] {m}", file=sys.stderr, flush=True))
        if stop is not None:
            return stop
        rep = bridge.route(a.input, a.output, seed=a.seed, time_s=a.time, workdir=a.workdir, opts=o)
        rep["feasibility"] = feas
        return rep
    return _finish(a, run_route, opts)


def finish_default(flag):
    """--finish / --no-finish as given; unset: on, except in a restart portfolio's attempt
    (HASLAM_FINISH_KEPT=1: the wrapper runs finish once on the board it keeps)."""
    if flag is not None:
        return bool(flag)
    return os.environ.get("HASLAM_FINISH_KEPT") != "1"


def _finish(a, run, opts):
    t0 = clock_now()
    # --set: the run's settings (haslam.settings), checked against the modules that declare them and read by each of
    # them whatever options dict reaches it; a key no module declares is an error, not a silent no-op
    from haslam import settings as S
    try:
        S.use(a.set)
    except S.SettingError as e:
        rep = dict(status="error", error=str(e))
        print(json.dumps(rep), flush=True)
        if a.report:
            with open(a.report, "w") as f:
                f.write(json.dumps(rep) + "\n")
        return 2
    try:
        rep = run(opts)
    except Exception as e:  # report and fail cleanly; haslambench records the log
        import traceback
        traceback.print_exc()
        rep = dict(status="error", error=f"{type(e).__name__}: {e}")
    # what the run did over KiCad's own values because a setting said so (haslam.settings.notice)
    rep.setdefault("hazards", []).extend(S.notices())
    from haslam.board_hazards import finish
    finish(rep, a.output, a.input, kind="route", mode=a.recheck, deadline=t0 + float(a.time) + RECHECK_GRACE_S,
           log=lambda m: print(f"[haslam.route] {m}", file=sys.stderr, flush=True))
    from haslam.budget import clock
    rep["budget"] = clock().report()   # the counted-work ledger in both modes (a record: restart.py keeps it per attempt)
    text = json.dumps(rep, default=str)
    if a.report:
        with open(a.report, "w") as f:
            f.write(text + "\n")
    print(text, flush=True)
    from haslam.board_hazards import exit_status
    return exit_status(rep, a, 0 if rep.get("status") in ("routed", "repaired", "finished") else 2)


if __name__ == "__main__":
    sys.exit(main())
