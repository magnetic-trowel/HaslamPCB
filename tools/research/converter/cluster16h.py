# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Jointly free a current-carrying corridor bounded by several movable objects."""
from collections import defaultdict
from dataclasses import replace
from math import dist,floor
import numpy as np
import shapely as sh
from shapely.ops import nearest_points

from evolve16d import obstacles,obstacle,guard,body,shapes,BOARD


def coordinated(p,pos,angles,ts,vs,bus,ctx,limit,protected,explore=None):
    pads = {k:list(shapes(v,pos[k],angles.get(k,0))) for k,v in p.items()}
    bodies = {k:body(v,pos[k],angles.get(k,0)) for k,v in p.items()}
    lands = [(g,0,n,0.,k) for k in p for n,g,_ in pads[k]]
    vias = [(sh.Point(x,y),2,n,.3,i) for i,(x,y,n) in enumerate(vs)]
    static = lands+vias
    plane = [(sh.Polygon(bus.outline),1,bus.net,0.)] if bus else []
    lines = [obstacle(t) for t in ts]
    room = guard([s[:4] for s in static]+plane+lines)
    attached = defaultdict(set)
    fixed = set()
    holes = {v[:2] for v in vs}
    # Endpoints are moved together, even when a short track has both ends
    # attached to objects in the same neighborhood.
    for g,z,n,r,k in static:
        if n in protected or (not z and (len(pads[k])!=2 or p[k]['package']=='wire')):
            fixed.add(k)
            continue
        points = {(i,j) for i,t in enumerate(ts) if t.net==n and (z or not t.layer)
                  for j,q in enumerate(t[:2]) if g.covers(sh.Point(q))}
        if not points or (not z and any(ts[i][j] in holes for i,j in points)):
            fixed.add(k)
        if z and any(t.net==n and vs[k][:2] not in t[:2] and
                     g.distance(lines[i][0])<r+t.width/2 for i,t in enumerate(ts)):
            fixed.add(k)
        attached[k].update(points)
    def power(i):
        return (ctx['amps'].get(ts[i]) or 0.)**2
    def priority(i):
        return power(i)*dist(*ts[i][:2])*max(0.,1/ts[i].width-1/limit)
    def candidate(index,steps):
        moving = set(steps)
        placed = dict(pos)
        drills = list(vs)
        touched = {}
        relocated = {}
        changed = []
        for k,step in steps.items():
            def translate(xy):
                return tuple(round(float(a+b),6) for a,b in zip(xy,step))
            if isinstance(k,int):
                x,y,n = vs[k]
                pt = translate((x,y))
                g = sh.Point(pt)
                if not BOARD.covers(g.buffer(.3)):
                    return
                if bus and n==bus.net and not sh.Polygon(bus.outline).covers(g.buffer(.4)):
                    return
                drills[k] = (*pt,n)
                relocated[x,y] = pt
                changed.append((g,2,n,.3,k))
            else:
                placed[k] = translate(pos[k])
                if not BOARD.covers(body(p[k],placed[k],angles.get(k,0))):
                    return
                changed.extend((g,0,n,0.,k) for n,g,_ in shapes(p[k],placed[k],angles.get(k,0)))
            for i,j in attached[k]:
                q = translate(ts[i][j])
                if (i,j) in touched and touched[i,j]!=q:
                    return
                touched[i,j] = q
        if any(i==index for i,j in touched):
            return
        for k in moving.intersection(p):
            g = body(p[k],placed[k],angles.get(k,0))
            for h,b in bodies.items():
                if h!=k and g.distance(b if h not in moving else body(p[h],placed[h],angles.get(h,0)))<.25:
                    return
        keep = [s for s in static if s[4] not in moving]
        for g,z,n,r,k in changed:
            for h,l,m,d,j in keep+changed:
                if k!=j and (n!=m or z==2 or l==2) and g.distance(h)<r+d+.2-1e-7:
                    return
        new = list(ts)
        affected = {i for i,j in touched}
        for i in affected:
            t = ts[i]
            new[i] = t._replace(a=touched.get((i,0),t.a),b=touched.get((i,1),t.b))
            if dist(*new[i][:2])<.05:
                return
        copper = [obstacle(t) if i in affected else lines[i] for i,t in enumerate(new)]
        for g,z,n,r,k in changed:
            if any(n!=m and (z==2 or z==l) and g.distance(h)<r+d+.2-1e-7
                   for h,l,m,d in copper+plane):
                return
        after = guard([s[:4] for s in keep+changed]+plane+copper)
        if any(after(new[i])<new[i].width-1e-7 for i in affected):
            return
        new_bus = bus
        if bus and relocated:
            new_bus = replace(bus,sites={k:relocated.get(tuple(q),q) for k,q in bus.sites.items()})
        if index is None:
            return placed,new,drills,new_bus,sorted(moving.intersection(p))
        t = ts[index]
        capacity = min(limit,floor(after(t)*100+1e-7)/100)
        burden = sum(power(i)*(dist(*new[i][:2])-dist(*ts[i][:2]))/ts[i].width for i in affected)
        return capacity,burden,(placed,new,drills,new_bus,sorted(moving.intersection(p))),affected

    if explore:
        return explore({k:v for k,v in attached.items() if k not in fixed and v},
                       lambda steps:candidate(None,steps))
    geometry,layer,nets,radius = map(np.asarray,zip(*(s[:4] for s in static)))
    # When the primary blocker itself hits a movable neighbor, grow the
    # group before testing any intermediate pose. This can free a row of
    # holes even when no member is free to move in isolation.
    from shapely.affinity import translate
    def neighbors(steps):
        todo = list(steps)
        while todo and len(steps)<=6:
            k = todo.pop()
            step = steps[k]
            for g,z,n,r,h in static:
                if h!=k:
                    continue
                gap = sh.distance(geometry,translate(g,*step))-radius-r
                for j in np.flatnonzero((gap<.2-1e-7)&((nets!=n)|(layer==2)|(z==2))):
                    other = static[j][4]
                    if other in fixed:
                        return False
                    if other not in steps:
                        steps[other] = step
                        todo.append(other)
        return (1 if ctx.get('coupled_clearance') else 2)<=len(steps)<=6
    best = 0.
    work = ctx['calls']
    order = sorted((i for i,t in enumerate(ts) if priority(i)>0 and t.net not in protected),
                   key=priority,reverse=True)
    probes = 0
    for i in order:
        t = ts[i]
        line = lines[i][0]
        old = max(t.width,min(limit,floor(room(t)*100+1e-7)/100))
        if old>=limit or power(i)*dist(*t[:2])*(1/old-1/limit)<=best:
            continue
        gap = sh.distance(geometry,line)-radius-.2
        near = np.flatnonzero((nets!=t.net)&((layer==2)|(layer==t.layer))&(gap<limit/2))
        if not {static[j][4] for j in near}-fixed:
            continue
        for fraction in (1.,.6,.3):
            target = old+fraction*(limit-old)
            steps = {}
            for j in sorted(near,key=lambda x:gap[x]):
                g,z,n,r,k = static[j]
                if 2*gap[j]>=target or k in steps:
                    continue
                if k in fixed:
                    break
                a,b = nearest_points(line,g)
                delta = np.subtract(b.coords[0],a.coords[0])
                if np.linalg.norm(delta)<1e-8:
                    break
                steps[k] = delta/np.linalg.norm(delta)*(target/2-gap[j]+.012)
            else:
                if not neighbors(steps):
                    continue
                # Explore simultaneous translated endpoints with extra clearance
                # for adjacent paths. Never move just one end of a connected pad.
                if ctx.get('coupled_clearance'):
                    work['coupled_trials'] += 1
                    for scale in (1.25,.75):
                        trial = candidate(i,{k:v*scale for k,v in steps.items()})
                        if trial is None:
                            continue
                        width,cost,result,affected = trial
                        gain = power(i)*dist(*t[:2])*(1/old-1/max(width,old))-max(0.,cost)
                        if gain>best:
                            best = gain
                            choice = result,affected,width-old,len(steps)
                probes += 1
                trial = candidate(i,steps)
                if trial is None:
                    continue
                width,cost,result,affected = trial
                if width<=old:
                    continue
                gain = power(i)*dist(*t[:2])*(1/old-1/width)-max(0.,cost)
                if gain>best:
                    best = gain
                    choice = result,affected,width-old,len(steps)
        if probes>=18:
            break
    work['group_probes'] += probes
    if best:
        result,affected,opening,count = choice
        for i in affected:
            ctx['amps'][result[1][i]] = ctx['amps'].get(ts[i])
        work.update(joint_objects=count,opened_mm=opening,estimated_A2_squares=best,
                    pad_shoves=len(result[-1]),drill_shoves=count-len(result[-1]))
        return result
    from corridor16g import shove
    # Relax a sequence of smaller constraints on the same candidate. Each
    # opening consumes space in the next probe. Check the whole set once.
    work['sequential'] += 1
    changes = set()
    old = set(vs)
    for _ in range(3):
        before = work['opened_mm']
        pos,ts,vs,bus,keys = shove(p,pos,angles,ts,vs,bus,ctx,limit,protected)
        changes.update(keys)
        if work['opened_mm']==before:
            break
    work['sequential_objects'] = len(changes)+len(old-set(vs))
    return pos,ts,vs,bus,sorted(changes)
