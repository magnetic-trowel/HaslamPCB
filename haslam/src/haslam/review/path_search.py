# SPDX-License-Identifier: GPL-3.0-or-later
"""Steer explicitly permitted strokes while preserving waypoints and widths.

Use the same constrained Delaunay mesh and funnel as the host tautener.
Each complete candidate goes back through the ordinary exact solid check.
"""
from collections import defaultdict
from copy import copy
import heapq
import math

import shapely as sh

from haslam.board.model import Track
from haslam.route.taut_geom import Mesh, funnel
from . import access_guard, stage
from .guide import Space
from .layout_links import _option, _paths, _detours
from .probe import _clearance


def _channel(poly, start, end):
    """Find a corridor through edge-adjacent triangles and pull its string taut."""
    mesh = Mesh(poly)
    src,dst = mesh.locate(start),mesh.locate(end)
    if src is None or dst is None:
        return
    costs = {src:0.}
    back,locations = {},{src:start,dst:end}
    queue = [(math.dist(start,end),src)]
    closed = set()
    while queue:
        _,i = heapq.heappop(queue)
        if i in closed:
            continue
        closed.add(i)
        if i==dst:
            portals = []
            while i!=src:
                i,edge = back[i]
                portals.append(edge)
            return [stage._point(v) for v,_,_ in funnel(mesh.xy,portals[::-1],start,end)]
        tri = mesh.tris[i]
        for edge,j in enumerate(tri.nb):
            if j is None or j in closed:
                continue
            if j not in locations:
                locations[j] = mesh.polys[j].centroid.coords[0]
            cost = costs[i]+math.dist(locations[i],locations[j])
            if cost<costs.get(j,math.inf):
                back[j] = (i,(tri.v[(edge+1)%3],tri.v[edge]))
                costs[j] = cost
                heapq.heappush(queue,(cost+math.dist(locations[j],end),j))


def _region(space,n,l,w):
    s=space.snapshot
    b=s.board
    def grow(r):
        # Circumscribe rounded corners and keep 2 editor units for rounding.
        return (r+w/2+2.e-6)/math.cos(math.pi/32)
    inner=space.outline.buffer(-grow(b.rules.edge_clearance+b.rules.max_error),quad_segs=8)
    parts=[]
    for gap,tree in space._groups(n,l):
        parts.extend(sh.buffer(tree.geometries,grow(gap),quad_segs=8))
    parts.extend(g.buffer(grow(b.rules.hole_clearance+.002),quad_segs=8) for g in s._holes)
    parts.extend(k.outline.buffer(grow(b.rules.max_error),quad_segs=8) for k in b.keepouts
                 if k.tracks and l in k.layers)
    for net,shape,radius in space.added[l]:
        if net!=n:
            gap=max(_clearance(b,n),_clearance(b,net))
            parts.append(shape.buffer(grow(radius+gap),quad_segs=8))
    return inner.difference(sh.union_all(parts)) if parts else inner


def _path_window(a,b,length,pad):
    """Enclose the ellipse of every path shorter than a legal incumbent."""
    dx,dy = b[0]-a[0],b[1]-a[1]
    x,y = (a[0]+b[0])/2,(a[1]+b[1])/2
    rx = .5*math.sqrt(max(0.,length*length-dy*dy))+pad
    ry = .5*math.sqrt(max(0.,length*length-dx*dx))+pad
    return sh.box(x-rx,y-ry,x+rx,y+ry)


def _detour(space,n,l,w,a,b,*,local=False):
    paths=[]
    def test(pts):
        if pts and pts[0]==a and pts[-1]==b and all(x!=y for x,y in zip(pts,pts[1:])):
            if _option(space,n,l,w,pts):
                paths.append(pts)

    for pts in _paths(a,b):
        test(pts)
        if paths and len(paths[0])==2:
            return paths[0]
    for pts in _detours(space,n,l,w,a,b):
        test(pts)
    try:
        area=_region(space,n,l,w)
        def visit(region):
            for g in sh.get_parts(region):
                if g.geom_type=="Polygon" and g.covers(sh.MultiPoint([a,b])):
                    test(_channel(g,a,b))

        if local:
            # Bound the costly triangulation only for hypothetical projections.
            # Even the local candidate must pass _option against the full board.
            bound = min((sum(map(math.dist,p,p[1:])) for p in paths),default=2*math.dist(a,b))
            try:
                visit(area.intersection(_path_window(a,b,bound,w)))
            except sh.errors.GEOSException:
                pass
        if not local or not paths:
            visit(area)
    except sh.errors.GEOSException:
        pass
    if paths:
        return min(paths,key=lambda pts:(sum(map(math.dist,pts,pts[1:])),len(pts)))


def _miter(a,b,c,d):
    """Intersection in front of a and behind d with a non-reversing turn."""
    u,v = b[0]-a[0],b[1]-a[1]
    x,y = d[0]-c[0],d[1]-c[1]
    det = u*y-v*x
    if not det or u*x+v*y<0:
        return
    p,q = d[0]-a[0],d[1]-a[1]
    t,s = (p*y-q*x)/det, (u*q-v*p)/det
    if t<=0 or s<=0:
        return
    try:
        return stage._point((a[0]+u*t,a[1]+v*t))
    except ValueError:
        # A nearly parallel pair can intersect outside the editor grid.
        return None


def tidy(space, net, layer, width, points):
    """Replace runs of tiny tangent chords while staying inside both trace tubes."""
    pts = list(points)
    i = 0
    while i+3<len(pts):
        direction = 0
        j = i+2
        while j<len(pts):
            a,b,c = pts[j-2:j+1]
            turn = (b[0]-a[0])*(c[1]-b[1])-(b[1]-a[1])*(c[0]-b[0])
            if direction*turn<0:
                break
            if turn:
                direction = turn
            j += 1
        for k in range(j-1,i+2,-1):
            arc = sh.LineString(pts[i:k+1])
            z = _miter(pts[i],pts[i+1],pts[k-1],pts[k])
            if z is None or z in (pts[i],pts[k]):
                continue
            legs = [pts[i],z,pts[k]]
            simple = sh.LineString(legs)
            if (not arc.buffer(width/2).covers(simple) or not simple.buffer(width/2).covers(arc)
                    or not _option(space,net,layer,width,legs)):
                continue
            pts[i+1:k] = [z]
            break
        i += 1
    if len(pts)>=len(points):
        return
    source,trial = sh.LineString(points),sh.LineString(pts)
    if (trial.is_simple and trial.buffer(width/2).covers(source) and source.buffer(width/2).covers(trial)
            and _option(space,net,layer,width,pts)):
        return pts


def _space(s,geometry,intent):
    view=copy(access_guard.constrained(s,access_guard.regions(intent)))
    view._shapes=defaultdict(list,{l:list(r) for l,r in view._shapes.items()})
    view._plated=defaultdict(list,{l:list(r) for l,r in view._plated.items()})
    for v in geometry["vias"]:
        center=sh.Point(v["at"])
        land=center.buffer(v["size"]/2/math.cos(math.pi/64),quad_segs=16)
        hole=center.buffer(v["drill"]/2/math.cos(math.pi/64),quad_segs=16)
        for l in s.z:
            view._shapes[l].append((v["net"],land,None))
            view._plated[l].append((v["net"],hole))
    return Space(view)


def _joints(s,g):
    """Retain same-net branch points, including crossings without an authored vertex."""
    related=defaultdict(list)
    for i,t in enumerate(g["tracks"]):
        related[t["net"],t["layer"]].append((i,sh.LineString([t["start"],t["end"]])))
    joints={}
    for (net,layer),tracks in related.items():
        vias=[sh.Point(v["at"]) for v in g["vias"] if v["net"]==net]
        pads=[geom.centroid for _,geom,layers in s.pads[net] if layer in layers and not geom.is_empty]
        for i,line in tracks:
            anchors=set(line.coords)
            for j,other in tracks:
                if j!=i and line.intersects(other):
                    for p in sh.get_coordinates(line.intersection(other)):
                        anchors.add(stage._point(p.tolist()))
            for p in pads+vias:
                if line.distance(p)<.5e-6:
                    anchors.add(stage._point(p.coords[0]))
            joints[i]=sorted(anchors,key=lambda p:(line.project(sh.Point(p)),p))
    return joints


def alternatives(s,geometry,steer,intent,rejected):
    tracks=geometry["tracks"]
    joints=_joints(s,geometry)
    todo=[i for i,t in enumerate(tracks) if t["net"] in steer]
    held=[i for i,t in enumerate(tracks) if t["net"] not in steer]
    orders=[todo,todo[::-1],sorted(todo,key=lambda i:-tracks[i]["width"])]
    seen,offered=set(),set()
    for order in orders:
        if tuple(order) in seen:
            continue
        seen.add(tuple(order))
        name="path"+str(len(seen))
        space=_space(s,geometry,intent)
        replacements={}
        changes=[]
        for i in held:
            t=tracks[i]
            space.added[t["layer"]].append((t["net"],sh.LineString([t["start"],t["end"]]),t["width"]/2))
        for i in order:
            t=tracks[i]
            n,l,w=t["net"],t["layer"],t["width"]
            a,b=tuple(t["start"]),tuple(t["end"])
            direct=(a,b)
            if _option(space,n,l,w,direct):
                pts=direct
            else:
                pts=[a]
                for x,y in zip(joints[i],joints[i][1:]):
                    path=_detour(space,n,l,w,x,y)
                    if not path:
                        break
                    pts.extend(path[1:])
                if pts[-1]!=b:
                    _,obstacle=space.room(Track("",n,l,w,a,b))
                    rejected.append(dict(id=name,segment=i,net=n,from_mm=list(a),to_mm=list(b),
                                         blocker=obstacle,reason="No full-width path at these waypoints"))
                    break
                changes.append(dict(segment=i,net=n,layer=l,width=w,points=[list(p) for p in pts]))
            space.added[l].append((n,sh.LineString(pts),w/2))
            replacements[i]=[dict(t,start=list(u),end=list(v)) for u,v in zip(pts,pts[1:])]
        else:
            if not changes:
                continue
            rows=[r for i,t in enumerate(tracks) for r in replacements.get(i,[t])]
            key=tuple((t["net"],t["layer"],t["width"],*t["start"],*t["end"]) for t in rows)
            if key not in offered:
                offered.add(key)
                yield name,dict(geometry,tracks=rows),changes

def reseat(s,geometry,nets):
    """Project a through-via off a same-net pad if the anchor remains inside the old land.

    Both the named drill and every coincident endpoint move together. All
    other points stay fixed. Do not invent a bridge on a different layer.
    """
    from shapely.ops import nearest_points
    moved,events,holes = {},[],[]
    tracks=geometry["tracks"]
    for i,v in enumerate(geometry["vias"]):
        n=v["net"]
        old=tuple(v["at"])
        if n not in nets:
            holes.append(v)
            continue
        center=sh.Point(old)
        radius=v["size"]/2
        limits=[]
        for _,g,layers in s.pads.get(n,[]):
            margin=max(radius,v["drill"]/2+s.board.rules.hole_to_hole if len(layers)>1 else 0.)
            if g.distance(center)<=margin+radius:
                limits.append(g.buffer((margin+3.e-6)/math.cos(math.pi/64),quad_segs=16))
        if not limits:
            holes.append(v)
            continue
        free=center.buffer(radius,quad_segs=16).difference(sh.union_all(limits))
        if free.covers(center) or free.is_empty:
            holes.append(v)
            continue
        _,point=nearest_points(center,free)
        coords=stage._point(point.coords[0])
        if math.dist(coords,old)>radius or coords==old:
            holes.append(v)
            continue
        # A via riding the middle of an authored segment is not a movable endpoint.
        if any(t["net"]==n and t["start"]!=v["at"] and t["end"]!=v["at"] and
               sh.LineString([t["start"],t["end"]]).distance(center)<=t["width"]/2+radius
               for t in tracks):
            holes.append(v)
            continue
        moved[n,old]=list(coords)
        holes.append(dict(v,at=list(coords)))
        events.append(dict(via=i+1,net=n,was=v["at"],at=list(coords)))
    if events:
        def shift(t):
            return dict(t,**{k:moved.get((t["net"],tuple(t[k])),t[k]) for k in ("start","end")})
        updated=list(map(shift,tracks))
        if all(t["start"]!=t["end"] for t in updated):
            return dict(geometry,vias=holes,tracks=updated),events


def balanced(s,geometry,floors,intent):
    """Jointly fit opposing tracks. Change only the widths allowed by the author.

    The geometry screen provides exact single-track envelopes and symmetric
    two-track constraints. No inference of current from the requested widths.
    The output still needs remeasurement after actual refill.
    """
    from .width_fit import _fit
    space=_space(s,geometry,intent)
    units=1_000_000
    tracks=geometry["tracks"]
    requested={}
    lower={}
    cap=[]
    pairs=[]
    groups=defaultdict(list)
    for i,t in enumerate(tracks):
        n,l,w,a,b=(t[k] for k in ("net","layer","width","start","end"))
        requested[i]=round(w*units)
        lower[i]=round(floors.get(n,w)*units)
        room,_=space.room(Track("",n,l,w,tuple(a),tuple(b)))
        if room is not None and room<w:
            cap.append((i,math.floor(room*units)-2))
        groups[l].append((i,n,sh.LineString([a,b])))
    for rows in groups.values():
        tree=sh.STRtree([r[2] for r in rows])
        gaps={net:_clearance(s.board,net) for _,net,_ in rows}
        reach=max(requested[i] for i,_,_ in rows)/units+max(gaps.values())
        for i,n,line in rows:
            for v in tree.query(line,predicate="dwithin",distance=reach):
                j,m,spine=rows[v]
                if i>=j or n==m:
                    continue
                room=2*(line.distance(spine)-max(gaps[n],gaps[m]))
                if room*units+1e-8<requested[i]+requested[j]:
                    pairs.append((i,j,math.floor(room*units)-4))
    result=_fit(requested,lower,cap,pairs)
    if not result:
        return
    changes=[dict(segment=i,net=tracks[i]["net"],requested_mm=requested[i]/units,width_mm=w/units)
             for i,w in result.items() if requested[i]!=w]
    if changes:
        return dict(geometry,tracks=[dict(t,width=result[i]/units) for i,t in enumerate(tracks)]),changes
