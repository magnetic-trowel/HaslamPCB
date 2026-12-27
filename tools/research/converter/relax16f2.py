# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Field-guided relaxation of legal copper, plus local visibility search."""
from collections import Counter,defaultdict
from math import dist
import numpy as np
import shapely as sh
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from evolve16d import Track,BOARD,guard,obstacle


def sections(ts,field,rows,*,fractions=(.500001,),capture=None,slopes=None):
    """RMS of the quasi-DC port solution across a transverse track cut.

    The first two loss channels are the mean sheet current density scaled
    by sqrt(area * sheet resistance). Undo that scaling before integration.
    Keep the complete port covariance including anticorrelated returns.
    """
    mesh = field['domain'].mesh
    src = field['sources']
    area = src.volume/mesh.thickness
    K = src.factors[:,:2,:5]/np.sqrt(area*mesh.sheet)[:,None,None]
    moments = np.array([x['port_moment'] for x in rows])
    xy = mesh.xyz*1000
    nets = np.asarray(mesh.nets)
    flat = np.ptp(xy[:,:,2],axis=1)<1e-9
    bottom = xy[:,0,2]<field['domain'].top*.5
    triangles = sh.polygons(xy[flat,:,:2])
    ids = np.flatnonzero(flat)
    tree = sh.STRtree(triangles)
    count = len(ts)
    ts = ts*len(fractions)
    a,b = np.asarray([t.a for t in ts]),np.asarray([t.b for t in ts])
    unit = (b-a)/np.linalg.norm(b-a,axis=1)[:,None]
    half = unit[:,::-1]*[-.5,.5]*np.asarray([t.width for t in ts])[:,None]
    # Avoid coincident internal mesh edges on symmetric layouts.
    mid = a+np.repeat(fractions,count)[:,None]*(b-a)
    width = np.array([t.width for t in ts])
    if slopes is not None:
        # Oblique sections around a contact must integrate flux along the
        # rotated normal and remain inside the finite length of this track.
        f = np.repeat(fractions,count)
        span = np.minimum(f,1-f)*np.linalg.norm(b-a,axis=1)
        offset = np.clip(np.repeat(slopes,count)*width/2,-span,span)
        half += unit*offset[:,None]
        width = 2*np.linalg.norm(half,axis=1)
        unit = 2*half[:,::-1]*[1.,-1.]/width[:,None]
    cuts = sh.linestrings(np.stack((mid-half,mid+half),axis=1))
    i,j = tree.query(cuts,predicate='intersects')
    match = (nets[ids[j]]==np.asarray([t.net for t in ts])[i]) & (bottom[ids[j]]==np.asarray([t.layer for t in ts])[i])
    i,j = i[match],j[match]
    lengths = sh.length(sh.intersection(cuts[i],triangles[j]))
    coefs = np.zeros((len(ts),5))
    np.add.at(coefs,i,lengths[:,None]*.001*np.einsum('ij,ijk->ik',unit[i],K[ids[j]]))
    amps = np.sqrt(np.maximum(0,np.einsum('ij,kjl,il->ik',coefs,moments,coefs).max(axis=1)))
    covered = np.bincount(i,weights=lengths,minlength=len(ts))
    if capture is not None:
        # Take one fully covered cut per edge, preserving the signed five-port map.
        valid = np.abs(covered-width)<1e-4
        pick = np.argmax(valid.reshape(-1,count),axis=0)*count+np.arange(count)
        ok = valid[pick]
        capture.update(ports=np.where(ok[:,None],coefs[pick],0.).tolist(),
                       covered=ok.tolist(),moments=moments.tolist())
    samples = [float(v) if abs(c-w)<1e-4 else None for w,v,c in zip(width,amps,covered)]
    if len(fractions)==1:
        return samples
    return [samples[i::count] for i in range(count)]


def visible(net,start,goals,obs,width,cache):
    """Shortest path on a local free-angle visibility graph on the front foil.

    Grid-independent tangent candidates around expanded tracks and pads.
    The graph spans one corridor. Blocked corridors can still use the maze.
    """
    targets = sorted(set(goals),key=lambda q:dist(q,start))[:5]
    if not targets:
        return None
    if start in targets:
        return [],[]
    shapes = [g for g,l,n,r in obs if l!=1 and n!=net]
    if not shapes:
        return [Track(start,targets[0],0,net,width)],[]
    radii = np.array([r+.2+width/2 for g,l,n,r in obs if l!=1 and n!=net])
    index = sh.STRtree(shapes)
    geo = np.asarray(shapes)
    def clear(lines):
        i,j = index.query(lines,predicate='dwithin',distance=radii.max())
        ok = np.ones(len(lines),bool)
        ok[i[sh.distance(lines[i],geo[j])<radii[j]-1e-7]] = False
        return ok
    direct = clear(sh.linestrings([[start,q] for q in targets]))
    if direct[0]:
        cache['direct'] += 1
        return [Track(start,targets[0],0,net,width)],[]
    base = sh.LineString([start,targets[0]])
    near = index.query(base,predicate='dwithin',distance=2.+radii.max())
    points = sh.get_coordinates(sh.buffer(geo[near],radii[near]*1.085+.005,quad_segs=2))
    points = np.unique(np.round(points,6),axis=0)
    pts = sh.points(points)
    points = points[clear(pts)&sh.covers(BOARD,pts)]
    detour = np.linalg.norm(points-start,axis=1)+np.linalg.norm(points-targets[0],axis=1)
    coords = np.vstack(([start],targets,points[np.argsort(detour)[:26]]))
    i,j = np.triu_indices(len(coords),1)
    edges = sh.linestrings(np.stack((coords[i],coords[j]),axis=1))
    use = clear(edges)
    graph = csr_matrix((sh.length(edges[use]),(i[use],j[use])),shape=(len(coords),)*2)
    cost,parent = dijkstra(graph,directed=False,indices=0,return_predecessors=True)
    k = int(np.argmin(cost[1:len(targets)+1]))+1
    if not np.isfinite(cost[k]):
        cache['maze'] += 1
        return None
    path = []
    while k:
        prev = int(parent[k])
        path.append(Track(tuple(coords[prev]),tuple(coords[k]),0,net,width))
        k = prev
    cache['visibility'] += 1
    return path[::-1],[]


def plan(r,ts,obs,method):
    from compact16f import blockers
    prior = r.get('pressure',{})
    amps = r['intent'].get('section_A',[])
    pressure = Counter({k:v*.6 for k,v in prior.items()})
    if len(amps)!=len(ts):
        amps = [None]*len(ts)
    for x in blockers(ts,obs):
        i = x['track']
        t = ts[i]
        if amps[i] and x['limit']>0:
            pressure[x['blocker']] += amps[i]**2*dist(t.a,t.b)/max(t.width,x['limit'])
    # Expand after a stalled search and tighten after productive edits.
    stalls = r.get('stalls',0)
    return dict(pressure=dict(pressure),amps=dict(zip(ts,amps)),stalls=stalls,
                radius=min(12.,4.+2.*stalls),groups=min(4,1+stalls),calls=Counter(),
                level=r['relax'],method=method)


def relax(ts,obs,vs,ctx,protected):
    """Coordinate descent on unconstrained bends, retaining every other branch."""
    tracks = list(ts)
    nodes = defaultdict(list)
    for i,t in enumerate(ts):
        for pt in t[:2]:
            nodes[t.net,t.layer,pt].append(i)
    fixed = {xy[:2] for xy in vs}
    copper = list(map(obstacle,tracks))
    pads = sh.STRtree([g for g,l,n,r in obs if l==0])
    todo = []
    for (n,l,xy),ids in nodes.items():
        if len(ids)!=2 or xy in fixed or n in protected:
            continue
        a,b = (tracks[i] for i in ids)
        if not l and len(pads.query(sh.Point(xy),predicate='intersects')):
            continue
        left,right = [t.a if t.b==xy else t.b for t in (a,b)]
        extra = dist(left,xy)+dist(xy,right)-dist(left,right)
        if extra<=1e-6 or left==right:
            continue
        power = max(ctx['amps'].get(t) or 0 for t in (a,b))**2
        todo.append((power*extra/min(a.width,b.width),extra,ids,xy))
    moved = 0
    for _,_,(i,j),xy in sorted(todo,reverse=True)[:int(ctx['radius'])*2]:
        a,b = tracks[i],tracks[j]
        u,v = [np.array(t.a if t.b==xy else t.b) for t in (a,b)]
        if np.array_equal(u,v):
            continue
        if any(k not in (i,j) and t.layer==a.layer and t.net==a.net and
               t.line().covers(sh.Point(xy)) for k,t in enumerate(tracks)):
            continue
        room = guard(obs+copper)
        # Continuous line search toward the projected straight run. Back
        # off at the first clearance boundary, preserving the original widths.
        origin = np.asarray(xy)
        target = u+np.clip((origin-u)@(v-u)/((v-u)@(v-u)),.05,.95)*(v-u)
        def attempt(f):
            q = tuple(np.round(origin+f*(target-origin),6))
            x,y = [t._replace(a=q) if t.a==xy else t._replace(b=q) for t in (a,b)]
            if min(dist(x.a,x.b),dist(y.a,y.b))<.05 or min(room(x)-x.width,room(y)-y.width)<-1e-7:
                return None
            return x,y
        pair = attempt(1.)
        if not pair:
            lo,hi = 0.,1.
            for _ in range(7):
                mid = (lo+hi)/2
                test = attempt(mid)
                if test:
                    pair,lo = test,mid
                else:
                    hi = mid
        if pair and pair!=(a,b):
            tracks[i],tracks[j] = pair
            copper[i],copper[j] = map(obstacle,pair)
            moved += 1
    ctx['calls']['bends'] += moved
    return tracks

def drift(p,pos,angles,ts,vs,bus,ctx,protected):
    """Move a released passive continuously under the tension of connected exits."""
    from evolve16d import body,shapes,obstacles
    lands = {k:list(shapes(part,pos[k],angles.get(k,0))) for k,part in p.items()}
    bodies = {k:body(part,pos[k],angles.get(k,0)) for k,part in p.items()}
    degree = Counter((t.net,q) for t in ts if not t.layer for q in t[:2])
    holes = {q[:2] for q in vs}
    obs = obstacles(p,pos,angles,vs,bus)+list(map(obstacle,ts))
    old = guard(obs)
    best = None
    for k,pads in lands.items():
        if len(pads)!=2 or p[k]['package']=='wire' or any(n in protected for n,_,_ in pads):
            continue
        ends = []
        for n,g,pt in pads:
            contacts = [(i,j) for i,t in enumerate(ts) if t.net==n and not t.layer
                        for j,q in enumerate(t[:2]) if g.covers(sh.Point(q))]
            if len(contacts)!=1:
                break
            i,j = contacts[0]
            q = ts[i][j]
            if q in holes or degree[n,q]!=1:
                break
            ends.append((i,j))
        if len(ends)!=2 or ends[0][0]==ends[1][0]:
            continue
        def weight(t):
            return (1+(ctx['amps'].get(t) or 0.)**2)/t.width
        force = np.zeros(2)
        for i,j in ends:
            t = ts[i]
            force += weight(t)*(np.subtract(t[1-j],t[j])/dist(t.a,t.b))
        norm = np.linalg.norm(force)
        if norm<1e-8:
            continue
        for step in (.25*ctx['radius'],.125*ctx['radius'],.0625*ctx['radius']):
            delta = step*force/norm
            center = tuple(np.round(pos[k]+delta,6))
            g = body(p[k],center,angles.get(k,0))
            if not BOARD.covers(g) or any(g.distance(b)<.25 for h,b in bodies.items() if h!=k):
                continue
            change = {}
            for i,j in ends:
                t = ts[i]
                change[i] = t._replace(**{'ab'[j]:tuple(np.round(t[j]+delta,6))})
            gain = sum(weight(ts[i])*(dist(*ts[i][:2])-dist(*t[:2])) for i,t in change.items())
            if gain<=0 or best and gain<=best[0]:
                continue
            if any(dist(t.a,t.b)<.1 or old(t)<t.width-1e-7 for t in change.values()):
                continue
            new = [change.get(i,t) for i,t in enumerate(ts)]
            placed = dict(pos,**{k:center})
            fixed = obstacles(p,placed,angles,vs,bus)+list(map(obstacle,new))
            check = guard(fixed)
            if any(check(t)<t.width-1e-7 for t in change.values()):
                continue
            if any(g.distance(shape)<r+.2-1e-7 for n,g,_ in shapes(p[k],center,angles.get(k,0))
                   for shape,l,net,r in fixed if l==2 or (l==0 and n!=net)):
                continue
            best = gain,k,placed,new
            break
    if best:
        ctx['calls']['translations'] += 1
        return best[2],best[3],[best[1]]
    return pos,ts,[]

def reinforce(tracks,obs,ctx,limit,protected):
    """Resolve a local neck separately from the rest of a high-loss segment.

    Only split where the length integral of I^2 * sheet squares decreases.
    Later allocation still checks the shared clearance with every other net.
    """
    copper = list(map(obstacle,tracks))
    budget = 2*ctx['groups']+2
    def burden(t):
        return (ctx['amps'].get(t) or 0)**2*dist(t.a,t.b)/t.width
    splits = {}
    for i in sorted(range(len(tracks)),key=lambda k:-burden(tracks[k])):
        t = tracks[i]
        if t.net in protected or t.width>=limit or not burden(t) or dist(t.a,t.b)<.6:
            continue
        room = guard(obs+copper)
        old = max(t.width,min(limit,room(t)))
        if old>=limit:
            continue
        best = None
        for f in (.2,.4,.6,.8):
            q = tuple(round(x+f*(y-x),6) for x,y in zip(t.a,t.b))
            left,right = t._replace(b=q),t._replace(a=q)
            widths = [min(limit,room(s)) for s in (left,right)]
            if min(widths)<t.width-1e-7:
                continue
            saved = dist(t.a,t.b)*(1/old-f/widths[0]-(1-f)/widths[1])
            if saved>0 and (not best or saved>best[0]):
                best = saved,left,right,widths
        if not best:
            continue
        gain,a,b,widths = best
        pair = [s._replace(width=max(t.width,float(np.floor(w*100)/100))) for s,w in zip((a,b),widths)]
        if pair[0].width==pair[1].width:
            continue
        splits[i] = pair
        copper.extend(map(obstacle,pair))
        for s in pair:
            ctx['amps'][s] = ctx['amps'][t]
        if len(splits)>=budget:
            break
    ctx['calls']['resolved_necks'] = len(splits)
    return [s for i,t in enumerate(tracks) for s in splits.get(i,[t])]
