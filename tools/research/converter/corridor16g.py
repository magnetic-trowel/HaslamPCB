# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Reserve power corridors before routing and reopen constrained branches in evolution."""
from math import dist,ceil,floor
from types import FunctionType
import maze10
import numpy as np
import shapely as sh
from shapely.ops import nearest_points
from evolve16d import BOARD,body,shapes,obstacle,obstacles,guard


def router(policy):
    """Bind a private mask callback for a single call of the reviewed router.

    The buck module is revision-pinned by the evidence library. Its policy
    interface exposes the live track list at prepare(), but has no per-net
    mask hook. Give only this invocation a local binding, without mutating
    maze10 or any other caller's globals. Revisit when the API adds a hook.
    """
    route = maze10.route
    if not getattr(policy,'reserve_loads',None):
        return route

    def mask(obs,code,width):
        grid = maze10.mask(obs,code,width)
        tracks,codes = policy.route_context
        key = next(k for k,v in codes.items() if v==code)
        reserve(grid,tracks,codes,key,policy)
        return grid

    if 'mask' not in route.__code__.co_names:
        raise RuntimeError('review the updated router mask interface')
    namespace = dict(route.__globals__,mask=mask)
    if getattr(policy,'graded',False):
        from weighted16h import overlay
        namespace = dict(route.__globals__)
        overlay(policy,namespace)
    bound = FunctionType(route.__code__,namespace,
                         route.__name__,route.__defaults__,route.__closure__)
    bound.__kwdefaults__ = route.__kwdefaults__
    return bound


def reserve(grid,tracks,codes,key,policy):
    """Soft copper costs and first-pass drill exclusion on already routed power.
    The unreserved passes still run if this search cannot connect every pad.
    Grid units are tenths of a millimetre.
    """
    loads = policy.reserve_loads
    peak = max(loads.values(),default=0.)
    if not peak or policy.attempt>=2:
        return
    widths = {codes[n]:policy.limit*(v/peak)**.5 for n,v in loads.items() if n in codes}
    for x,y,u,v,l,n,w in tracks:
        width = widths.get(n,0.)
        if n==codes[key] or width<=w or (x!=u and y!=v):
            continue
        for layer,margin in ((l,3),(2,5)):
            pad = width*5+margin
            rect = grid[layer,max(0,floor(min(y,v)-pad)+1):ceil(max(y,v)+pad),
                              max(0,floor(min(x,u)-pad)+1):ceil(max(x,u)+pad)]
            if layer==2:
                if policy.attempt==0:
                    rect[:] = 2
            else:
                np.maximum(rect,1,out=rect)


def place_clear(p,pos,demand,limit):
    """Move support lands off projected power links before routing or stitching."""
    placed = dict(pos)
    pins = {}
    for ref,part in p.items():
        for row,(n,g,pt) in zip(part['lands'],shapes(part,pos[ref],0)):
            key = f'{ref}.{row[0]}'
            if key not in pins or g.area>pins[key][1]:
                pins[key] = n,g.area,pt
    links = demand['links']
    fixed = {pin.split('.')[0] for a,b,_ in links for pin in (a,b)}
    spans = [(pins[a][0],sh.LineString([pins[a][2],pins[b][2]]),w)
             for a,b,w in links if w>0 and pins[a][2]!=pins[b][2]]
    if not spans:
        return placed
    nets,lines,w = map(np.asarray,zip(*spans))
    weights = w/w.max()
    target = .2+.5*limit*np.sqrt(weights)
    if demand.get('early'):
        # Bias the reserved corridor into the more open shoulder before
        # routing. Preserve actual pin positions at both ends.
        fixed_lands = [(n,g) for ref in fixed for n,g,_ in shapes(p[ref],pos[ref],0)]
        for j,line in enumerate(lines):
            if line.length<=2*target[j]:
                continue
            a,b = np.asarray(line.coords)
            normal = (b-a)[::-1]*[-1,1]/line.length
            candidates = [sh.LineString([a,a+.2*(b-a)+normal*w,b-.2*(b-a)+normal*w,b])
                          for w in (0.,.5*target[j],-.5*target[j])]
            other = [g for n,g in fixed_lands if n!=nets[j]]
            if other:
                lanes = [sh.LineString(q.coords[1:3]) for q in candidates]
                lines[j] = candidates[int(np.argmin([np.square(np.maximum(0,target[j]-sh.distance(l,other))).sum()
                                                     for l in lanes]))]
    # Integrate the squared width deficit. This is a smooth placement
    # preference. Only the materialized fields determine fitness.
    boxes = {k:body(v,pos[k],0) for k,v in p.items()}
    for k,part in p.items():
        if k in fixed or len(part['lands'])!=2 or part['package']=='wire':
            continue
        def cost(xy):
            value = 0.
            for n,g,_ in shapes(part,xy,0):
                deficit = np.maximum(0,target-sh.distance(lines,g))
                value += np.sum(weights*(nets!=n)*deficit**2)
            return value
        base = cost(pos[k])
        if not base:
            continue
        best = base
        others = [b for j,b in boxes.items() if j!=k]
        # Keep a half-mm grid compatible with the initial package escape.
        for dx,dy in ((i,j) for i in (-2,-1,0,1,2) for j in (-2,-1,0,1,2) if i or j):
            xy = tuple(a+b*.5 for a,b in zip(pos[k],(dx,dy)))
            g = body(part,xy,0)
            if not BOARD.covers(g) or min(sh.distance(g,others))<1.:
                continue
            score = cost(xy)
            if (score,dist(pos[k],xy))<(best,dist(pos[k],placed[k])):
                best,placed[k],boxes[k] = score,xy,g
    return placed


def shove(p,pos,angles,ts,vs,bus,ctx,limit,protected):
    """Translate a limiting land pair or via and reroute all its end segments.

    Rank by recoverable I^2 squares less added branch dissipation. Reject
    disconnected junctions, land/drill conflicts and changes to protected nets.
    """
    from compact16f import blockers
    from dataclasses import replace
    obs = obstacles(p,pos,angles,vs,bus)
    pads = {k:list(shapes(v,pos[k],angles.get(k,0))) for k,v in p.items()}
    owners = {g.bounds:k for k,lands in pads.items() for _,g,_ in lands}
    fixed = {k:body(v,pos[k],angles.get(k,0)) for k,v in p.items()}
    def weight(t):
        return (ctx['amps'].get(t) or 0.)**2
    def gain(row):
        t = ts[row['track']]
        return weight(t)*dist(*t[:2])*(1/max(t.width,row['limit'])-1/limit)
    best = 0.
    result = pos,ts,vs,bus,[]
    updates = {}
    work = ctx['calls']
    def movable(x):
        k = owners.get(x['bounds'])
        return x['kind']=='via' or (x['kind']=='land or zone' and k and len(pads[k])==2
                                     and p[k]['package']!='wire' and not ts[x['track']].layer)
    candidates = [x for x in blockers(ts,obs) if movable(x) and x['net'] not in protected
                  and x['blocker'] not in protected and gain(x)>0]
    work['movable_limits'] += len(candidates)
    for row in sorted(candidates,key=gain,reverse=True)[:12]:
        if gain(row)<=best:
            continue
        t = ts[row['track']]
        k = None
        if row['kind']=='via':
            xy = row['bounds'][:2]
            hole = (*xy,row['blocker'])
            if hole not in vs:
                continue
            contacts = {(i,j) for i,u in enumerate(ts) if u.net==hole[2]
                        for j,q in enumerate(u[:2]) if q==xy}
            if not contacts or any(u.net==hole[2] and xy not in u[:2] and
                                   u.line().distance(sh.Point(xy))<=u.width/2+.3 for u in ts):
                continue
            g = sh.Point(xy)
        else:
            k = owners.get(row['bounds'])
            if not k or len(pads[k])!=2 or p[k]['package']=='wire' or t.layer:
                continue
            if any(n in protected for n,_,_ in pads[k]):
                continue
            ends = [[(i,j) for i,u in enumerate(ts) if not u.layer and u.net==n
                     for j,q in enumerate(u[:2]) if land.covers(sh.Point(q))] for n,land,_ in pads[k]]
            if not all(ends):
                continue
            contacts = {pair for e in ends for pair in e}
            if any(ts[i][j]==v[:2] for i,j in contacts for v in vs):
                continue
            xy = pos[k]
            g = next(land for _,land,_ in pads[k] if land.bounds==row['bounds'])
        if len({i for i,j in contacts})!=len(contacts) or any(ts[i].net in protected for i,j in contacts):
            continue
        a,b = nearest_points(t.line(),g)
        delta = np.subtract(b.coords[0],a.coords[0])
        if np.linalg.norm(delta)<1e-9:
            continue
        delta /= np.linalg.norm(delta)
        stride = max(.1,(limit-row['limit'])/2+.01)
        for tilt,scale in ((0,1.),(0,.5),(1,1.),(-1,1.),(0,2.)):
            step = (delta+tilt*delta[::-1]*[-1,1])*stride*scale
            q = tuple(map(float,np.round(xy+step,6)))
            placed,drills,plane = pos,list(vs),bus
            if k:
                shape = body(p[k],q,angles.get(k,0))
                if not BOARD.covers(shape) or any(shape.distance(h)<.25 for r,h in fixed.items() if r!=k):
                    continue
                placed = dict(pos,**{k:q})
            else:
                point = sh.Point(q)
                if not BOARD.covers(point.buffer(.3)):
                    continue
                drills[vs.index(hole)] = (*q,hole[2])
                if bus and bus.net==hole[2]:
                    if not sh.Polygon(bus.outline).covers(point.buffer(.4)):
                        continue
                    plane = replace(bus,sites={ref:q if tuple(v)==xy else v for ref,v in bus.sites.items()})
            edits = {i:ts[i]._replace(**{'ab'[j]:tuple(map(float,np.round(ts[i][j]+step,6)))})
                     for i,j in contacts}
            if any(dist(*u[:2])<.05 for u in edits.values()):
                continue
            new = [edits.get(i,u) for i,u in enumerate(ts)]
            # Replace just the moved obstacles and their incident copper.
            moved = ([(land,0,n,0.) for n,land,_ in shapes(p[k],q,angles.get(k,0))]
                     if k else [(point,2,hole[2],.3)])
            def displaced(v):
                if k:
                    return v[1]==0 and owners.get(v[0].bounds)==k
                return v[1]==2 and v[0].bounds==row['bounds']
            keep = [v for v in obs if not displaced(v)]
            other = keep+list(map(obstacle,new))
            if any(s.distance(h)<r+d+.2-1e-7 for s,l,n,r in moved for h,z,m,d in other
                   if (z==l or z==2 or l==2) and (m!=n or z==2 or (l==2 and d==0 and z==0))):
                continue
            after = guard(other+moved)
            if any(after(u)<u.width-1e-7 for u in edits.values()):
                continue
            # Match the hundredth-millimetre quantization in allocate().
            width = min(limit,floor(after(t)*100+1e-7)/100)
            old = max(t.width,floor(row['limit']*100+1e-7)/100)
            if width<=old:
                continue
            added = sum(weight(ts[i])*(dist(*u[:2])-dist(*ts[i][:2]))/u.width for i,u in edits.items())
            saving = weight(t)*dist(*t[:2])*(1/old-1/width)-max(0.,added)
            if saving>best:
                best,result = saving,(placed,new,drills,plane,[k] if k else [])
                updates = {u:ctx['amps'].get(ts[i]) for i,u in edits.items()}
                kind,opened = ('pad' if k else 'drill'),width-old
    if best:
        ctx['amps'].update(updates)
        work[kind+'_shoves'] += 1
        work['opened_mm'] += opened
        work['estimated_A2_squares'] += best
    return result
