# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Launch narrow lands into movable, layer-sized trunks. Proposals require a refill."""

import math

import numpy as np
from scipy.ndimage import distance_transform_edt
from scipy.sparse.csgraph import dijkstra
from shapely.geometry import LineString
from shapely.ops import unary_union

from haslam.route.critical_recheck import pad_poly

from . import escape, interface, wire
from .copper import _graph, net_clearance


def launch(board, row, port, reserved, hint=None, scale=1.0, gaps=None, *, envelope=None):
    """Find the lowest estimated resistance from a driven land to an accessible trunk."""
    net = row["net"]
    pins = {pin for group in row["terminal"] for pin in group}
    anchors = [
        (f, p)
        for f in board.footprints
        for p in f.pads
        if p.net == net and f"{f.ref}.{p.number}" in pins
    ]
    layers = [
        l for l in board.stackup.copper if any(escape._on(p, l) for f, p in anchors)
    ]
    if not layers or not board.outline:
        raise ValueError("no driving land or outline")
    window = unary_union(board.outline)
    body = wire.envelope(board, board.stackup.copper)
    limits = escape.inside(board, window)
    current = max(abs(port.get("current_A") or 0), row["load_A"])
    obstacles = escape.obstacles(board, {}, net, window, layers=layers)
    floors, clearances = escape.layer_floors(board, [net], layers)
    best = None
    for layer in layers:
        minimum = floors[net, layer]
        width = (
            math.ceil(
                1000
                * max(minimum, escape.lane_width(board, net, current, layer) * scale)
            )
            / 1000
        )

        def gap(n, layer=layer):
            return max(
                clearances[net, layer],
                net_clearance(board, n),
                net_clearance(board, net),
                (gaps or {}).get(frozenset([net, n]), 0.0),
            )

        blocked = []
        for k, o, c, g in obstacles[layer]:
            if k == "via_keepout":
                continue
            if k in ("track", "via"):
                c = max(c, gap(o.net))
            if envelope is not None and k == "pad":
                # A class or layer rule can exceed the pad's local override.
                c = max(c, gap(o[1].net))
            blocked.append(g.buffer(c + 0.004))
        for n, l, w, x, y in reserved:
            if layer == l:
                blocked.append(LineString([x, y]).buffer(w / 2 + gap(n) + 0.006))
        obstacles_here = unary_union(blocked + [limits.boundary])
        land = unary_union(
            [pad_poly(f, p, layer) for f, p in anchors if escape._on(p, layer)]
        )
        result = route(land, limits, obstacles_here, body, hint, minimum, width, envelope=envelope)
        if result:
            thickness = board.stackup.cu_thickness[board.stackup.copper.index(layer)]
            cost = sum(math.dist(x, y) / w for w, x, y in result) / thickness
            if best is None or cost < best[0]:
                best = cost, [(net, layer, *t) for t in result]
    if not best:
        raise ValueError("no flared route to full width")
    return best[1]


def route(land, limits, blocked, body, hint, minimum, width, *, envelope=None):
    """Search by squares of copper. Clamp the width of every emitted edge to exact geometry."""
    pitch = min(0.05, minimum / 3)
    region = land.envelope.buffer(max(5.0, 4 * width)).envelope
    if region.area / pitch**2 > 400000:
        pitch = math.sqrt(region.area / 400000)
    raster = escape.Raster(region, pitch)
    allowed = raster.mask(
        limits.buffer(-minimum / 2).difference(blocked.buffer(minimum / 2 + 0.003))
    )
    if envelope is not None:
        allowed &= raster.mask(envelope.buffer(-minimum / 2 - .004))
    source = raster.mask(land.buffer(-min(minimum * 0.25, 0.04))) & allowed
    if not source.any():
        return
    # Exterior-connected at full width, with room for the last segment.
    free = limits.buffer(-width / 2).difference(blocked.buffer(width / 2 + 0.004))
    perimeter = body.buffer(width)
    targets = unary_union(
        [g for g in getattr(free, "geoms", [free]) if not perimeter.covers(g)]
    )
    if envelope is not None:
        # Only emitted copper must stay inside the old hull. The external
        # approach can cross its boundary, so compute reach before clipping.
        targets = targets.intersection(envelope.buffer(-width / 2))
        blocked = unary_union([blocked, envelope.boundary])
    goals = raster.mask(
        targets.buffer(-pitch * 1.5).difference(land.buffer(width / 2 + 0.06))
    )
    if hint:
        x, y = body.centroid.coords[0]
        goals &= (
            (raster.x0 + (np.arange(raster.nx) + 0.5) * pitch - x) * hint[0]
            + (raster.y0 + (np.arange(raster.ny)[:, None] + 0.5) * pitch - y) * hint[1]
        ) > 0
    if not goals.any():
        return
    diameters = minimum + 2 * pitch * np.maximum(0, distance_transform_edt(allowed) - 1)
    graph, flat, indices = _graph(allowed, 1 / np.minimum(diameters, width))
    dist, prev, _ = dijkstra(
        graph, indices=indices[source], min_only=True, return_predecessors=True
    )
    ends = indices[goals & allowed]
    ends = ends[np.isfinite(dist[ends]) & (dist[ends] > 0)]

    def xy(i):
        j, k = divmod(int(flat[i]), raster.nx)
        return (raster.x0 + (k + 0.5) * pitch, raster.y0 + (j + 0.5) * pitch)

    order = np.argsort(dist[ends])
    if envelope is None:
        order = order[:24]
    for node in ends[order]:
        pts = [xy(node)]
        while prev[node] >= 0:
            node = prev[node]
            pts.append(xy(node))
        segments = []
        for x, y in zip(pts[:0:-1], pts[-2::-1]):
            radius = LineString([x, y]).distance(blocked)
            w = min(width, math.floor(2000 * radius) / 1000)
            if w < minimum:
                break
            if segments and segments[-1][0] == w:
                a = segments[-1][1]
                if abs(math.dist(a, x) + math.dist(x, y) - math.dist(a, y)) < 1e-8:
                    x = segments.pop()[1]
            segments.append((w, x, y))
        else:
            if segments and segments[-1][0] >= width:
                return segments


def bridge_crossing(path, exits, nets, aim):
    """Offer a layer change on a crossing branch, away from all solder lands."""
    from shapely.geometry import LineString, Point

    from haslam.board.kicad_file import load
    from haslam.route import critical_write
    from haslam.route.critical_physics import r_track, r_via, via_current

    from .copper import _track_geom

    b = load(str(path))
    ports = {e["net"]: e["port"] for e in exits}
    region = wire.envelope(b, b.stackup.copper)
    bounds = region.envelope.buffer(1.0, join_style=2)
    cuts = {}
    for net in nets:
        p = ports[net]
        start = Point(p["x"], p["y"])
        if net in aim:
            dx, dy = aim[net]
            target = Point(start.x + dx * bounds.length, start.y + dy * bounds.length)
        else:
            fp = min(
                (f for f in b.footprints if any(q.net == net for q in f.pads)),
                key=lambda f: start.distance(Point(f.x, f.y)),
            )
            dx, dy = start.x - fp.x, start.y - fp.y
            if abs(dx) > abs(dy):
                target = Point(start.x + math.copysign(bounds.length, dx), start.y)
            else:
                target = Point(start.x, start.y + math.copysign(bounds.length, dy))
        ray = LineString([start, target])
        for tr in b.tracks:
            if tr.net in nets or tr.locked or tr.mid or tr.layer != p["layer"]:
                continue
            if ray.intersects(_track_geom(tr)):
                cuts[tr.uuid] = tr
    if not cuts:
        raise ValueError("no movable crossing")
    tracks, holes = [], {}
    for t in cuts.values():
        n = t.net
        port = ports.get(n)
        _, diameter, drill = escape._spec(b, n)
        diameter, drill = escape.compact_via(b.rules, diameter, drill)
        if (
            not port
            or port.get("current_A") is None
            or interface.port_load(port) > via_current(drill)
        ):
            raise ValueError("unverified crossing load")
        other = (
            b.stackup.copper[-1]
            if t.layer == b.stackup.copper[0]
            else b.stackup.copper[0]
        )
        # Leave enough conductance to pay for both barrels. Keep metal at
        # least as wide as the via land where the return has room.
        stack = b.stackup
        length = math.dist(t.start, t.end)
        old = r_track(length, t.width, stack.cu_thickness[stack.copper.index(t.layer)])
        margin = old - 2 * r_via(stack.thickness, drill)
        target = r_track(length, 1.0, stack.cu_thickness[stack.copper.index(other)])
        w = max(
            t.width,
            diameter,
            escape._current_width(b, interface.port_load(port), other),
            min(2 * diameter, target / margin) if margin > 0 else 2 * diameter,
        )
        tracks.append((n, other, w, t.start, t.end))
        for x, y in (t.start, t.end):
            holes[n, x, y] = (n, x, y, diameter, drill)
    holes = {
        key: v
        for key, v in holes.items()
        if sum(t.net == key[0] and key[1:] in (t.start, t.end) for t in cuts.values())
        == 1
    }
    critical_write.edit(path, path, remove=list(cuts))
    with critical_write.seeded_uuids(
        critical_write.uuid_seed(path.read_bytes().hex(), tracks)
    ):
        critical_write.append_items(
            path,
            path,
            tracks=[(*t, critical_write.new_uuid(), False) for t in tracks],
            vias=[(*v, critical_write.new_uuid(), False) for v in holes.values()],
        )
    for e in exits:
        count = sum(n == e["net"] for n, x, y in holes)
        if count:
            e["vias"] = e.get("vias", 0) + count
