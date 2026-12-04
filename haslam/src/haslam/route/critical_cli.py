# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Command line of the critical-net router.

    python -m haslam.route.critical_cli route INPUT OUTPUT [--seed N] [--time S] [--no-bridge]
                                     [--rails auto|all|none] [--kinds cell,decap,crystal,chain]
                                     [--guards cell,crystal|none] [--chain-tail] [--rail-light]
                                     [--complete-mm MM] [--island-mm MM] [--no-stitch] [--trim-tol F]
                                     [--soft complete,pad|none] [--skip ID,ID] [--planes cost|keep|strict|allow]
                                     [--pad-shapes kicad|outside] [--last-mile-soft] [--bridge-opt KEY=VALUE]
                                     [--rounds N] [--physics-fidelity fast|exact|multi] [--physics-k K]
                                     [--intent FILE]
                                     [--workdir DIR] [--keep] [--report FILE]
    python -m haslam.route.critical_cli physics BOARD [--brief FILE] [--physics-fidelity fast|exact|multi]

`route` routes the critical copper of INPUT (a placed .kicad_pcb with its project files
beside it), locks it, lets the Freerouting bridge route everything else around it, runs
`--rounds` recheck / re-tweak rounds, and writes OUTPUT = INPUT + routing. The JSON report
is the last line of stdout. As a haslambench method:

    haslambench run --adapter haslam-crit --kinds route \\
      --command "<venv>/bin/python -m haslam.route.critical_cli route {input} {output} --seed {attempt} --time {timeout}"

`physics` prints the routed physics of a finished board's modules (critical_recheck).
`--physics-fidelity` (haslam.physics.exact): exact evaluates every routed loop of the module
stage and the recheck by PEEC; multi searches with the closed forms and re-scores each
decision's fast top `--physics-k` (4) by PEEC, the recheck by PEEC; fast (default) as before.
Both reports end with "hazards" and "hazard_summary" (haslam.hazards); `route` rechecks OUTPUT
with the safety checks forced on (--recheck, haslam.board_hazards), `physics` flags modules over
their allocation (u > 1). Exit status: 0 when an output was written, 2 otherwise.
"""
from haslam.budget import now as clock_now
import argparse
import json
import sys
import time


def _bridge_opts(items):
    """{key: value} from KEY=VALUE strings, numbers as numbers."""
    out = {}
    for it in items or []:
        k, _, v = it.partition("=")
        for cast in (int, float):
            try:
                v = cast(v)
                break
            except ValueError:
                pass
        out[k.strip().replace("-", "_")] = v
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(prog="haslam.route.critical_cli")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("route", help="critical copper, then the bridge, then recheck")
    r.add_argument("input")
    r.add_argument("output")
    r.add_argument("--seed", type=int, default=0)
    r.add_argument("--time", type=float, default=900.0)
    r.add_argument("--no-bridge", action="store_true", help="critical copper only")
    r.add_argument("--rails", default="auto", choices=("auto", "all", "none"))
    r.add_argument("--kinds", default="cell,path,decap,rgroup,crystal,chain")
    r.add_argument("--guards", default="cell,path,crystal",
                   help="modules whose ground plane the bridge must keep other nets off (or 'none')")
    r.add_argument("--chain-tail", action="store_true",
                   help="also route a protection chain's hops after the protector (default: the bridge does)")
    r.add_argument("--rail-light", action="store_true",
                   help="also route rail branches that need only the class width (default: the bridge does)")
    r.add_argument("--complete-mm", type=float, default=None,
                   help="join a rail's own pads within this reach of its critical copper (0: off)")
    r.add_argument("--island-mm", type=float, default=None,
                   help="join a rail's critical-copper islands within this reach (0: off)")
    r.add_argument("--no-stitch", action="store_true", help="no stitching vias for isolated ground-pour pieces")
    r.add_argument("--trim-tol", type=float, default=None,
                   help="narrow loop hops while the loop stays within this fraction of the wide loop (0: off)")
    r.add_argument("--soft", default=None,
                   help="joins written unlocked for Freerouting to keep or rip: complete,pad (or 'none')")
    r.add_argument("--escape-mm", type=float, default=None,
                   help="escape corridors this long out of dense ICs' signal pins (critical copper keeps out)")
    r.add_argument("--dense-ic-pins", type=int, default=None,
                   help="ICs with at least this many pads get no ground-pin vias from the critical stage")
    r.add_argument("--skip", default="", help="comma-separated module id prefixes to leave out (diagnosis)")
    r.add_argument("--rounds", type=int, default=0, help="recheck / re-tweak rounds after the bridge")
    r.add_argument("--planes", default="cost", choices=("cost", "keep", "strict", "allow"),
                   help="the bridge's inner plane layers (haslam.route.bridge DEFAULT_OPTS planes)")
    r.add_argument("--pad-shapes", default="kicad", choices=("kicad", "outside"),
                   help="the bridge's pin polygons (haslam.route.bridge DEFAULT_OPTS pad_shapes)")
    r.add_argument("--last-mile-soft", action="store_true",
                   help="the bridge's last mile may re-lay critical copper when only it blocks a join, kept "
                        "when routed physics holds (the joint loop's rule; critical.soft_critical)")
    r.add_argument("--bridge-opt", action="append", default=[], metavar="KEY=VALUE",
                   help="another haslam.route.bridge DEFAULT_OPTS entry, e.g. rounds=auto, router_share=auto")
    r.add_argument("--opt", action="append", default=[], metavar="KEY=VALUE",
                   help="another haslam.route.critical DEFAULTS entry (checked), e.g. rail_over_cap=1, via_A=1.0")
    r.add_argument("--budgets", help="board.budgets.json from `haslam.sim.cli budgets`: simulated allocations")
    r.add_argument("--intent", help="intent file (JSON, as haslam.em.pnr --intent): its requirements dT_max_K and "
                                    "drop_share size the critical copper (default 10 K, 2 %%)")
    r.add_argument("--workdir")
    r.add_argument("--keep", action="store_true")
    r.add_argument("--report")
    from haslam.board_hazards import add_arguments as recheck_args
    recheck_args(r)
    p = sub.add_parser("physics", help="routed physics of a finished board's modules")
    p.add_argument("board")
    p.add_argument("--brief")
    from haslam.physics import exact as EX
    EX.add_cli_args(r)
    EX.add_cli_args(p)
    a = ap.parse_args(argv)
    EX.configure(a.physics_fidelity, a.physics_k)
    from haslam.cli import _numba_cache
    _numba_cache()
    t0 = clock_now()
    log = lambda m: print(f"[haslam.crit] {m}", file=sys.stderr, flush=True)   # noqa: E731
    if a.cmd == "route":
        from haslam.budget import start_run
        start_run(float(a.time))     # the wall ceiling under counted budgets, and the clock's report at exit
        from haslam.route import critical
        opts = dict(rails=a.rails, kinds=tuple(k for k in a.kinds.split(",") if k), keep=a.keep,
                    guards=tuple(k for k in a.guards.split(",") if k and k != "none"),
                    chain_tail=a.chain_tail, rail_light=a.rail_light, stitch=not a.no_stitch)
        if a.complete_mm is not None:
            opts["complete_mm"] = a.complete_mm
        if a.island_mm is not None:
            opts["island_mm"] = a.island_mm
        if a.soft is not None:
            opts["soft"] = tuple(x for x in a.soft.split(",") if x and x != "none")
        if a.last_mile_soft:
            opts["lm_soft"] = True
        if a.escape_mm is not None:
            opts["escape_mm"] = a.escape_mm
        if a.dense_ic_pins is not None:
            opts["dense_ic_pins"] = a.dense_ic_pins
        if a.skip:
            opts["skip"] = tuple(x for x in a.skip.split(",") if x)
        if a.trim_tol is not None:
            opts["trim_tol"] = a.trim_tol
        if a.budgets:
            opts["budgets"] = a.budgets
        for k, v in _bridge_opts(a.opt).items():
            if k not in critical.DEFAULTS:
                raise SystemExit(f"--opt {k}: not a haslam.route.critical option ({', '.join(sorted(critical.DEFAULTS))})")
            opts[k] = v
        from haslam.excite.beliefs import load_intent
        from haslam.intent.facts import for_board
        doc = load_intent(a.intent) if a.intent else for_board(a.input)[0]
        if doc:
            opts.update(critical.intent_opts(doc))
            opts["intent_source"] = "--intent" if a.intent else "board"
        rep = critical.run(a.input, a.output, seed=a.seed, time_s=a.time, opts=opts, rounds=a.rounds,
                           workdir=a.workdir, bridge=not a.no_bridge,
                           bridge_opts=dict(_bridge_opts(a.bridge_opt), planes=a.planes, pad_shapes=a.pad_shapes))
        if a.physics_fidelity != "fast":
            rep["physics_fidelity"] = EX.summary()
        from haslam.board_hazards import finish
        finish(rep, a.output, a.input, kind="route", mode=a.recheck, deadline=t0 + float(a.time), log=log)
        text = json.dumps(rep, default=str)
        if a.report:
            with open(a.report, "w") as f:
                f.write(text + "\n")
        print(text, flush=True)
        from haslam.board_hazards import exit_status
        return exit_status(rep, a, 0 if rep.get("status") == "ok" else 2)
    if a.cmd == "physics":
        from haslam.route.critical_recheck import board_physics
        brief = json.load(open(a.brief)) if a.brief else None
        from haslam.board_hazards import static_hazards
        from haslam.hazards import finalize, physics_hazards
        ph = board_physics(a.board, brief=brief, pdn=True)
        finalize(ph, extra=physics_hazards(ph) + static_hazards(a.board, brief=brief))
        print(json.dumps(ph, default=str), flush=True)
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
