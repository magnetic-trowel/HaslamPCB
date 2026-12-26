# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Routed feedback for proposal generation. Final ranking uses extracted fields."""
import heapq
import math
import shapely as sh
from haslam.board.geom import track_line
from .commutation import cycles


def path(board, net, a, b):
    """Least-cost connected track chain. Plane-only links have no track attribution."""
    from haslam.route.critical_recheck import pad_poly
    parts=[]
    for f in board.footprints:
        for p in f.pads:
            if p.net==net:
                layers=set(board.stackup.copper) if "*.Cu" in p.layers else set(p.layers)&set(board.stackup.copper)
                for layer in sorted(layers):
                    parts.append((pad_poly(f,p,layer),layers if getattr(p,"drill",0) else {layer},0.,f.ref,None))
    for i,t in enumerate(board.tracks):
        if t.net==net:
            line=track_line(t)
            # Relative partial inductance proxy. Do not count this as measured L.
            cost=line.length*math.log1p(2*line.length/t.width)
            parts.append((line.buffer(t.width/2),{t.layer},cost,None,i))
    for v in board.vias:
        if v.net==net:
            parts.append((sh.Point(v.x,v.y).buffer(v.size/2),set(v.layers),
                          1.6*math.log1p(3.2/v.drill),None,None))
    tree=sh.STRtree([g for g,*_ in parts])
    queue=[(0.,i,[]) for i,p in enumerate(parts) if p[3]==a]
    heapq.heapify(queue)
    seen=set()
    while queue:
        cost,i,ids=heapq.heappop(queue)
        if i in seen:
            continue
        seen.add(i)
        g,layers,_,ref,_=parts[i]
        if ref==b:
            return dict(a=a,b=b,net=net,burden=cost,tracks=ids)
        for j in tree.query(g,predicate="intersects"):
            _,other,w,_,idx=parts[j]
            if j not in seen and layers & other:
                heapq.heappush(queue,(cost+w,int(j),ids+([] if idx is None else [idx])))
    return dict(a=a,b=b,net=net,burden=None,tracks=[])


def signals(board,power):
    tracks=[t for t in board.tracks if t.net and t.net not in power]
    vias=[v for v in board.vias if v.net and v.net not in power]
    return dict(signal_mm=sum(math.dist(t.start,t.end) for t in tracks),signal_vias=len(vias))


def detours(board,power):
    """Reserve the direct chord of each bent host escape, weighted by excess length.

    Adjacent segments are joined only at unambiguous degree-two nodes.
    A branch or layer change ends a run. No geometric exclusion is imposed.
    """
    from collections import defaultdict
    nodes=defaultdict(list)
    for t in board.tracks:
        if t.net and t.net not in power:
            for a,b in ((t.start,t.end),(t.end,t.start)):
                nodes[t.net,t.layer,tuple(a)].append(tuple(b))
    candidates={}
    for (net,layer,mid),ends in nodes.items():
        if len(ends)!=2:
            continue
        a,b=sorted(ends)
        excess=math.dist(mid,a)+math.dist(mid,b)-math.dist(a,b)
        if a!=b and excess>1e-9:
            candidates[net]=max(candidates.get(net,(0.,())),(excess,(*a,*b)))
    return [candidates[k][1] for k in sorted(candidates)]


def analyze(board,cell):
    power=set(cell["nets"].values())
    pairs={(net,a,b) for cycle in cycles(board,cell)
           for (a,net),(b,n) in zip(cycle,cycle[1:]) if net==n and a!=b}
    paths=[path(board,*p) for p in sorted(pairs)]
    total=sum(p["burden"] or 0 for p in paths)
    for p in paths:
        p["weight"]=len(paths)*(p["burden"] or 0)/(total or 1)
    # Reserve both escape directions where the parent changed signal layers.
    links=detours(board,power)
    for v in board.vias:
        if v.net and v.net not in power:
            r=v.size
            links.extend([(v.x-r,v.y,v.x+r,v.y),(v.x,v.y-r,v.x,v.y+r)])
    return dict(paths=paths,links=links,**signals(board,power))
