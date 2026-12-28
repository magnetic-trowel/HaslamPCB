# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Locate geometric evidence for a separately measured coupling, without editing."""
from collections import defaultdict

import shapely as sh

from .fills import drill_mask


def _mm(x):
    return float(f"{x:.7g}")


def _site(point, objects, tracks, electrodes):
    """Prefer an actual pad/via over a coincident stroke endpoint."""
    def order(item):
        shape, node = item
        return shape.distance(point), node not in electrodes, id(shape) not in tracks

    shape, node = min(objects, key=order)
    site = dict(xy_mm=[round(point.x, 6), round(point.y, 6)])
    if node in electrodes:
        site["contact"] = electrodes[node]
    elif id(shape) in tracks:
        t = tracks[id(shape)]
        site.update(uuid=t.uuid, ends_mm=[t.start, t.end], width_mm=t.width)
        if t.mid:
            site["arc_mid_mm"] = t.mid
    else:
        site["region"] = "saved copper"
    return site


def witness(snapshot, aggressors, victim, *, preserve=()):
    """Nearest in-plane edges and largest projected intersection, in board mm.

    The named victim is read-only. Source nets with any locked routing object
    are protected as in assist. Geometry locates a possible intervention, not
    the origin of a particular fraction of the measured Maxwell coefficient.
    """
    sources = {aggressors} if isinstance(aggressors, str) else set(aggressors)
    if not sources or victim in sources:
        return {"unavailable": "declare distinct source and victim nets"}
    nets = sources | {victim}
    b = snapshot.board
    fixed = set(preserve) | {t.net for group in (b.tracks, b.vias, b.zones)
                             for t in group if t.locked}
    mask = drill_mask(snapshot)
    pieces = defaultdict(list)
    for layer in snapshot.z:
        for name, shape, node in snapshot._shapes.get(layer, ()):
            if name in nets:
                pieces[name, layer].append((shape, node))
    metal = {}
    for key, objects in pieces.items():
        face = mask(key[1], sh.union_all([s for s, _ in objects]))
        if face.area > 0:
            metal[key] = face
    if {name for name, _ in metal} != nets:
        return {"unavailable": "missing source or victim copper"}
    tracks = {id(shape):t for key in metal for t,shape in snapshot._strokes.get(key, ())}
    layers = list(snapshot.z)
    best = {}
    for (target, layer), face in metal.items():
        if target != victim:
            continue
        for (source, other), active in metal.items():
            if source not in sources:
                continue
            overlap = face.intersection(active) if layer != other else None
            if overlap is not None and overlap.area > 0:
                part = max(sh.get_parts(overlap), key=lambda g:g.area)
                a = c = part.representative_point()
                kind, score = "broadside", -part.area
                how = {"projected_mm2": _mm(part.area)}
            else:
                edge = sh.shortest_line(face, active)
                a, c = sh.get_point(edge, 0), sh.get_point(edge, 1)
                kind, score = ("lateral" if layer == other else "offset"), edge.length
                how = {"gap_mm": _mm(score)}
            if layer != other:
                dz = abs(snapshot.z[layer]-snapshot.z[other])
                h = dz-(snapshot.thickness[layer]+snapshot.thickness[other])/2
                how["face_gap_mm"] = _mm(h)
                i, j = sorted((layers.index(layer), layers.index(other)))
                if j-i > 1:
                    how["intervening_layers"] = layers[i+1:j]
                if kind == "offset":
                    score = (score**2 + h**2)**.5
            if kind not in best or score < best[kind][0]:
                best[kind] = (score, source, layer, other, a, c, how)

    out = {"victim": victim}
    electrodes = snapshot._electrodes
    movable = False
    for kind in ("lateral", "broadside", "offset"):
        if kind not in best or kind == "offset" and len(best) > 1:
            continue
        _, source, layer, other, a, c, how = best[kind]
        target = _site(a, pieces[victim, layer], tracks, electrodes)
        active = _site(c, pieces[source, other], tracks, electrodes)
        out[kind] = dict(aggressor=source, preserve_source=source in fixed,
                         target=dict(layer=layer, **target), source=dict(layer=other, **active), **how)
        movable |= source not in fixed and "contact" not in active

    # A pad pair can be the closest feature regardless of how tracks are routed.
    # Point to a real exposed escape if the minimum itself cannot be moved.
    if not movable and "lateral" in out and not out["lateral"]["preserve_source"]:
        _, source, layer, *_ = best["lateral"]
        objects = pieces[source, layer]
        contacts = sh.union_all([g for g,n in objects if n in electrodes])
        route = metal[source, layer].difference(contacts)
        if route.area > 0:
            edge = sh.shortest_line(metal[victim, layer], route)
            available = [(g,n) for g,n in objects if n not in electrodes]
            if available:
                out["lateral"]["escape"] = dict(
                    gap_mm=_mm(edge.length), **_site(sh.get_point(edge, 1), available, tracks, electrodes))
                movable = True
    if movable:
        out["try"] = ("Keep victim, contacts and protected copper fixed. If permitted, offset the "
                      "marked source escape or trim its facing edge. Refill and compare C, return and pulse loss.")
    else:
        out["try"] = "Keep these contacts and protected nets fixed. Check the edge and receiver impedance."
    return out
