#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Which of a held stage's controller pins are walled in, and by what (haslam.stage.escape).

    stage_escape.py BOARD.kicad_pcb [--cell ID] [--drc routing-drc.json] [--json OUT] [--grid 0.05]

BOARD is a delivered board with a held stage (zones named haslam-pst:<cell>:<role>); its project file beside it gives
the rules. For every pin of each held cell's controller that is on none of the stage's nets and has something to
connect to, one row:

- partner: the nearest other pad of the pin's net, its distance from the pin, and whether that part lies inside the
  stage's extent (the convex hull of the held zones and the stage's parts);
- open: KiCad reports the pin unconnected (--drc: the run's routing DRC report);
- escape: can a track of the net's class width, with the net's via, get from the pin to the partner (inside the
  extent) or beyond the extent (partner outside), against the board's fixed copper: every pad, the held pours and
  vias, other nets' zone fills, rule areas, holes, the edge. Other nets' routed tracks and free vias are left out (the
  router could have laid them differently). "layer": on the pin's own layer; "via": only through a via; "no": walled;
- wall: for a pin that is walled or needs a via, the smallest of {held pour, held vias, stage parts' pads, the
  controller's own pads, other parts' pads, other pours} whose removal opens it on the pin's layer.

The diagnosis reads geometry only; nothing here decides anything in haslam.
"""
import argparse
import gzip
import itertools
import json
import sys
from pathlib import Path


def held_cells(board):
    out = {}
    for z in board.zones:
        nm = z.name or ""
        if nm.startswith("haslam-pst:"):
            cell = nm[len("haslam-pst:"):].rsplit(":", 1)[0]
            out.setdefault(cell, []).append(z)
    return out


def drc_open(path):
    """{(ref, pad number)} KiCad reports unconnected, and the nets named."""
    if not path:
        return None
    import re
    op = gzip.open if str(path).endswith(".gz") else open
    d = json.load(op(path, "rt"))
    pads = set()
    for u in d.get("unconnected_items") or []:
        for it in u.get("items") or []:
            m = re.match(r"Pad (\S+) \[.*\] of (\S+) on", it.get("description") or "")
            if m:
                pads.add((m.group(2), m.group(1)))
    return pads


CATS = ("held pour", "held vias", "stage pads", "own pads", "other pads", "other pours")


def diagnose(path, cell_id=None, drc=None, grid=0.05):
    from shapely.geometry import Point
    from shapely.ops import unary_union
    from haslam.board import transform
    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build
    from haslam.route.critical_recheck import fills_of, pad_poly
    from haslam.stage import escape
    from haslam.stage.copper import net_clearance, stage_info
    b = load(str(path))
    fills = fills_of(str(path))
    opens = drc_open(drc)
    cells = {s.get("id"): s for s in build(b, facts=False).get("structures") or []}
    rows = []
    for cid, zones in sorted(held_cells(b).items()):
        key = next((k for k in cells if k and (k == cid or k.replace(":", "_") == cid.replace(":", "_"))), None)
        if key is None or (cell_id and key != cell_id):
            continue
        cell = cells[key]
        info = stage_info(b, cell)
        by = {fp.uuid: fp for fp in b.footprints}
        anchor = by.get(cell.get("controller")) or by.get((cell.get("switches") or {}).get("high"))
        stage_nets = set(info["nets"])
        members = {fp.uuid for fp in info["fps"]}
        polys = [z.outline for z in zones if z.outline is not None]
        for fp in info["fps"]:
            polys += list(transform.courtyard(fp, which="extent") or [])
        region = unary_union(polys).convex_hull
        held_via = {v.uuid for v in b.vias if v.net in stage_nets and region.contains(Point(v.x, v.y))}

        def cat(kind, obj, layer):
            if kind == "fill":
                return "held pour" if obj in stage_nets else "other pours"
            if kind == "via":
                return "held vias" if obj.uuid in held_via else "routed"
            if kind == "track":
                return "routed"
            if kind in ("pad", "hole") and kind == "pad":
                fp = obj[0]
                return "own pads" if fp is anchor else "stage pads" if fp.uuid in members else "other pads"
            return "fixed"

        for pad in anchor.pads:
            net = pad.net
            if not net or net in stage_nets:
                continue
            others = [(fp, p) for fp in b.footprints for p in fp.pads if p.net == net and p is not pad]
            if not others:
                continue
            pfp, pp = min(others, key=lambda o: Point(o[1].x, o[1].y).distance(Point(pad.x, pad.y)))
            dist = Point(pp.x, pp.y).distance(Point(pad.x, pad.y))
            p_in = region.contains(Point(pfp.x, pfp.y))
            clr = net_clearance(b, net)
            w, vs, vd = escape._spec(b, net)
            cu = list(b.stackup.copper)
            margin = 2 * (clr + max(w, vs))
            window = region.buffer(margin, join_style=2).envelope
            obst = escape.obstacles(b, fills, net, window)
            beyond = window.difference(region.buffer(clr + w / 2, join_style=2))
            goal = {}
            for l in cu:
                gs = [pad_poly(f, q, l) for f, q in others if escape._on(q, l)]
                gs = [g for g in gs if g.intersects(window)]
                goal[l] = unary_union(gs + [beyond])
            start = escape.pad_start(anchor, pad, cu)
            r = b.rules
            hc = float(getattr(r, "hole_clearance", 0.0) or 0.0) if r else 0.0

            def run(dropped=()):
                res = escape.reach(obst, start, w, window, via=(vs, vd), grid=grid, bounds=escape.inside(b, window),
                                   drop=lambda k, o, l: cat(k, o, l) == "routed" or cat(k, o, l) in dropped,
                                   hole_clearance=hc)
                return bool(escape.reaches(res, goal, on_layer=True)), bool(escape.reaches(res, goal))

            on, any_ = run()
            esc = "layer" if on else "via" if any_ else "no"
            wall = None
            if not on:
                for k in range(1, len(CATS) + 1):
                    hit = [c for c in itertools.combinations(CATS, k) if run(c)[0]]
                    if hit:
                        wall = [" + ".join(c) for c in hit]
                        break
            rows.append(dict(cell=key, pin=f"{anchor.ref}.{pad.number}", name=pad.pinfunction or "", net=net,
                             partner=f"{pfp.ref}.{pp.number}", partner_mm=round(dist, 2), partner_inside=p_in,
                             open=None if opens is None else (anchor.ref, pad.number) in opens,
                             escape=esc, wall=wall, w=w, clearance=clr, via=vs))
    return rows


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("board")
    ap.add_argument("--cell")
    ap.add_argument("--drc")
    ap.add_argument("--json")
    ap.add_argument("--grid", type=float, default=0.05)
    a = ap.parse_args()
    rows = diagnose(a.board, a.cell, a.drc, a.grid)
    if a.json:
        Path(a.json).write_text(json.dumps(rows, indent=1))
    print("| pin | net | partner (mm, inside stage) | open | escape | wall |")
    print("|---|---|---|---|---|---|")
    for r in rows:
        print(f"| {r['pin']} {r['name']} | {r['net']} | {r['partner']} ({r['partner_mm']}, "
              f"{'in' if r['partner_inside'] else 'out'}) | {'' if r['open'] is None else 'OPEN' if r['open'] else 'ok'} | "
              f"{r['escape']} | {'; '.join(r['wall'] or []) if r['wall'] is not None else ''} |")
    return 0


if __name__ == "__main__":
    sys.exit(main())
