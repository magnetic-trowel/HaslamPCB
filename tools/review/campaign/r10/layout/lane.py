# SPDX-License-Identifier: GPL-3.0-or-later
"""Search a one-coordinate interval without a fixed translation grid.

For fixed rotation and one fixed coordinate the sum of straight distances
from a moving footprint to its external contacts is convex. Its sublevel
interval is a necessary condition for retaining a loop's path length. Always
recompute the tree and exact geometry before accepting an endpoint.
"""
from __future__ import annotations

import math

from haslam.review.settle import _SNAP


def leq(a,b):
    # Floating-point tie, never a board qualification threshold.
    return a<=b or math.isclose(a,b,rel_tol=2.e-12,abs_tol=2.e-14)


def interval(left,right,anchors,constant,limit):
    def value(x):
        return constant+sum(math.hypot(x-u,v) for u,v in anchors)

    def gradient(x):
        return sum((x-u)/math.hypot(x-u,v) for u,v in anchors if x!=u or v)

    # Bisection to floating point precision, with final coordinates rounded
    # to the one-nanometre editor grid. This is not a board tolerance.
    a,b = left,right
    for _ in range(48):
        m = (a+b)/2
        if gradient(m)<0:
            a = m
        else:
            b = m
    center = (a+b)/2
    if value(center)>limit+1.e-12:
        return None

    def boundary(outside):
        if value(outside)<=limit:
            return outside
        good = center
        for _ in range(48):
            mid = (good+outside)/2
            if value(mid)>limit:
                outside = mid
            else:
                good = mid
        return good

    return boundary(left),boundary(right),(center,*[x for x,y in anchors])


def translations(study,n,state,initial):
    scene,model = study.scene,study.m
    x,y,angle = state[n]
    blocks = list(scene.blocks)
    for other in sorted(set(state)-{n}):
        blocks.extend(scene.blocks_of(other,state[other]))
    boxes = model.boxes(state)
    xy = (boxes[:,:2]+boxes[:,2:])/2
    walls = scene.shape(n,angle)[0]
    limits = scene.interval(n,angle)
    obstacles = [(h[0]-g[2],h[1]-g[3],h[2]-g[0],h[3]-g[1])
                 for s,k,g in walls for u,v,h in blocks if s==u and not (k and v)]
    segments = []
    local = model.local(n,angle)
    spot = (local[:,:2]+local[:,2:])/2
    start = model.parts[n].start
    for j,legs in enumerate(study.legs):
        target = initial.get(("drive" if j%2==0 else "receive")+str(j//2))
        if target is None:
            continue
        links = []
        constant = 0.
        for net,a,b in legs:
            i,h = study.idx[net][a],study.idx[net][b]
            if model.owner[i]==model.owner[h]==n:
                constant += math.dist(xy[i],xy[h])
            elif model.owner[i]==n:
                links.append(xy[h]-spot[i-start])
            elif model.owner[h]==n:
                links.append(xy[i]-spot[h-start])
            else:
                constant += math.dist(xy[i],xy[h])
        if links:
            segments.append((links,constant,target))
    if not segments:
        return

    for i in (0,1):
        j = 1-i
        p,q = state[n][i],state[n][j]
        values = {float(q)}
        for links,_,_ in segments:
            values.update(float(t[j]) for t in links)
            values.add(float(sum(t[j] for t in links)/len(links)))
        for block in obstacles:
            if block[i]<=p<=block[i+2]:
                values.update([block[j]-_SNAP,block[j+2]+_SNAP])
        for v in sorted(values,key=lambda z:(abs(z-q),z)):
            v = round(v,6)
            if not limits[j]<=v<=limits[j+2]:
                continue
            lo,hi = limits[i],limits[i+2]
            cuts = {p}
            for links,constant,target in segments:
                span = interval(lo,hi,[(t[i],t[j]-v) for t in links],constant,target)
                if not span:
                    break
                lo,hi,align = span
                cuts.update(align)
            else:
                for block in obstacles:
                    if block[j]<v<block[j+2]:
                        cuts.update([block[i]-_SNAP,block[i+2]+_SNAP])
                xs = {math.ceil(lo*1e6)*1.e-6,math.floor(hi*1e6)*1.e-6}
                xs.update(z for z in cuts if lo<=z<=hi)
                for u in sorted(xs):
                    tx,ty = (round(float(u),6),v) if i==0 else (v,round(float(u),6))
                    if not any(l<tx<r and top<ty<bottom for l,top,r,bottom in obstacles):
                        yield tx,ty,angle


def refine(study,state,initial):
    best = study.measures(state)
    active = [k for k,v in best.items() if k.startswith("shared") and v and initial[k]]
    names = sorted({owner for group in study.legs for net,a,b in group for pin in (a,b)
                    if (owner:=study.m.owner[study.idx[net][pin]])})
    tested = accepted = 0

    def rank(row):
        return (math.prod(row[k]/initial[k] for k in active),
                row["feed"],sum(row[k] for k in row if k.startswith(("drive","receive"))))

    if active:
        for order in (names,names[::-1]):
            for n in order:
                candidates = []
                for p in dict.fromkeys(translations(study,n,state,initial)):
                    if p==state[n]:
                        continue
                    proposed = {**state,n:p}
                    tested += 1
                    row = study.measures(proposed)
                    if (all(leq(row[k],old) for k,old in initial.items() if not k.startswith("area"))
                            and rank(row)<rank(best)):
                        candidates.append((rank(row),proposed,row))
                for _,proposed,row in sorted(candidates,key=lambda r:r[0]):
                    if study.legal(proposed):
                        state,best = proposed,row
                        accepted += 1
                        break
    return state,tested,accepted
