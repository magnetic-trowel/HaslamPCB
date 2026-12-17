# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Find the nearby exposed wall of an otherwise buried stage lane end."""
from shapely.geometry import Point, LineString
from shapely.ops import unary_union


def exposed(design, mesh, layer, bp):
    """Return visible wall triangles, keeping the original endpoint on its layer.

    The mesh inflates both the synthetic port and its physical landing.
    The landing can completely hide the port. Never leave through a remote
    edge of a connected pour. Reach only along directly overlapping metal.
    """
    bi, pi = bp
    body = design.bodies[bi]
    pad = body.pads[pi]
    if pad.port != "lane" or not pad.net or layer not in design.pad_layers(body, pad):
        return []
    start = Point(design.pad_point(bi, pi))
    copper = [(i, c) for i, c in enumerate(body.copper)
              if c.net == pad.net and layer in design.pad_layers(body, c)
              and c.shape.covers(pad.shape.centroid)]
    if not copper:
        return []
    landing = body.place(unary_union([c.shape for _, c in copper]))
    if not landing.covers(start):
        return []
    # Follow the existing copper up to its physical edge, then cross
    # the mesh's clearance margin. No new pad or via is created.
    radius = design.min_width / 2
    boundary = design.outline.buffer(-design.edge_clearance - radius)
    obstacles = [(g, max(design.min_clearance, design.nets[pad.net].clearance,
                         design.nets[n].clearance if n in design.nets else 0.,
                         design.pair_clearance(pad.net, n) if n and getattr(design, "pair_clearance", None) else 0.))
                 for g, n, _, _ in design.copper_on(layer) if n != pad.net]
    obstacles += [(g, 0.) for g, layers, kinds in design.keepouts
                  if "tracks" in kinds and (layer in layers or "*" in layers)]
    # A mitered corner can extend farther than one normal offset.
    # Require the complete ray to remain inside this same landing's
    # mesh envelope, and never cross a slot to a second piece.
    envelope = landing.buffer(mesh.m + 1e-6, join_style="mitre", mitre_limit=1.5)
    found = {}
    for i, _ in copper:
        for tri, seg in mesh.entries(bi, -i-1):
            target = LineString(seg).interpolate(.5, normalized=True)
            ray = LineString([start, target])
            if not ray.length or not boundary.covers(ray):
                continue
            if not envelope.covers(ray) or ray.intersection(landing).geom_type != "LineString":
                continue
            if any(ray.distance(g) + 1e-8 < radius + gap for g, gap in obstacles):
                continue
            key = (ray.length, seg)
            if tri not in found or key < found[tri]:
                found[tri] = key
    if not found:
        return []
    nearest = min(d for d, _ in found.values())
    return [(t, seg) for t, (d, seg) in sorted(found.items()) if d <= nearest + design.min_width]


def margin_walls(path, clearance):
    """Stroke board Margin drawings as copper obstacles, independent of courtyards."""
    from pathlib import Path
    from haslam.board.kicad_file import GR_SHAPES, _shape_layers, _stroked, parse_board, shape_pieces
    text = Path(path).read_text(encoding="utf-8")
    if "Margin" not in text:
        return []
    result = []
    for item in parse_board(text):
        if (isinstance(item, list) and item and item[0] in GR_SHAPES
                and "Margin" in _shape_layers(item)):
            for shape in _stroked(item, *shape_pieces(item)):
                wall = shape.buffer(clearance)
                if not wall.is_empty:
                    result.append(wall)
    return result


def separate(design):
    """Translate a whole movable body away from Margin after ordinary seeding.

    A convex obstacle minus a convex land gives the forbidden translations
    for that pair. Try the nearest boundary of the union, then each single
    obstacle. Only keep legal moves. Keep all bodies rigid and on their side.
    """
    from shapely.geometry import MultiPoint
    from shapely.ops import nearest_points
    from . import relax
    origin = Point(0, 0)
    changes = []
    for i, body in enumerate(design.bodies):
        if body.fixed or getattr(body, "stage", None) is None:
            continue        # only a held stage module is moved off Margin (relax.legal's "margin" kind)
        denied = []
        for p in [*body.pads, *body.copper]:
            shape = body.place(p.shape)
            index = getattr(design, "margin_index", None)
            for k in index.query(shape) if index is not None else range(len(design.margin_walls)):
                wall = design.margin_walls[k]
                if not wall.intersects(shape):
                    continue
                for a in relax._convex_pieces(wall):
                    for b in relax._convex_pieces(shape):
                        g = MultiPoint((a[:, None, :] - b).reshape(-1, 2)).convex_hull
                        if g.contains(origin):
                            denied.append(g.buffer(.001))
        if not denied:
            continue
        x, y = body.x, body.y
        # Expand the forbidden region only for constraints encountered
        # by a trial. An adjacent part may block the shortest translation
        # but leave a corner available along the same wall.
        active = set()
        while True:
            q = nearest_points(origin, unary_union(denied).boundary)[1]
            distance, dx, dy = q.distance(origin), q.x, q.y
            body.x, body.y = x + dx, y + dy
            try:
                hits = {(kind, b if i == a else a) for kind, a, b, _ in relax.legal(design)
                        if i in (a, b)}
            finally:
                body.x, body.y = x, y
            if not hits:
                body.x, body.y = x + dx, y + dy
                changes.append(dict(refs=list(body.refs), before=[x, y], after=[body.x, body.y],
                                    displacement_mm=distance, conflicts=len(denied), reason="Margin copper clearance"))
                break
            before = len(denied)
            for kind, other in sorted(hits - active):
                active.add((kind, other))
                outline = body.place(body.outline)
                if kind == "overlap":
                    part = design.bodies[other]
                    blockers = [part.place(part.outline)]
                elif kind == "keepout":
                    blockers = [g for g, layers, kinds in design.keepouts
                                if "footprints" in kinds and relax._side_mask(body) & relax._keepout_mask(design, layers)]
                elif kind == "outside":
                    region = relax._region(design)
                    if region is None:
                        break
                    blockers = [region.envelope.buffer(distance + outline.length).difference(region)]
                elif kind == "margin":
                    blockers = design.margin_walls
                else:
                    continue
                lands = [body.place(p.shape) for p in [*body.pads, *body.copper]]
                shapes = lands if kind == "margin" else [outline]
                if kind == "outside":
                    shapes += lands
                for blocker in blockers:
                    if kind == "outside":
                        # A convex cover may bridge the entire board-shaped hole.
                        import shapely
                        triangles = shapely.constrained_delaunay_triangles(blocker)
                        pieces = [relax._bound_verts(t) for t in relax._merge_convex(triangles.geoms)]
                    else:
                        pieces = relax._convex_pieces(blocker)
                    for shape in shapes:
                        if shape.distance(blocker) > distance + .001:
                            continue
                        for b in relax._convex_pieces(shape):
                            for a in pieces:
                                denied.append(MultiPoint((a[:, None, :] - b).reshape(-1, 2)).convex_hull.buffer(.001))
            if before == len(denied):
                break
    return changes
