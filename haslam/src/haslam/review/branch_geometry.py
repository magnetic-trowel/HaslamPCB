# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Two-terminal switch branch visibility routing. No board writes or solver calls."""
from collections import defaultdict
from dataclasses import dataclass
from heapq import heappush, heappop
from math import cos, dist, floor, pi, sqrt

import numpy as np
import shapely as sh

from .probe import _clearance


@dataclass
class Chain:
    net: str
    contacts: tuple
    tracks: list
    vias: list

    @property
    def ids(self):
        return {x.uuid for x in self.tracks+self.vias}

    @property
    def area(self):
        return sum(t.width*dist(t.start,t.end) for t in self.tracks)

    @property
    def squares(self):
        return sum(dist(t.start,t.end)/t.width for t in self.tracks)


def chains(s,net):
    """Cut at pads, never at arbitrary vertices in energized copper."""
    if s.fills.get(net) or not s.pads.get(net):
        return
    pads = s.pads[net]
    if len({p[0] for p in pads}) != len(pads):
        return
    ts = [t for t in s.board.tracks if t.net == net]
    vs = [v for v in s.board.vias if v.net == net]
    # A flat set of same-net strokes, where geometries joining only inside
    # a pad can remain as branches independently connected to that pad.
    ids = {t.uuid:i for i,t in enumerate(ts+vs)}
    if len(ids)!=len(ts)+len(vs) or not all(ids) or not ts:
        return
    edges, hits = defaultdict(set), defaultdict(set)
    for layer in s.z:
        rows = [(ids[t.uuid],g) for t,g in s._strokes.get((net,layer),())]
        rows += [(ids[v.uuid],sh.Point(v.x,v.y).buffer(v.size/2)) for v in vs if layer in v.layers]
        lands = {p:g for p,g,layers in pads if layer in layers}
        cover = sh.union_all(list(lands.values()))
        tree = sh.STRtree([g for _,g in rows])
        for i,g in rows:
            hits[i].update(p for p,x in lands.items() if x.intersects(g))
            for j in tree.query(g,predicate="intersects"):
                k,x = rows[j]
                if i!=k and not cover.covers(g.intersection(x)):
                    edges[i].add(k)
    todo = set(ids.values())
    while todo:
        walk, seen, pins = [min(todo)], set(), set()
        while walk:
            i = walk.pop()
            if i in seen:
                continue
            seen.add(i)
            pins.update(hits[i])
            walk.extend(edges[i])
        todo -= seen
        if len(pins)!=2 or any((ts+vs)[i].locked for i in seen):
            continue
        pieces = [t for i,t in enumerate(ts) if i in seen]
        barrels = [v for i,v in enumerate(vs,len(ts)) if i in seen]
        if (not pieces or any(t.mid for t in pieces)
                or any(set(v.layers)!=set(s.z) or v.type not in ("through","through_hole","") for v in barrels)):
            continue
        yield Chain(net,tuple(sorted(pins)),pieces,barrels)


def allowed(s,net,layer,remove,reservations,protected):
    """Continuous copper room before the half-width offset."""
    b = s.board
    cut = {id(g) for (n,l),rows in s._strokes.items() if l==layer
           for t,g in rows if t.uuid in remove}
    refill = {id(g) for r in s.saved.layers if r.net and r.net not in protected and
              r.layer==layer and r.status=="saved_unverified" for g in r.polygons}
    # Movable vias are left as keepouts unless a negotiation explicitly drops
    # the barrel. Only the corresponding holes can then be released.
    excluded = {(v.net,round(v.x,6),round(v.y,6)) for v in b.vias if v.uuid in remove}
    def via(n,g):
        return excluded and (n,round(g.centroid.x,6),round(g.centroid.y,6)) in excluded
    gap = _clearance(b,net)
    skip = cut|refill
    obstacles = [g.buffer(max(gap,_clearance(b,n),s._local_gap.get(id(g),0.)))
                 for n,g,node in s._shapes[layer] if n!=net and id(g) not in skip
                 and not (str(s._electrodes.get(node,"")).startswith("via(") and via(n,g))]
    obstacles += [g.buffer(b.rules.hole_clearance) for n,g in s._plated[layer] if n!=net and not via(n,g)]
    obstacles += [g.buffer(b.rules.hole_clearance) for g in s._holes]
    obstacles += [k.outline for k in b.keepouts if k.tracks and layer in k.layers]
    for n,l,w,x,y in reservations:
        if l==layer and n!=net:
            obstacles.append(sh.LineString([x,y]).buffer(max(gap,_clearance(b,n))+w/2))
    return sh.union_all(b.outline).buffer(-b.rules.edge_clearance).difference(sh.union_all(obstacles))


def path(room, a,b,w):
    """A visibility graph on the eroded free space. Every chord must be covered."""
    # Non-inscribed envelope for the round stroke ends plus CAD grid slack.
    avail = room.buffer(-w/(2*cos(pi/64))-0.002)
    start,end = sh.Point(a),sh.Point(b)
    region = next((g for g in sh.get_parts(avail) if g.covers(start) and g.covers(end)),None)
    if region is None:
        return
    sh.prepare(region)
    if region.covers(sh.LineString([a,b])):
        return [a,b]
    # Sample a second inward offset so sight lines can turn tightly without
    # enumerating every polygonized arc vertex. The exact first region gates them.
    outline = region.buffer(-w/24).simplify(w/32)
    p = sh.get_coordinates(outline)
    # Limit visibility work on distant islands without changing local arc sampling.
    if len(p)>2048:
        d = max(dist(a,b),w)
        p = p[np.all((p>=np.minimum(a,b)-d)&(p<=np.maximum(a,b)+d),axis=1)]
    if not len(p) or len(p)>2048:
        return
    pts = np.unique(p.round(6),axis=0)
    points = np.vstack(([a,b],pts))
    remaining = np.ones(len(points),bool)
    costs = np.full(len(points),np.inf)
    costs[0] = 0
    parent = {}
    queue = [(dist(a,b),0)]
    while queue:
        _,i = heappop(queue)
        if not remaining[i]:
            continue
        remaining[i] = False
        if i == 1:
            route = [b]
            while i:
                i = parent[i]
                route.append(tuple(map(float,points[i])))
            return route[::-1]
        scores = np.linalg.norm(points-points[i],axis=1)+costs[i]
        ids = np.nonzero(remaining & (scores<costs))[0]
        if not len(ids):
            continue
        starts = np.broadcast_to(points[i],(len(ids),2))
        lines = sh.linestrings(np.stack((starts,points[ids]),axis=1))
        for j in ids[sh.covers(region,lines)]:
            parent[j] = i
            costs[j] = scores[j]
            heappush(queue,(scores[j]+dist(points[j],b),j))


def segments(net,l,w,p):
    return [(net,l,w,tuple(round(v,6) for v in a),tuple(round(v,6) for v in b))
            for a,b in zip(p,p[1:]) if dist(a,b)>1e-6]


def reroute(s,branch,remove,reserved,protected,widths):
    ports = {name:(tuple(g.centroid.coords[0]),layers) for name,g,layers in s.pads[branch.net]}
    (a,la),(b,lb) = [ports[k] for k in branch.contacts]
    for layer in sorted(set(la)&set(lb)):
        room = allowed(s,branch.net,layer,remove,reserved,protected)
        for w in widths:
            line = path(room,a,b,w)
            if line:
                yield segments(branch.net,layer,w,line)


def move_barrel(s,t,removed,power,protected):
    """Keep the remote tap via. Escape the supply pad locally, then jump under the corridor."""
    if len(t.vias)!=2 or set(s.z)!={"F.Cu","B.Cu"}:
        return
    net = t.net
    pads = {name:(g,layers) for name,g,layers in s.pads[net]}
    a,b = (pads[c] for c in t.contacts)
    if a[1]!=b[1] or len(a[1])!=1:
        return
    front, = a[1]
    back, = set(s.z)-{front}
    w = min(e.width for e in t.tracks)
    faces = {l:allowed(s,net,l,removed,power,protected) for l in (front,back)}
    for launch,target in ((a,b),(b,a)):
        x,y = [tuple(m[0].centroid.coords[0]) for m in (launch,target)]
        hold,moved = sorted(t.vias,key=lambda v:dist(y,(v.x,v.y)))
        dest = (hold.x,hold.y)
        size,drill = moved.size,moved.drill
        radius = size/2
        keep = path(faces[front],y,dest,w)
        if not keep:
            continue
        zone = faces[front].intersection(faces[back]).buffer(-radius-.005)
        # No via-in-pad. Use only the donor's original drill technology.
        forbidden = [g for rows in s.pads.values() for _,g,_ in rows]
        forbidden.extend(k.outline for k in s.board.keepouts if k.vias)
        forbidden.extend(sh.Point(v.x,v.y).buffer(v.size/2)
                         for v in s.board.vias if v.uuid!=moved.uuid)
        zone = zone.difference(sh.union_all(forbidden).buffer(radius+_clearance(s.board,net)))
        ring = launch[0].buffer(radius+_clearance(s.board,net)+w)
        inside = zone.intersection(ring)
        choices = [g.representative_point() for g in sh.get_parts(inside) if g.area]
        choices.extend(sh.Point(v) for v in sh.get_coordinates(ring) if zone.contains(sh.Point(v)))
        for point in sorted(choices,key=lambda g:g.distance(sh.Point(dest))+g.distance(sh.Point(x))):
            via = (round(point.x,6),round(point.y,6))
            launch_line = path(faces[front],x,via,w)
            if not launch_line:
                continue
            link = path(faces[back],via,dest,w)
            if link:
                lines = (segments(net,front,w,launch_line)+segments(net,back,w,link)
                         +segments(net,front,w,keep))
                yield lines,(net,*via,size,drill),hold.uuid
                break


def expand(room,track,cap):
    """Release local bottlenecks instead of setting the entire leg to its narrowest chord."""
    net,layer,w,a,b = track
    count = max(1,min(512,int(dist(a,b)/w)))
    points = np.linspace(a,b,count+1).round(6)
    widths = [w]
    while widths[-1] < cap:
        widths.append(min(widths[-1]*2,cap))
    # Quantize to a small width ladder and merge adjacent equal chords.
    spans = []
    for x,y in zip(points,points[1:]):
        line = sh.LineString([x,y])
        limit = 2*(line.distance(room.boundary)-.002) if room.covers(line) else w
        target = max([w]+[u for u in widths if u<=limit])
        if spans and target==spans[-1][0]:
            spans[-1] = target,spans[-1][1],y
        else:
            spans.append((target,x,y))
    return [(net,layer,width,tuple(map(float,x)),tuple(map(float,y))) for width,x,y in spans]


def stretch(s,arm,variant,protected,cap):
    """Spread along the fresh corridor, treating the exchanged tap as an obstacle."""
    moved = variant.get("vias",[])
    reserves = [t for t in variant["tracks"] if t[0]!=arm.net]
    rooms, out = {},[]
    for t in variant["tracks"]:
        net,l,w,a,b = t
        if net!=arm.net:
            out.append(t)
            continue
        if l not in rooms:
            zone = allowed(s,net,l,set(variant["remove"]),reserves,protected)
            for n,x,y,size,drill in moved:
                radius = max(max(_clearance(s.board,n),_clearance(s.board,net))+size/2,
                             s.board.rules.hole_clearance+drill/2)
                zone = zone.difference(sh.Point(x,y).buffer(radius))
            rooms[l] = zone
        out.extend(expand(rooms[l],t,cap))
    if any(t[2]>max(v[2] for v in variant['tracks'] if v[0]==arm.net) for t in out if t[0]==arm.net):
        return dict(variant,tracks=out,mode=variant["mode"]+"-spread")


def choices(s,net,flow,taps,protected):
    """Open the highest resistance path first. Negotiate a tap only if direct routing fails."""
    minimum = s.board.rules.track_min
    for arm in sorted(chains(s,net),key=lambda a:-a.squares):
        a,b = arm.contacts
        if flow.get(a,0)*flow.get(b,0)>=0:
            continue
        mouths = [min(g.bounds[2]-g.bounds[0],g.bounds[3]-g.bounds[1])
                  for key,g,_ in s.pads[net] if key in arm.contacts]
        cap = max(minimum,round(max(mouths),4))
        widths = sorted({minimum,round(sqrt(minimum*cap),4),round(min(mouths),4),cap},reverse=True)
        widths = [w for w in widths if w>=minimum]
        found = False
        for t in (None,*taps):
            if found:
                break
            remove = arm.ids | (t.ids if t else set())
            for tracks in reroute(s,arm,remove,[],protected,widths):
                candidate = dict(through=arm.contacts,tracks=tracks,remove=sorted(remove))
                if t:
                    extra = next(reroute(s,t,remove,tracks,protected,
                                         [min(e.width for e in t.tracks)]),None)
                    if not extra:
                        relocation = next(move_barrel(s,t,remove,tracks,protected),None)
                        if not relocation:
                            continue
                        extra,via,kept = relocation
                        candidate.update(remove=sorted(remove-{kept}),vias=[via])
                    candidate.update(donor=t.contacts,tracks=tracks+extra)
                v = stretch(s,arm,dict(candidate,mode="path"),protected,cap) or candidate
                conductors = [(w,dist(a,b)) for n,l,w,a,b in v["tracks"] if n==net]
                if (not arm.vias and sum(ln/w for w,ln in conductors)>=arm.squares
                        and sum(ln*w for w,ln in conductors)>=arm.area):
                    continue
                yield v
                found = True
                break
