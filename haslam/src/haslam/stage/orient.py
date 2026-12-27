# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Pin-level coordinate descent for front-side movable footprints."""
import re
from collections import defaultdict
import numpy as np
from .relax_host import envelope


def orient(board,poses,drive,loops=(),*,passes=1,diagonal=False,step=.5,plane="GND",spacing=1.,cycles=(),feedback=(),response=(),corridors=None):
    """Drop-in poses from a packed rectangular host. Keep all fixed pins exact."""
    fp={f.ref:f for f in board.footprints}
    pos={r:np.array(poses.get(r,(f.x,f.y)),float) for r,f in fp.items()}
    if any(f.rot or f.side!='F' for f in fp.values() if f.ref in poses):
        raise ValueError('expected front-side zero-angle placement input')
    shape={}
    bounds={}
    nets=defaultdict(dict)
    local=defaultdict(dict)
    angle=dict.fromkeys(fp,0.)
    for r,f in fp.items():
        a,c,u,v=envelope(f)-np.tile([f.x,f.y],2)
        shape[r]=np.array([[a,c],[a,v],[u,c],[u,v]])
        bounds[r]=np.r_[a,c,u,v]+np.tile(pos[r],2)
        for n in {p.net for p in f.pads if p.net}:
            d=np.mean([[p.x-f.x,p.y-f.y] for p in f.pads if p.net==n],axis=0)
            local[r][n]=d
            nets[n][r]=pos[r]+d
    weights=defaultdict(float)
    for n,row in drive.items():
        for token,current in row.items():
            weights[n,token.split('.')[0]]+=float(np.max(np.abs(current)))
    hot={r for loop,_ in loops for r in loop}
    perimeter=board.outline[0].bounds
    dense={r:any(min(p.size)<.4 for p in f.pads) for r,f in fp.items()}
    initial={k:v.copy() for k,v in pos.items()}
    for iteration in range(passes):
        for r in sorted(poses,key=lambda r:(r not in hot,-len(fp[r].pads),r)):
            f=fp[r]
            options=np.arange(0,360,22.5 if diagonal and len(f.pads)==2 and r not in hot else 90)
            rad=np.deg2rad(options)
            co,si=np.cos(rad),np.sin(rad)
            rot=np.stack([co,-si,si,co],axis=1).reshape(-1,2,2)
            offsets=shape[r]@rot
            size=np.c_[offsets.min(1),offsets.max(1)]
            anchor=(np.array([f.pads[0].lx,f.pads[0].ly])@rot)
            fixed=np.round((pos[r]+anchor)*8)/8-anchor
            shifts=np.array([[0,0],[step,0],[-step,0],[0,step],[0,-step]]) if step else np.zeros((1,2))
            xy=(fixed[:,None,:]+shifts).reshape(-1,2)
            ids=np.repeat(np.arange(len(rot)),len(shifts))
            box=size[ids]+np.tile(xy,2)
            other=np.array([bounds[j] for j in fp if j!=r])
            valid=((box[:,:2]>=np.array(perimeter[:2])+1)&(box[:,2:]<=np.array(perimeter[2:])-1)).all(1)
            gap=np.maximum(box[:,None,:2]-other[:,2:],other[:,:2]-box[:,None,2:]).max(2)
            valid&=(gap>=spacing*np.array([2.45 if dense[ref] or dense[r] else 1.05 for ref in fp if ref!=r])-1e-8).all(1)
            if not valid.any():
                continue
            value=np.zeros(len(ids))
            for n,d in local[r].items():
                if n==plane:
                    continue
                dest=[pt for j,pt in nets[n].items() if j!=r]
                if not dest:
                    continue
                src=xy+(d@rot)[ids]
                dist=np.linalg.norm(src[:,None,:]-dest,axis=2)
                w=weights[n,r]
                if w:
                    for j,pt in nets[n].items():
                        if j!=r and weights[n,j]:
                            value+=min(w,weights[n,j])**2*np.linalg.norm(src-pt,axis=1)
                value+=dist.min(axis=1)
            # Include enclosed commutation area, including the return to the bank.
            for loop,w in loops:
                if r not in loop:
                    continue
                pts=[xy if j==r else pos[j][None,:] for j in loop]
                cross=sum(a[:,0]*c[:,1]-a[:,1]*c[:,0] for a,c in zip(pts,pts[1:]+pts[:1]))
                value+=w*np.sqrt(abs(cross)*.5)
            if cycles:
                from .commutation import cost
                for ci,cycle in enumerate(cycles):
                    if not any(ref==r for ref,_ in cycle):
                        continue
                    trial=[xy+(local[r][net] @ rot)[ids] if ref==r else
                           np.broadcast_to(nets[net][ref],xy.shape) for ref,net in cycle]
                    trial=np.stack(trial,axis=1)
                    value+=cost(trial)/len(cycles)
                    if response:
                        from .loop_response import trial_cost
                        value+=trial_cost(trial,cycle,response[ci])/len(cycles)
            for branch in feedback:
                a,b,n=branch["a"],branch["b"],branch["net"]
                if r in (a,b) and n in local[r]:
                    dest=nets[n].get(b if r==a else a)
                    if dest is not None:
                        src=xy+(local[r][n] @ rot)[ids]
                        value+=branch["weight"]*np.linalg.norm(src-dest,axis=1)
            if corridors and r in corridors:
                # Repel only the part encroaching on a parent signal corridor.
                # Use its rotated extent and continuous distance to the segment.
                for a,b,c,d in corridors[r]:
                    direction=np.array([c-a,d-b])
                    center=(box[:,:2]+box[:,2:])/2
                    delta=center-initial[r]-[a,b]
                    t=np.clip(delta @ direction/max(direction @ direction,1e-12),0,1)
                    margin=(box[:,2:]-box[:,:2])/2
                    value+=np.maximum(0,np.min(margin+spacing-abs(delta-t[:,None]*direction),axis=1))
            k=int(np.argmin(np.where(valid,value,np.inf)))
            pos[r],angle[r],bounds[r]=xy[k],options[ids[k]],box[k]
            for n,d in local[r].items():
                nets[n][r]=pos[r]+d@rot[ids[k]]
    return {r:(*pos[r],float(angle[r])) for r in poses}


_AT=re.compile(r'\(at ([-.0-9]+) ([-.0-9]+)(?: ([-.0-9]+))?\)')
_BLOCK=re.compile(r'^\t\(footprint\b.*?^\t\)$',re.M|re.S)


def place(raw,poses):
    """KiCad stores local pad positions and absolute pad angles."""
    def footprint(m):
        ref=re.search(r'\(property "Reference" "([^"]+)"',m[0])[1]
        if ref not in poses:
            return m[0]
        x,y,a=poses[ref]
        head=True
        def transform(at):
            nonlocal head
            if head:
                head=False
                if float(at[3] or 0):
                    raise ValueError('expected zero-angle source')
                return f'(at {x:.6f} {y:.6f} {a:g})'
            return f'(at {at[1]} {at[2]} {(float(at[3] or 0)+a)%360:g})'
        return _AT.sub(transform,m[0])
    return _BLOCK.sub(footprint,raw)
