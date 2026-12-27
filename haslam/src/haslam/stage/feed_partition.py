# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Divide contested soft copper by distance to actual routed conductors.

This is a proposal, never a substitute for refill or current extraction.
Core zones are outside the allocation. Preserve unique territory and put
clearance on both sides of boundaries shared between different nets.
"""
from collections import defaultdict
import math

import shapely as sh


def _territory(lines, domain, spacing):
    """Nearest sampled centreline. Tie ordering is independent of net names."""
    seeds = {}
    for net, paths in lines.items():
        for path in paths:
            for xy in sh.segmentize(path, spacing).coords:
                prior = seeds.setdefault(xy, net)
                if prior != net:
                    raise ValueError("coincident paths on different nets")
    xy = sorted(seeds)
    sites = sh.points(xy)
    index = sh.STRtree(sites)
    cells = sh.get_parts(sh.voronoi_polygons(sh.MultiPoint(xy), extend_to=domain.envelope))
    if len(cells) != len(sites):
        raise ValueError("ambiguous feed sites")
    tiles = defaultdict(list)
    for cell, i in zip(cells,index.nearest(cells)):
        tiles[seeds[xy[i]]].append(cell)
    return {net:sh.union_all(parts) for net,parts in tiles.items()}


def partition(board, zones, *, resolution=1.):
    """Return feed zone tuples with overlaps divided once per copper layer."""
    from .copper import net_clearance
    if not math.isfinite(resolution) or resolution <= 0:
        raise ValueError("invalid resolution")
    by_layer = defaultdict(list)
    tracks = defaultdict(list)
    for t in board.tracks:
        if t.mid is None:
            points = (t.start,t.end)
        else:
            from haslam.route.copper import arc_points
            points = arc_points(t.start,t.mid,t.end)
        line = sh.LineString(points)
        if line.length:
            tracks[t.layer,t.net].append(line)
    for z in zones:
        by_layer[z[1]].append(z)
    out = []
    for layer, rows in by_layer.items():
        paths = {n:tracks[layer,n] for n,*_ in rows if tracks[layer,n]}
        if len(paths)<2:
            out.extend(rows)
            continue
        shapes = [sh.Polygon(z[2][0],z[2][1:]) for z in rows]
        nets = {n:sh.union_all([g for g,z in zip(shapes,rows) if z[0]==n]) for n in paths}
        if not any(a.intersection(b).area for i,a in enumerate(nets.values())
                   for b in list(nets.values())[:i]):
            out.extend(rows)
            continue
        clearance = {n:net_clearance(board,n) for n in paths}
        pitch = min(z[5] for z in rows) * resolution
        territory = _territory(paths,sh.union_all(list(nets.values())),pitch)
        for (net,ly,rings,name,priority,thick),g in zip(rows,shapes):
            if net not in territory:
                out.append((net,ly,rings,name,priority,thick))
                continue
            for other in sorted(nets):
                if other==net or not g.intersects(nets[other]):
                    continue
                gap = max(clearance[other],clearance[net])
                g = g.difference(nets[other].intersection(territory[other]).buffer(gap/2))
            for p in sh.get_parts(g):
                if p.geom_type=="Polygon" and not p.buffer(-thick/2).is_empty:
                    rings=[list(p.exterior.coords)]+[list(h.coords) for h in p.interiors]
                    out.append((net,ly,rings,name,priority,thick))
    return out
