# SPDX-License-Identifier: GPL-3.0-or-later
"""Candidate parallel branches for a measured overload on a two-layer return."""
import math

from shapely.geometry import Point
from shapely.ops import unary_union


def branches(board, fills, section, *, terminal, layer, width_mm, angles=(90, -90, 180), scale=1.):
    """Offer independent paths from one SMD contact to an existing opposite pour.

    Preserve every original item. A caller must check membership and assembly
    permissions, then write, refill, run DRC and remeasure every candidate.
    """
    layers = board.stackup.copper
    if len(layers) != 2 or layer not in layers or not math.isfinite(width_mm) or width_mm <= 0:
        raise ValueError("need two layers and positive trace width")
    if not math.isfinite(section["utilization"]) or section["utilization"] <= 1:
        raise ValueError("need an overloaded section")
    if not math.isfinite(scale) or scale <= 0:
        raise ValueError("invalid branch scale")
    net = section["net"]
    sites = [p for f in board.footprints for p in f.pads if f"{f.ref}.{p.number}" == terminal]
    if len(sites) != 1 or sites[0].net != net or sites[0].kind != "smd" or layer not in sites[0].layers:
        raise ValueError("need one matching surface contact")
    anchor = (sites[0].x, sites[0].y)
    old = (section["x_mm"], section["y_mm"])
    matches = [v for v in board.vias if v.net == net and (v.x, v.y) == old
               and v.drill == section["drill_mm"] and not v.locked]
    if len(matches) != 1:
        raise ValueError("need an existing free via")
    via = matches[0]
    arms = [t for t in board.tracks if t.net == net and t.layer == layer and not t.locked and not t.mid
            and any(math.dist(p, anchor) < 1e-5 and math.dist(q, old) < 1e-5
                    for p, q in ((t.start, t.end), (t.end, t.start)))]
    if len(arms) != 1:
        raise ValueError("requires a single direct fanout")
    arm = arms[0]
    opposite = layers[1-layers.index(layer)]
    back = unary_union(fills.get(net, {}).get(opposite, ()))
    islands = getattr(back, "geoms", [back])
    back = next((p for p in islands if p.covers(Point(old))), None)
    if back is None:
        return
    dx, dy = scale*(old[0]-anchor[0]), scale*(old[1]-anchor[1])
    for angle in angles:
        a = math.radians(angle)
        u, v = math.cos(a), math.sin(a)
        target = (round(anchor[0]+u*dx-v*dy, 6), round(anchor[1]+v*dx+u*dy, 6))
        if (not back.covers(Point(target).buffer(via.size/2))
                or any(math.dist(target, (p.x, p.y)) <= (via.size+p.size)/2 for p in board.vias)):
            continue
        yield dict(angle=angle, verified=False,
                   tracks=[(net, layer, max(width_mm, arm.width), anchor, target, None, False)],
                   vias=[(net, *target, via.size, via.drill, None, False)])
