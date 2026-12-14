# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Local launch proposals on isolated stages. All lengths are mm.

The fixed pin field may require a thin neck. Measure the width of the
straight trunk beyond it separately. Nothing here qualifies copper.
"""
from __future__ import annotations

import math
import random
from copy import copy
from dataclasses import dataclass, replace

from shapely import affinity, get_coordinates
from shapely.geometry import LineString, Point
from shapely.ops import nearest_points, substring, unary_union

from haslam.board import transform
from haslam.route.critical_physics import via_current
from haslam.route.critical_recheck import pad_poly
from . import escape, poses, stage_anchor, wire
from .copper import stage_info


@dataclass(frozen=True)
class Proposal:
    original: dict
    proposed: dict
    touched: tuple
    net: str
    layer: str
    segment: tuple
    demand_mm: float
    available_mm: float
    recovered_mm: float | None
    blockers: tuple
    explanation: str
    bridge: bool = False


def _layers(board, fills, net, window):
    obs = escape.obstacles(board, fills, net, window)
    floors, gaps = escape.layer_floors(board, [net], list(obs))
    for layer, items in obs.items():
        obs[layer] = [(k, o, max(c, gaps[net, layer]) if k in ("track", "pad", "via", "fill") else c, g)
                      for k, o, c, g in items]
    return obs, {layer: floors[net, layer] for layer in obs}


def access(board, fills, fp, pad, goal, amps, grid=.05):
    """Connected area test at full demand, with a conservative single-barrel limit.

    Return the maps too, so callers can intersect an approach or return mask.
    Unknown current never implies a qualified transition.
    """
    window = unary_union(board.outline)
    obs, floors = _layers(board, fills, pad.net, window)
    widths = {l: max(floors[l], escape.lane_width(board, pad.net, amps, l)) for l in obs}
    _, size, drill = escape._spec(board, pad.net)
    capacity = via_current(drill) if drill else 0.
    rules = board.rules
    permitted = (size >= rules.via_min and drill >= rules.via_drill_min
                 and size - drill >= 2 * rules.annular_min and len(obs) > 1)
    via = (size, drill) if permitted and amps and abs(amps) <= capacity else None
    start = escape.pad_start(fp, pad, obs)
    result = escape.reach(obs, start, widths, window, via, grid,
                          escape.inside(board, window), hole_clearance=board.rules.hole_clearance or 0.)
    return dict(layers=escape.reaches(result, goal), widths=widths,
                barrel_A=capacity, via=via, maps=result)


def _owner(k, obj):
    if k == "pad":
        return obj[0].uuid
    return None


def _obstacle(k, obj):
    if k == "pad":
        return f"{obj[0].ref}.{obj[1].number}"
    if k in ("track", "via"):
        return obj.net
    return str(obj) if isinstance(obj, str) else k


def measure(line, obstacles, demand, moves=None):
    """Diameter of the largest clear constant-width sweep along this segment."""
    room, hits = demand, []
    for kind, obj, gap, geom in obstacles:
        uid = _owner(kind, obj)
        if moves and uid in moves:
            x, y, rot, _ = moves[uid]
            fp = obj[0]
            geom = affinity.rotate(geom, fp.rot - rot, origin=(fp.x, fp.y))
            geom = affinity.translate(geom, x - fp.x, y - fp.y)
        width = max(0., 2 * (line.distance(geom) - gap))
        if width < demand - 1e-6:
            room = min(room, width)
            hits.append((kind, _obstacle(kind, obj), uid, gap, width))
    return room, tuple(sorted(hits, key=lambda h: h[-1]))


def _push(line, geom, gap, width):
    a, b = nearest_points(line, geom)
    if a.distance(b) < 1e-7:
        a, b = nearest_points(line, geom.centroid)
    d = a.distance(b)
    if d < 1e-7:
        (x, y), (u, v) = line.coords
        dx, dy = (y-v)/line.length, (u-x)/line.length
    else:
        dx, dy = (b.x-a.x)/d, (b.y-a.y)/d
    # Boundary penetration even if the proposed centre line cuts the pad.
    depth = max((a.x-x)*dx + (a.y-y)*dy for x, y in geom.convex_hull.exterior.coords)
    return dx, dy, max(0., width/2 + gap + depth + .005)


def _members(board, cells, full):
    fixed = {stage_anchor(c) for c in cells} | {f.uuid for f in full.footprints if f.locked}
    allowed = {}
    for cell in cells:
        info = stage_info(board, cell)
        candidates = poses.movable(board, cell, info, bootstrap=True, driven=True)
        # A series gate resistor breaks the direct-drive heuristic. An
        # explicitly identified switch can move in a complete tree rebuild.
        switches = set((cell.get("switches") or {}).values())
        candidates.extend(f for f in info["fps"] if f.uuid in switches and not f.locked)
        for fp in candidates:
            if fp.uuid not in fixed and fp.on_board and not any(p.drill for p in fp.pads):
                allowed[fp.uuid] = fp
    return allowed


def _rays(fp, pad, layer, body, aim, width):
    land = pad_poly(fp, pad, layer)
    x, y = land.centroid.coords[0]
    for i in range(8):
        dx, dy = transform.rotate(1., 0., i*45)
        if aim and dx*aim[0] + dy*aim[1] <= 0:
            continue
        if (x-fp.x)*dx + (y-fp.y)*dy < -1e-8:
            continue
        end = body.buffer(width).bounds
        length = math.hypot(end[2]-end[0], end[3]-end[1])
        ray = LineString([(x, y), (x+dx*length, y+dy*length)])
        clipped = ray.intersection(body.buffer(width))
        if clipped.geom_type == "LineString" and clipped.length > 0:
            yield clipped


def _options(pushes, members, maximum, slides=()):
    """Also slide along the obstacle face while preserving outward relief."""
    for forward, lateral in slides:
        if not 0 < forward < math.inf or not math.isfinite(lateral):
            raise ValueError("invalid slide")
        for u, (dx, dy, depth) in pushes.items():
            x = depth*(forward*dx-lateral*dy)
            y = depth*(forward*dy+lateral*dx)
            if .001 <= math.hypot(x, y) <= maximum:
                yield {u: (x, y, 0.)}
    for u, (dx, dy, depth) in pushes.items():
        for theta in (90, -90, 180):
            yield {u: (0., 0., theta)}
        for scale in (1., .5, .25):
            d = min(maximum, depth)*scale
            if d < .001:
                continue
            step = (d*dx, d*dy, 0.)
            yield {u: step}
            for v in members:
                if v == u:
                    continue
                if v in pushes:
                    a, b, h = pushes[v]
                    h = min(h, maximum)*scale
                    yield {u: step, v: (a*h, b*h, 0.)}
                else:
                    # Let a touching neighbour follow instead of interpenetrating.
                    yield {u: step, v: step}


def _face_terminals(pair, row, obstacles, members, legal, repeated):
    """Open the direct terminal span when a layer change is overloaded."""
    from itertools import product

    layer, parts = pair
    net = row["net"]
    demand = row["full_output_width_mm"]
    # Compare the same two terminal centroids before and after rotation.
    # The estimated gain is a width, never a predicted electrical benefit.
    before = LineString([g.centroid for _, g in parts])
    room, hits = measure(before, obstacles, demand)
    if not hits:
        return
    angles = [(0, 90, -90, 180) if f.uuid in members else (0,) for f, _ in parts]
    for turns in product(*angles):
        original, change, endpoints = {}, {}, []
        for (f, g), angle in zip(parts, turns):
            if angle:
                original[f.uuid] = (f.x, f.y, f.rot, f.side)
                change[f.uuid] = (f.x, f.y, transform.norm_deg(f.rot+angle), f.side)
            endpoints.append(affinity.rotate(g.centroid, -angle, origin=(f.x, f.y)))
        if not change or repeated(change) or not legal(change):
            continue
        line = LineString(endpoints)
        gain = measure(line, obstacles, demand, change)[0] - room
        if gain <= .001 or line.length > before.length:
            continue
        touched = {p.net for u in change for p in members[u].pads if p.net}
        rank = gain / (len(change) * line.length + .1)
        yield rank, Proposal(original, change, tuple(sorted(touched)), net, layer,
                             tuple(line.coords), demand, room, gain, hits,
                             f"rotate toward paired terminal on {layer} to bypass overloaded barrel", bridge=True)


def propose(board, cells, full, rows, *, aim=None, blind_seed=None, maximum=math.inf,
            history=(), limit=None, fills=None, paired=False, paired_sampling=None, slides=()):
    """Return (ranked proposals, diagnostics) from measured stress rows.

    Only isolated, regenerable stages are supported. The caller must rebuild
    all trees and judge the refill. history holds previously tried pose maps.
    """
    if not cells or not board.outline:
        raise ValueError("need cells and a bounded isolated stage")
    if not maximum > 0 or (limit is not None and limit < 1):
        raise ValueError("need positive displacement and proposal limits")
    slides = tuple(slides)
    members = _members(board, cells, full)
    body = wire.envelope(board, board.stackup.copper)
    bounds = escape.inside(board, unary_union(board.outline))
    blank = copy(board)
    blank.tracks, blank.vias = [], []
    blank.zones = [z for z in board.zones if z.footprint]
    scenes, choices, diagnostics = {}, {}, []
    rays = []
    rng = random.Random(blind_seed)
    info = stage_info(blank, cells[0])

    def repeated(change):
        # KiCad serializes coordinates at nanometre precision.
        return any(old.keys() == change.keys() and all(
            old[u][3] == side and math.dist(old[u][:2], (x, y)) <= .000002
            and abs(transform.norm_deg(old[u][2] - r)) < 1e-6
            for u, (x, y, r, side) in change.items()) for old in history)

    def legal(change):
        ids = tuple(sorted(change))
        if ids not in scenes:
            layer = members[ids[0]].side + ".Cu"
            scenes[ids] = poses.Scene(blank, cells[0], dict(info, layer=layer),
                                      [members[u] for u in ids])
        placed = []
        for u in ids:
            f = members[u]
            x, y, r, side = change[u]
            if side != members[ids[0]].side or not scenes[ids].legal(f, x, y, r, placed):
                return False
            placed.append((u, poses._court(f, x, y, r), (x, y, r)))
        return True

    for row in rows:
        if (row.get("state") != "nominal" or not row.get("over_limit")
                or not row.get("load_A") or not math.isfinite(row["load_A"])):
            continue
        net = row["net"]
        pins = {pin for group in row.get("terminal", []) for pin in group}
        obs, floors = _layers(board, fills, net, bounds)
        gaps = escape.layer_floors(board, [net], list(obs))[1] if paired and obs else {}
        pair = terminal_groups(board, row)
        if pair and (row.get("max_via_util") or 0) > 1 and row.get("full_output_width_mm"):
            layer = pair[0]
            rigid = [i for i in obs[layer] if i[0] not in ("via_keepout", "fill")
                     and (i[0] not in ("track", "via") or i[1].locked)]
            rigid.append(("edge", "outline", 0., bounds.boundary))
            for rank, proposal in _face_terminals(pair, row, rigid, members, legal, repeated):
                key = tuple(sorted(proposal.proposed.items()))
                if key not in choices or rank > choices[key][0]:
                    choices[key] = rank, proposal
        for fp in board.footprints:
            for pad in fp.pads:
                if pad.net != net or f"{fp.ref}.{pad.number}" not in pins:
                    continue
                for layer, items in obs.items():
                    if not escape._on(pad, layer):
                        continue
                    width = max(floors[layer], escape.lane_width(board, net, row["load_A"], layer))
                    hard = [item for item in items if item[0] not in ("via_keepout", "fill")
                            and (item[0] not in ("track", "via") or item[1].locked)]
                    hard.append(("edge", "outline", 0., bounds.boundary))
                    movable = {u: f for u, f in members.items() if u != fp.uuid}
                    fixed = [it for it in hard if _owner(*it[:2]) not in movable]
                    count = 0
                    for ray in _rays(fp, pad, layer, body, (aim or {}).get(net), width):
                        thin = max(floors[layer], escape._spec(board, net)[0])
                        if not bounds.covers(ray) or measure(ray, fixed, thin)[1]:
                            continue
                        # Skip only the fixed neck, never an unreachable obstacle.
                        cut = 0.
                        for _, _, gap, g in fixed:
                            if ray.distance(g) < gap + width/2:
                                cross = ray.intersection(g.buffer(gap + width/2 + .003))
                                cut = max([cut] + [ray.project(Point(p)) for p in get_coordinates(cross)])
                        if cut + width/2 >= ray.length:
                            continue
                        trunk = substring(ray, cut, ray.length)
                        room, hits = measure(trunk, hard, width)
                        _, actual = measure(trunk, [i for i in items if i[0] != "via_keepout"], width)
                        count += 1
                        diagnostics.append(dict(net=net, layer=layer, segment=tuple(trunk.coords),
                                                neck_mm=cut, demand_mm=width, available_mm=room,
                                                blockers=actual, fixed_neck=measure(ray, fixed, width)[1]))
                        pushes = {}
                        for kind, obj, gap, geom in hard:
                            u = _owner(kind, obj)
                            if u in movable and trunk.distance(geom) < gap + width/2:
                                vector = _push(trunk, geom, gap, width)
                                if u not in pushes or vector[2] > pushes[u][2]:
                                    pushes[u] = vector
                        if paired and pushes:
                            from .paired_pose import Lane
                            from .copper import net_clearance
                            rays.append(Lane(net=net, layer=layer, pushes=pushes,
                                source=fp.uuid, trunk=trunk, ray=ray, thin=thin, width=width,
                                hard=hard, hits=actual, room=room,
                                gap=max(net_clearance(board, net), gaps[net, layer])))
                        for delta in _options(pushes, movable, maximum, slides):
                            original, change = {}, {}
                            for u, (dx, dy, turn) in delta.items():
                                f = members[u]
                                original[u] = (f.x, f.y, f.rot, f.side)
                                change[u] = (f.x+dx, f.y+dy, transform.norm_deg(f.rot+turn), f.side)
                            if repeated(change) or not legal(change):
                                continue
                            gain = measure(trunk, hard, width, change)[0] - room
                            if gain <= .001 or measure(ray, hard, thin, change)[1]:
                                continue
                            touched = {p.net for u in change for p in members[u].pads if p.net}
                            touched.update(h[1] for h in actual if h[0] in ("via", "track", "fill"))
                            key = tuple(sorted(change.items()))
                            cost = sum(math.hypot(x, y) + abs(t)/180 for x, y, t in delta.values())
                            rank = gain/(.1+cost)
                            if key not in choices or rank > choices[key][0]:
                                choices[key] = rank, Proposal(
                                    original, change, tuple(sorted(touched | {net})), net, layer,
                                    tuple(trunk.coords), width, room, gain, actual,
                                    f"{hits[0][1]} limits {layer} after {cut:.3f} mm of fixed neck")
                    if not count:
                        diagnostics.append(dict(net=net, layer=layer, review="assembly or topology",
                                                reason="no sampled straight escape through fixed geometry"))
    ranked = [p for _, p in sorted(choices.values(), key=lambda v: (not v[1].bridge, -v[0]))]
    if paired:
        from .paired_pose import pairs
        returns = sorted({c["gnd"] for c in cells if c.get("gnd")})
        ranked = pairs(rays, members, legal, repeated, maximum, fills or {},
                       returns, sampling=paired_sampling) + ranked
    if blind_seed is None:
        return ranked[:limit], diagnostics

    # Match the moved bodies and translation norms. Draw legal directions
    # without conditioning their acceptance on predicted clearance gain.
    blind = []
    for p in ranked:
        if any(old[2] != p.proposed[u][2] for u, old in p.original.items()):
            continue
        for _ in range(24):
            change = {}
            for u, (x, y, r, side) in p.original.items():
                d = math.dist((x, y), p.proposed[u][:2])
                dx, dy = transform.rotate(d, 0., rng.uniform(0, 360))
                change[u] = (x+dx, y+dy, r, side)
            if not repeated(change) and legal(change):
                if paired and hasattr(p, "sweeps"):
                    p = replace(p, sweeps=(), return_overlap_mm2=None)
                blind.append(replace(p, proposed=change, recovered_mm=None,
                                     explanation="random legal direction matched by translation length"))
                break
        if limit is not None and len(blind) >= limit:
            break
    return blind, diagnostics


def access_report(board, fills, cells, rows, exits, *, grid=.075):
    """Probe pilot land-to-exit reach for stressed terminals and their returns.

    Use the actual exit layer. A missing return current remains unknown, even
    if a geometric connection at the routing floor is possible. This probes
    constant-width routes, not the resistance of a tapered copper sheet.
    """
    ports = {e["net"]: e["port"] for e in exits if e.get("port")}
    by_cell = {c["id"]: c for c in cells}
    tests = {}
    for row in rows:
        if not row.get("over_limit") or row.get("state") != "nominal":
            continue
        net = row["net"]
        pins = {pin for group in row.get("terminal", ()) for pin in group}
        ground = by_cell.get(row.get("cell"), {}).get("gnd")
        for fp in board.footprints:
            if not any(f"{fp.ref}.{p.number}" in pins and p.net == net for p in fp.pads):
                continue
            for index, p in enumerate(fp.pads):
                driven = p.net == net and f"{fp.ref}.{p.number}" in pins
                if not driven and (not ground or p.net != ground):
                    continue
                port = ports.get(p.net, {})
                amps = row.get("load_A") if driven else port.get("current_A")
                tests[fp.uuid, index, driven, amps] = fp, p, port
    out = []
    for (_, _, driven, amps), (fp, pad, port) in tests.items():
        rec = dict(net=pad.net, pad=f"{fp.ref}.{pad.number}", role="drive" if driven else "return",
                   current_A=amps)
        out.append(rec)
        if not port:
            rec["state"] = "no external port"
            continue
        target = {port["layer"]: Point(port["x"], port["y"]).buffer(grid)}
        result = access(board, fills, fp, pad, target, amps, grid)
        rec.update(state="geometric estimate" if amps else "current unknown",
                   reachable=bool(result["layers"]), barrel_A=result["barrel_A"],
                   through_via=result["via"], widths_mm=result["widths"])
    return out


def terminal_groups(board, row):
    """Common surface and terminal shapes for independent switch paths.

    Require a unique package per terminal and every named land on one
    surface. Never infer a bridge from the net name or the exit layer.
    """
    groups = row.get("terminal") or ()
    if len(groups) != 2 or not all(groups):
        return
    lands = {}
    for fp in board.footprints:
        for p in fp.pads:
            if p.net == row["net"]:
                lands.setdefault(f"{fp.ref}.{p.number}", []).append((fp, p))
    if any(pin not in lands for group in groups for pin in group):
        return
    parts = [[item for pin in group for item in lands[pin]] for group in groups]
    a, b = [g[0][0] for g in parts]
    if a.uuid == b.uuid or a.side != b.side:
        return
    layer = a.side + ".Cu"
    if any(f.uuid != group[0][0].uuid or p.drill or not escape._on(p, layer)
           for group in parts for f, p in group):
        return
    return layer, [(group[0][0], unary_union([pad_poly(f, p, layer) for f, p in group]))
                   for group in parts]


def links(board, rows, envelope):
    """Copper candidates only. KiCad clips these to clearance and keepouts."""
    for row in rows:
        if (row.get("state") != "nominal" or not row.get("over_limit")
                or not row.get("load_A") or not math.isfinite(row["load_A"])):
            continue
        pair = terminal_groups(board, row)
        if not pair:
            continue
        layer, parts = pair
        width = escape.lane_width(board, row["net"], row["load_A"], layer)
        terminals = unary_union([g for _, g in parts])
        shape = terminals.convex_hull.buffer(width / 2)
        clipped = shape.intersection(envelope)
        if clipped.geom_type == "Polygon" and not clipped.is_empty and clipped.covers(terminals):
            yield row["net"], layer, clipped
