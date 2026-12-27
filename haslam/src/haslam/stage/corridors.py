# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Incremental orthogonal routing between translated banks of placed parts.

The benchmark explicitly reopens old placement locks except for host ports
and converter interiors. A cut never bisects a footprint, via or fixed block.
Keep the original segments and insert the missing copper in the new space.
"""
from dataclasses import dataclass
from collections import defaultdict
import math
import numpy as np
from haslam.board.transform import courtyard
from .clusters import discover


@dataclass(frozen=True)
class Corridor:
    axis: int
    at: float
    width: float


def groups(board):
    """Hyperedges overlap. A switch participates in three local loops,
    output distribution and the common return simultaneously."""
    result={}
    for c in discover(board):
        result[c.drain,'release']={c.diode,c.connector}
        result[c.drain,'gate']={c.series,c.pull,c.switch}
        result[c.drain,'drive']={c.switch,c.diode,c.connector}
        result.setdefault((c.rail,'rail'),set()).update([c.connector,c.diode])
        result.setdefault((c.return_net,'return'),set()).update([c.switch,c.pull])
    for f in board.footprints:
        for p in f.pads:
            for key in ((p.net,'rail'),(p.net,'return')):
                if key in result:
                    result[key].add(f.ref)
    return result


def spaces(board,axis,rigid=(),step=.5):
    """Group feasible cuts by the connector displacement they imply."""
    bounds=board.outline[0].bounds
    pos=np.arange(bounds[axis]+2,bounds[axis+2]-2,step)
    spans={}
    for f in board.footprints:
        gs=courtyard(f,which='extent')
        if not gs:
            raise ValueError('unknown extent '+f.ref)
        spans[f.ref]=(min(g.bounds[axis] for g in gs),max(g.bounds[axis+2] for g in gs))
    blocks=list(spans.values())
    for refs in rigid:
        if refs:
            blocks.append((min(spans[r][0] for r in refs),max(spans[r][1] for r in refs)))
    for v in board.vias:
        p=(v.x,v.y)[axis]
        blocks.append((p-v.size/2,p+v.size/2))
    for a,b in blocks:
        pos=pos[(pos<a-.1)|(pos>b+.1)]
    # At a vertex, splitting two consecutive segments can add the same
    # bridge twice. Move the trial cut off all endpoints instead.
    for t in board.tracks:
        if t.mid:
            raise ValueError('nonlinear track unsupported')
        for x in (t.start[axis],t.end[axis]):
            pos=pos[np.abs(pos-x)>.001]
    by=defaultdict(list)
    for p in pos:
        ids=tuple(sorted(r for r,(a,b) in spans.items() if r.startswith('J') and a>p))
        by[ids].append(float(p))
    return dict(by)


def cross(a,b,c):
    u,v=a[c.axis],b[c.axis]
    if (u>c.at)==(v>c.at):
        return None
    fraction=(c.at-u)/(v-u)
    j=1-c.axis
    return a[j]+fraction*(b[j]-a[j])


def route(a,b,c):
    """Extend a straight conductor, retaining diagonal approach angles."""
    i=c.axis
    def shifted(p):
        q=list(p)
        if p[i]>c.at:
            q[i]+=c.width
        return tuple(q)
    middle=cross(a,b,c)
    if middle is None or a[1-i]==b[1-i]:
        return [shifted(a),shifted(b)]
    p=[0.,0.]
    p[i],p[1-i]=c.at,middle
    q=p.copy()
    q[i]+=c.width
    pair=[tuple(p),tuple(q)]
    return [shifted(a),*(pair if a[i]<b[i] else pair[::-1]),shifted(b)]


def evaluate_cut(board,c,amps,loss_per_mm,hyperedges):
    """Route every crossing before choosing the placement. Reject colliding
    bridge intervals. Estimate dissipation and magnetic loop area growth."""
    by=defaultdict(list)
    cost=0.
    for i,t in enumerate(board.tracks):
        y=cross(t.start,t.end,c)
        if y is None:
            continue
        for z,w,n in by[t.layer]:
            if n!=t.net and abs(z-y)<(w+t.width)/2+.19999:
                return None
        by[t.layer].append((y,t.width,t.net))
        cost+=loss_per_mm.get(i,0)*c.width
    fp={f.ref:f for f in board.footprints}
    loop=0.
    for (net,kind),refs in hyperedges.items():
        if kind in ('rail','return'):
            continue
        xy=[(fp[r].x,fp[r].y) for r in refs]
        if len({p[c.axis]>c.at for p in xy})==2:
            span=[p[1-c.axis] for p in xy]
            loop+=amps.get(net,0)*c.width*(max(span)-min(span))
    return cost,loop


def allocate(board,options,baseline,amps,loss_per_mm,edges):
    """Retain feasible reference placement. Reduce loss without enlarging
    the current-weighted loop-area estimate when the reference is legal."""
    choices=[]
    for c in options:
        v=evaluate_cut(board,c,amps,loss_per_mm,edges)
        if v is not None:
            choices.append((v,c))
    if not choices:
        return baseline
    ref=next((v for v,c in choices if c==baseline),None)
    eligible=[(v,c) for v,c in choices if ref is None or v[1]<=ref[1]]
    return min(eligible,key=lambda pair:(pair[0],abs(pair[1].at-baseline.at)))[1]


class Density:
    """Use integrated triangle I²R, not peak corner singularities, for priority.
    A stroke's equivalent current follows from its local sheet resistance.
    Overlapping samples are ranking hints only. Never sum scores as power.
    """
    def __init__(self,board,samples,amps):
        from scipy.spatial import cKDTree
        self.index={}
        self.amps=amps
        self.foil=dict(zip(board.stackup.copper,board.stackup.cu_thickness))
        for key,items in samples.items():
            xy=np.concatenate([a for a,w in items])
            self.index[key]=cKDTree(xy),np.concatenate([w for a,w in items])

    def __call__(self,t,line):
        entry=self.index.get((t.net,t.layer))
        if entry is None:
            return 0.,0.
        tree,power=entry
        a,b=np.array(t.start),np.array(t.end)
        mid=(a+b)/2
        ids=tree.query_ball_point(mid,line.length/2+t.width/2)
        if not ids:
            return 0.,0.
        rel=tree.data[ids]-mid
        ux,uy=(b-a)/line.length
        inside=(abs(rel[:,0]*ux+rel[:,1]*uy)<=line.length/2)&(
                abs(rel[:,1]*ux-rel[:,0]*uy)<=t.width/2)
        watts=float(power[ids][inside].sum())
        resistance=1.724e-5*line.length/(self.foil[t.layer]*t.width)
        amp=min(self.amps.get(t.net,math.inf),math.sqrt(watts/resistance))
        return watts,amp


def transport(board,cut,rates):
    """Map a parent field to reopened strokes. Refill before acceptance."""
    # Transport loss density to each daughter segment. This is a proposal
    # heuristic only. Refill and solve the finished board from scratch.
    if len(rates)!=len(board.tracks):
        raise ValueError("stale parent field")
    lookup={}
    for t,(w,a) in zip(board.tracks,rates):
        ps=route(t.start,t.end,cut)
        for p,q in zip(ps,ps[1:]):
            lookup[t.net,t.layer,tuple(round(x,6) for x in p),tuple(round(x,6) for x in q)]=w,a
    def profile(t,line):
        w,a=lookup[t.net,t.layer,t.start,t.end]
        return w*line.length,a
    return profile
