# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Exact stroke reduction and local alternate-path sensitivity proposals."""
from collections import defaultdict,Counter
from dataclasses import replace
from math import dist,gcd,pi,sqrt
from heapq import heappop,heappush
import shapely as sh
import numpy as np
from evolve16d import Track
from joint16 import require


def indexed(obs,tracks,limit):
    """Exact up to limit. Existing centerlines stay fixed, radii can change.
    Include appended offset lanes immediately, even before the next rebuild.
    """
    from evolve16d import CLEAR
    fixed = len(obs)
    def rebuild():
        items = obs+tracks
        return sh.STRtree([o[0] for o in items]),len(tracks),max(limit/2,max(o[3] for o in items))
    tree,n,r = rebuild()
    def room(t):
        nonlocal tree,n,r
        if len(tracks)-n>sqrt(n):
            tree,n,r = rebuild()
        a,b,c,d = t.line().bounds
        margin = r+limit/2+CLEAR+1e-8
        hits = tree.query(sh.box(a-margin,b-margin,c+margin,d+margin))
        near = [obs[i] if i<fixed else tracks[i-fixed] for i in hits]+tracks[n:]
        line = t.line()
        return 2*(min((line.distance(g)-w for g,z,net,w in near
                       if z in (2,t.layer) and net!=t.net),default=100.)-CLEAR)
    return room


def canonical(ts,protected):
    """Merge equal-width intervals on exact integer lines. Never interpolate across a gap."""
    byline = defaultdict(list)
    fixed = []
    vertices = Counter((t.net,t.layer,tuple(round(v*1e6) for v in q)) for t in ts for q in (t.a,t.b))
    for t in ts:
        if t.net in protected:
            fixed.append(t)
            continue
        a,b = sorted((tuple(round(v*1e6) for v in q) for q in (t.a,t.b)))
        dx,dy = b[0]-a[0],b[1]-a[1]
        scale = gcd(dx,dy)
        if not scale:
            fixed.append(t)
            continue
        dx //= scale
        dy //= scale
        byline[t.net,t.layer,dx,dy,dy*a[0]-dx*a[1]].append((t.width,a,b))
    for (net,z,*_),entries in byline.items():
        runs = []
        for width,a,b in sorted(entries,key=lambda e:(-e[0],e[1],e[2])):
            if runs and runs[-1][0]==width and runs[-1][2]>a:
                runs[-1][2] = max(runs[-1][2],b)
            else:
                runs.append([width,a,b])
        kept = [(w,a,b) for i,(w,a,b) in enumerate(runs)
                if not any(x<=a and b<=y for _,x,y in runs[:i])]
        if len(kept)<len(entries):
            delta = Counter(q for _,a,b in entries for q in (a,b))
            delta.subtract(q for _,a,b in kept for q in (a,b))
            if any(vertices[net,z,q]-n==1 and n>0 for q,n in delta.items()):
                kept = entries
            else:
                for q,n in delta.items():
                    vertices[net,z,q] -= n
        for width,a,b in kept:
            fixed.append(Track(tuple(v/1e6 for v in a),tuple(v/1e6 for v in b),z,net,width))
    return fixed


def outlines(zones):
    result = []
    for z in zones:
        g = sh.Polygon(z.outline)
        clean = g.simplify(0)
        if g.equals(clean) and clean.geom_type=='Polygon':
            z = replace(z,outline=tuple(clean.exterior.coords[:-1]))
        result.append(z)
    return result


def detour(graph,start,end,skip):
    """Shortest connected path in sheet squares after excluding one feature."""
    heap = [(0.,start)]
    best,prev = {start:0.},{}
    while heap:
        cost,u = heappop(heap)
        if u==end:
            edges = []
            while u!=start:
                u,e = prev[u]
                edges.append(e)
            return cost,edges
        if cost>best[u]:
            continue
        for v,r,e in graph[u]:
            if e==skip or cost+r>=best.get(v,float('inf')):
                continue
            best[v] = cost+r
            prev[v] = u,e
            heappush(heap,(best[v],v))
    return None


def candidates(ts,vs,loss,barrels,protected,bus,foil,gap,receiver):
    # Use explicit copper connections only. Uncertain fill/pad shortcuts
    # cannot authorize opening an otherwise unique current path.
    from board15 import PLATING_M
    info = {}
    graph = defaultdict(list)
    pins = set(map(tuple,bus.sites.values())) if bus else set()
    for i,t in enumerate(ts):
        if i in loss and t.net not in protected and t.a!=t.b:
            info['track',i] = ((t.net,t.layer,*t.a),(t.net,t.layer,*t.b),
                               dist(t.a,t.b)/(t.width*foil[t.layer]),loss[i],dist(t.a,t.b)*t.width)
    for i,(x,y,n) in enumerate(vs):
        if i in barrels and n not in protected:
            info['via',i] = ((n,0,x,y),(n,1,x,y),gap/(pi*.3*PLATING_M*1000),barrels[i],pi*.3**2*2)
    for k,(a,b,r,_,_) in info.items():
        graph[a].append((b,r,k))
        graph[b].append((a,r,k))
    probes = np.asarray(receiver['probes'])*1000
    center = np.mean(probes[:,:2],axis=0)
    rows = []
    for key,(a,b,r,w,area) in info.items():
        if key[0]=='via' and a[2:] in pins:
            continue
        path = detour(graph,a,b,key)
        if not path:
            continue
        alt,edges = path
        # First-order I²R cost of redirecting current through a connected
        # path. Thermal spreading penalty grows with removed conductance.
        dr = w*alt/r
        thermal = 1/(r+alt)+1/r
        # Magnetic moment proxy from redirected current times loop area.
        u = a
        moment = np.zeros(3)
        for e in edges[::-1]+[key]:
            x,y = info[e][:2]
            v = y if u==x else x
            moment += np.cross([*u[2:],u[1]*gap],[*v[2:],v[1]*gap])
            u = v
        coupling = sqrt(w/r)*np.linalg.norm(moment)/(2*(gap+dist(a[2:],center))**2)
        rows.append(dict(key=key,path=edges,loss_mW=float(dr),thermal=float(thermal),
                         coupling=float(coupling),area=float(area)))
    return rows


def remove(ts,vs,rows,action):
    """Preserve each accepted detour while removing a nonconflicting batch."""
    kind = 'via' if action=='unpair' else 'track'
    options = [r for r in rows if r['key'][0]==kind]
    require(options,'no explicit alternate path')
    def rank(r):
        return r['loss_mW']/r['area'],r['thermal']/r['area'],r['coupling']/r['area']
    values = np.asarray(list(map(rank,options)))
    norm = np.maximum(values.max(0),1e-20)
    score = np.max(values/norm,axis=1)
    locked,drop = set(),set()
    launches = set()
    chosen = []
    for i in np.argsort(score,kind='stable'):
        r = options[i]
        if r['key'] in locked or drop.intersection(r['path']):
            continue
        spokes = set()
        if kind=='via':
            x,y,n = vs[r['key'][1]]
            for z in (0,1):
                ids = [k for k,t in enumerate(ts) if t.layer==z and t.net==n and (x,y) in t[:2]]
                if len(ids)==1:
                    spokes.add(('track',ids[0]))
            if spokes & locked or launches.intersection(r['path']):
                continue
            launches.update(spokes)
        chosen.append(r)
        drop.add(r['key'])
        locked.update(r['path'])
        if kind=='track' or len(drop)>=sqrt(len(options)):
            break
    drop.update(launches)
    return ([t for i,t in enumerate(ts) if ('track',i) not in drop],
            [v for i,v in enumerate(vs) if ('via',i) not in drop],chosen)
