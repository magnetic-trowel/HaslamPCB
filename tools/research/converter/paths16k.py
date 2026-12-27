# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Width and centerline search between protected branch anchors."""
from collections import Counter
from math import dist
import numpy as np
import shapely as sh
from evolve16d import Track,obstacle,obstacles,BOARD,CLEAR,runs
from shift16j import squares,open_side


def chain_options(chain,obs,limit,taper):
    # Offset the whole polyline, not individual endpoints. Keep all bends
    # as stations and insert intermediate sections for access and flares.
    t = chain[0]
    pts = list(t[:2])
    for edge in chain[1:]:
        if edge is chain[1] and pts[-1] not in edge[:2]:
            pts.reverse()
        if pts[-1] not in edge[:2]:
            return None
        pts.append(edge.b if edge.a==pts[-1] else edge.a)
    if pts[0]==pts[-1]:
        return None
    stations = [pts[0]]
    for a,b in zip(pts,pts[1:]):
        if dist(a,b)==0:
            return None
        stations.extend(np.linspace(a,b,min(7,max(1,int(np.ceil(dist(a,b)/1.6))))+1)[1:])
    if len(stations)<3:
        return None
    points = np.array(stations)
    step = points[2:]-points[:-2]
    normal = step[:,::-1]*[-1,1]/np.maximum(1e-8,np.linalg.norm(step,axis=1)[:,None])
    offsets = np.array([0.,.25,-.25,.5,-.5,.95,-.95])
    xy = np.repeat(points[:,None,:],len(offsets),axis=1)
    xy[1:-1] += normal[:,None,:]*offsets[None,:,None]
    xy = xy.round(6)
    a,b = np.broadcast_arrays(xy[:-1,:,None,:],xy[1:,None,:,:])
    links = np.stack([a,b],axis=-2)
    size = np.linalg.norm(a-b,axis=-1)
    nearby = [(g,r) for g,l,n,r in obs if n!=t.net and l in (2,t.layer)]
    lo,hi = np.array(BOARD.bounds).reshape(2,2)
    room = np.minimum(links-lo,hi-links).min(axis=(-1,-2))
    if nearby:
        geom,radii = map(np.asarray,zip(*nearby))
        active = sh.distance(geom,sh.LineString(points))<=limit/2+1+CLEAR+radii
        if active.any():
            lines = sh.linestrings(links)
            room = np.minimum(room,(sh.distance(lines[...,None],geom[active])-radii[active]).min(axis=-1)-CLEAR-1.e-6)
    widths = np.minimum(limit,np.floor(room*200+1e-7)/100)
    # Minimize squares along the entire chain, with optional transition
    # cost. Keep a sharp-transition variant for constrained pin escapes.
    cost = np.zeros(len(offsets))
    prev = np.full(len(offsets),t.width)
    history = []
    for length,w in zip(size,widths):
        loss = length/np.maximum(.2,w)
        if taper:
            loss += .15*abs(w-prev[:,None])
        trial = np.where((w>=.2)&(length>.025),loss+cost[:,None],np.inf)
        arg = trial.argmin(axis=0)
        history.append(arg)
        cost = trial.min(axis=0)
        prev = w[arg,np.arange(len(arg))]
    if not np.isfinite(cost[0]):
        return None
    idx = [0]
    for back in reversed(history):
        idx.append(back[idx[-1]])
    idx.reverse()
    w = widths[np.arange(len(widths)),idx[:-1],idx[1:]]
    l = size[np.arange(len(widths)),idx[:-1],idx[1:]]
    if taper:
        for seq in (range(1,len(w)),range(len(w)-2,-1,-1)):
            for i in seq:
                j = i-seq.step
                w[i] = min(w[i],np.floor((w[j]+.4142*(l[i]+l[j]))*100)/100)
    result = []
    for i,width in enumerate(w):
        edge = t._replace(a=tuple(xy[i,idx[i]]),b=tuple(xy[i+1,idx[i+1]]),width=float(width))
        if result and result[-1].width==width and abs(dist(result[-1].a,edge.b)-dist(*result[-1][:2])-l[i])<1e-10:
            edge = edge._replace(a=result.pop().a)
        result.append(edge)
    return result


def paths(ts,obs,vs,limit,loads,protected,work,taper):
    # Preserve tees, lands and drills. Regenerate the more constrained
    # neighbor first, then consider the combined cost of both edits.
    blocked = {v[:2] for v in vs}
    for t in ts:
        for p in t[:2]:
            if any(n==t.net and z==t.layer and g.covers(sh.Point(p)) for g,z,n,_ in obs):
                blocked.add(p)
    groups = [[ts[j] for j in ix] for ix in runs(ts,blocked)
              if ts[ix[0]].net in loads and ts[ix[0]].net not in protected and len(ix)<=15]
    def burden(group):
        return loads[group[0].net]*squares(group)
    order = sorted(groups,key=burden,reverse=True)
    def connected(old,new,rest):
        # A tee can land partway along a segment or overlap its flank.
        # Preserve each such connection, including pads and via annuli.
        for g,l,n,r in rest:
            if n!=old[0].net or l not in (old[0].layer,2):
                continue
            def touches(edges):
                return any(g.distance(t.line())<=t.width/2+r+1e-7 for t in edges)
            if touches(old) and not touches(new):
                return False
        return True
    out = list(ts)
    for group in order[:5]:
        if not all(t in out for t in group):
            continue
        n = group[0].net
        line = sh.union_all([t.line() for t in group])
        pair = next((g for g in order if g[0].net!=n and g[0].layer==group[0].layer
                    and all(t in out for t in g) and any(t.line().distance(line)<limit for t in g)),None)
        best,candidate = 0.,None
        for batch in ([[group],[pair,group],[group,pair]] if pair else [[group]]):
            trial = out.copy()
            saving = 0.
            for g in batch:
                for t in g:
                    trial.remove(t)
                rest = obs+list(map(obstacle,trial))
                new = chain_options(g,rest,limit,taper)
                if not new or not connected(g,new,rest):
                    break
                saving += burden(g)-burden(new)
                trial.extend(new)
            else:
                if saving>best:
                    best,candidate = saving,(trial,len(batch))
        if candidate:
            out,num = candidate
            work['joint_paths' if num==2 else 'single_paths'] += 1
            work['graded_paths'] += int(taper)*num
    return out


def early(lines,p,pos,bus,width,loads,*,policy=None,angles=None):
    from board15 import nets_for
    codes = {net:i for i,net in enumerate(sorted(nets_for(p)),1)}
    names = {i:k for k,i in codes.items()}
    tracks,vias = lines
    def pt(x,y):
        return round(11+x*.1,6),round(11+y*.1,6)
    ts = [Track(pt(x,y),pt(u,v),int(z),names[n],w) for x,y,u,v,z,n,w in tracks]
    vs = [(*pt(x,y),names[n]) for x,y,n in vias]
    work = Counter()
    obs = obstacles(p,pos,angles or {},vs,bus)
    if policy and policy.get('continuous'):
        from evolve16d import allocate
        limit = policy['limit']
        protected = policy['protected']
        ts = allocate(ts,obs,vs,loads,[],limit,.25,protected)
        new = open_side(ts,obs,limit,loads,protected,work,{},continuous=True)
    else:
        new = open_side(ts,obs,width,loads,(),work,{})
    grid = lambda x:round((x-11)*10,5)
    return ([(*map(grid,(*t.a,*t.b)),t.layer,codes[t.net],t.width) for t in new],vias),dict(work)
