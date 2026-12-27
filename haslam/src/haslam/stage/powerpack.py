# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Repack connected power islands before allocating the shared wiring area."""
from collections import defaultdict
import numpy as np
from .relax_host import envelope


def affinities(board,drive,returns):
    """Contract repeated pads per device. Preserve multi-terminal branches."""
    graph=defaultdict(lambda:defaultdict(float))
    def link(a,b,c):
        if a!=b:
            graph[a][b]+=c
            graph[b][a]+=c
    pins=defaultdict(set)
    for f in board.footprints:
        for p in f.pads:
            if p.net and p.net not in returns:
                pins[p.net].add(f.ref)
    mass=defaultdict(float)
    for n,refs in pins.items():
        for a in refs:
            for b in refs:
                if a<b:
                    link(a,b,1/max(1,len(refs)-1))
        if n not in drive:
            continue
        load=defaultdict(float)
        for pin,amp in drive[n].items():
            ref=pin.split('.')[0]
            load[ref]+=np.max(np.abs(amp))
        for a,w in load.items():
            mass[a]+=w
            for b,v in load.items():
                if a<b:
                    link(a,b,min(w,v)**2)
        # Shunt capacitors close commutation loops at switch arrays.
        for f in board.footprints:
            if f.ref not in refs or not f.ref.startswith('C') or not any(p.net in returns for p in f.pads):
                continue
            for a,w in load.items():
                if a.startswith('Q'):
                    link(a,f.ref,w*w)
                    mass[f.ref]+=w
    return graph,mass


def arrange(b,seed,drive,returns=('GND',),*,loops=(),spacing=1.):
    rng=np.random.default_rng(seed)
    graph,mass=affinities(b,drive,returns)
    for loop,weight in loops:
        for a,c in zip(loop,loop[1:]+loop[:1]):
            graph[a][c]+=weight
            graph[c][a]+=weight
            mass[a]+=weight**.5
    x,y,w,h=b.outline[0].bounds
    # Use a local cluster anchor, leaving the fixed antenna module and
    # headers in place. A complete proposal is legalized before routing.
    fp={f.ref:f for f in b.footprints}
    pos={r:np.array([f.x,f.y]) for r,f in fp.items()}
    box={r:envelope(f)-np.tile(pos[r],2) for r,f in fp.items()}
    taken=[envelope(f) for f in b.footprints if f.locked]
    placed={r:p for r,p in pos.items() if fp[r].locked}
    X,Y=np.meshgrid(np.arange(x+1,w,max(.25,spacing)),np.arange(y+1,h,max(.25,spacing)))
    xy=np.column_stack([X.ravel(),Y.ravel()])
    anchor=np.array([w,h])*rng.uniform([.34,.26],[.55,.73])
    # Global graph relaxation with fixed external terminals.
    goal=pos.copy()
    for _ in range(10):
        goal={r:placed[r] if r in placed else
              (anchor*3+sum(c*goal[j] for j,c in graph[r].items()))/(3+sum(graph[r].values()))
              for r in fp}
    order=sorted(set(fp)-set(placed))
    rank={r:(len(fp[r].pads)+2*mass[r]+np.prod(box[r][2:]-box[r][:2])**.5)*rng.uniform(.9,1.1)
          for r in order}
    for r in sorted(order,key=lambda r:-rank[r]):
        f=fp[r]
        pad=np.array([f.pads[0].x,f.pads[0].y])-pos[r]
        delta=np.round(pad*8)/8-pad
        a,c,u,v=box[r]+np.tile(delta,2)
        xx,yy=xy.T
        ok=(xx+a>=x+1)&(xx+u<=w-1)&(yy+c>=y+1)&(yy+v<=h-1)
        space=spacing*(2.1 if len(f.pads)>=8 else 1.4)
        for l,t,right,bottom in taken:
            ok&=(xx+a>=right+space)|(xx+u<=l-space)|(yy+c>=bottom+space)|(yy+v<=t-space)
        pts=xy[ok]+delta
        if not len(pts):
            raise ValueError('insufficient packing area')
        cost=2*np.linalg.norm(pts-goal[r],axis=1)+rng.random(len(pts))*1.5
        for j,weight in graph[r].items():
            if j in placed:
                cost+=weight*np.linalg.norm(pts-placed[j],axis=1)
        placed[r]=pts[np.argmin(cost)]
        taken.append(box[r]+np.tile(placed[r],2))
    return {r:tuple(p) for r,p in placed.items() if not fp[r].locked}
