# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Predict local thermal access on the routing canvas.

Unlike the pre-route strips in constraints.thermal_corridors, test each
direction against the copper actually present, including host routing.
The estimate is advisory. It cannot certify refilled island connectivity,
custom zone fill behaviour, or the final KiCad spoke count.
"""
from collections import defaultdict
import math
from pathlib import Path
import tempfile

import shapely as sh
from shapely.geometry import mapping

from . import constraints as C, rules as R
from .copper import arc_points


def _zone_poly(z):
    return sh.union_all([g for g in map(C._poly, z.get("rings", [])) if g is not None])


def _connection(p, z):
    connection = p.get("zone_connection")
    if connection in (None, "inherited"):
        connection = z.get("pad_connection", "thermal")
    if connection == "thru_hole_only":
        return "thermal" if p.get("attr") == "pth" else "full"
    return connection


def _zone_id(board, z, polygon):
    if z.get("uuid"):
        return z["uuid"]
    same = [x for x in board.zones if (x.name or "") == (z.get("name") or "") and x.net == z["net"] and
            set(x.layers) == set(z["layers"])]
    if len(same) == 1:
        return same[0].uuid
    return next((x.uuid for x in same if x.outline.equals(polygon)), None)


def _obstacles(board, info, lands, zones):
    """Surface obstacles and their actual layer span. No cached fill polygons."""
    rows = defaultdict(list)
    for p, shapes in lands:
        for layer, g in shapes.items():
            rows[layer].append((g, C.pad_item(info, p), p))
        h = p.get("hole")
        if h:
            g = sh.LineString([h["a"], h["b"]]).buffer(h["width"]/2)
            for layer in info["copper"]:
                rows[layer].append((g, dict(type="Hole", net=p.get("net")), p))
    for t in board.tracks:
        pts = arc_points(t.start, t.mid, t.end) if t.mid else [t.start, t.end]
        g = sh.LineString(pts).buffer(t.width/2)
        rows[t.layer].append((g, C.net_item(info, t.net, "track", t.layer, t.width), dict(uuid=t.uuid)))
    cu = info["copper"]
    for v in board.vias:
        a, b = sorted([cu.index(v.layers[0]), cu.index(v.layers[-1])])
        pt = sh.Point(v.x, v.y)
        for layer in cu[a:b+1]:
            rows[layer].append((pt.buffer(v.size/2), C.net_item(info, v.net, "via", layer), dict(uuid=v.uuid)))
            rows[layer].append((pt.buffer(v.drill/2), dict(type="Hole", net=v.net), dict(uuid=v.uuid)))
    for graphic in info.get("graphics", ()):
        for layer, rings in graphic["layers"].items():
            for r in rings:
                g = C._poly(r)
                if g is not None:
                    rows[layer].append((g, C.graphic_item(info, graphic), graphic))
    for z, g in zones:
        if z.get("rule_area") and not z.get("no_fills"):
            continue
        for layer in z["layers"]:
            rows[layer].append((g, dict(type="Keepout" if z.get("rule_area") else "Zone", net=z.get("net")), z))
    return rows


def _clearances(info, layer, z, obstacles, rules):
    settings = info["settings"]
    zone = C.net_item(info, z["net"], "track", layer)
    zone.update(type="Zone", layers=z["layers"])
    clearance = max(z.get("clearance") or 0, settings.get("min_clearance", 0))
    for shape, item, meta in obstacles:
        kind = item["type"]
        if kind == "Keepout":
            gap = 0.
        elif kind == "Hole":
            if item.get("net") == z["net"]:
                continue
            gap = settings.get("hole_clearance", 0.)
        elif item.get("net") == z["net"]:
            continue
        else:
            if kind == "Zone" and meta.get("priority", 0) <= z.get("priority", 0):
                continue
            gap = max(clearance, R.strictest(rules, "clearance", zone, item, layer).min or 0.,
                      (meta.get("own_clearance") or {}).get(layer) or 0.,
                      meta.get("clearance") or 0.)
        yield shape, gap, dict(kind=kind, net=item.get("net"), uuid=meta.get("uuid"),
                               ref=meta.get("ref"), number=meta.get("number"), clearance_mm=gap)


def _directions(p, cop, z, domain, obstacles, tree, radius):
    gap = p.get("thermal_gap") or z.get("thermal_gap") or .5
    web = z.get("min_thickness") or 0.
    box = cop.minimum_rotated_rectangle
    if box.is_empty or box.geom_type != "Polygon":
        return
    rect = list(box.exterior.coords)
    width = max(web, min(p.get("spoke_width") or z.get("spoke_width") or .5,
                         math.dist(rect[0], rect[1]), math.dist(rect[1], rect[2])))
    x, y = p["pos"]
    if not cop.covers(sh.Point(x, y)):
        # Offset or custom lands can place the origin outside the copper.
        # Their centre and spoke outline require the actual zone filler.
        return
    far = max(math.dist((x, y), pt) for pt in rect) + gap + web
    for k in range(4):
        angle = ((p.get("spoke_angle") or 0.) + (p.get("orient") or 0.) + 90*k) % 360
        a = math.radians(angle)
        dx, dy = math.cos(a), -math.sin(a)
        def point(d):
            return x + d*dx, y + d*dy
        ray = sh.LineString([(x, y), point(far)])
        hit = ray.intersection(cop)
        if hit.is_empty:
            continue
        # A web-width centre path must reach pourable copper beyond the
        # relief gap. Measure from the actual pad edge, even on oblique pads.
        edge = max(math.dist((x, y), xy) for xy in sh.get_coordinates(hit))
        land = edge + gap + web/2
        path = sh.LineString([point(edge), point(land)])
        strip = path.buffer(width/2, cap_style="flat")
        core = path.buffer(web/2) if web else path
        blocked = []
        if not domain.covers(core):
            blocked.append(dict(kind="boundary"))
        for j in sorted(tree.query(core, predicate="dwithin", distance=radius)):
            g, clearance, desc = obstacles[j]
            dist = g.distance(core)
            if dist < clearance - 1e-7 or (clearance == 0 and g.intersects(core)):
                blocked.append(dict(desc, gap_mm=round(dist, 6)))
        yield dict(angle_deg=angle, clear=not blocked, blockers=blocked,
                   geometry=mapping(strip), reservation=mapping(strip.buffer(z["clearance_mm"])),
                   width_mm=width, gap_mm=gap, landing=point(land))


def reservations(rows):
    """Protect contestable directions while leaving roomy and already trapped pads alone.

    The existing corridor planner chooses the actual strips, including its
    veto for a neighbouring pin's last escape. Infeasible locations need
    placement work and cannot be cured by blocking more routing lanes.
    """
    ids=set()
    blocked=[]
    unknown=0
    for row in rows:
        if row["unknown"] or not row["pad_uuid"]:
            unknown+=1
        elif not row["solid_alternative"]:
            if row["available"] < row["required"]:
                blocked.append({k:row[k] for k in ("ref","number","layer","available","required")})
            elif row["available"] < len(row["directions"]):
                ids.add(row["pad_uuid"])
    return dict(assessed=len(rows), unknown=unknown, constrained=blocked, requested=sorted(ids))


def assess(board, path=None, *, nets=None, info=None):
    """JSON-ready access rows. `info` is export_dsn at the current poses.

    Geometry is physical spoke copper in board mm. Reservation includes
    zone clearance, but a new trace must also allow for its own half width
    and any stricter pair rule. Geometry and clearance describe a possible
    throat only. Refill and DRC remain mandatory.
    """
    if info is None:
        if path is None:
            raise ValueError("thermal access needs a KiCad board path or current routing info")
        from haslam.board import pcbnew_io
        with tempfile.TemporaryDirectory(prefix="thermal-access-") as tmp:
            info = pcbnew_io.export_dsn(path, Path(tmp)/"access.dsn", probes=False)
    settings = info["settings"]
    required = int(settings.get("min_resolved_spokes", 2))
    if required <= 0:
        return []
    rules = (C.rule_board(info, path) if path is not None else
             R.build(info["copper"], settings, info["netclasses"], info["nets"]))
    lands = [(p, C._pad_shapes(p)[1]) for p in info["pads"]]
    zones = []
    by_id = {z.uuid: z for z in board.zones}
    for z in info.get("zones", []):
        if z.get("teardrop"):
            continue
        poly = _zone_poly(z)
        if not z.get("rule_area") and z.get("net"):
            uid = _zone_id(board, z, poly)
            z = dict(z, uuid=uid)
            # Some pcbnew versions expose only full, thermal or none.
            if uid in by_id and by_id[uid].connect == "thru_hole_only":
                z["pad_connection"] = "thru_hole_only"
        zones.append((z, poly))
    outline = sh.union_all(board.outline).buffer(-settings.get("edge_clearance", 0.))
    obstacles = _obstacles(board, info, lands, zones)
    result = []
    for z, poly in zones:
        net = z.get("net")
        if z.get("rule_area") or not net or (nets is not None and net not in nets):
            continue
        domain = poly.intersection(outline)
        uid = z["uuid"]
        z = dict(z, clearance_mm=max(z.get("clearance") or 0., settings.get("min_clearance", 0.)))
        for layer in z["layers"]:
            targets = [(p, shapes[layer]) for p, shapes in lands if layer in shapes and
                       p.get("net") == net and _connection(p, z) == "thermal" and
                       poly.intersection(shapes[layer]).area > 0]
            if not targets:
                continue
            rows = list(_clearances(info, layer, z, obstacles[layer], rules))
            tree = sh.STRtree([g for g, _, _ in rows])
            radius = max([r for _, r, _ in rows] or [0.])
            higher = [(other, g) for other, g in zones if other.get("net") == net and
                      not other.get("rule_area") and layer in other["layers"] and
                      other.get("priority", 0) > z.get("priority", 0)]
            for p, cop in targets:
                directions = list(_directions(p, cop, z, domain, rows, tree, radius))
                count = sum(d["clear"] for d in directions)
                solid = any(_connection(p, other) in ("full", "solid") and
                            g.intersection(cop).area > 0 for other, g in higher)
                unknown = len(directions) != 4 or not uid
                result.append(dict(zone_uuid=uid, zone=z.get("name"), layer=layer, net=net,
                                   ref=p["ref"], number=p["number"], pad_uuid=p["uuid"],
                                   required=required, available=count, directions=directions,
                                   unknown=unknown, solid_alternative=solid,
                                   insufficient=count < required and not unknown,
                                   # Zero spokes can be a complete disconnect or
                                   # an intentional track exit. Only a partial
                                   # connection predicts a missing-spoke error.
                                   spoke_risk=0 < count < required and not (unknown or solid)))
    return result
