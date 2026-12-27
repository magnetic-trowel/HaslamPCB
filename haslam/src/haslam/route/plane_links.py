# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded candidates connecting terminal copper to a parallel plane or opposite-side trace."""
import math
from shapely.geometry import Point, LineString
from shapely.ops import unary_union
from shapely import prepare

from haslam.board.model import Via
from . import arcs


def links(pc, net, pads, tracks, spec, cfg, inj):
    """Grow one group per terminal. All supporting copper must exist in this candidate."""
    from .stage_fill import HeldFill
    sp = pc.sp
    held = HeldFill(sp, pc.fills)
    fills = pc.fills.get(net, {})
    allow = spec.get("via_in_pad", cfg.get("via_in_pad", False))
    stitch = spec.get("plane_stitching", cfg.get("plane_stitching", True))
    if not pc.o["vias"] or not (allow or (fills and stitch)):
        return
    D, d = sp.via_size(net)
    pitch = max(D, sp.same_net_via_pitch(net), d + (sp.settings.get("hole_to_hole") or .25)) + .01
    radius = D / 2 + .002
    metal = {layer: list(gs) for layer, gs in fills.items() if gs}
    for t in tracks:
        metal.setdefault(t.layer, []).append(LineString(arcs.track_coords(t)).buffer(t.width / 2))
    copper = {l: unary_union(gs).buffer(-radius) for l, gs in metal.items()}
    for g in copper.values():
        prepare(g)
    lands = [it for it in sp.pads if it.kind == "pad" and it.net == net and it.smd]
    limit = spec.get("max_parallel_vias", 4)
    active = sorted((p for p in pads if inj.get(p[0])), key=lambda p: (-abs(inj[p[0]]), p[0]))[:8]
    for inside in (False, True):
        if not (allow if inside else stitch and fills):
            continue
        rows = []
        for token, pad, layers in active:
            if len(layers) != 1:
                continue
            layer = next(iter(layers))
            target = next((it for it in lands if it.geom is pad), None)
            if inside and target is None:
                continue
            if not inside and layer not in copper:
                continue
            opposite = [g for l, g in copper.items() if l != layer and (inside or l in fills or layer in fills)]
            if not opposite:
                continue
            x, y = pad.centroid.coords[0]
            x0, y0, x1, y1 = pad.bounds
            if inside:
                # Centered grids permit even counts on a small exposed land.
                nx = max(1, min(limit, 1 + math.floor((x1-x0-2*radius)/pitch)))
                ny = max(1, min(limit, 1 + math.floor((y1-y0-2*radius)/pitch)))
                dx = (x1-x0-2*radius-.002) / max(1, nx-1)
                dy = (y1-y0-2*radius-.002) / max(1, ny-1)
                points = [(x+(i-(nx-1)/2)*dx, y+(j-(ny-1)/2)*dy)
                          for i in range(nx) for j in range(ny)]
            else:
                points = []
                for k in range(3):
                    gap = radius + .05 + k*pitch
                    for offset in (0., pitch, -pitch, 2*pitch, -2*pitch):
                        points.extend([(x0-gap, y+offset), (x1+gap, y+offset),
                                       (x+offset, y0-gap), (x+offset, y1+gap)])
            if inside:
                # Prefer a spread array around the centroid. Keep a center site for single holes.
                points.sort(key=lambda xy: -math.dist((x, y), xy))
                points.append((x, y))
            else:
                points.sort(key=lambda xy: math.dist((x, y), xy))
            row = []
            for a, b in points:
                a, b = round(a, 6), round(b, 6)
                p = Point(a, b)
                if inside:
                    if not pad.covers(p) or pad.boundary.distance(p) < radius:
                        continue
                elif not copper[layer].covers(p):
                    continue
                if not any(g.covers(p) for g in opposite):
                    continue
                if any(it.geom.distance(p) < radius for it in lands if not inside or it is not target):
                    continue
                if sp.via_violations(net, a, b, size=D, drill=d, ignore=(target,) if inside else (), first=True):
                    continue
                if held.blocks(net, a, b, D):
                    continue
                if any(math.hypot(a-v.x, b-v.y) < pitch-2e-6 for v in row):
                    continue
                row.append(Via("", net, a, b, D, d, [sp.cu[0], sp.cu[-1]]))
                if len(row) >= limit:
                    break
            if row:
                rows.append(row)
        added = []
        for i in range(max(map(len, rows), default=0)):
            before = len(added)
            for row in rows:
                if i < len(row):
                    v = row[i]
                    if all(math.hypot(v.x-u.x, v.y-u.y) >= pitch-2e-6 for u in added):
                        added.append(v)
            if len(added) > before:
                yield "via-in-pad" if inside else "plane stitch", list(added)
