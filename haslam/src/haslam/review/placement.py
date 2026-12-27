# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded local placement search. All dimensions in mm. No route is assumed."""
from collections import Counter, defaultdict
from functools import lru_cache
from math import cos, sin, radians, dist, isfinite
from statistics import mean

import shapely as sh
from shapely.affinity import translate

from haslam.board.transform import courtyard, place_geom
from haslam.place.legalize import pad_shape
from .summary import digest


def _front(rows):
    # Maintain every non-dominated placement. Equal scores can have different routing.
    front = []
    for point, values in sorted(rows.items(), key=lambda pair: pair[1]):
        if not any(other != values and all(x <= y for x,y in zip(other,values))
                   for _,other in front):
            front.append((point, values))
    return front


def _diverse(front, limit):
    # Round-robin axis extremes with a different pose for each suggestion.
    if not front:
        return []
    orders = [sorted(front, key=lambda p:p[1][i]) for i in range(len(front[0][1]))]
    picked = {}
    for group in zip(*orders):
        for state,values in group:
            picked[state] = values
            if len(picked) >= limit:
                return list(picked)
    return list(picked)


def plan(snapshot, spec, protected=()):
    if not isinstance(spec,dict) or spec.keys()-{"move","angles","drive","step_mm","rounds","limit","clearance_mm"}:
        raise ValueError("expected move, drive and optional angles, step_mm, clearance_mm, rounds, limit")
    names, drive = spec.get("move"), spec.get("drive")
    angles = spec.get("angles",[0,90,180,270])
    step, clearance = spec.get("step_mm",.5), spec.get("clearance_mm",0.)
    rounds, limit = spec.get("rounds",2), spec.get("limit",4)
    numeric = lambda x: type(x) in (int,float) and isfinite(x)
    if (not isinstance(names,list) or not names or not all(isinstance(n,str) and n for n in names)
            or len(names)!=len(set(names)) or not isinstance(angles,list) or not angles
            or not all(numeric(a) for a in angles) or not numeric(step) or step<=0
            or not numeric(clearance) or clearance<0 or type(rounds)!=int or not 1<=rounds<=12
            or type(limit)!=int or not 1<=limit<=100):
        raise ValueError("invalid group, orientations or search budget")
    if not isinstance(drive,list) or not drive:
        raise ValueError("provide ordered [net, source, sink] legs")
    b = snapshot.board
    outline = sh.union_all(b.outline)
    if outline.is_empty:
        raise ValueError("placement needs a closed board outline")
    sh.prepare(outline)
    parts = {f.ref:f for f in b.footprints if f.pads}
    counts = Counter(f.ref for f in b.footprints)
    for n in names:
        if counts[n]!=1 or n not in parts:
            raise ValueError(f"unknown or ambiguous part {n}")
        if parts[n].locked or parts[n].edge_cuts or any(p.net in protected for p in parts[n].pads):
            raise ValueError(f"fixed or protected part {n}")
    if len(parts)!=sum(bool(f.pads) for f in b.footprints):
        raise ValueError("ambiguous component reference")
    origin = {n:(f.x,f.y,f.rot%360) for n,f in parts.items()}
    initial = tuple(origin[n] for n in names)
    terminals = defaultdict(list)
    nets = defaultdict(list)
    fallback = []
    for n,f in parts.items():
        if not f.courtyard:
            fallback.append(n)
        for p in f.pads:
            if p.net:
                a = place_geom(pad_shape(p),0,0,0,f.side).centroid
                pin = (n,a.x,a.y)
                terminals[p.net,f"{n}.{p.number}"].append(pin)
                nets[p.net].append(pin)
    pins = []
    for leg in drive:
        if not isinstance(leg,list) or len(leg)!=3 or not all(isinstance(a,str) for a in leg) or leg[1]==leg[2]:
            raise ValueError("invalid current path")
        for key in leg[1:]:
            options = terminals[leg[0],key]
            if len(options)!=1:
                raise ValueError(f"unknown or ambiguous terminal {key}")
            pins.append(options[0])
    if not any(p[0] in names for p in pins):
        raise ValueError("group must include a path terminal")
    touched = [v for v in nets.values() if any(p[0] in names for p in v)]

    @lru_cache(None)
    def shape(n, angle):
        f = parts[n]
        other = 'F' if f.side=='B' else 'B'
        faces = {f.side:courtyard(f,0,0,angle,which='extent'),
                 other:courtyard(f,0,0,angle,which='opposite')}
        for p in f.pads:
            for side in faces:
                layer = side+'.Cu'
                if layer in p.layers:
                    faces[side].append(place_geom(pad_shape(p,layer),0,0,angle,f.side))
        return {side:sh.union_all(gs) for side,gs in faces.items() if gs}

    @lru_cache(8192)
    def located(n,pose):
        x,y,angle=pose
        return {s:translate(g,x,y) for s,g in shape(n,angle).items()}

    fixed = defaultdict(list)
    for n in parts.keys()-set(names):
        for side,g in located(n,origin[n]).items():
            fixed[side].append(g)
    for k in b.keepouts:
        if k.footprints or k.pads:
            for s in ('F','B'):
                if s+'.Cu' in k.layers:
                    fixed[s].append(k.outline)
    obstacles = {s:sh.union_all(gs) for s,gs in fixed.items()}
    for g in obstacles.values():
        sh.prepare(g)

    @lru_cache(8192)
    def legal_pose(n,pose):
        for s,g in located(n,pose).items():
            if not outline.covers(g) or (s in obstacles and obstacles[s].intersects(g)):
                return False
            if clearance and (outline.boundary.distance(g)<clearance or
                              (s in obstacles and obstacles[s].distance(g)<clearance)):
                return False
        return True

    def legal(state):
        prior = defaultdict(list)
        for n,pose in zip(names,state):
            if pose!=origin[n] and not legal_pose(n,pose):
                return False
            for side,g in located(n,pose).items():
                for h,moved in prior[side]:
                    if not moved and pose==origin[n]:
                        continue
                    if g.intersects(h) or (clearance and g.distance(h)<clearance):
                        return False
                prior[side].append((g,pose!=origin[n]))
        return True

    def points(state):
        poses = dict(origin, **dict(zip(names,state)))
        def point(pin):
            n,u,v=pin
            x,y,a=poses[n]
            a=radians(a)
            return (x+u*cos(a)+v*sin(a),y-u*sin(a)+v*cos(a))
        return point

    def score(state):
        point=points(state)
        q=list(map(point,pins))
        # Absolute triangle fan prevents cancellation across crossed ideal links.
        cx,cy=map(mean,zip(*q))
        area=sum(abs((x-cx)*(v-cy)-(y-cy)*(u-cx)) for (x,y),(u,v) in zip(q,q[1:]+q[:1]))/2
        lengths=[dist(a,b) for a,b in zip(q[::2],q[1::2])]
        span=sum(max(axis)-min(axis) for net in touched for axis in zip(*map(point,net)))
        return tuple(round(v,6) for v in (sum(lengths),area,span,max(lengths)))

    axes = ["direct_mm","fan_mm2","net_span_mm","longest_mm"]
    scores = {}
    seen = {initial}
    def consider(state):
        if state not in seen:
            seen.add(state)
            if legal(state):
                scores[state]=score(state)

    beam=[initial]
    for level in range(rounds):
        delta=step/(2**level)
        for state in beam:
            point=points(state)
            for i,n in enumerate(names):
                x,y,rot=state[i]
                # Rotated pad alignment plus tangencies at the other loop parts.
                targets=[(point(pin),pin[0]) for pin in pins if pin[0]!=n]
                for angle in sorted(set(a%360 for a in angles)):
                    g=shape(n,angle)[parts[n].side]
                    x0,y0,x1,y1=g.bounds
                    locations={(x,y)}
                    for dx in (-delta,0,delta):
                        for dy in (-delta,0,delta):
                            locations.add((x+dx,y+dy))
                    if not level:
                        for (tx,ty),ref in targets:
                            pose=state[names.index(ref)] if ref in names else origin[ref]
                            bounds=located(ref,pose).get(parts[n].side)
                            if bounds is None:
                                continue
                            a,b0,c,d=bounds.bounds
                            gap=clearance+delta/2
                            for shift in (-delta,0,delta):
                                locations.update([(a-x1-gap,ty+shift),(c-x0+gap,ty+shift),
                                                  (tx+shift,b0-y1-gap),(tx+shift,d-y0+gap)])
                    for u,v in sorted(locations):
                        consider(state[:i]+((round(u,5),round(v,5),angle),)+state[i+1:])
            for dx,dy in ((delta,0),(-delta,0),(0,delta),(0,-delta)):
                consider(tuple((x+dx,y+dy,a) for x,y,a in state))
        beam=_diverse(_front(scores),max(4,limit)) or [initial]
    front=_front(scores)
    chosen=_diverse(front,limit)
    def entry(state):
        move={n:p for n,p in zip(names,state) if p!=origin[n]}
        return dict(id=digest([snapshot.saved.board_sha256,move])[:16],place=move,
                    estimates=dict(zip(axes,scores[state])))
    return dict(schema="haslam.review.placement/1",board_sha256=snapshot.saved.board_sha256,
                scope="Planar placement proxies only. Rip up affected routes, reroute, refill, DRC and remeasure.",
                request=spec, fallback_extents=sorted(fallback), tried=len(seen)-1, legal=len(scores),
                baseline=dict(zip(axes,score(initial))), alternatives=[entry(s) for s in chosen],
                frontier=[entry(s) for s,_ in front])
