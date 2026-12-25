# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A physics score for ranking layouts of one board that KiCad ranks equal (tools/haslamres/restart.py --rank-score).

    python -m haslam.excite.rankscore BOARD.kicad_pcb --score-out OUT.json [--parts rail,cell]

Writes {"score": [..], "log": [..], "parts": {..}}, lower better, compared element by element (restart.py: the
first element that differs by more than the margin decides; "log" flags the elements that are sums of logarithms,
whose difference is compared with ln(1 + margin) instead of their ratio with the margin):
- rail: the worst rail resistance in mOhm of the routed copper (haslam.route.critical_recheck.board_physics "_rails",
  the joint scorecard's worst_rail_mohm): power copper drawn narrow or long reads high (obd-solar FRICTION #55, W4);
  "open" when a load has no copper path and KiCad's DRC report beside the board (drc.json, as the judge leaves it) lists
  that net as unconnected; null when only this copper model finds no path, or there is no report;
- cell: haslam.excite.cellquote's score, {cell: ln L + ln R of its hot-loop window, null without a quote}; restart.py
  sums the cells both boards have a quote for;
- refplane: haslam.physics.return_path's score, the sum of dV/V = L_x / (Z0 t_r) over the return-path findings (voids
  under a net, layer changes without a return via or across reference nets, each at the net's edge rate); null when
  the board has no reference fill to judge. Not in the default parts: name it (--parts rail,cell,refplane) for a
  sprint arm until an A/B shows it picks better boards.
A part that cannot be measured is null and decides nothing; "open" is worse than any number (restart.py best_scored)."""
from __future__ import annotations

import argparse
import json
import math
import sys


def rail_mohm(path):
    from haslam import drc_items
    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build
    from haslam.route.critical_recheck import board_physics
    from .evaluate import load_drc
    b = load(path)
    ph = board_physics(b, brief=build(b), kinds=("cell",))
    rails = {net: list(res.values()) for net, res in (ph.get("_rails") or {}).items() if isinstance(res, dict)}
    unreached = {net for net, vs in rails.items() if None in vs}
    if unreached:         # a load its rail does not reach has no resistance: the worst of the rest read lower for it
        shown = drc_items.open_nets(load_drc(path)[0])
        return "open" if unreached & set(drc_items.board_nets(shown, rails)) else None
    loads = [v for vs in rails.values() for v in vs]
    worst = [v for v in loads if isinstance(v, (int, float)) and math.isfinite(v)]
    return round(max(worst), 3) if worst else None


def cell_score(path):
    from .cellquote import quote_cells, score
    return score(quote_cells(path, log=lambda *a: None))


def refplane(path):
    from haslam.physics import return_path
    r = return_path.analyze(path)
    return None if r["summary"].get("no_reference_copper") else r["summary"]["score"]


PARTS = dict(rail=rail_mohm, cell=cell_score, refplane=refplane)
LOG_PARTS = {"cell"}          # sums of logarithms: restart.py compares their difference, not their ratio


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m haslam.excite.rankscore", description=__doc__.split("\n\n")[0])
    ap.add_argument("board")
    ap.add_argument("--score-out", required=True)
    ap.add_argument("--parts", default="rail,cell", help="comma-separated, in order: rail, cell, refplane")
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
    out = dict(score=[parts.get(n) for n in names], log=[n in LOG_PARTS for n in names], parts=parts)
    with open(a.score_out, "w") as f:
        json.dump(out, f)
    print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
