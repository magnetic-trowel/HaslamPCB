# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Offer short return accesses to a shared reference, including a new reference.

The caller must refill, check DRC and specialist retention, and score the
result. A geometric connection proposal alone is not an electrical result.
"""
from collections import defaultdict

import shapely as sh

from haslam.route.critical_recheck import pad_poly
from . import opportunities, rail_search
from .copper import _via_spec
from .integrate import board_inside


def _contacts(board, cells, ground):
    # Host ports and loads can carry the same current as the stage. Do not
    # stitch every unrelated ground or the return of a feedback divider.
    members = {ref for c in cells for role in ("controller", "switches", "input_caps", "output_caps")
               for ref in c.get("roles", {}).get(role, ())}
    rails = {c["nets"][n] for c in cells for n in ("vin", "vout")}
    feedback = {ref for c in cells for ref in c.get("roles", {}).get("feedback", ())}
    for f in board.footprints:
        if "dnp" in (f.attrs or ()) or f.ref in feedback:
            continue
        if f.ref not in members and not any(p.net in rails for p in f.pads):
            continue
        for p in f.pads:
            if p.net == ground and p.kind != "np_thru_hole":
                yield f, p, pad_poly(f, p)


def _along_return(land, faces, sites, clear, radius):
    """Approach the terminal along actual connected metal on its own side."""
    face = next((g for g in faces if g.intersects(land)), None)
    if face is None:
        return None
    # Prefer a drill on an existing wide stroke. If that is unavailable,
    # let a short collar join to the flank of a narrow section.
    for margin in (0., radius, 2*radius):
        reach = sites.intersection(face.buffer(margin))
        if reach.is_empty:
            continue
        line = sh.shortest_line(land, reach)
        at = sh.Point(line.coords[-1])
        bridge = sh.shortest_line(face, at)
        collar = bridge.buffer(radius).intersection(clear)
        if any(core.intersects(face) and core.covers(at) for core in sh.get_parts(collar.buffer(-.125))):
            return line, at, collar
    return None


def propose(board, fills, cells, seed, *, parallel=False, follow=False):
    """Return additive polygons, through vias and the evidence for one domain."""
    report = dict(mode="return_access", contacts=[], direct=[], skipped=[], parallel=parallel, follow=follow)
    layers = board.stackup.copper
    inside = board_inside(board)
    if not cells or len(layers) < 2 or inside is None or inside.is_empty:
        return [], [], report
    grounds = sorted({c["nets"]["gnd"] for c in cells})
    ground = grounds[seed % len(grounds)]
    cells = [c for c in cells if c["nets"]["gnd"] == ground]
    pads = list(_contacts(board, cells, ground))
    if len(pads) < 2:
        return [], [], report
    # Prefer the image layer for the side with most surface terminals.
    counts = {l:sum(not p.drill and l in p.layers for _, p, _ in pads) for l in layers}
    source = max(counts, key=counts.get)
    dest, spacing = rail_search.references(board, fills, cells)[ground, source]
    size, drill, gap = _via_spec(board, ground)
    radius = size / 2
    gap = max(gap, .2) + .015  # additive zone clearance and outline simplification
    report.update(net=ground, layer=dest, spacing_mm=spacing)
    quiet = tuple({n for c in cells for n in c.get("sensitive", ())})
    voids = tuple(k.outline for k in board.keepouts if k.vias)
    ctx = opportunities.Routing(board, fills, {}, {}, (ground,), (), quiet, voids=voids)
    metal, lands, blocked = opportunities.captures(ctx)
    faces = {}
    forbidden = defaultdict(list)
    for (n, layer), g in metal.items():
        if n != ground:
            forbidden[layer].append(g)
    for (n, layer), gs in lands.items():
        if n != ground:
            forbidden[layer].extend(gs)
    for v in board.vias:
        if v.net != ground:
            for l in layers:
                forbidden[l].append(sh.Point(v.x, v.y).buffer(v.size/2))
    for zone in [*board.zones, *board.keepouts]:
        if zone.outline is not None and (getattr(zone, "copperpour", False) or getattr(zone, "locked", False)):
            for l in zone.layers:
                forbidden[l].append(zone.outline)
    clear = {l:inside.difference(sh.union_all(forbidden[l]).buffer(gap)) for l in layers}
    # A barrel crosses every layer. Exclude even same-net lands, existing
    # holes and route keepouts. No via-in-pad manufacturing assumption.
    free = inside.buffer(-radius).difference(
        sh.union_all([blocked, *(g for gs in forbidden.values() for g in gs)]).buffer(radius + gap))
    # Offer a compact reference under this port group, or use the connected
    # free region. Both preserve the actual filled foreign copper.
    sheet = clear[dest]
    if (seed // len(grounds)) % 2 == 0:
        sheet = sheet.intersection(sh.union_all([g for _, _, g in pads]).convex_hull.buffer(spacing + size))
    old = sh.union_all(fills.get(ground, {}).get(dest, []))
    pieces = [g for g in sh.get_parts(sheet) if g.geom_type == "Polygon" and not g.buffer(-radius).is_empty]
    patches, taps = [], []
    def spans(v, side):
        ends = [layers.index(l) for l in v.layers]
        return all(min(ends) <= layers.index(l) <= max(ends) for l in (side, dest))
    # Existing through contacts and new taps must reach the same conductive
    # region. Never add a detached sheet or an isolated, floating barrel.
    for piece in sorted(pieces, key=lambda g:-g.area):
        sites = piece.buffer(-radius).intersection(free)
        direct = []
        proposals = []
        follow_lands = {}
        for f, p, land in pads:
            name = f"{f.ref}.{p.number}"
            if dest in p.layers or "*.Cu" in p.layers:
                if piece.intersection(land).area > 0:
                    direct.append(name)
                    continue
                # A through pin may have an antipad in the chosen image.
                # Access the image from its other side just as for an SMD.
            if sites.is_empty:
                continue
            side = next((l for l in layers if l != dest and (l in p.layers or "*.Cu" in p.layers)), None)
            if not side:
                continue
            line = sh.shortest_line(land, sites)
            target = sh.Point(line.coords[-1])
            collar = sh.union_all([land, target.buffer(radius)]).convex_hull
            # Allow asymmetric growth against a neighbouring land. Require
            # the useful core to survive the additive zone's minimum width.
            collar = collar.intersection(clear[side])
            indirect = False
            if line.length > spacing + size or not any(
                    core.intersects(land) and core.covers(target) for core in sh.get_parts(collar.buffer(-.125))):
                if not follow:
                    continue
                if side not in faces:
                    faces[side] = sh.get_parts(sh.union_all([metal.get((ground, side)), *lands[ground, side]]))
                alternative = _along_return(land, faces[side], sites, clear[side], radius)
                if alternative is None:
                    continue
                line, target, collar = alternative
                follow_lands[name] = land
                indirect = True
            if any(v.net == ground and spans(v, side)
                   and piece.covers(sh.Point(v.x, v.y)) and land.distance(sh.Point(v.x, v.y)) <= line.length
                   for v in board.vias):
                continue
            if parallel and not indirect:
                # A separate landing enlarges the entry into the shared
                # plane and shares the finite barrel resistance. Discount
                # the first drill, then find another legal contact nearby.
                space = sites.difference(target.buffer(size + gap + .001, quad_segs=32))
                if not space.is_empty:
                    other = sh.shortest_line(land, space)
                    at = sh.Point(other.coords[-1])
                    pair = sh.union_all([land, target.buffer(radius), at.buffer(radius)]).convex_hull
                    pair = pair.intersection(clear[side])
                    if other.length <= spacing + size and any(
                            core.intersects(land) and core.covers(target) and core.covers(at)
                            for core in sh.get_parts(pair.buffer(-.125))):
                        proposals.append((other.length, name, side, at, pair, False))
            proposals.append((line.length, name, side, target, collar, indirect))
        if len(direct) + len(proposals) < 2:
            continue
        new = []
        for length, name, side, point, collar, indirect in sorted(proposals, key=lambda row:row[:2]):
            if any(point.distance(item[3]) < size + gap for item in new):
                if not indirect:
                    report["skipped"].append(name)
                    continue
                other_sites = sites.difference(sh.union_all([i[3] for i in new]).buffer(size + gap + .001,
                                                                                       quad_segs=32))
                alternative = _along_return(follow_lands[name], faces[side], other_sites, clear[side], radius)
                if alternative is None:
                    report["skipped"].append(name)
                    continue
                line, point, collar = alternative
                length = line.length
            zones = list(rail_search.outlines(collar, ground, side))
            if zones:
                new.append((name, side, length, point, zones, indirect))
        if len(set(direct) | {item[0] for item in new}) < 2:
            continue
        if not old.covers(piece):
            patches.extend(rail_search.outlines(piece, ground, dest))
        report["direct"].extend(direct)
        for name, side, length, point, zones, indirect in new:
            patches.extend(zones)
            taps.append(dict(net=ground, x=point.x, y=point.y, size=size, drill=drill))
            report["contacts"].append(dict(pad=name, layer=side, access_mm=length, along_return=indirect))
        if patches:
            break
    return patches, taps, report
