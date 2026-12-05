# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Width the feed copper reached on a delivered board against the width its current needs.

    m3_feed_width.py OUT.kicad_pcb MENU_DIR OUT.json

Per power net between a held stage (its haslam-pst: zones on the board) and the board's other current-carrying parts
(haslam.stage.integrate.feed_copper's edges under the modules' stated currents, mode "need": the width the edge's
current needs, IPC-2221 at the evaluator's heating limit), the copper of that net KiCad fills and the router laid on
the stage's layer is cut across the edge at nine places between its ends: reached_min_mm / reached_median_mm are the
least and the median width of copper found there, against need_mm. Needs KiCad (zone fills).
"""
import json
import statistics
import sys
from pathlib import Path


def main(argv=None):
    board_path, menu_dir, out = (argv or sys.argv[1:])[:3]
    from shapely.geometry import LineString
    from shapely.ops import unary_union
    from haslam.board.kicad_file import load
    from haslam.physics import feeds as FE
    from haslam.route.critical_recheck import fills_of
    from haslam.stage import integrate as SI
    b = load(board_path)
    mods = SI.load_modules(sorted(Path(menu_dir).glob("*.module.json")))
    held = {":".join((z.name or "").split(":")[1:-1]) for z in b.zones if (z.name or "").startswith("haslam-pst:")}
    menu = SI.menus(mods)
    cells = {c for c in menu if any(h.startswith(c) for h in held)}
    feeds = SI.feed_currents(b, board_path, mods)
    fmods = [vs[0] for c, vs in menu.items() if c in cells]
    res = dict(board=board_path, held=sorted(cells), feeds=[])
    if fmods:
        _z, rep = SI.feed_copper(b, fmods, cells, feeds, {c: "need" for c in cells})
        fills = fills_of(board_path)
        allp = FE.by_net(b, feeds)
        layer = next((z.layers[0] for z in b.zones if (z.name or "").startswith("haslam-pst:")), "F.Cu")
        for r in rep:
            pos = {d[0]: (d[2], d[3]) for d in allp.get(r["net"]) or []}
            a_, b_ = pos.get(r["edge"][0]), pos.get(r["edge"][1])
            if a_ is None or b_ is None:
                continue
            cu = [g for g in ((fills.get(r["net"]) or {}).get(layer) or [])]
            cu += [LineString([t.start, t.end]).buffer(t.width / 2) for t in b.tracks if t.net == r["net"] and t.layer == layer]
            cu = unary_union(cu) if cu else None
            line = LineString([a_, b_])
            L = line.length
            nx, ny = (b_[1] - a_[1]) / L, -(b_[0] - a_[0]) / L
            half = max(4.0 * r["width_mm"], 2.0)
            ws = []
            for k in range(1, 10):
                p = line.interpolate(k / 10.0, normalized=True)
                cut = LineString([(p.x - nx * half, p.y - ny * half), (p.x + nx * half, p.y + ny * half)])
                ws.append(0.0 if cu is None else cut.intersection(cu).length)
            res["feeds"].append(dict(cell=r["cell"], net=r["net"], edge=r["edge"], I_A=r["I_A"], length_mm=r["length_mm"],
                                     need_mm=r["width_mm"], reached_min_mm=round(min(ws), 3),
                                     reached_median_mm=round(statistics.median(ws), 3), layer=layer))
    Path(out).write_text(json.dumps(res, indent=1))
    print(json.dumps(res["feeds"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
