# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Continuous group placement using a field-calibrated routing graph.

The graph represents likely paths between excited pads. Each update solves
Kirchhoff's equations again. It only proposes poses, never scores a PCB.
"""
import numpy as np
from haslam.board.transform import courtyard


def flow(x,src,edges,scale):
    """Minimize resistive dissipation and differentiate at stationary current."""
    if len(x)==2 and len(edges)==1:
        d=x[0]-x[1]
        length=max(1e-6,float(d @ d)**.5)
        factor=scale[0]*src[0]**2
        g=d*(factor/length)
        return length*factor,np.array([g,-g])
    a,b=edges.T
    delta=x[a]-x[b]
    length=np.maximum(1e-6,np.linalg.norm(delta,axis=1))
    conductance=1/(length*scale)
    mat=np.zeros((len(x),len(x)))
    for i,j in ((a,b),(b,a)):
        np.add.at(mat,(i,i),conductance)
        np.add.at(mat,(i,j),-conductance)
    v=np.r_[np.linalg.solve(mat[:-1,:-1],src[:-1]),0.]
    amp=(v[a]-v[b])*conductance
    force=(scale*amp**2/length)[:,None]*delta
    gradient=np.zeros_like(x)
    np.add.at(gradient,a,force)
    np.add.at(gradient,b,-force)
    return float(v @ src),gradient


def envelope(f):
    polygons=courtyard(f,which='extent')
    if not polygons:
        raise ValueError('missing extent '+f.ref)
    xy=np.array([p.bounds for p in polygons])
    return np.r_[xy[:,:2].min(axis=0),xy[:,2:].max(axis=0)]


class Relax:
    """Translate rigid cells together. Keep absolute external ports fixed."""
    def __init__(self,b,groups,drive,loss,weights,heat,return_net):
        self.groups=groups
        self.fixed=len(groups)
        owners={ref:i for i,group in enumerate(groups) for ref in group}
        if len(owners)!=sum(map(len,groups)):
            raise ValueError('overlapping rigid blocks')
        fp=b.footprints
        if not owners.keys()<={f.ref for f in fp}:
            raise ValueError('unknown block member')
        self.fp=fp
        self.owner=np.array([owners.get(f.ref,self.fixed) for f in fp])
        self.box=np.array([envelope(f) for f in fp])
        self.limit=np.array(b.outline[0].bounds)
        self.padbox=np.array([self.pad_bounds(f) for f in fp])
        self.edge=b.rules.edge_clearance
        self.xy=np.array([[f.x,f.y] for f in fp])
        self.heat=np.array([heat.get(f.ref,0.) for f in fp])
        self.thermal_length=np.sqrt(390*1000*min(b.stackup.cu_thickness)/24)
        pins={f.ref+'.'+p.number:(p.x,p.y,self.owner[i]) for i,f in enumerate(fp) for p in f.pads}
        self.graph=[]
        weight=np.asarray(weights)
        if weight.shape!=(len(b.tracks),2):
            raise ValueError('stale field')
        for net,row in drive.items():
            ports=[k for k,v in row.items() if abs(np.mean(v))>1e-9]
            src=np.array([np.mean(row[k]) for k in ports])
            if not len(ports) or loss[net]<=0:
                continue
            if abs(src.sum())>1e-7:
                raise ValueError('unbalanced drive')
            loc=np.array([pins[k] for k in ports])
            own=loc[:,2].astype(int)
            if len(set(own))<2:
                continue
            # Parallel paths redistribute current. Penalize lengths in
            # proportion to measured sheet dissipation, including bottlenecks.
            edges=np.array([(i,j) for i in range(len(ports)) for j in range(i)])
            x=loc[:,:2]
            bias=np.ones(len(edges))
            strokes=[(i,(np.array(t.start)+t.end)/2) for i,t in enumerate(b.tracks) if t.net==net]
            if strokes:
                ix,pts=zip(*strokes)
                watts=weight[list(ix)].sum(axis=1)
                if watts.sum()>0:
                    a,c=x[edges[:,0]],x[edges[:,1]]
                    u=c-a
                    d=np.asarray(pts)[:,None,:]-a
                    f=np.clip((d*u).sum(axis=2)/np.maximum(1e-8,(u*u).sum(axis=1)),0,1)
                    closest=np.linalg.norm(d-f[:,:,None]*u,axis=2).argmin(axis=1)
                    bias+=np.bincount(closest,weights=watts,minlength=len(edges))/watts.sum()
            power,_=flow(x,src,edges,bias)
            target=loss[net]
            if net==return_net:
                target+=float(weight[:,1].sum())
            self.graph.append((x,own,src,edges,bias*target/power))
        self.pairs=np.array([(i,j) for i in range(len(fp)) for j in range(i)
                             if self.owner[i]!=self.owner[j]])
        i,j=self.pairs.T
        self.gaps=np.minimum(.25,np.maximum(self.box[i,:2]-self.box[j,2:],
                           self.box[j,:2]-self.box[i,2:]).max(axis=1))
        self.active=[]
        # Translate pairwise box tests into forbidden relative offsets.
        self.ranges=[]
        for box,margin in [(self.box,0.),(self.padbox,self.edge)]:
            lower=np.full((self.fixed,2),-np.inf)
            upper=np.full((self.fixed,2),np.inf)
            active=self.owner!=self.fixed
            np.maximum.at(lower,self.owner[active],self.limit[:2]+margin-box[active,:2])
            np.minimum.at(upper,self.owner[active],self.limit[2:]-margin-box[active,2:])
            self.ranges.append((lower,upper))
        for k in range(self.fixed):
            ids=(self.owner[i]==k)|(self.owner[j]==k)
            a,c=i[ids],j[ids]
            gap=self.gaps[ids,None]-1e-8
            self.active.append((self.owner[a],self.owner[c],self.box[c,:2]-self.box[a,2:]-gap,
                                self.box[c,2:]-self.box[a,:2]+gap))
        self.zero=np.zeros((self.fixed+1,2))
        self.thermal_ref=self.thermal(self.zero)

    @staticmethod
    def pad_bounds(f):
        from haslam.route.critical_recheck import pad_poly
        bb=np.array([pad_poly(f,p).bounds for p in f.pads])
        return np.r_[bb[:,:2].min(axis=0),bb[:,2:].max(axis=0)] if len(bb) else envelope(f)

    def thermal(self,shift):
        # Differential source overlap in the sheet spreading approximation.
        i,j=self.pairs.T
        pos=self.xy+shift[self.owner]
        r2=((pos[i]-pos[j])**2).sum(axis=1)
        return float(np.sum(self.heat[i]*self.heat[j]/(1+r2/self.thermal_length**2)))

    def value(self,shift):
        watts=0.
        grad=np.zeros_like(shift)
        for x,own,src,edges,scale in self.graph:
            w,g=flow(x+shift[own],src,edges,scale)
            np.add.at(grad,own,g)
            watts+=w
        grad[-1]=0
        return watts,grad

    def legal(self,shift,index=None,guard=True):
        if np.any(shift[-1]):
            return False
        if index is not None:
            for lo,hi in self.ranges[:2 if guard else 1]:
                if (shift[index]<lo[index]).any() or (shift[index]>hi[index]).any():
                    return False
            a,b,lower,upper=self.active[index]
            delta=shift[a]-shift[b]
            return not ((delta>lower)&(delta<upper)).all(axis=1).any()
        box=self.box+np.tile(shift[self.owner],(1,2))
        lo,hi=self.limit[:2],self.limit[2:]
        moving=self.owner!=self.fixed
        if np.any(box[moving,:2]<lo) or np.any(box[moving,2:]>hi):
            return False
        if guard:
            pad=self.padbox+np.tile(shift[self.owner],(1,2))
            if np.any(pad[moving,:2]<lo+self.edge) or np.any(pad[moving,2:]>hi-self.edge):
                return False
        i,j=self.pairs.T
        minimum=self.gaps
        gap=np.maximum(box[i,:2]-box[j,2:],box[j,:2]-box[i,2:]).max(axis=1)
        return bool(np.all(gap>=minimum-1e-8))

    def descend(self,iterations=12,pitch=.125,trust=None,guard=True):
        """Projected block descent with a line search and lattice legalization."""
        shift=self.zero.copy()
        trust=trust or min(self.limit[2:]-self.limit[:2])/4
        history=[self.value(shift)[0]]
        for step in range(iterations):
            _,g=self.value(shift)
            changed=False
            for index in np.argsort(-np.linalg.norm(g[:-1],axis=1)):
                _,g=self.value(shift)
                if not np.any(g[index]):
                    continue
                d=-g[index]/np.linalg.norm(g[index])
                best=None
                for direction in (d,d*[1,0],d*[0,1]):
                    scale=trust
                    while scale>=pitch/2:
                        trial=shift.copy()
                        trial[index]=np.rint((trial[index]+direction*scale)/pitch)*pitch
                        scale*=.5
                        if np.linalg.norm(trial[index])>trust+1e-8 or not self.legal(trial,index,guard):
                            continue
                        if np.array_equal(trial[index],shift[index]):
                            continue
                        val=self.value(trial)[0]
                        if val<history[-1] and (best is None or val<best[0]):
                            best=(val,trial)
                        break
                if best:
                    val,shift=best
                    history.append(val)
                    changed=True
            if not changed:
                break
        if not self.legal(shift,guard=guard):
            raise ArithmeticError('compound step broke group clearance')
        return shift,history
