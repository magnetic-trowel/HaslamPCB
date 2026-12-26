# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Pin-driven neighborhood repair on a routed packaged converter."""
from collections import defaultdict, Counter
from math import dist
import numpy as np
import shapely as sh
from evolve16d import (Track, guard, obstacle, obstacles, ANGLES, BOARD, body,
                       shapes, transform, require, tracks_of, load, parts, Return)
import maze10


def pins(p,pos,angles):
    return {k:list(shapes(v,pos[k],angles.get(k,0))) for k,v in p.items()}


def describe(tracks,vias,loads):
    lengths = Counter()
    joints = defaultdict(list)
    diagonal = 0.
    for t in tracks:
        length = dist(t.a,t.b)
        lengths[t.net] += length
        for xy in t[:2]:
            joints[t.net,t.layer,xy].append(t)
        if all(x!=y for x,y in zip(t.a,t.b)):
            diagonal += length
    steps = 0
    for pair in joints.values():
        if len(pair)==2 and pair[0].width!=pair[1].width:
            a,b = pair
            x,y = np.subtract(a.a,a.b)
            u,v = np.subtract(b.a,b.b)
            steps += int(abs(x*v-y*u)<1e-9)
    return dict(length_mm=sum(lengths.values()),signal_mm=sum(v for n,v in lengths.items() if n not in loads),
                steps=steps,diagonal_mm=diagonal,vias=len(vias),nets=dict(lengths))


def blockers(ts,obs):
    """Report clearance limits separately from any estimate of branch current."""
    shapes = obs+list(map(obstacle,ts))
    geo,layer,net,radius = map(np.asarray,zip(*shapes))
    for i,t in enumerate(ts):
        ix = np.flatnonzero(((layer==2)|(layer==t.layer)) & (net!=t.net))
        if not len(ix):
            continue
        gap = sh.distance(geo[ix],t.line())-radius[ix]
        j = ix[gap.argmin()]
        g,l,n,r = shapes[j]
        yield dict(track=i,net=t.net,start=t.a,end=t.b,width=t.width,limit=round(2*(min(gap)-.2),6),
                   blocker=n,kind='via' if l==2 else 'track' if r else 'land or zone',bounds=g.bounds)


def groups(p,pads,loads,protected):
    # A controller pin and its complete set of two-land support parts.
    by_net = defaultdict(list)
    for k,lands in pads.items():
        for n,_,xy in lands:
            by_net[n].append((k,xy))
    for n,ends in by_net.items():
        hub = [xy for k,xy in ends if 'exits' in p[k]]
        others = [k for k,_ in ends if 'exits' not in p[k]]
        if n in loads or len(hub)!=1 or not others or len(set(others))!=len(others):
            continue
        if all(len(pads[k])==2 and p[k]['package']!='wire' and
               all(a not in protected and (a==n or a in loads) for a,_,_ in pads[k]) for k in others):
            yield n,hub[0],others


def detach(ts,vs,pads,moving,signal,bus):
    # Follow only degree-one tails. Stop at interior taps, fixed terminals
    # and zone stitches. The rest of the board remains available as targets.
    tracks = [t for t in ts if t.net!=signal]
    vias = [v for v in vs if v[2]!=signal]
    fixed = [(n,g) for k in pads if k not in moving for n,g,_ in pads[k]]
    for k in moving:
        for n,g,_ in pads[k]:
            if n==signal:
                continue
            pts = {q for t in tracks if not t.layer and t.net==n for q in t[:2] if g.covers(sh.Point(q))}
            pts = {q for q in pts if sum(t.layer==0 and t.net==n and q in t[:2] for t in tracks)==1}
            if len(pts)!=1:
                continue
            pt,z = pts.pop(),0
            while True:
                point = sh.Point(pt)
                if not z and any(a==n and shape.covers(point) for a,shape in fixed):
                    break
                incident = [t for t in tracks if t.net==n and t.layer==z and pt in t[:2]]
                via = (*pt,n)
                if via in vias:
                    if incident or (bus and bus.net==n):
                        break
                    vias.remove(via)
                    z = 1-z
                    continue
                if len(incident)!=1:
                    break
                edge = incident[0]
                if any(t.net==n and t.layer==z and t!=edge and
                       (t.line().covers(point) or any(q not in edge[:2] and edge.line().covers(sh.Point(q))
                                                      for q in t[:2])) for t in tracks):
                    break
                tracks.remove(edge)
                pt = edge.b if edge.a==pt else edge.a
    return tracks,vias


def positions(part,signal,anchor,other,obs,bodies,step=.5,radius=10.,steer=None):
    # Evaluate the complete orientation grid together. Order by pin distances,
    # with exact polygon checks before routing.
    rows = sorted(part['lands'],key=lambda x:part['pins'][str(x[0])]!=signal)
    offsets = np.asarray([[transform(row[1:3],(0,0),a) for row in rows] for a in ANGLES])
    xy = np.mgrid[-radius:radius+.01:step,-radius:radius+.01:step].reshape(2,-1).T+anchor
    q = xy[:,None,None,:]+offsets
    cost = np.linalg.norm(q[:,:,0]-anchor,axis=-1)+np.linalg.norm(q[:,:,1]-other,axis=-1)
    if steer is not None:
        # Bias the sensitive end toward its anchor. Fit coupling hints in
        # distance units by scaling to the half-grid displacement.
        cost += np.linalg.norm(q[:,:,0]-anchor,axis=-1)
        norm = sum(abs(v) for v in steer.values())
        for src in ('SW','LX'):
            w = steer.get(signal+'/'+src,0.)
            if not w:
                continue
            pieces = [g for g,l,n,r in obs if n==src and l==0]
            if pieces:
                xy_src = sh.get_coordinates(sh.union_all(pieces).convex_hull.centroid)[0]
                cost += (w/norm)*radius/(1+np.linalg.norm(q[:,:,0]-xy_src,axis=-1))
    index = sh.STRtree(bodies)
    front = [(g,n,r,l) for g,l,n,r in obs if l!=1]
    tree = sh.STRtree([x[0] for x in front])
    max_r = max(x[2] for x in front)
    def clear(n,g):
        for j in tree.query(g,predicate='dwithin',distance=max_r+.2):
            shape,net,r,l = front[j]
            if (l==2 or net!=n) and g.distance(shape)<r+.2-1e-7:
                return False
        return True
    # Vectorized body prefilter per orientation.
    for j,a in enumerate(ANGLES):
        b = body(part,(0,0),a)
        coords = sh.get_coordinates(b)
        polys = sh.polygons(coords[None,:,:]+xy[:,None,:])
        cost[index.query(polys,predicate='dwithin',distance=.25)[0],j] = np.inf
        cost[~sh.covers(BOARD,polys),j] = np.inf
    # A circle inscribed in each land eliminates impossible sites in bulk.
    for h,row in enumerate(rows):
        n = part['pins'][str(row[0])]
        invalid = [g.buffer(r+.2+min(row[-2:])/2-1e-7,quad_segs=4) for g,net,r,l in front if net!=n or l==2]
        union = sh.union_all(invalid)
        sh.prepare(union)
        cost[sh.contains_xy(union,q[:,:,h,0],q[:,:,h,1])] = np.inf
    for idx in np.argsort(cost.ravel(),kind='stable'):
        i,j = divmod(int(idx),len(ANGLES))
        if not np.isfinite(cost[i,j]):
            break
        center = tuple(map(float,xy[i]))
        lands = list(shapes(part,center,ANGLES[j]))
        if all(clear(n,g) for n,g,_ in lands):
            yield center,ANGLES[j],lands


def grid(x):
    return round((x-11)*10)


def world(x,y):
    return (round(11+x/10,6),round(11+y/10,6))


def clearance_mask(net,obs,width):
    # Masks combine by maximum, so fixed copper need only be painted
    # once per net while evaluating a batch of alternative poses.
    boxes = []
    for g,l,n,r in obs:
        if n==net and l!=2 and r:
            continue
        x,y,u,v = g.bounds
        boxes.append(((x-r-11)*10,(y-r-11)*10,(u+r-11)*10,(v+r-11)*10,
                      l,int(n==net),2 if l==2 else 1))
    mask = maze10.mask(np.asarray(boxes,float).reshape(-1,7),1,width)
    # Bounding boxes close narrow exits beside round track ends. Repaint
    # the front using swept copper instead of rectangular corners.
    mask[0].fill(0)
    for g,l,n,r in obs:
        if l==1 or n==net:
            continue
        margin = r+width/2+.2-1e-7
        x,y,u,v = g.bounds
        a,b = max(0,grid(x-margin)),max(0,grid(y-margin))
        c,d = min(580,grid(u+margin)),min(480,grid(v+margin))
        if c<a or d<b:
            continue
        yy,xx = np.ogrid[b:d+1,a:c+1]
        mask[0,b:d+1,a:c+1][sh.contains_xy(g.buffer(margin),11+xx/10,11+yy/10)] = 2
    return mask


def connect(net,start,goals,obs,extra,cache,width=.2,ctx=None):
    if ctx:
        if ctx.get('level',0)>=8:
            from guide16l import straight
            if ctx.get('corridor'):
                from portfolio16v import corridor
                path = corridor(net,start,goals,obs+extra,width,ctx)
                if path is not None:
                    return path
            line = straight(net,start,goals,obs+extra,width)
            if line is not None:
                ctx['calls']['direct_fast'] += 1
                return line
        from relax16f2 import visible
        direct = visible(net,start,goals,obs+extra,width,ctx['calls'])
        if direct is not None:
            return direct
    # This cache belongs to one immutable obstacle set for one part.
    if (net,width) not in cache:
        cache[net,width] = clearance_mask(net,obs,width)
    mask = np.maximum(cache[net,width],clearance_mask(net,extra,width))
    tree = np.zeros(581*481*2,np.bool_)
    targets = {}
    for pt in goals:
        x,y = map(grid,pt)
        if 0<=x<=580 and 0<=y<=480 and mask[0,y,x]!=2:
            tree[y*581+x] = True
            targets[x,y] = pt
    if not targets:
        return None
    x,y = map(grid,start)
    if not (0<=x<=580 and 0<=y<=480) or mask[0,y,x]==2:
        return None
    xx,yy = zip(*targets)
    steps = maze10.path(mask,tree,y*581+x,350,25,(min(xx),min(yy),max(xx),max(yy)))
    if not steps:
        return None
    pts = [maze10.decode(i) for i in steps]
    if pts[0]!=(x,y,0):
        pts.reverse()
    turns = [pts[0]]+[b for a,b,c in zip(pts,pts[1:],pts[2:]) if
                       any(i+k!=2*j for i,j,k in zip(a,b,c))]+[pts[-1]]
    points = [(world(u,v),l) for u,v,l in turns]
    points[0] = start,0
    points[-1] = targets[pts[-1][:2]],0
    check = guard(obs+extra)
    tracks,vias = [],[]
    i = 0
    while i<len(points)-1:
        a,l = points[i]
        if points[i+1][1]!=l:
            vias.append((*a,net))
            i += 1
            continue
        end = i+1
        while end+1<len(points) and points[end+1][1]==l:
            end += 1
        for j in range(end,i,-1):
            b = points[j][0]
            if a==b:
                i = j
                break
            t = Track(a,b,l,net,width)
            if check(t)>=width-1e-7:
                tracks.append(t)
                i = j
                break
        else:
            return None
    return tracks,vias


def bend_options(edges,obs,limit,goals=()):
    """Adjust free bends on a new branch only, before other nets attach."""
    if not edges:
        return edges
    check = guard(obs)
    edges = edges.copy()
    # The closest tap can sit at a pinch. Slide the attachment to another
    # point of the same retained tree before adjusting its approach bends.
    last = edges[-1]
    if not last.layer:
        best_cost = float('inf')
        for pt in dict.fromkeys([last.b,*goals]):
            if pt==last.a or dist(last.a,pt)/limit*2>=best_cost:
                continue
            t = last._replace(b=pt)
            width = min(limit,check(t))
            if width>=.2-1e-7:
                cost = dist(last.a,pt)*(1/width+1/limit)
                if cost<best_cost:
                    best_cost,edges[-1] = cost,t
    for i in range(1,len(edges)):
        a,b = edges[i-1:i+1]
        if a.layer!=b.layer or a.b!=b.a:
            continue
        x,y = a.b
        candidates = [(x,y),((a.a[0]+b.b[0])/2,(a.a[1]+b.b[1])/2)]
        for step in (.5,1.,2.,3.):
            candidates.extend((x+u*step,y+v*step) for u in (-1,0,1) for v in (-1,0,1) if u or v)
        best = float('inf')
        for q in candidates:
            pt = tuple(round(w,6) for w in q)
            if not BOARD.covers(sh.Point(pt)) or pt in (a.a,b.b):
                continue
            left,right = a._replace(b=pt),b._replace(a=pt)
            w,z = min(limit,check(left)),min(limit,check(right))
            if min(w,z)<.2-1e-7:
                continue
            length = dist(a.a,pt)+dist(pt,b.b)
            # Sheet squares estimate with length as a secondary regularizer.
            cost = dist(a.a,pt)/w+dist(pt,b.b)/z+length/limit
            if cost<best:
                best = cost
                edges[i-1:i+1] = left,right
    return edges


def new_stitch(pt,net,bus,obs):
    # Search the existing continuous return core. No new zone is assumed.
    core = sh.Polygon(bus.outline).buffer(-.42)
    grid = np.mgrid[-8:8.01:.5,-8:8.01:.5].reshape(2,-1).T+pt
    grid = grid[sh.contains_xy(core,*grid.T)]
    check = guard(obs)
    for i in np.argsort(np.linalg.norm(grid-pt,axis=1)):
        xy = tuple(round(float(a),6) for a in grid[i])
        q = sh.Point(xy)
        if any(q.distance(g)<.501+r for g,l,n,r in obs if n!=net or l==2 or (l==0 and not r)):
            continue
        t = Track(pt,xy,0,net,.3)
        if check(t)>=.3:
            return [t],[(*xy,net)]
    return None


def repair(p,pos,angles,ts,vs,bus,loads,protected,group,variant=0,rail=False,ctx=None):
    n,anchor,keys = group
    pads = pins(p,pos,angles)
    tracks,vias = detach(ts,vs,pads,keys,None if rail else n,bus)
    fixed = {k:v for k,v in p.items() if k not in keys}
    launches = []
    if ctx and ctx.get('method')=='tighten':
        from guide16l import launch_targets
        launches = launch_targets(bus,protected,ts,tracks,pads,{k:pads[k] for k in fixed},vias)
    targets = defaultdict(list)
    for k in fixed:
        for net,_,pt in pads[k]:
            targets[net].append(pt)
    for t in tracks:
        if not t.layer:
            targets[t.net].extend(t[:2])
    placed = dict(pos)
    rot = dict(angles)
    if rail:
        targets[n] = [anchor]
    for k in keys[::(-1 if variant%2 else 1)]:
        partner = next(a for a,_,_ in pads[k] if a!=n)
        if launches and partner==bus.net:
            pt = next(pt for a,_,pt in pads[k] if a==partner)
            site = min(launches,key=lambda xy:dist(xy,pt))
            targets[partner] = [site]
            launches.remove(site)
            ctx['calls']['reconnected_launches'] += 1
        if not targets[partner]:
            return None
        hub = [pt for key in fixed if 'exits' in p[key] for a,_,pt in pads[key] if a==partner]
        shift = None
        if rail and bus and partner==bus.net:
            sites = [tuple(pt) for ref,pt in bus.sites.items() if ref.split('.')[0]==k]
            if sites:
                targets[partner] = sites
                if len(sites)==1 and not any(sites[0] in t[:2] and t.net==partner for t in tracks):
                    shift = sites[0]
        target = min(hub or targets[partner],key=lambda pt:dist(pt,anchor))
        obs = obstacles(fixed,placed,rot,vias,bus)+list(map(obstacle,tracks))
        bodies = [body(v,placed[j],rot.get(j,0)) for j,v in fixed.items()]
        cache = {}
        best = None
        poses = positions(p[k],n,anchor,target,obs,bodies,radius=ctx['radius'] if ctx else 10.,
                          steer=ctx.get('steer') if ctx else None)
        if ctx and 'rank_poses' in ctx and 'predict' in ctx:
            poses = ctx['rank_poses'](k,poses)
        for j,(xy,a,lands) in enumerate(poses):
            if j>=18 or (j>=(3 if ctx and ctx.get('level',0)>=8 else 5) and best):
                break
            if j<variant%3:
                continue
            extra = [(g,0,net,0.) for net,g,_ in lands]
            new,holes = [],[]
            for net,g,pt in sorted(lands,key=lambda x:x[0]!=n):
                path = (new_stitch(pt,net,bus,obs+extra) if shift and net==partner
                        else connect(net,pt,targets[net],obs,extra,cache,ctx=ctx))
                if path is None:
                    break
                edges,drills = path
                if net in loads and not rail:
                    edges = bend_options(edges,obs+extra,max((t.width for t in tracks if t.net==net),default=.2),targets[net])
                new.extend(edges)
                holes.extend(drills)
                extra.extend(map(obstacle,edges))
                extra.extend((sh.Point(x,y),2,v,.3) for x,y,v in drills)
            else:
                cost = sum(dist(e.a,e.b) for e in new)+3*len(holes)
                if ctx and 'predict' in ctx:
                    # Compare actual escape paths, not just the distance
                    # between terminals. The partial group is common to
                    # all poses, so only compare inside this iteration.
                    hint = ctx['predict'](tracks+new,dict(placed,**{k:xy}),dict(rot,**{k:a}))
                    cost = (hint['noise_V'],cost)
                    ctx['calls']['guided_poses'] += 1
                if not best or cost<best[0]:
                    best = cost,xy,a,lands,new,holes
        if not best:
            return None
        _,placed[k],rot[k],lands,new,holes = best
        tracks.extend(new)
        if shift:
            vias.remove((*shift,partner))
        vias.extend(holes)
        fixed[k] = p[k]
        for net,_,pt in lands:
            targets[net].append(pt)
        for t in new:
            if t.net==n and not t.layer:
                targets[n].extend(t[:2])
    before,after = (describe(t,v,loads) for t,v in ((ts,vs),(tracks,vias)))
    if rail:
        return placed,rot,tracks,vias
    if ctx and ctx.get('method')=='tighten':
        return placed,rot,tracks,vias
    if after['length_mm']>=before['length_mm'] or after['nets'].get(n,0)>=before['nets'][n]:
        return None
    return placed,rot,tracks,vias


def spans(p,pos,angles,links):
    pads = pins(p,pos,angles)
    for a,b,_ in links:
        i,u = a.split('.')
        j,v = b.split('.')
        if 'wire' in (p[i]['package'],p[j]['package']):
            continue
        def pad(k,id):
            return next(pt for row,(_,_,pt) in zip(p[k]['lands'],pads[k]) if str(row[0])==id)
        yield i,j,pad(i,u),pad(j,v)


def loop_span(p,pos,angles,links):
    return sum(dist(x,y) for i,j,x,y in spans(p,pos,angles,links))


def bypass(p,pos,angles,ts,vs,bus,loads,protected,links,variant,ctx=None):
    # Only move two-land shunts with a direct internal return link.
    # Hold the main through route fixed. Never remove a whole supply net.
    pads = pins(p,pos,angles)
    pairs = defaultdict(list)
    for i,j,a,b in spans(p,pos,angles,links):
        for k,h,x,y in ((i,j,a,b),(j,i,b,a)):
            if len(pads[k])==2 and k.startswith('C') and not set(p[k]['pins'].values()).intersection(protected):
                pairs[k].append((dist(x,y),next(n for n,_,pt in pads[k] if pt==x),y))
    before = loop_span(p,pos,angles,links)
    for k in sorted(pairs,key=lambda k:-sum(row[0] for row in pairs[k])):
        if len(set(a for _,a,_ in pairs[k]))<2:
            continue
        # Supply node toward inductor/controller, return toward the controller.
        for _,n,anchor in sorted(pairs[k],reverse=True):
            if bus and n==bus.net:
                continue
            result = repair(p,pos,angles,ts,vs,bus,loads,protected,(n,anchor,[k]),variant,True,ctx)
            if result and loop_span(p,*result[:2],links)<before:
                return (*result,[k])
    return pos,angles,ts,vs,[]


def compact(p,pos,angles,ts,vs,bus,loads,protected,variant=0,count=2,ctx=None):
    stats = describe(ts,vs,loads)
    options = sorted(groups(p,pins(p,pos,angles),loads,protected),
                     key=lambda g:-stats['nets'].get(g[0],0))
    if ctx:
        count = ctx['groups']
    if ctx and variant%2:
        options.sort(key=lambda g:-ctx['pressure'].get(g[0],0))
    elif variant%2:
        # Ask which removable signals are costing supply traces the most room.
        penalty = Counter()
        for row in blockers(ts,obstacles(p,pos,angles,vs,bus)):
            if row['net'] in loads:
                penalty[row['blocker']] += dist(row['start'],row['end'])/row['width']
        options.sort(key=lambda g:-penalty[g[0]])
    done = []
    for group in options[:count]:
        if not stats['nets'].get(group[0]):
            continue
        choice = repair(p,pos,angles,ts,vs,bus,loads,protected,group,variant,ctx=ctx)
        if choice:
            pos,angles,ts,vs = choice
            done.extend(group[2])
    return pos,angles,ts,vs,done


def indicators(path,r):
    b = load(path)
    metrics = describe(tracks_of(b),b.vias,r['intent']['loads'])
    return dict(signal_mm=metrics['signal_mm'],steps=metrics['steps'],
                internal_mm=loop_span(parts(r['model']),r['pos'],r.get('angles',{}),r['intent']['links']))
