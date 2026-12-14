# SPDX-License-Identifier: GPL-3.0-or-later
"""Experimental via-and-endpoint relocation. Always recheck the exported host."""
from math import cos, sin, tau, dist, isfinite
import re

from shapely.geometry import LineString, Point
from shapely.ops import unary_union

from haslam.route.arcs import track_coords
from haslam.route.critical_recheck import pad_poly
from haslam.route.critical_write import routing
from .copper import net_clearance


def propose(board, net, ids, drill, *, step=.025, rings=12, directions=32, margin=.01):
    """Preserve annular width, shifting minimally outside foreign features.

    This proposal excludes pours from obstacles. DRC, hole rules, mechanical
    restrictions, assembly, refill displacement and path loads require new
    measurements. Refuse locked or shared endpoints and via-in-pad edits.
    """
    ids = tuple(ids)
    selected = [v for v in board.vias if v.uuid in ids]
    if (not selected or len(selected) != len(set(ids)) or len(ids) != len(selected) or not net or not 0 < step < float("inf")
            or not 0 <= margin < float("inf") or directions < 1 or rings < 0 or not 0 < drill < float("inf")
            or any(v.locked or v.type != "through" or v.net != net or
                   not v.uuid or drill <= v.drill for v in selected)):
        raise ValueError("unavailable via move")
    layers = board.stackup.copper
    gap = net_clearance(board, net)
    walls = {l: [] for l in layers}

    def add(layer, geom, other):
        walls[layer].append(geom.buffer(max(gap, net_clearance(board, other))+margin))

    pads = []
    for fp in board.footprints:
        for p in fp.pads:
            for layer in layers:
                if layer in p.layers:
                    geom = pad_poly(fp, p, layer)
                    pads.append(geom)
                    if p.net != net:
                        add(layer, geom, p.net)
    for t in board.tracks:
        if t.net != net:
            add(t.layer, LineString(track_coords(t)).buffer(t.width/2), t.net)
    for v in board.vias:
        if v.net != net:
            for layer in layers:
                add(layer, Point(v.x, v.y).buffer(v.size/2), v.net)
    walls = {l: unary_union(parts) for l, parts in walls.items()}
    bounds = unary_union([*pads, *walls.values()])
    edits = {}
    for v in selected:
        old = (v.x, v.y)
        size = round(v.size + drill - v.drill, 6)
        ends = []
        for t in board.tracks:
            if t.net != net:
                continue
            for side, end in (("start", t.start), ("end", t.end)):
                if dist(old, end) <= min(t.width, v.size)/2:
                    if t.mid or t.locked or not t.uuid or t.uuid in edits:
                        raise ValueError("protected or shared segment")
                    ends.append((t, side, end))
        if not ends or any(p.distance(Point(old)) <= v.size/2 for p in pads):
            raise ValueError("unverified attachment or via in pad")
        for i in range(rings*directions+1):
            radius = ((i-1)//directions+1)*step
            angle = tau*(i-1)/directions
            xy = tuple(round(c+d, 6) for c, d in zip(old, (radius*cos(angle), radius*sin(angle))))
            if bounds.distance(Point(xy)) < size/2:
                continue
            changes = {}
            for t, side, end in ends:
                fixed = t.end if side == "start" else t.start
                if radius and (dist(xy, fixed) < t.width or
                               LineString([fixed, xy]).distance(walls[t.layer]) < t.width/2):
                    break
                if radius:
                    changes[t.uuid] = {side: xy}
            else:
                edits[v.uuid] = dict(at=xy, drill=(drill,), size=(size,))
                edits.update(changes)
                break
        else:
            raise ValueError("no local clearance")
    return edits


def render(source, edits):
    """Apply a proposal to KiCad text in memory, preserving unrelated objects."""
    pending = dict(edits)
    items = routing(source)
    keys = [item["uuid"] for item in items if item["uuid"] in pending]
    if len(keys) != len(set(keys)):
        raise ValueError("duplicate routing identity")
    for item in reversed(items):
        fields = pending.pop(item["uuid"], None)
        if fields is None:
            continue
        allowed = {"via": {"at", "size", "drill"}, "segment": {"start", "end"}}
        if not item["uuid"] or item["locked"] or not fields or not fields.keys() <= allowed.get(item["kind"], set()):
            raise ValueError("invalid routing edit")
        a, b = item["start"], item["end"]
        block = source[a:b]
        for name, values in fields.items():
            scalar = name in ("size", "drill")
            if (len(values) != (1 if scalar else 2) or not all(map(isfinite, values))
                    or (scalar and values[0] <= 0)):
                raise ValueError("invalid routing value")
            replacement = "(" + name + " " + " ".join(f"{x:.6f}" for x in values) + ")"
            block, count = re.subn(r"\(" + name + r"\s+[^()]+\)", replacement, block)
            if count != 1:
                raise ValueError("unexpected routing field")
        source = source[:a] + block + source[b:]
    if pending:
        raise ValueError("missing routing identity")
    return source
