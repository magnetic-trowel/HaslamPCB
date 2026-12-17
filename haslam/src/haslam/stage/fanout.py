# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Joint planar escape proposals for rows of independent single-land stubs.

The returned tracks are proposals only. Refill, DRC, access, independent
terminal stress, commutation and coupled heat checks remain mandatory.
"""

import math
from collections import defaultdict
from copy import copy

from shapely.geometry import LineString, Point
from shapely.ops import unary_union

from haslam.route.critical_recheck import pad_poly

from . import escape, interface
from .copper import net_clearance


def banks(board, exits):
    """Group straight, movable stubs by owner, layer and outward direction."""
    pads, tracks = defaultdict(list), defaultdict(list)
    for fp in board.footprints:
        for pad in fp.pads:
            if pad.net:
                pads[pad.net].append((fp, pad))
    for t in board.tracks:
        tracks[t.net].append(t)
    fixed = {v.net for v in board.vias}
    fixed.update(z.net for z in board.zones if z.locked or z.name == "stage-port")
    groups = defaultdict(list)
    for e in exits:
        net, port = e["net"], e["port"]
        if net in fixed or len(pads[net]) != 1 or len(tracks[net]) != 1:
            continue
        fp, pad = pads[net][0]
        t = tracks[net][0]
        if t.locked or not t.uuid or t.mid or t.layer != port["layer"]:
            continue
        tip = port["x"], port["y"]
        a, b = sorted((t.start, t.end), key=lambda pt: math.dist(pt, tip))
        if math.dist(a, tip) > 0.0002 or math.dist(a, b) < 0.01:
            continue
        if not escape._on(pad, t.layer):
            continue
        land = pad_poly(fp, pad, t.layer)
        if not land.covers(Point(b)):
            continue
        dx, dy = a[0] - b[0], a[1] - b[1]
        if min(abs(dx), abs(dy)) > 0.0002:
            continue
        axis = int(abs(dy) > abs(dx))
        sign = 1 if a[axis] > b[axis] else -1
        groups[fp.uuid, t.layer, axis, sign].append((e, t, land))
    return groups


def rays(bank, axis, sign, driven, length, slope):
    """Fan siblings away from the central driven trace without permuting pins."""
    side = 1 - axis
    ordered = sorted(bank, key=lambda item: item[2].centroid.coords[0][side])
    candidates = [i for i, (e, _, _) in enumerate(ordered) if e["net"] in driven]
    if not candidates:
        return {}
    center = min(candidates, key=lambda i: abs(2 * i + 1 - len(ordered)))
    front = max(sign * g.bounds[axis + (2 if sign > 0 else 0)] for _, _, g in ordered)
    lines = {}
    for i, (e, t, g) in enumerate(ordered):
        n = e["net"]
        offset = i - center
        direction = (offset > 0) - (offset < 0)
        half = (g.bounds[side + 2] - g.bounds[side]) / 2
        start = list(g.centroid.coords[0])
        if n in driven and offset:
            start[side] += direction * max(0.0, half - t.width / 2) * 0.5
        start[axis] = g.bounds[axis + (2 if sign > 0 else 0)]
        elbow = start.copy()
        elbow[axis] = sign * (front + 0.02)
        end = elbow.copy()
        end[axis] += sign * length
        spread = abs(offset) if n in driven else 1 + 0.05 * (abs(offset) - 1)
        end[side] += direction * slope * spread * length
        if g.distance(Point(start)) > 0.0001:
            raise ValueError("unsupported land edge")
        lines[n] = tuple(map(tuple, (start, elbow, end)))
    return lines


def taper(points, wall, floor, trunk, peak, step=0.1):
    """Inscribed capsules along a ray. Reserve a real rated terminal segment."""
    segments = []
    for a, b in zip(points, points[1:]):
        count = math.ceil(math.dist(a, b) / step)
        if count > 256:
            raise ValueError("excessive fan length")
        x = a
        for i in range(1, count + 1):
            y = tuple(u + (v - u) * i / count for u, v in zip(a, b))
            radius = LineString([x, y]).distance(wall)
            w = math.floor(1000 * min(peak, 2 * radius)) / 1000
            if w + 1e-9 < floor:
                raise ValueError("blocked fan neck")
            if segments and segments[-1][0] == w and i > 1:
                segments[-1] = (w, segments[-1][1], y)
            else:
                segments.append((w, x, y))
            x = y
    if not segments or segments[-1][0] < trunk:
        raise ValueError("insufficient landing width")
    # Keep the external continuation at the rated width. The flare may
    # be wider immediately behind it to spread current out of the land.
    a, b = points[-2:]
    tip = tuple(v + (v - u) * 0.025 / math.dist(a, b) for u, v in zip(a, b))
    if LineString([b, tip]).distance(wall) < trunk / 2:
        raise ValueError("blocked landing")
    return [*segments, (trunk, b, tip)]


def propose(board, exits, rows, nets, slope):
    """Only change whole banks that contain a loaded path. No new vias."""
    targets = set(nets)
    routes = {}
    entries = {}
    for (_, layer, axis, sign), bank in banks(board, exits).items():
        names = {e["net"] for e, _, _ in bank}
        driven = names & targets
        if not driven or len(bank) < 2:
            continue
        widths = {}
        for e, t, _ in bank:
            n = e["net"]
            load = max(interface.port_load(e["port"]), rows.get(n, {}).get("load_A", 0))
            minimum = escape.lane_width(board, n, load, layer)
            widths[n] = (
                math.ceil(1000 * max(t.width, e["port"]["w_mm"], minimum)) / 1000
            )
        length = max(1.0, 2 * max(widths.values()))
        routes.update(rays(bank, axis, sign, driven, length, slope))
        for e, t, _ in bank:
            entries[t.net] = (e, t, widths[t.net])
    if not targets or not targets.issubset(routes):
        raise ValueError("no complete movable bank")
    view = copy(board)
    view.tracks = [t for t in board.tracks if t.net not in routes]
    window = unary_union(board.outline)
    limits = escape.inside(board, window)
    tracks = []
    for n in sorted(routes, key=lambda n: (n in targets, n)):
        e, t, width = entries[n]
        points = routes[n]
        layer = t.layer
        if n in targets:
            obs = escape.obstacles(view, {}, n, window, layers=[layer])[layer]
            obstacles = [
                g.buffer(c + 0.005) for k, _, c, g in obs if k != "via_keepout"
            ]
            for other, lay, w, a, b in tracks:
                if lay == layer:
                    gap = max(net_clearance(board, n), net_clearance(board, other))
                    obstacles.append(LineString([a, b]).buffer(w / 2 + gap + 0.006))
            wall = unary_union([limits.boundary, *obstacles])
            floor = escape.layer_floors(board, [n], [layer])[0][n, layer]
            parts = taper(points, wall, floor, width, 2.25 * width)
        else:
            parts = [(width, a, b) for a, b in zip(points, points[1:])]
        if any(
            not limits.covers(LineString([a, b]).buffer(w / 2)) for w, a, b in parts
        ):
            raise ValueError("fan outside routing area")
        tracks.extend((n, layer, w, a, b) for w, a, b in parts)
        x, y = parts[-1][2]
        port = e["port"]
        e.update(
            previous_port=port,
            port=dict(port, x=x, y=y, w_mm=width),
            w_mm=width,
            length_mm=sum(math.dist(a, b) for _, a, b in parts),
            vias=0,
        )
    return [t.uuid for _, t, _ in entries.values()], tracks


def extend(board, exits, nets, length, factor, rows, threshold):
    """Move the contacts out along actual terminal tracks, reserving real copper.

    Widen only paths near the stress limit. Never infer a direction at a fork.
    A fresh refill and whole interface check must follow this proposal.
    """
    if not math.isfinite(length) or length <= 0 or not 1 <= factor <= 2:
        raise ValueError("invalid extension")
    tracks = []
    for e in exits:
        n = e["net"]
        if n not in nets:
            continue
        port = e["port"]
        tip = (port["x"], port["y"])
        ends = [
            (t, a)
            for t in board.tracks
            if t.net == n and t.layer == port["layer"]
            for a, b in ((t.start, t.end), (t.end, t.start))
            if math.dist(b, tip) < 0.0002
        ]
        if len(ends) != 1:
            raise ValueError("ambiguous continuation")
        t, a = ends[0]
        distance = math.dist(a, tip)
        if t.locked or t.mid or distance < 0.001:
            raise ValueError("unsupported continuation")
        end = tuple(y + length * (y - x) / distance for x, y in zip(a, tip))
        r = rows[n]
        scale = factor if r["rise_K"] + r["rise_delta_K"] >= threshold else 1.0
        width = math.ceil(1000 * scale * port["w_mm"] - 1e-9) / 1000
        tracks.append((n, t.layer, width, tip, end))
        e.update(
            previous_port=port,
            port=dict(port, x=end[0], y=end[1], w_mm=width),
            length_mm=e["length_mm"] + length,
            w_mm=width,
        )
    if len(tracks) != len(nets):
        raise ValueError("incomplete continuation")
    return tracks
