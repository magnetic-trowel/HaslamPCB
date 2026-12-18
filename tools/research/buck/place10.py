# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Legalize M9 components on the staging outline, dimensions in millimeters."""
from random import Random
from numba import njit
import numpy as np
from escape10 import fanout

# Body envelopes include the larger of the provisional case and the lands.
BODY = {'XGL4030':(4.4,4.4),'PWP0016A':(7.4,5.2),'Q3A':(3.8,3.6),
        'DRL0008A':(2.2,2.),'1206':(4.2,1.9),'0805':(3,1.5),
        '0603':(2.5,1.1),'wire':(6.6,3.2),'SOD-123':(4.5,1.9)}


@njit(cache=True)
def legal_sites(dx,dy,floor,boxes):
    """Scan sorted half-mm rows, clipping exclusion rectangles once per row."""
    result = np.empty((94*114,2))
    used = 0
    xs = np.arange(12.,69.,.5)
    for row in range(94):
        y = 12.+row*.5
        if y<floor or y>59-dy:
            continue
        ok = np.ones(114,np.bool_)
        for x,v,a,b in boxes:
            if abs(y-v)<b:
                # Use the original difference test even at fractional boundaries.
                for i in range(114):
                    if abs(xs[i]-x)<a:
                        ok[i] = False
        for i in range(114):
            if ok[i] and 11+dx<=xs[i]<=69-dx:
                result[used,0],result[used,1] = xs[i],y
                used += 1
    return result[:used]


def place(parts,seed,*,fixed=None,anchors_mm=None):
    rng = Random(seed)
    xy = {}
    pins = {k:{int(i):np.array([x,y]) for i,x,y,_,_ in p['lands']} for k,p in parts.items()}
    discrete = 'Q1' in parts
    phase,paths = fanout(parts['U1'])
    reserve = max(abs(x) for path in paths.values() for _,(x,y) in path)/10+.4
    hub = 'Q1' if discrete else 'U1'
    center = np.array([rng.randint(34,40),rng.randint(29,41)])
    # Candidate translations on a half mm grid. J1/J2 stay accessible at opposite edges.
    sizes = {k:np.array(BODY[p['package']])/2 for k,p in parts.items()}
    anchors = {'J1':(15,rng.randint(23,47)),'J2':(65,rng.randint(23,47)),hub:center}
    if anchors_mm:
        anchors.update(anchors_mm)
        center = np.asarray(anchors[hub])
    if fixed:
        anchors.update(fixed)
        center = np.array(anchors[hub])
    for k,v in anchors.items():
        xy[k] = np.array(v,dtype=float)
    edges = {k:[] for k in parts}
    def link(a,b,w):
        edges[a].append((b,w))
        edges[b].append((a,w))
    for k,p in parts.items():
        for i,net in p['pins'].items():
            if net in ('','GND'):
                continue
            for j,q in parts.items():
                if j>=k:
                    continue
                for h,n in q['pins'].items():
                    if n==net:
                        w = 1. if net not in ('VIN','OUT','SW') else .24
                        edges[k].append((j,w,int(i),int(h)))
                        edges[j].append((k,w,int(h),int(i)))
    if discrete:
        link('Q1','Q2',12)
        link('Q2','L1',7)
        link('U1','Q2',4)
    link(hub,'L1',6)
    for k in ('C1','C2','C3','C4','C5','C6','C7','C11','C12','C13','C14'):
        if k in parts:
            link(k,'L1' if k in ('C6','C7') else hub if k in ('C1','C2','C3','C4') else 'U1',5)
    priority = ['Q2','L1','U1','C1','C2','C3','C4','C6','C7','C5','C13','C12']
    order = sorted(set(parts)-set(xy))
    rng.shuffle(order)
    order.sort(key=lambda k:rng.random()+(0 if k in priority else 2)+
               (-2 if k in ('Q2','L1') else -1 if k=='U1' else 0))
    gap = rng.choice([1.3,1.6,2.])
    for k in order:
        dx,dy = sizes[k]
        floor = max(11+dy,anchors['Q2'][1]+4+dy) if fixed else 11+dy
        boxes = []
        for j,(x,y) in xy.items():
            a,b = sizes[j]+sizes[k]+gap
            if 'U1' in (k,j):
                a += reserve-sizes['U1'][0]
                b += .7
            boxes.append((x,y,a,b))
        free = legal_sites(dx,dy,float(floor),np.array(boxes))
        if not len(free):
            raise ValueError('no legal placement')
        def distance(target):
            return abs(free[:,0]-target[0])+abs(free[:,1]-target[1])
        score = .5*distance(center)
        for j,w,*pair in edges[k]:
            if j in xy:
                target = xy[j] if not pair else xy[j]+pins[j][pair[1]]-pins[k][pair[0]]
                score += w*distance(target)
        # Sample near-optimal sites to explore different local neighborhoods.
        count = min(len(free),rng.randint(5,65))
        xy[k] = free[rng.choice(np.argpartition(score,count-1)[:count])]
    xy['U1'][1] += phase/10
    return {k:tuple(map(float,v)) for k,v in xy.items()}


def mutate(parts,positions,seed):
    """Local moves preserving the connector locations and escape bands."""
    rng = Random(seed)
    positions = {k:tuple(v) for k,v in positions.items()}
    pos = dict(positions)
    shapes = {k:BODY[p['package']] for k,p in parts.items()}
    _,paths = fanout(parts['U1'])
    shapes['U1'] = (max(abs(x) for path in paths.values() for _,(x,y) in path)/5+.8,
                    shapes['U1'][1]+.8)
    refs = [k for k in sorted(pos) if k[0]!='J']
    for _ in range(rng.randint(1,4)):
        for trial in range(80):
            k = rng.choice(refs)
            a,b = shapes[k]
            u,v = pos[k]
            x,y = u+rng.randint(-7,7)/2,v+rng.randint(-7,7)/2
            if (x,y)==(u,v) or not (11+a/2<x<69-a/2 and 11+b/2<y<59-b/2):
                continue
            if all(j==k or abs(x-f)>=(a+shapes[j][0])/2+1 or abs(y-g)>=(b+shapes[j][1])/2+1
                   for j,(f,g) in pos.items()):
                pos[k] = (x,y)
                break
    if pos==positions:
        raise ValueError('no legal mutation')
    return pos
