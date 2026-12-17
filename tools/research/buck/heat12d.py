# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fast conforming meshing and safeguarded electrothermal iteration."""
import numpy as np
from scipy.spatial import cKDTree
from thermal86 import Native,triangulate


def presplit(nodes,edges):
    """Reject a segment only with witnesses that NO empty disk passes through its ends.

    Centers are midpoint + t*perpendicular. For any vertex x relative to the
    midpoint, 2*t*(x.perp) <= x.x - radius**2. A subset suffices to prove
    infeasibility. Let Qhull handle all ties and missed witnesses at the end.
    """
    for _ in range(18):
        if max(len(nodes),len(edges))>80000:
            raise MemoryError('thermal interface budget')
        half = (edges[:,1]-edges[:,0])/2
        active = np.flatnonzero(np.sum(half**2,1)>1e-6)
        if not len(active):
            break
        mid = edges[active].mean(1)
        tree = cKDTree(nodes)
        r2 = np.sum(half[active]**2,1)
        perp = half[active,::-1]*[-1,1]
        lo,hi = np.full(len(mid),-np.inf),np.full(len(mid),np.inf)
        idx = np.arange(len(mid))
        for _ in range(16):
            if not len(idx):
                break
            t = np.clip(0.,lo[idx],hi[idx])
            d,witness = tree.query(mid[idx]+t[:,None]*perp[idx])
            cut = d**2 < r2[idx]*(1+t*t)-2e-12
            i = idx[cut]
            x = nodes[witness[cut]]-mid[i]
            scale = 2*np.einsum('ij,ij->i',perp[i],x)
            rhs = np.einsum('ij,ij->i',x,x)-r2[i]+1e-12
            nz = abs(scale)>1e-13
            slope = np.divide(rhs,scale,out=np.zeros_like(rhs),where=nz)
            lo[i] = np.where(nz & (scale<0),np.maximum(lo[i],slope),lo[i])
            hi[i] = np.where(nz & (scale>0),np.minimum(hi[i],slope),hi[i])
            line = i[(scale==0)&(rhs<0)]
            lo[line],hi[line] = 1.,-1.
            idx = i[nz & (lo[i]<=hi[i]) & (abs(slope)<1e4)]
        missing = active[lo>hi]
        if not len(missing):
            break
        seg = edges[missing]
        center = seg.mean(1)
        edges = np.vstack((np.delete(edges,missing,axis=0),np.stack((seg[:,0],center),1),
                           np.stack((center,seg[:,1]),1)))
        nodes = np.unique(np.vstack((nodes,center)),axis=0)
    return nodes,edges


def thermal(domain):
    tri = triangulate(domain.lines,domain.outline,.6,holes=domain.holes,presplit=presplit)
    return Native(domain,tri,True)


class Mixer:
    def __init__(self,cold):
        self.cold = cold
        self.history = []
        self.counts = []

    def harmonics(self,n,fs,iteration):
        # A truncated waveform may seed temperature, never certify a metric.
        m = min(n,max(32,int(np.ceil(20e6/fs)))) if self.cold and not iteration else n
        self.counts.append(m)
        return m

    def step(self,state,target,full):
        if not full:
            return target
        r = target-state
        norm = np.linalg.norm(r,np.inf)
        if self.history and norm>self.history[-1][2]:
            self.history.clear()
        self.history = self.history[-2:]+[(target,r,norm)]
        if len(self.history)==1:
            return target
        dt,dr = (np.diff(np.stack([a[j] for a in self.history]),axis=0).T for j in (0,1))
        correction = dt @ np.linalg.lstsq(dr,r,rcond=1e-9)[0]
        if np.linalg.norm(correction,np.inf)>norm:
            return target
        return target-correction


class CompactHeat:
    """Remove identically zero RT0 channels and contract all cells with one BLAS call."""
    def __init__(self,sources):
        self.model = sources.model
        a = sources.factors
        self.size = len(a)
        mask = np.any(a!=0,axis=2)
        self.rows = np.nonzero(mask)[0]
        self.factors = np.ascontiguousarray(a[mask])

    def watts(self,moment):
        a = self.factors
        heat = np.einsum('ij,ij->i',a @ moment,a)
        watts = np.bincount(self.rows,heat,minlength=self.size)
        if not np.isfinite(watts).all() or watts.min() < -1e-13:
            raise ArithmeticError('invalid Joule heat')
        return np.maximum(watts,0.)
