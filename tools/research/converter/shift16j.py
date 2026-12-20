# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Preserve terminals, junctions and protected nets while replacing local branches."""
from collections import defaultdict
from math import dist,floor
import shapely as sh
import numpy as np
from evolve16d import Track,BOARD,CLEAR,obstacle,guard


def squares(ts):
    return sum(dist(t.a,t.b)/t.width for t in ts)


def offsets(t,limit):
    a,b = map(np.asarray,t[:2])
    length = dist(a,b)
    e = (b-a)/length
    normal = e[::-1]*[-1,1]
    for shift in np.unique(np.minimum((limit-t.width)/2,[.1,.25,.5,.85,1.2])):
        if shift<=0:
            continue
        for sign in (1,-1):
            for inset in (shift,shift+min(length/5,limit/2)):
                if length<=2*inset+1e-6:
                    continue
                u,v = (tuple(np.round(p+sign*shift*normal+i*inset*e,6)) for i,p in ((1,a),(-1,b)))
                yield [t._replace(b=u),t._replace(a=u,b=v),t._replace(a=v)]


def open_side(ts,obs,limit,loads,protected,work,amps,*,continuous=False,rank=None):
    """Grow into a free shoulder only if the whole replacement costs fewer squares."""
    out = list(ts)
    def priority(t):
        i = amps.get(t)
        return (i*i if i is not None else loads[t.net])*dist(*t[:2])/t.width
    options = [t for t in ts if t.net in loads and t.net not in protected and t.width<limit
               and dist(*t[:2])>(.2 if continuous else 2*t.width)]
    if continuous:
        work['offset_candidates'] += len(options)
    if continuous:
        # One sweep is bounded by the effective number of high-burden runs.
        # Recompute after each physical edit, including short necks.
        weights = np.asarray([priority(t) for t in options])
        count = int(np.ceil(weights.sum()/np.linalg.norm(weights))) if weights.any() else 0
        budget = min(len(options),2*count)
        work['offset_examined'] += budget
    else:
        budget = 12
    for t in sorted(options,key=priority,reverse=True)[:budget]:
        # The unchanged same-net track set may include an incident tee or
        # overlapping branch. Never remove a contact along the interior.
        line = t.line()
        rest = obs+[obstacle(x) for x in out if x!=t]
        if not rest:
            continue
        geo,layers,nets,radii = map(np.asarray,zip(*rest))
        adjacent = (layers==t.layer)|(layers==2)
        gap = sh.distance(geo,line)-radii
        touching = (nets==t.net)&adjacent&(gap<=t.width/2)
        if touching.any():
            at = np.minimum(*(sh.distance(geo[touching],sh.Point(p)) for p in t[:2]))
            if np.any(at>radii[touching]+1e-7):
                continue
        near = (nets!=t.net)&adjacent&(gap<limit+2*CLEAR)
        if not near.any():
            continue
        options3 = list(offsets(t,limit))
        if not options3:
            continue
        coords = np.array([x[:2] for option in options3 for x in option])
        lines = sh.linestrings(coords)
        room = (sh.distance(lines[:,None],geo[near])-radii[near]).min(axis=1)-CLEAR
        lo,hi = np.array(BOARD.bounds).reshape(2,2)
        room = np.minimum(room,np.minimum(coords-lo,hi-coords).min(axis=(1,2)))
        widths = np.minimum(limit,np.floor(room*200+1e-7)/100)
        feasible = (widths.reshape(-1,3)>=t.width-1e-7).all(axis=1)
        if not feasible.any():
            continue
        costs = (sh.length(lines)/np.maximum(t.width,widths)).reshape(-1,3).sum(axis=1)
        scores = costs if rank is None else rank(t,options3,widths.reshape(-1,3),costs,feasible,work)
        idx = int(np.argmin(np.where(feasible,scores,np.inf)))
        best = float(costs[idx])
        replacement = ([x._replace(width=float(w)) for x,w in zip(options3[idx],widths.reshape(-1,3)[idx])]
                       if best<squares([t]) else None)
        if replacement:
            work['offsets'] += 1
            work['saved_squares'] += squares([t])-best
            work['widened_mm'] += dist(*replacement[1][:2])
            i = out.index(t)
            out[i:i+1] = replacement
    return out


def detour(ts,obs,loads,protected,work):
    """Cut only a degree-two chain between fixed anchors. Search alternate
    layers locally with the rest of the layout frozen and full DRC on export.
    """
    from compact16f import connect
    links = defaultdict(set)
    for i,t in enumerate(ts):
        if t.net in protected or t.layer:
            continue
        for p in t[:2]:
            links[t.net,p].add(i)
    fixed = {(n,p) for (n,p),indices in links.items() if len(indices)!=2 or any(
             m==n and z in (0,2) and g.distance(sh.Point(p))<=r+1e-6 for g,z,m,r in obs)}
    chains = []
    for n,p in sorted(fixed):
        if n not in loads and n not in ('FB','COMP','CZ'):
            continue
        for first in sorted(links[n,p]):
            q,cut,i = p,[],first
            while i not in cut:
                cut.append(i)
                q = ts[i].a if ts[i].b==q else ts[i].b
                if (n,q) in fixed:
                    break
                i, = links[n,q]-{i}
            if p<q and len(cut)>1:
                old = [ts[j] for j in cut]
                chains.append((squares(old)-dist(p,q)/max(t.width for t in old),n,p,q,cut))
    for _,n,p,q,cut in sorted(chains,reverse=True)[:8]:
        old = [ts[i] for i in cut]
        keep = [t for i,t in enumerate(ts) if i not in cut]
        obstacles = obs+list(map(obstacle,keep))
        width = min(t.width for t in old)
        # Clearance of a new through hole is checked against both layers.
        candidate = connect(n,p,[q],obstacles,[],{},width=min(.2,width))
        if candidate:
            trial,holes = candidate
            if not trial:
                continue
            room = guard(obstacles)
            trial = [t._replace(width=min(max(x.width for x in old),floor(room(t)*100+1e-7)/100)) for t in trial]
            if min(t.width for t in trial)>=width and squares(trial)<squares(old):
                work['replaced'] += len(cut)
                return keep+trial,holes
    return ts,[]
