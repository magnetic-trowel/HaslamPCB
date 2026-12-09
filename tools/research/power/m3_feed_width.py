# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Width the feed copper reached on a delivered board against the width its current needs.

    m3_feed_width.py OUT.kicad_pcb MENU_DIR OUT.json

Per power net between a held stage (its haslam-pst: zones on the board) and the board's other current-carrying parts
(haslam.stage.integrate.feed_copper's edges under the modules' stated currents, mode "need": the width the net's
largest edge current needs, IPC-2221 at the evaluator's heating limit): the copper of that net (KiCad's fills and
the tracks) is cut across each routed track of the net outside the stage's own copper, at its middle and its
quarter points, on the track's layer; reached_min_mm / reached_median_mm are the least and the median width of
copper found there over the net's tracks, against need_mm. A net with no track outside the stage (joined by pours
alone) is cut across the straight line between the edge's ends instead (along: "line"). Needs KiCad (zone fills).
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
        stage_cu = {}
        for z in b.zones:
            if (z.name or "").startswith("haslam-pst:") and not (z.name or "").endswith(":spread") and z.outline is not None:
                for l in z.layers or ():
                    stage_cu.setdefault((z.net, l), []).append(z.outline)
        seen = set()
        for r in rep:
            if r["net"] in seen:
                continue
            seen.add(r["net"])
            net, need = r["net"], r["width_mm"]
            half = max(4.0 * need, 2.0)

            def across(layer, p, q):
                """Copper width of the net on `layer` across the segment p-q at its quarter points and middle."""
                cu = [g for g in ((fills.get(net) or {}).get(layer) or [])]
                cu += [LineString([t.start, t.end]).buffer(t.width / 2) for t in b.tracks if t.net == net and t.layer == layer]
                if not cu:
                    return [0.0, 0.0, 0.0]
                cu = unary_union(cu)
                line = LineString([p, q])
                L = line.length
                if L <= 0:
                    return []
                nx, ny = (q[1] - p[1]) / L, -(q[0] - p[0]) / L
                out_ = []
                for k in (0.25, 0.5, 0.75):
                    c = line.interpolate(k, normalized=True)
                    cut = LineString([(c.x - nx * half, c.y - ny * half), (c.x + nx * half, c.y + ny * half)])
                    hit = cut.intersection(cu)
                    # the piece of copper the track itself lies in
                    parts = [g for g in getattr(hit, "geoms", [hit]) if g.length > 0 and g.distance(c) < 1e-6]
                    out_.append(max((g.length for g in parts), default=0.0))
                return out_
            ws, along = [], "tracks"
            for t in b.tracks:
                if t.net != net:
                    continue
                seg = LineString([t.start, t.end])
                own = stage_cu.get((net, t.layer))
                if own and unary_union(own).buffer(1e-6).contains(seg):
                    continue                    # inside the held stage's own copper
                ws += across(t.layer, t.start, t.end)
            if not ws:
                along = "line"
                pos = {d[0]: (d[2], d[3]) for d in allp.get(net) or []}
                a_, b_ = pos.get(r["edge"][0]), pos.get(r["edge"][1])
                if a_ is not None and b_ is not None:
                    ws = across(layer, a_, b_)
            if ws:
                res["feeds"].append(dict(cell=r["cell"], net=net, I_A=max(x["I_A"] for x in rep if x["net"] == net),
                                         need_mm=need, reached_min_mm=round(min(ws), 3),
                                         reached_median_mm=round(statistics.median(ws), 3), along=along, cuts=len(ws)))
    Path(out).write_text(json.dumps(res, indent=1))
    print(json.dumps(res["feeds"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
