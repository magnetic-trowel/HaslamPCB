# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Negotiate changes against previously routed individual connections."""
import numpy as np
import shapely as sh
from .commutate import Protected,pours
from .gridhost import route
from .shoulder import allocate,shoulders


class Negotiated(Protected):
    def __init__(self,*args,voids=(),areas=(),prior=None,release=(),pair_rules=False,prioritize_after=None,**kw):
        super().__init__(*args,**kw)
        self.voids=voids
        self.areas=areas
        self.prior=prior or {}
        self.release=set(release)
        self.pair_rules=pair_rules
        self.pair_masks=None
        self.prioritize_after=prioritize_after
        self.rounds=0

    def prepare(self,board,nets,grid,holes,taps,pitch,wire,diam,gap,plane):
        edges=super().prepare(board,nets,grid,holes,taps,pitch,wire,diam,gap,plane)
        if self.pair_rules:
            from .pair_masks import PairMasks
            self.pair_masks=PairMasks(board,nets,grid,holes,pitch,wire,diam,gap,self.physical)
        return edges

    def exclude(self,grid,holes,pitch):
        for rule,shape,wire,diam in self.areas:
            # Genuine rule polygons, not their bounding boxes. A terminal's
            # inflated clearance can touch one without its land being inside.
            x,y=np.ogrid[:holes.shape[0],:holes.shape[1]]
            if rule.vias:
                holes[sh.intersects_xy(shape.buffer(diam/2),x*pitch,y*pitch)]=-1
            if rule.tracks:
                blocked=sh.intersects_xy(shape.buffer(wire/2+pitch/2),x*pitch,y*pitch)
                for layer,name in zip(grid,self.board.stackup.copper):
                    if not rule.layers or name in rule.layers or any("*" in s or "&" in s for s in rule.layers):
                        layer[blocked]=-1
        for shape in self.voids:
            x,y,w,h=shape.bounds
            region=np.s_[max(0,int((x-.4)/pitch)):int((w+.4)/pitch)+1,
                         max(0,int((y-.4)/pitch)):int((h+.4)/pitch)+1]
            if np.any(grid[0][region]>0):
                raise ValueError('antenna intersects terminal')
            holes[region]=-1
            for layer in grid:
                layer[region]=-1

    def order(self,edges,rng,priority,grid):
        if self.pair_masks is not None:
            self.pair_masks.reset()
        self.paths={}
        self.hits=0
        ordered=super().order(edges,rng,priority,grid)
        self.rounds+=1
        if self.prioritize_after is not None and self.rounds>self.prioritize_after:
            # A failed gate or return can otherwise stay behind every
            # power trunk forever. Preserve the old order among ties.
            ordered.sort(key=lambda e:-priority.get(e,0.))
        return ordered

    def key(self,e):
        return self.names[e[1]-1],e[2],e[3],self.pitch

    def replay(self,e,grid,holes):
        key=self.key(e)
        path=self.prior.get(key)
        if path is None or key[0] in self.release:
            return None
        x,y,z=path.T
        if np.any(x<0) or np.any(y<0) or x.max()>=holes.shape[0] or y.max()>=holes.shape[1] or z.max()>=len(grid):
            return None
        used=grid[z,x,y]
        via=np.flatnonzero(np.diff(z))
        stop=holes[x[via],y[via]]
        if np.any((used!=0)&(used!=e[1])) or np.any((stop!=0)&(stop!=e[1])):
            return None
        self.hits+=1
        return path

    def claim(self,e,path):
        if self.pair_masks is not None:
            self.pair_masks.claim(self.names[e[1]-1],path)
        self.paths[self.key(e)]=path
        super().claim(e,path)


def negotiate(board,drive,senses,seed,*,aggressors,sensitive,price,tries,plane="GND",oblique=False,wire=.16,diam=.46,gap=.16,limit=3.1,pitch=.125,**options):
    plan=Negotiated(board,drive,senses,aggressors=aggressors,sensitive=sensitive,price=price,**options)
    tr,vs,k=route(plan.board,seed,tries=tries,plane=plane,wire=wire,diam=diam,gap=gap,pitch=pitch,
                  fanout=True,layers=min(3,len(board.stackup.copper)),planner=plan)
    restricted=tuple(plan.voids)+tuple(g for k,g,_,_ in plan.areas if k.tracks)
    plan.straightened=0
    if oblique:
        from .angles import straighten
        old=len(tr)
        tr=straighten(plan.board,tr,vs,drive,wire=wire,gap=gap+.006,voids=restricted)
        plan.straightened=old-len(tr)
    lines,width=allocate(plan.board,tr,vs,drive,limit=limit,wire=wire,gap=gap+.006,voids=restricted)
    original,physical=plan.reconnect(lines,vs)
    shifted,new=shoulders(plan.board,lines,width,vs,[n for n in drive if n not in plan.aggressors],limit=limit,gap=gap+.006,voids=restricted)
    final,_=plan.reconnect(shifted,vs)
    if plan.voids:
        mask=sh.union_all(plan.voids)
        if np.any(sh.distance(sh.linestrings([t[2:] for t in shifted]),mask)<=new/2) or any(
            mask.distance(sh.Point(v['x'],v['y']))<=v['size']/2 for v in vs):
            raise ValueError('growth into antenna')
    return (final,new),(original,width),physical,k,(plan,shifted,new,vs)


def spread(state,drive,heat):
    """Grow hot DC segments continuously through the clipping boundary."""
    plan,lines,widths,vs=state
    lengths=np.linalg.norm(np.diff(np.asarray([t[2:] for t in lines]),axis=1)[:,0],axis=1)
    density=heat/np.maximum(lengths*widths,1e-8)
    level=np.median(density[density>1e-7]) if np.any(density>1e-7) else 1.
    extra=.42+2.8*np.sqrt(density/(density+level))
    return pours(state,drive,extra,exclude=plan.voids),extra


def spreading_width(state,drive,extra,*,switches=False):
    """Estimate the connected pour width by probing both sides of each segment.

    Stop on the first foreign track, land, barrel or cutout. Use a harmonic
    average along the segment so narrow passages dominate series resistance.
    """
    from haslam.route.critical_recheck import pad_poly
    plan,lines,width,vs=state
    labels=np.asarray([r[0] for r in lines])
    layers=np.asarray([r[1] for r in lines])
    xy=np.asarray([r[2:] for r in lines])
    ix=np.flatnonzero(np.isin(labels,list(set(drive) if switches else set(drive)-plan.aggressors)))
    if not len(ix):
        return width.copy()
    fixed=[(p.net,-1 if p.drill else 0,pad_poly(f,p)) for f in plan.board.footprints for p in f.pads]
    fixed.extend((v['net'],-1,sh.Point(v['x'],v['y']).buffer(v['size']/2)) for v in vs)
    fixed.extend(('',-1,g) for g in (*plan.voids,plan.board.outline[0].boundary))
    names,z,poly=map(np.asarray,zip(*fixed))
    shapes=np.r_[poly,sh.linestrings(xy)]
    radii=np.r_[np.zeros(len(poly)),width/2]
    names=np.r_[names,labels]
    z=np.r_[z,layers]
    d=xy[ix,1]-xy[ix,0]
    normal=d[:,::-1]*[-1,1]/np.linalg.norm(d,axis=1)[:,None]
    mid=xy[ix,None,0]+d[:,None]*np.array([.2,.5,.8])[None,:,None]
    direction=normal[:,None,None,:]*np.array([1,-1])[None,None,:,None]
    start=mid[:,:,None,:]+direction*width[ix,None,None,None]/2
    end=start+direction*extra[ix,None,None,None]
    rays=sh.linestrings(np.stack([start,end],axis=-2).reshape(-1,2,2))
    # Bounding boxes reject most unrelated copper before exact distances.
    a,b=sh.STRtree(shapes).query(sh.box(*(sh.bounds(rays)+np.array([-1,-1,1,1])*(max(width)/2+.2)).T))
    src=ix[a//6]
    select=(names[b]!=labels[src])&((z[b]<0)|(z[b]==layers[src]))
    a,b=a[select],b[select]
    # Distance to a nearby obstacle bounds the unobstructed radial disk.
    margin=extra[ix].repeat(6)
    point=sh.points(start.reshape(-1,2))
    near=sh.distance(rays[a],shapes[b])<radii[b]+.18
    a,b=a[near],b[near]
    np.minimum.at(margin,a,sh.distance(point[a],shapes[b])-radii[b]-.18)
    samples=width[ix,None]+np.maximum(0,margin.reshape(-1,3,2)).sum(2)
    effective=width.copy()
    effective[ix]=1/np.mean(1/samples,axis=1)
    return effective


def descend(board,poses,drive,detail,turn=0,*,moves=2,scale=1.):
    """Test local translations against an I²R gradient and courtyard bounds."""
    from .relax_host import envelope
    lines,width,loss,_,heat,_=detail
    fp={f.ref:f for f in board.footprints}
    boxes={r:envelope(f) for r,f in fp.items()}
    xy=np.array([t[2:] for t in lines])
    delta=xy[:,1]-xy[:,0]
    length=np.linalg.norm(delta,axis=1)
    stress=heat/np.maximum(width*length,1e-9)
    order=sorted(loss,key=lambda n:-np.mean(loss[n]))
    target=order[turn%len(order)]
    active=np.flatnonzero([t[0]==target and w>0 for t,w in zip(lines,heat)])
    if not len(active):
        return poses,target
    spot=xy[active[np.argmax(stress[active])]].mean(axis=0)
    refs={pin.split('.')[0] for pin in drive[target]}
    # Move nearby obstructors away and draw driven terminals together.
    out=poses.copy()
    shifts=np.array([(x,y) for x in (-1,0,1) for y in (-1,0,1)])
    shifts=np.vstack([shifts*s for s in (.5,1.,2.)])
    shifts*=scale
    moved=0
    for ref in sorted(poses,key=lambda r:(r not in refs,np.linalg.norm(np.array(poses[r][:2])-spot),r)):
        if moves is not None and moved>=moves:
            break
        f=fp[ref]
        box=boxes[ref]
        if ref in refs:
            anchors=np.array([[fp[j].x,fp[j].y] for j in refs if j!=ref])
            if not len(anchors):
                continue
            diff=np.array([f.x,f.y])-anchors
            objective=np.linalg.norm(diff[None]+shifts[:,None],axis=2).sum(1)
        else:
            away=np.clip(spot,box[:2],box[2:])-spot
            if np.linalg.norm(away)>1.25:
                continue
            objective=-(shifts@away)+.4*np.sum(shifts**2,axis=1)
        proposed=box+np.tile(shifts,2)
        other=np.array([v for r,v in boxes.items() if r!=ref])
        gap=np.maximum(proposed[:,None,:2]-other[:,2:],other[:,:2]-proposed[:,None,2:]).max(2)
        bounds=np.array(board.outline[0].bounds)
        ok=(gap>=1.05).all(1)&(proposed[:,:2]>=bounds[:2]+1).all(1)&(proposed[:,2:]<=bounds[2:]-1).all(1)
        if not ok.any():
            continue
        i=np.argmin(np.where(ok,objective,np.inf))
        x,y,a=poses[ref]
        out[ref]=(x+shifts[i,0],y+shifts[i,1],a)
        moved+=int(np.any(shifts[i]))
        boxes[ref]=proposed[i]
    return out,target
