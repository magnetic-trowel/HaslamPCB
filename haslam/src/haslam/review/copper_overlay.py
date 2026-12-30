# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Reconstruct simultaneous edits on a throwaway current-sheet model.

This is a clipping prediction, never a refill. Keep the saved and proposed
metal separate so the host can replay the exact edit and recheck the result.
"""
from collections import defaultdict
from dataclasses import replace
import math

import shapely as sh

from . import distribute as D
from . import reinforce as R
from .branch_vias import reserve
from .fill_preview import _open
from .probe import _clearance
from .refine import _pour_clearance


def _blocks(view, layer):
    """Clearance obstacles for a single *face*. A zone on B.Cu cannot
    impose its zone gap on F.Cu. Keep local pad and plated-hole rules.
    """
    b = view.board
    for n,g,_ in view._shapes[layer]:
        yield n,g,view._local_gap.get(id(g),0.)
    for n,g in view._plated.get(layer,()):
        yield n,g,b.rules.hole_clearance
    for g in view._holes:
        yield "",g,b.rules.hole_clearance
    for k in b.keepouts:
        if k.copperpour and layer in k.layers:
            yield "",k.outline,0.
    for g in b.netless.get(layer,()):
        yield "",g,0.


def _cut(shape,net,gap,obstacles,clearances):
    halos = []
    for name,body,extra in obstacles:
        if name==net:
            continue
        space = max(gap,clearances.get(name,0.),clearances[net],extra)
        if shape.distance(body)<=space:
            halos.append(body.buffer(space,quad_segs=8))
    return shape.difference(sh.union_all(halos)) if halos else shape


def build(snapshot,request,editable,*,solids_only=False):
    """Reserve solids before applying high-priority zones and old plane cuts."""
    from .stage import _widths
    view = R._view(snapshot)
    widths = _widths(snapshot.board,request,set(editable))
    old = {id(p) for by_layer in snapshot.fills.values() for parts in by_layer.values() for p in parts}
    changes = defaultdict(list)
    view._broad = {}
    for layer,items in view._shapes.items():
        view._shapes[layer] = [row for row in items if solids_only or id(row[1]) not in old]
    start = {l:len(view._shapes[l]) for l in view.z}
    start_holes = {l:len(view._plated[l]) for l in view.z}
    for i,t in enumerate(view.board.tracks):
        if t.uuid in widths and t.width!=widths[t.uuid]:
            updated = replace(t,width=widths[t.uuid])
            view.board.tracks[i] = updated
            enlarged = R._reserve(updated)
            view._broad[id(enlarged)] = t
            view._shapes[t.layer].append((t.net,enlarged,None))
    g = request.get("geometry",{})
    reserve(view,dict(tracks=g.get("tracks",()),vias=g.get("vias",())),defaultdict(list))
    if solids_only:
        return view
    rules = view.board.rules
    for l in view.z:
        changes[l].extend((n,geom,0.) for n,geom,_ in view._shapes[l][start[l]:])
        changes[l].extend((n,geom,rules.hole_clearance) for n,geom in view._plated[l][start_holes[l]:])
    clearances = {n:_clearance(view.board,n) for n in set(view.board.nets)|set(editable)|{""}}
    edge = sh.union_all(view.board.outline).buffer(-rules.edge_clearance) if view.board.outline else None
    zones = {z.uuid:z for z in view.board.zones}
    settings = {id(p):zones[row.zone] for row in view.saved.layers for p in row.polygons if row.zone in zones}
    exposed = set()
    added = defaultdict(list)
    for layer in view.z:
        obstacles = list(_blocks(view,layer))
        for item in reversed(g.get("pours",())):
            if item["layer"]!=layer:
                continue
            net = item["net"]
            shape = sh.Polygon(item["ring"])
            if edge is not None:
                shape = shape.intersection(edge)
            gap = _pour_clearance(view.board,item)
            body = _open(_cut(shape,net,gap,obstacles,clearances),D._ZONE_WEB)
            if body.is_empty:
                continue
            obstacles.append((net,body,gap))
            changes[layer].append((net,body,gap))
            added[net,layer].extend(D._areas(body))
        for n,faces in view.fills.items():
            kept = []
            for p in faces.get(layer,()):
                zone = settings.get(id(p))
                if not zone or n!=zone.net or layer not in zone.layers:
                    if changes[layer]:
                        raise ValueError("missing zone settings")
                    kept.append(p)
                    continue
                left = _cut(p,n,zone.clearance,changes[layer],clearances)
                if left is not p and left.area < p.area-D._GRID**2:
                    if n not in editable:
                        raise ValueError("would move a plane with no editable load on "+n)
                    exposed.add(n)
                    kept.extend(D._areas(_open(left,zone.min_thickness)))
                else:
                    kept.append(p)
            if layer in faces:
                faces[layer] = kept
    view._proposed = {id(g) for parts in added.values() for g in parts}
    for (n,l),parts in added.items():
        view.fills.setdefault(n,{}).setdefault(l,[]).extend(parts)
    for n,faces in view.fills.items():
        for layer,parts in faces.items():
            view._shapes[layer].extend((n,p,None) for p in parts)
    from .summary import digest
    view._overlay_identity = (digest(request), frozenset(exposed))
    return view,exposed


def affected(view, request, exposed):
    """All modeled conductors changed by a clipped child.

    Trimming a proposal can remove its last pour on a rail while leaving
    a widened track, a solid shunt or a drill. Include those nets too.
    """
    nets = {track.net for track in view._broad.values()}
    geometry = request.get("geometry",{})
    nets.update(q["net"] for key in ("vias","tracks","pours") for q in geometry.get(key,()))
    return nets | set(exposed)


def solid_access(view,flex=()):
    """Scan the predicted open apertures, including room in new trial pours."""
    solid = R._view(view)
    for layer,rows in solid._shapes.items():
        solid._shapes[layer] = [row for row in rows if id(row[1]) not in view._proposed
                                and (id(row[1]) not in view._broad or row[0] not in flex)]
    return solid

def preserve_access(solid,request,flex):
    """Sacrifice only proposed increases where needed to feed a new barrel."""
    from haslam.route.arcs import track_coords
    from .guide import Space
    room = Space(solid)
    b = solid.board
    holes = [(v["net"],sh.Point(v["at"]),v["size"]/2,v["drill"]/2)
             for v in request.get("geometry",{}).get("vias",())]
    for t in solid._broad.values():
        if t.net not in flex or t.uuid not in request.get("tracks",{}):
            continue
        width,_ = room.room(t)
        proposed = request["tracks"][t.uuid]
        if width is not None and width<proposed:
            proposed = max(t.width,math.floor((width-2.e-6)*1.e6)/1.e6)
        if holes:
            # stage._screen circumscribes the widened stroke before checking
            # vias. Keep the original gain when that exact polygon clears.
            path = sh.LineString(track_coords(t))
            scale = 2*math.cos(math.pi/64)
            envelope = None
            for n,point,land,hole in holes:
                if n==t.net:
                    continue
                gap = max(_clearance(b,n),_clearance(b,t.net))
                keep = max(land+gap,hole+b.rules.hole_clearance)
                cap = scale*(path.distance(point)-keep)
                if cap>proposed:
                    continue
                if envelope is None:
                    envelope = path.buffer(proposed/scale,quad_segs=16)
                d = point.distance(envelope)
                if d<=land or d-land<gap or d-hole<b.rules.hole_clearance:
                    proposed = max(t.width,math.floor((cap-2.e-6)*1.e6)/1.e6)
                    envelope = None
        request["tracks"][t.uuid] = proposed
