# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Joint signal escape selection over existing chains and alternative chords."""
from collections import defaultdict
import math
import numpy as np
import shapely as sh
from .guidance import bundles


def choose(arcs,conflicts):
    """Binary flow conservation on each ordered chain, with shared clearance cuts."""
    from scipy.optimize import milp, Bounds, LinearConstraint
    from scipy.sparse import coo_matrix
    rows=[]
    cols=[]
    data=[]
    nodes={}
    for i,(start,end,cost) in enumerate(arcs):
        for node,value in ((start,1),(end,-1)):
            rows.append(nodes.setdefault(node,len(nodes)))
            cols.append(i)
            data.append(value)
    n=len(nodes)
    source=np.zeros(n)
    for k,v in nodes.items():
        if k[1]==0:
            source[v]=1
        if k[1]==k[2]:
            source[v]=-1
    for j,(a,b) in enumerate(conflicts):
        rows.extend([n+j]*2)
        cols.extend([a,b])
        data.extend([1,1])
    mat=coo_matrix((data,(rows,cols)),shape=(n+len(conflicts),len(arcs))).tocsc()
    bounds=LinearConstraint(mat,np.r_[source,np.zeros(len(conflicts))],
                           np.r_[source,np.ones(len(conflicts))])
    res=milp([e[2] for e in arcs],integrality=1,bounds=Bounds(0,1),constraints=bounds)
    if not res.success:
        raise ValueError("unresolved bus flow: "+res.message)
    return np.flatnonzero(res.x>.5)


def sites(start,end,old):
    """Project onto the free span and explore both normals away from the old barrel."""
    a,b=np.asarray(start[1:]),np.asarray(end[1:])
    delta=b-a
    length=np.linalg.norm(delta)
    if length<1e-6:
        return
    normal=np.array([-delta[1],delta[0]])/length
    shift=(np.array([old.x,old.y])-a) @ delta/length**2
    for t in sorted({.25,.5,.75,float(np.clip(shift,.05,.95))}):
        for offset in (0.,old.size,-old.size):
            yield tuple(np.round(a+t*delta+offset*normal,6))


def propose(board,protected,gap=.2,*,free=True):
    from haslam.route.critical_recheck import pad_poly
    from .integrate import board_inside
    layers=board.stackup.copper
    buses=bundles(board,protected)
    active={row[0] for group in buses for row in group}
    if len(layers)!=2 or not active:
        return {},{}
    active.difference_update(t.net for t in board.tracks if t.locked or t.mid)
    active.difference_update(v.net for v in board.vias if v.locked)
    keep=board_inside(board)
    fixed=defaultdict(list)
    pads=defaultdict(list)
    links=defaultdict(list)
    for f in board.footprints:
        for p in f.pads:
            for l in layers:
                if l in p.layers or "*.Cu" in p.layers:
                    g=pad_poly(f,p,l)
                    fixed[l].append((p.net,g))
                    pads[p.net,l].append(g)
    for v in board.vias:
        if v.net in active:
            links[v.net].append((v,*[(l,v.x,v.y) for l in layers]))
        else:
            for l in layers:
                fixed[l].append((v.net,sh.Point(v.x,v.y).buffer(v.size/2)))
    for t in board.tracks:
        if t.net in active:
            links[t.net].append((t,(t.layer,*t.start),(t.layer,*t.end)))
        else:
            fixed[t.layer].append((t.net,sh.LineString([t.start,t.end]).buffer(t.width/2)))
    trees={l:sh.STRtree([g for _,g in fixed[l]]) for l in layers}
    arcs=[]
    shapes=defaultdict(list)
    changes={}
    moved=set()
    lands=sh.STRtree([g for group in pads.values() for g in group])
    chains=0
    for net,edges in links.items():
        graph=defaultdict(list)
        for u,a,b in edges:
            graph[a].append((u,b))
            graph[b].append((u,a))
        stops={p for p in graph if len(graph[p])!=2 or
               any(g.covers(sh.Point(p[1:])) for g in pads[net,p[0]])}
        # Retain closed chains and branches. Only bypass degree-two vertices.
        seen=set()
        for start in sorted(graph,key=lambda p:(p not in stops,p)):
            for first,end in graph[start]:
                if first.uuid in seen:
                    continue
                items=[first]
                points=[start,end]
                seen.add(first.uuid)
                while end not in stops:
                    opts=[e for e in graph[end] if e[0].uuid not in seen]
                    if not opts:
                        break
                    u,end=opts[0]
                    items.append(u)
                    points.append(end)
                    seen.add(u.uuid)
                chains+=1
                def node(i):
                    return (chains,i,len(items))
                for i,u in enumerate(items):
                    a=points[i]
                    l=a[0]
                    for j in range(i+1,len(points)):
                        z=points[j]
                        idx=len(arcs)
                        if j==i+1 and hasattr(u,"drill"):
                            for layer in layers:
                                shapes[layer].append((idx,net,sh.Point(u.x,u.y).buffer(u.size/2)))
                            arcs.append((node(i),node(j),board.stackup.thickness))
                            continue
                        if free and z[0]!=l and j>=i+3 and hasattr(items[i],"width") and hasattr(items[j-1],"width"):
                            part=items[i:j]
                            vs=[v for v in part if hasattr(v,"drill")]
                            widths={v.width for v in part if hasattr(v,"width")}
                            if len(vs)==1 and len(widths)==1:
                                via=vs[0]
                                old=sum(math.dist(v.start,v.end) for v in part if hasattr(v,"width"))
                                for xy in sites(a,z,via):
                                    legs=[sh.LineString([q[1:],xy]) for q in (a,z)]
                                    run=sum(g.length for g in legs)
                                    if run>=old-1e-6 or min(g.length for g in legs)<1e-5:
                                        continue
                                    disk=sh.Point(xy).buffer(via.size/2)
                                    if len(lands.query(disk,predicate="intersects")):
                                        continue
                                    pieces=[g.buffer(part[0].width/2).union(disk) for g in legs]
                                    if any(not keep.covers(g) or any(fixed[q[0]][k][0]!=net for k in
                                          trees[q[0]].query(g,predicate="dwithin",distance=gap-1e-6))
                                          for g,q in zip(pieces,(a,z))):
                                        continue
                                    h=len(arcs)
                                    arcs.append((node(i),node(j),run+board.stackup.thickness))
                                    for q,g in zip((a,z),pieces):
                                        shapes[q[0]].append((h,net,g))
                                    edits={v.uuid:None for v in part}
                                    edits.update({part[0].uuid:(a,(l,*xy)),via.uuid:xy,
                                                  part[-1].uuid:((z[0],*xy),z)})
                                    changes[h]=edits
                                    moved.add(h)
                        if z[0]!=l or a==z:
                            continue
                        part=items[i:j]
                        widths={v.width for v in part if hasattr(v,"width")}
                        if len(widths)!=1:
                            continue
                        line=sh.LineString([a[1:],z[1:]])
                        metal=line.buffer(next(iter(widths))/2)
                        if j>i+1:
                            if not keep.covers(metal) or any(fixed[l][k][0]!=net for k in
                                    trees[l].query(metal,predicate="dwithin",distance=gap-1e-6)):
                                continue
                            changes[idx]={v.uuid:None for v in part}
                            changes[idx][next(v.uuid for v in part if hasattr(v,"width"))]=(a,z)
                        shapes[l].append((idx,net,metal))
                        arcs.append((node(i),node(j),line.length))
    if not changes:
        return {},{}
    conflicts=set()
    for layer,parts in shapes.items():
        tree=sh.STRtree([g for _,_,g in parts])
        for i,n,g in parts:
            if i not in changes:
                continue
            for j in tree.query(g,predicate="dwithin",distance=gap-1e-6):
                k,m,_=parts[j]
                if n!=m:
                    conflicts.add(tuple(sorted((i,k))))
    chosen=choose(arcs,sorted(conflicts))
    edits={uid:change for i in chosen for uid,change in changes.get(i,{}).items()}
    return edits,dict(groups=len(buses),nets=len(links),chains=chains,arcs=len(arcs),
                      moved=len(moved.intersection(chosen)),via_options=len(moved),conflicts=len(conflicts),replacements=sum(i in changes for i in map(int,chosen)))
