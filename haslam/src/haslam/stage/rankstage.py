# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Physics score of a routed board's converter stages (PST5, docs/topics/architecture/power-stage-synthesis.md).

    python -m haslam.stage.rankstage BOARD.kicad_pcb [--drc drc.json] --score-out OUT.json

OUT.json: {"score": [hard, open, watts], "cells": {...}}, lower better element by element:
- hard: stage limits beyond the part's rating at the worst corner (overshoot above V_abs itself, i.e. its u above
  1/0.85 of the derated line; junction temperature above the part's class rating);
- open: commutation cells whose hot loop does not close (they cannot be priced);
- watts: layout watts of all closed cells at the typical point (haslam.stage.terms.cost_W).
This is the score `tools/haslamres/restart.py --rank-score` takes (branch plx/rank-physics: attempts of equal KiCad
rank are ranked by it), and haslam.rank.physics_board_rank's physics fields.
"""
import argparse
import json
import sys

from haslam.stage import terms as T

OVERSHOOT_ABS_U = 1 / 0.85     # u is overshoot over the 0.85 x V_abs line; above this the peak passes V_abs itself


def score(path, drc=None, log=lambda *a: None):
    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build
    from haslam.excite.evaluate import evaluate
    ev = evaluate(str(path), drc=drc if drc else False, log=log)
    ids = [s["id"] for s in build(load(path), facts=False).get("structures") or [] if s.get("kind") == "commutation_cell"]
    hard, opened, watts, cells = 0, 0, 0.0, {}
    for cid in ids:
        v = T.full_view(ev, cid)
        u = T.limit_u(v)
        c = T.cost_W(v)
        h = int(u.get("overshoot", 0.0) > OVERSHOOT_ABS_U) + int(u.get("temp.junction", 0.0) > 1.0)
        hard += h
        if c is None:
            opened += 1
        else:
            watts += c
        cells[cid] = dict(hard=h, cost_W=c, limit_u=u)
    return dict(score=[hard, opened, watts], cells=cells)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("board")
    ap.add_argument("--drc", default=None)
    ap.add_argument("--score-out", required=True)
    a = ap.parse_args(argv)
    out = score(a.board, a.drc)
    with open(a.score_out, "w") as f:
        json.dump(out, f, default=str)
    return 0


if __name__ == "__main__":
    sys.exit(main())
