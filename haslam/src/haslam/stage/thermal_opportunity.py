# SPDX-License-Identifier: GPL-3.0-or-later
"""Finite thermal probes. The existing physical feedback loop owns acceptance."""

import math
from copy import copy
from types import SimpleNamespace

import numpy as np
from shapely.geometry import LineString, Point
from shapely.ops import nearest_points, unary_union

from haslam.board import transform
from haslam.route.critical_recheck import pad_poly

from . import escape, thermal


def connected(old, patch, width):
    """Keep only regions reachable through a neck of the requested diameter."""
    r = width / 2
    core = old.buffer(-r)
    return unary_union(
        [
            p.buffer(r).intersection(patch)
            for p in thermal._polys(patch.buffer(-r))
            if p.intersection(core).area > 1e-6
        ]
    )


def _terminal_components(grid, net):
    """Flood copper components from pads across the actual plated spans."""
    from shapely import STRtree

    pieces, trees, live = {}, {}, {}
    for layer in grid.names:
        polygons = list(thermal._polys(unary_union(grid.sites.get((layer, net), ()))))
        pieces[layer] = polygons
        trees[layer] = tree = STRtree(polygons)
        live[layer] = set()
        for f in grid.board.footprints:
            for p in f.pads:
                if p.net != net or p.kind == "np_thru_hole" or not escape._on(p, layer):
                    continue
                land = pad_poly(f, p, layer)
                live[layer].update(
                    i
                    for i in tree.query(land)
                    if polygons[i].intersection(land).area > 1e-6
                )

    links = []
    for v in grid.board.vias:
        if v.net != net:
            continue
        ends = [grid.names.index(l) for l in v.layers if l in grid.names]
        span = (
            grid.names if v.type == "through" else grid.names[min(ends) : max(ends) + 1]
        )
        center = Point(v.x, v.y)
        links.append(
            [
                (l, i)
                for l in span
                for i in trees[l].query(center, predicate="intersects")
            ]
        )
    changed = True
    while changed:
        changed = False
        for link in links:
            if any(i in live[l] for l, i in link):
                for l, i in link:
                    if i not in live[l]:
                        live[l].add(i)
                        changed = True
    return {l: unary_union([pieces[l][i] for i in sorted(live[l])]) for l in grid.names}


def rooted(grid, layer, net):
    """Cache per immutable thermal grid. Construct a new grid after each refill."""
    if not hasattr(grid, "_thermal_components"):
        grid._thermal_components = {}
    if net not in grid._thermal_components:
        grid._thermal_components[net] = _terminal_components(grid, net)
    return grid._thermal_components[net][layer]


def patches(room, old, hot, width, pitch, areas):
    """Match new area, excluding overlap. Clip each disk before connectivity testing."""
    near = nearest_points(hot, old)[1]
    available = connected(old, room, width)
    if available.is_empty:
        return
    # Centre on a reachable edge when the field maximum is inside a large pour.
    fresh = available.difference(old)
    if fresh.area < pitch**2:
        return
    edge = nearest_points(hot, fresh)[1]
    for label, center in [("peak", edge), ("nearest", near)]:
        if label == "nearest" and center.distance(edge) < pitch / 2:
            continue
        for target in areas:
            lo, hi = 0.0, max(width, math.sqrt(target), center.distance(fresh) + width)
            while (
                hi < room.length and fresh.intersection(center.buffer(hi)).area < target
            ):
                hi *= 2
            for _ in range(10):
                mid = (lo + hi) / 2
                if fresh.intersection(center.buffer(mid)).area < target:
                    lo = mid
                else:
                    hi = mid
            patch = connected(old, room.intersection(center.buffer(hi)), width)
            if patch.difference(old).area >= pitch**2:
                yield label, target, patch
            if target >= fresh.area:
                break
    pieces = sorted(thermal._polys(old), key=hot.distance)
    if len(pieces) > 1:
        reservoir = max(pieces[1:], key=lambda p: p.area)
        a, b = (g.buffer(-width) for g in (pieces[0], reservoir))
        if a.is_empty or b.is_empty:
            return
        line = LineString(nearest_points(a, b))
        bridge = connected(old, line.buffer(width * 1.1).intersection(room), width)
        for p in thermal._polys(bridge):
            if all(p.intersection(g).area > 1e-6 for g in (pieces[0], reservoir)):
                yield "bridge", None, p


def stitch_sites(m, net, old, room, block, hot):
    """Through barrels only, inside existing front and back copper, clear of all pads."""
    b = m.board
    _, size, drill = escape._spec(b, net)
    r = b.rules
    if drill < r.via_drill_min or size < max(r.via_min, drill + 2 * r.annular_min):
        return
    land = old.intersection(rooted(m, m.names[-1], net)).intersection(room)
    if land.is_empty:
        return
    avoid = [g.buffer(c + 0.01) for obs in block.values() for _, _, c, g in obs]
    avoid.extend(
        Point(v.x, v.y).buffer(max(v.size, v.drill + 2 * r.hole_to_hole) / 2)
        for v in b.vias
    )
    avoid.extend(
        pad_poly(f, p, l).buffer(r.hole_to_hole)
        for f in b.footprints
        for p in f.pads
        for l in m.names
        if escape._on(p, l)
    )
    free = land.difference(unary_union(avoid)).buffer(-size / 2 - 0.01)
    for _ in range(2):
        if free.is_empty:
            break
        point = nearest_points(hot, free)[1]
        yield {"xy": point.coords[0], "size_mm": size, "drill_mm": drill}
        free = free.difference(point.buffer(size + r.hole_to_hole + 0.02))


def probe(scene, layer, shape, stitches):
    """Keep the original DC injection map fixed, including for barrel probes."""
    if not stitches:
        return scene.solve((layer, shape))
    trial = copy(scene)
    m = trial.grid = copy(scene.grid)
    m.vias = m.vias.copy()
    m.lab = m.lab.copy()
    for v in stitches:
        m.vias.append(
            SimpleNamespace(
                x=v["xy"][0],
                y=v["xy"][1],
                drill=v["drill_mm"],
                layers=range(len(m.names)),
            )
        )
        m.lab[:, m.cells_in(Point(v["xy"]).buffer(v["size_mm"] / 2))] = 1
    return trial.solve()


def balanced(r):
    return (
        r["state"] == "estimated"
        and math.isfinite(r["total_W"])
        and abs(r["energy_residual_W"]) <= 1e-6 * max(1.0, r["total_W"])
    )


def survey(scene, fills, before, cells, exits, anchor, areas=(4.0, 12.0, 32.0)):
    """Return mutually exclusive choices plus the measured, including rejected, probes."""
    m = scene.grid
    if not balanced(before):
        return [], [{"state": "unbalanced_baseline"}]
    _, j, i = np.unravel_index(scene.field.argmax(), scene.field.shape)
    hot = Point(m.x0 + (i + 0.5) * m.pitch, m.y0 + (j + 0.5) * m.pitch)
    choices, rows = [], []
    for net, k, layer, width, _, room, block in thermal._rooms(
        scene, fills, cells, exits
    ):
        old = rooted(m, layer, net)
        if old.is_empty:
            continue
        local = (
            transform.flip_layer(layer, len(m.names))
            if anchor and anchor.side == "B"
            else layer
        )
        trials = [
            (kind, goal, g, [])
            for kind, goal, g in patches(room, old, hot, width, m.pitch, areas)
        ]
        if k == 0 and len(m.names) > 1:
            sites = list(stitch_sites(m, net, old, room, block, hot))
            trials.extend(
                ("stitch", None, Point().buffer(0), sites[:n])
                for n in range(1, len(sites) + 1)
            )
        seen = set()
        for kind, goal, g, vias in trials:
            # A refill can feed thousands of arc facets back into the next
            # zone. Bound that growth before raster pricing, within the room.
            if not vias:
                tol = min(0.004, width / 20)
                small = g.simplify(tol).intersection(room)
                if small.is_valid and not small.is_empty:
                    g = unary_union(
                        [
                            p
                            for p in thermal._polys(small)
                            if p.intersection(old).area > 1e-6
                        ]
                    )
            mask = (m.cells_in(g).tobytes(), len(vias))
            if mask in seen:
                continue
            seen.add(mask)
            add = g.difference(old)
            if not vias and (g.is_empty or add.area < m.pitch**2):
                continue
            after = probe(scene, layer, g, vias)
            row = {
                "net": net,
                "layer": local,
                "kind": kind,
                "target_mm2": goal,
                "added_mm2": add.area,
                "distance_mm": hot.distance(Point(vias[0]["xy"]) if vias else add),
                "via_count": len(vias),
                "state": after["state"],
            }
            rows.append(row)
            if not balanced(after):
                row["rejected"] = "nonfinite or unbalanced solve"
                continue
            gain = before["excess_K"] - after["excess_K"]
            benefits = {
                r: p["junction_C"] - after["packages"][r]["junction_C"]
                for r, p in before["packages"].items()
            }
            row.update(
                gain_K=gain,
                peak_K=after["peak_rise_K"],
                junction_C=after["junction_C"],
                total_W=after["total_W"],
                residual_W=after["energy_residual_W"],
                package_excess_K={
                    r: p["junction_C"] - p["limit_C"]
                    for r, p in after["packages"].items()
                },
            )
            if (
                gain <= 1e-5
                or after["peak_rise_K"] > before["peak_rise_K"]
                or (after["junction_C"] or 0) > (before["junction_C"] or 0)
                or set(after["high_parts"]) - set(before["high_parts"])
            ):
                row["rejected"] = "insufficient gain or regression"
                continue
            touched = sum(
                p.area
                for p in thermal._polys(old)
                if p.intersection(g).area > 1e-6
                or any(p.covers(Point(v["xy"])) for v in vias)
            )
            if anchor:
                vias = [
                    dict(
                        v,
                        xy=transform.to_local(
                            *v["xy"], anchor.x, anchor.y, anchor.rot, anchor.side
                        ),
                    )
                    for v in vias
                ]
            choices.append(
                {
                    "net": net,
                    "layer": local,
                    "thickness_mm": m.layers[k].t,
                    "geometry": thermal._encode(g, anchor),
                    "kind": kind,
                    "connected_mm2": touched,
                    "added_mm2": add.area,
                    "neck_mm": width,
                    "stitches": vias,
                    "required_vias": len(vias),
                    "connectivity": "through_both_faces" if vias else "same_layer",
                    "predicted_rise_K": row["peak_K"],
                    "predicted_junction_C": row["junction_C"],
                    "gain_K": gain,
                    "shared_package_gain_K": benefits,
                    "remaining_K": max(0.0, after["excess_K"]),
                    "target_met": after["excess_K"] <= 0,
                    "exclusive_group": "one_per_stage_then_resolve",
                    "uncertainty_K": None,
                    "scope": "fixed_current_mesh_requires_refill",
                }
            )
    # Avoid spending the physical budget on near-duplicates ahead of
    # alternative layers and lower-cost area increments.
    choices.sort(key=lambda q: (-q["gain_K"], q["added_mm2"]))
    first, rest = [], []
    used = set()
    for q in choices:
        key = q["net"], q["layer"], q["required_vias"], round(q["added_mm2"])
        (rest if key in used else first).append(q)
        used.add(key)
    return first + rest, rows


def fulfillment(request, previous, current):
    """Measure a placed request on two co-registered refills. Never prorate heat."""
    net, layer = request["net"], request["layer"]
    old = rooted(previous, layer, net)
    new = rooted(current, layer, net)
    geometry = unary_union(request["geometry"])
    delivered = (
        connected(old, new, request["neck_mm"]).difference(old).intersection(geometry)
    )
    stitches = request["stitches"]
    count = sum(
        all(
            rooted(current, face, net).covers(Point(site["xy"]))
            for face in (current.names[0], current.names[-1])
        )
        and any(
            v.net == net
            and v.type == "through"
            and math.dist((v.x, v.y), site["xy"]) < 1e-5
            and v.drill >= site["drill_mm"] - 1e-6
            and v.size >= site["size_mm"] - 1e-6
            for v in current.board.vias
        )
        for site in stitches
    )
    return {
        "delivered_mm2": delivered.area,
        "outstanding_mm2": max(0.0, request["added_mm2"] - delivered.area),
        "delivered_vias": count,
        "outstanding_vias": max(0, request["required_vias"] - count),
        "requires_resolve": True,
    }


def check_gain(request, before, after):
    """Compare a prediction with a fresh matched pair, including refill and mesh error."""
    if not (
        balanced(before)
        and balanced(after)
        and before["pitch_mm"] == after["pitch_mm"]
        and before["scope"] == after["scope"]
        and before["ambient_C"] == after["ambient_C"]
        and before["h_W_m2K"] == after["h_W_m2K"]
        and before["shortfalls"] == after["shortfalls"]
        and before["unresolved_packages"] == after["unresolved_packages"]
        and before["packages"].keys() == after["packages"].keys()
        and before["solved_rails"] == after["solved_rails"]
        and set(before["unresolved_rails"]) == set(after["unresolved_rails"])
    ):
        raise ValueError("unmatched thermal evidence")
    gain = before["excess_K"] - after["excess_K"]
    return dict(
        request,
        measured_gain_K=gain,
        uncertainty_K=abs(request["gain_K"] - gain),
        remaining_K=max(0.0, after["excess_K"]),
        target_met=after["excess_K"] <= 0,
        scope="matched_refill_discrepancy",
    )


def obstruction_moves(board, request, steps=(0.25, 0.5, 1.0)):
    """Suggest board-frame translations for an obstructed placed pour.

    Only screen pad clearance and component extents here. A placement owner
    must approve mobility, reroute, verify exits and regenerate the survey.
    """
    from shapely.affinity import translate

    shape = unary_union(request["geometry"])
    layer, net = request["layer"], request["net"]
    if shape.is_empty:
        return
    boundary = unary_union(board.outline).buffer(-board.rules.edge_clearance)
    clearance = thermal.net_clearance(board, net)
    for fp in board.footprints:
        if fp.locked or any(p.drill for p in fp.pads):
            continue
        block = unary_union(
            [
                pad_poly(fp, p, layer).buffer(
                    max(
                        clearance,
                        thermal.net_clearance(board, p.net, p.clearance or 0.0),
                    )
                )
                for p in fp.pads
                if p.net != net and escape._on(p, layer)
            ]
        )
        overlap = shape.intersection(block).area
        if overlap <= 1e-6:
            continue
        body = unary_union(transform.courtyard(fp, which="extent"))
        if body.is_empty:
            continue
        others = unary_union(
            [
                poly
                for other in board.footprints
                if other is not fp and other.side == fp.side
                for poly in transform.courtyard(other, which="extent")
            ]
        )
        for delta in steps:
            for dx, dy in ((delta, 0), (-delta, 0), (0, delta), (0, -delta)):
                proposed = translate(body, dx, dy)
                if not boundary.covers(proposed) or proposed.intersects(others):
                    continue
                if translate(block, dx, dy).disjoint(shape):
                    yield {
                        "kind": "move_component",
                        "uuid": fp.uuid,
                        "ref": fp.ref,
                        "delta_mm": (dx, dy),
                        "frame": "board",
                        "obstruction_mm2": overlap,
                        "requires_reroute": True,
                        "requires_resolve": True,
                    }
