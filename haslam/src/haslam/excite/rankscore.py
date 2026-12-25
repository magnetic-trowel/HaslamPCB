# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A physics score for ranking layouts of one board that KiCad ranks equal (tools/haslamres/restart.py --rank-score).

    python -m haslam.excite.rankscore BOARD.kicad_pcb --score-out OUT.json [--parts rail,cell]

Writes {"score": [..], "log": [..], "parts": {..}}, lower better, compared element by element (restart.py: the
first element that differs by more than the margin decides; "log" flags elements that are sums of logarithms: none
here). The parts rail and cell share three elements, in physical units, so nothing weighs one against the other by hand:
- open: loads that draw current with no copper path from their rail's source, and hot loops that do not close: their
  watts are unknown, so they come before the watts;
- limit: the worst of 1 and every limit's u: a load's rail drop over DROP_SHARE of its rail's voltage
  (haslam.excite.dc), a switch node's overshoot over what its rating allows. Below its limit a drop or an overshoot
  harms nothing, so all layouts within their limits are equal here;
- watts: the I^2 R loss of the rails' copper under the planned DC currents (haslam.route.critical_recheck.rail_flow) plus the
  hot loops' 1/2 L I^2 f_sw + I^2 D (1 - D) R (haslam.excite.cellquote.operating).
Until 2026-12 the rail part was the largest mOhm from a source to any part on its rail, whatever current that part draws
(a capacitor's path counted like the regulator's), and the cell part the sum of ln L + ln R, in which 10 % of a 0.1 A
cell's R weighed as much as 10 % of a 10 A cell's L.
- refplane, an element of its own: haslam.physics.return_path's score, the sum of dV/V = L_x / (Z0 t_r) over the
  return-path findings (voids under a net, layer changes without a return via or across reference nets, each at the
  net's edge rate); null when the board has no reference fill to judge. Not in the default parts: name it (--parts
  rail,cell,refplane) for a sprint arm until an A/B shows it picks better boards.
A part that cannot be measured is null; restart.py then keeps the incumbent (no decision from a missing value):
the three shared elements are all null when either part fails, or when a cell that has a loop could not be quoted."""
from __future__ import annotations

import argparse
import json
import math
import sys


def rail(path):
    """{open, limit, watts} of the rails' copper under the board's DC plan (the evaluator's currents)."""
    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build
    from haslam.route.critical_recheck import RoutedBoard, fills_of, rail_flow
    from haslam.route.power_copper import _operating
    from . import dc as DC
    from .beliefs import board_facts
    b = load(path)
    brief = build(b)
    inj = DC.planned_injections(b, board_facts(_operating(path), str(path)), per_net=True) or {}
    opened, limit, watts = 0, 0.0, 0.0
    for net, r in rail_flow(RoutedBoard(b, fills=fills_of(path), brief=brief), brief, inj).items():
        V = abs(float((brief["nets"].get(net) or {}).get("volts") or 0.0))
        opened += len(r["open"])
        watts += r["loss_W"]
        if V:
            limit = max([limit] + [x["drop_V"] / (DC.DROP_SHARE * V) for x in r["loads"].values()])
    return dict(open=opened, limit=limit, watts=watts)


def cell(path):
    """{open, limit, watts} of the switching cells' hot loops; None when a cell's quote failed on this copper. A cell that
    no copper could give a quote (cellquote's any_copper) says nothing about this layout and is left out."""
    from haslam.route.power_copper import _operating
    from .beliefs import board_facts
    from .cellquote import quote_cells
    opened, limit, watts = 0, 0.0, 0.0
    for r in quote_cells(path, intent=board_facts(_operating(path), str(path)), log=lambda *a: None):
        if r["state"] == "open":
            opened += 1
        elif r["state"] == "ok" and "loss_W" in r:
            limit, watts = max(limit, r["overshoot_u"]), watts + r["loss_W"]
        elif r["state"] != "ok" and not r.get("any_copper"):
            return None
    return dict(open=opened, limit=limit, watts=watts)


def shared(parts):
    """The [open, limit, watts] elements of the rail and cell parts together; nulls when one is missing."""
    if any(p is None for p in parts):
        return [None, None, None]
    return [sum(p["open"] for p in parts), max([1.0] + [p["limit"] for p in parts]), sum(p["watts"] for p in parts)]


def refplane(path):
    from haslam.physics import return_path
    r = return_path.analyze(path)
    return None if r["summary"].get("no_reference_copper") else r["summary"]["score"]


PARTS = dict(rail=rail, cell=cell, refplane=refplane)
SHARED = ("rail", "cell")     # these give the open, limit and watts elements together


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m haslam.excite.rankscore", description=__doc__.split("\n\n")[0])
    ap.add_argument("board")
    ap.add_argument("--score-out", required=True)
    ap.add_argument("--parts", default="rail,cell", help="comma-separated: rail, cell (together the open, limit and watts "
                                                               "elements), refplane")
    a = ap.parse_args(argv)
    names = [p.strip() for p in a.parts.split(",") if p.strip()]
    bad = [p for p in names if p not in PARTS]
    if bad:
        ap.error(f"--parts: unknown {bad}; known {sorted(PARTS)}")
    parts = {}
    for n in names:
        try:
            parts[n] = PARTS[n](a.board)
        except Exception as e:  # noqa: BLE001 - an unmeasured part is null, never a crash of the portfolio
            parts[n] = None
            parts[f"{n}_error"] = f"{type(e).__name__}: {e}"[:300]
    both = [parts[n] for n in names if n in SHARED]
    score = (shared(both) if both else []) + [parts[n] for n in names if n not in SHARED]
    out = dict(score=score, log=[False] * len(score), parts=parts)
    with open(a.score_out, "w") as f:
        json.dump(out, f)
    print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
