# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Discover low-side switch groups from connectivity. All coordinates in mm."""
from dataclasses import dataclass
from collections import defaultdict
import math
import numpy as np
from shapely import union_all


@dataclass(frozen=True)
class Channel:
    connector: str
    switch: str
    diode: str
    series: str
    pull: str
    rail: str
    drain: str
    gate: str
    return_net: str


def discover(board):
    """Require unique net incidence, including the anti-parallel diode.
    Reference designators need only follow the standard class convention.
    """
    by=defaultdict(set)
    nets={}
    for f in board.footprints:
        nets[f.ref]={p.net for p in f.pads if p.net}
        for net in nets[f.ref]:
            by[net].add(f.ref)
    out=[]
    for j,pair in nets.items():
        if not j.startswith('J') or len(pair)!=2:
            continue
        matches=[]
        for drain in pair:
            rail,=pair-{drain}
            ds=[d for d in by[drain] if d.startswith('D') and nets[d]==pair]
            for q in by[drain]:
                if not q.startswith('Q') or len(nets[q])!=3 or rail in nets[q]:
                    continue
                for gate in nets[q]-{drain}:
                    gnd,=nets[q]-{drain,gate}
                    resistors=[r for r in by[gate] if r.startswith('R') and len(nets[r])==2]
                    pull=[r for r in resistors if gnd in nets[r]]
                    series=[r for r in resistors if not nets[r]&{gnd,rail,drain}]
                    if len(ds)==len(pull)==len(series)==1:
                        matches.append(Channel(j,q,ds[0],series[0],pull[0],rail,drain,gate,gnd))
        if len(matches)==1:
            out.append(matches[0])
    return sorted(out,key=lambda c:c.connector)


def rotations(fp):
    if not fp.courtyard:
        raise ValueError('missing courtyard '+fp.ref)
    a,b,x,y=union_all(fp.courtyard).bounds
    for r,(c,s) in enumerate(((1,0),(0,1),(-1,0),(0,-1))):
        def turn(u,v):
            return [c*u+s*v,c*v-s*u]
        # Conservative, centered clearance envelope for displaced bodies.
        w,h=max(abs(a),abs(x)),max(abs(b),abs(y))
        yield (90*r, (h,w) if s else (w,h),{p.net:turn(p.lx,p.ly) for p in fp.pads})


def cluster(fp,channel,port,extent,blocks,phase=0):
    """Generate courtyard-safe poses around the actual load pads. Recompute
    the channel when the cell rotates or crosses its provisional boundary.
    """
    ch=channel
    conn=fp[ch.connector]
    pads={p.net:np.array([p.x,p.y]) for p in conn.pads}
    sink=pads[ch.drain]
    src=pads[ch.rail]
    placed={}
    obstacles=list(blocks)
    x,y,u,v=extent
    # Two orderings trade off commutation and recirculation loop lengths.
    order=[ch.switch,ch.diode] if phase%2==0 else [ch.diode,ch.switch]
    cost=0.
    for ref in order+[ch.series,ch.pull]:
        f=fp[ref]
        if f.locked or f.side!='F':
            return None
        if ref==ch.diode:
            targets={ch.drain:sink,ch.rail:src}
        elif ref==ch.switch:
            targets={ch.drain:sink,ch.return_net:port}
        else:
            targets={ch.gate:gate}
            if ref==ch.pull:
                targets[ch.return_net]=source
        center=next(iter(targets.values()))
        t=np.arange(16)*math.pi/8+phase*math.pi/16
        samples=np.round(center+np.outer(np.arange(2,26,1.25),
                    np.stack([np.cos(t),np.sin(t)]).ravel()).reshape(-1,2),3)
        left,top,right,bottom=np.asarray(obstacles).T
        best=None
        for angle,(w,h),offsets in rotations(f):
            w+=.18
            h+=.18
            a,b=samples.T
            ok=(a>x+w)&(a<u-w)&(b>y+h)&(b<v-h)
            ok &= ~((a[:,None]+w>left)&(a[:,None]-w<right)&
                    (b[:,None]+h>top)&(b[:,None]-h<bottom)).any(axis=1)
            if not ok.any():
                continue
            pts=samples[ok]
            values=sum(np.linalg.norm(pts+offsets[n]-xy,axis=1)
                       for n,xy in targets.items())
            i=values.argmin()
            if best is None or values[i]<best[0]:
                best=values[i],angle,pts[i],offsets,w,h
        if best is None:
            return None
        score,angle,xy,offsets,w,h=best
        if ref==ch.switch:
            gate=xy+offsets[ch.gate]
            source=xy+offsets[ch.return_net]
        a,b=xy
        placed[ref]=[float(a),float(b),angle]
        obstacles.append((a-w,b-h,a+w,b+h))
        if ref in order:
            cost+=float(score)
    return placed,obstacles,cost


def fixed_boxes(board):
    from haslam.board.transform import courtyard
    return [g.bounds for f in board.footprints if f.locked for g in courtyard(f,which='extent')]


def attach(ex,row,channels,phase):
    fp={f.ref:f for f in ex.board.footprints}
    blocks=fixed_boxes(ex.board)+[b.core.buffer(.45).bounds for b in row['bids']]
    blocks.extend(g.bounds for g in getattr(ex.reserved,'geoms',[ex.reserved]) if not g.is_empty)
    layout={}
    burden=0.
    for ch in channels[::1 if phase%2==0 else -1]:
        owners=[b for b in row['bids'] if b.module['nets']['vout']==ch.rail]
        if len(owners)!=1:
            return None
        b=owners[0]
        link=next((l for l in ex.offer['cells'][b.cell]['links']
                   if l['terminal'].split('.')[0]==ch.connector and l['role']=='vout'),None)
        if link is None:
            return None
        port=np.array(b.pose[:2])
        result=cluster(fp,ch,port,ex.free.bounds,blocks,phase)
        if not result:
            return None
        poses,blocks,length=result
        if layout.keys() & poses.keys():
            return None
        layout.update(poses)
        burden+=link['A']**2*length*1.724e-5/(link['width_mm']*ex.board.stackup.cu_thickness[0])
    return layout,burden


def evolve(ex,seed=0,generations=3,beam=4):
    """Compete rigid, local and adaptive bids. Each mutation gets a fresh
    downstream switch placement. Keep surviving parents across generations.
    """
    from .negotiate import compromise,frontier
    rng=np.random.default_rng(seed)
    channels=discover(ex.board)
    cells=sorted(ex.menu)
    rigid=[ex.replies(c,0,None,'rigid',4) for c in cells]
    if all(rigid):
        from itertools import product,islice
        for bids in islice(product(*rigid),16):
            g=ex.compose(bids,'none')
            if g:
                ex.archive.append(ex.price(g))
    # Give limited search a spread of loss, temperature and space extremes.
    pool=ex.archive
    if not pool:
        raise ValueError('empty host portfolio')
    candidates=[compromise(pool)]+[min(pool,key=lambda r:r['vector'][i]) for i in (0,1,3)]
    candidates+= [r for r in pool if r['resource']=='none'][-1:]
    seen=set()
    survivors=[]
    for step in range(generations):
        new=[]
        for row in candidates:
            key=(row['resource'],tuple((b.pose,b.module['variant']) for b in row['bids']),step%2)
            if key in seen:
                continue
            seen.add(key)
            result=attach(ex,row,channels,step)
            if result is None:
                continue
            layout,burden=result
            # Terminate supply at the connector but route the switched
            # return via the MOSFET instead of assuming a grounded load.
            vector=list(row['vector'])
            ground=sum(line.length*c for b in row['bids'] for (net,line,_,c,_),l in
                       zip(b.feeds,ex.offer['cells'][b.cell]['links'])
                       if l['role']=='gnd' and any(l['terminal'].split('.')[0]==ch.connector for ch in channels))
            vector[0]+=burden-(ground if row['resource'] not in ('ground','both') else 0.)
            vector.append(burden+sum(c*line.length for b in row['bids']
                                     for n,line,_,c,_ in b.feeds if n!=b.module['nets']['gnd']))
            new.append(dict(row=row,layout=layout,vector=vector))
        survivors=frontier(survivors+new)
        if not survivors:
            candidates=pool[:beam]
            continue
        parents=[compromise(survivors),min(survivors,key=lambda r:r['vector'][0])]
        candidates=[p['row'] for p in parents]
        for i in range(beam):
            parent=parents[i%len(parents)]['row']
            bids=list(parent['bids'])
            j=int(rng.integers(len(bids)))
            b=bids[j]
            spec=ex.offer['cells'][b.cell]
            group=ex.menu[b.cell]
            index=group.index(b.module)
            if i%3==1:
                index=int(rng.integers(len(group)))
            a,x,r=b.pose
            # Move toward the output terminals with exploratory transverse jitter.
            ends=[l['xy'] for l in spec['links'] if l['role']=='vout']
            if not ends:
                continue
            direction=np.mean(ends,axis=0)-[a,x]
            move=direction/max(1,np.linalg.norm(direction))+rng.uniform(-1,1,2)
            u,v=np.round([a,x]+move*spec['step_mm']/(step+1),3)
            alt=ex.bid(b.cell,index,(float(u),float(v),(r+(90 if i%3==2 else 0))%360))
            if not alt:
                continue
            bids[j]=alt
            resource=parent['resource']
            if i%2 and 'ground' in ex.offer['planes']:
                resource='ground'
            item=ex.compose(bids,resource)
            if item:
                row=ex.price(item)
                if row:
                    candidates.append(row)
    if not survivors:
        return compromise(pool),{}
    # Estimated internal dissipation largely cancels for a common BOM.
    # Include an explicit access axis so a plane grant cannot hide a long
    # connection to a switch on the far side of a module.
    best=compromise(survivors)
    ex.archive.extend(x['row'] for x in survivors)
    ex.rounds.append(dict(joint_trials=len(seen),front=len(survivors),
                          choice=ex.describe(best['row'])))
    return best['row'],best['layout']


def rescue(base):
    """Reuse a compatible rigid library when the adaptive cluster fails.
    Retry at most once. No rescue can relax a hard host constraint.
    """
    channels=discover(base.board)
    row=base.search(rounds=1,count=6,limit=36)
    result=attach(base,row,channels,0)
    return row,result[0] if result else {}
