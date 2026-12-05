# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""python -m haslam.elastic IN.kicad_pcb OUT.kicad_pcb [--seed N] [--modules FILE] [--report R.json] [--no-judge]
    [--ground SPEC] [--time S] [--budget-x F] [--metrics]

IN is an unplaced board (footprints, nets, outline, rules). Poses and copper in it are not read, except locked parts.
--ground SPEC selects the ground schemes (haslam.elastic.grounds: 'none', 'auto', or e.g. 'vias,plane=30,local').
--metrics adds the ground metrics of the written board (haslam.elastic.grounds.metrics) to the report.
"""
from __future__ import annotations

import argparse
import json
import sys
import time

from . import io, loop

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
    ap.add_argument("--ground", default=DEFAULT_GROUND, help="ground SPEC (haslam.elastic.grounds); default %(default)s")
    ap.add_argument("--budget-x", type=float, default=1.0, help="multiply the default time budget")
    ap.add_argument("--metrics", action="store_true", help="ground metrics of the written board in the report")
    a = ap.parse_args(argv)
    design = io.load(a.board, modules=a.modules)
    budget = None
    if a.budget_x != 1.0:
        parts = sum(len(b.refs) for b in design.bodies) or len(design.bodies)
        budget = a.budget_x * loop.SECONDS_PER_PART * max(parts, 10)
    t0 = time.time()
    plan, drawn, rep = loop.run(design, seed=a.seed, budget=budget,
                                deadline=time.time() + a.time if a.time else None, ground=a.ground)
    rep["run_s"] = time.time() - t0
    rep["write"] = io.write(design, drawn, a.out)
    j = None
    if not a.no_judge:
        j = io.judge(a.out, design=design)
        rep["judge"] = dict(unconnected=len(j["unconnected"]), counts=j["counts"])
        print(f"KiCad: {len(j['unconnected'])} unconnected, errors {j['counts']}")
    if a.metrics:
        from .grounds import metrics
        rep["metrics"] = metrics.measure(io.load(a.board, modules=a.modules), a.out, judge=j)
    if a.report:
        with open(a.report, "w") as f:
            json.dump(rep, f, indent=1, default=str)
    return 0


if __name__ == "__main__":
    sys.exit(main())
