# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""M4 panel products on M2 triangles. SI coordinates never snap to FFT cells."""
from itertools import product
from math import prod
import numpy as np
from scipy import fft, sparse as sp
from scipy.spatial import cKDTree
from scipy.spatial.distance import cdist
from .surface_field import geometry, kernel, _volume, _volume_self, _potential
from .panel_integrals import reserve


def _pairs(mesh, geo, a, b, radius):
    """Symmetric M2 panel and volume averages for distinct face pairs."""
    center, area, normal = geo
    tri = mesh.xyz
    delta = tri-center[:,None]
    cov = delta.transpose(0,2,1) @ delta/12
    trace = np.trace(cov,axis1=1,axis2=2)
    t = mesh.thickness

    def integrate(i,j,du=0.,dv=0.):
        offset = .5*(normal[i]*(du*t[i,None])-normal[j]*(dv*t[j,None]))
        return sum(_potential(center[i]+offset+.5*delta[i,k],tri[j],normal[j])
                   for k in range(3))/(3*area[j])

    result = np.empty((len(a),2))
    for start in range(0,len(a),4096):
        block = slice(start,start+4096)
        i,j = a[block],b[block]
        diff = center[i]-center[j]
        r = np.linalg.norm(diff,axis=1)
        near = r < 2*(radius[i]+radius[j])
        g = np.empty(len(i))
        x,y = i[near],j[near]
        g[near] = (integrate(x,y)+integrate(y,x))/2
        far = ~near
        x,y,d = i[far],j[far],r[far]
        u = diff[far]/d[:,None]
        moment = np.einsum('ij,ijk,ik->i',u,cov[x]+cov[y],u)
        g[far] = (1+(3*moment-trace[x]-trace[y])/(2*d*d))/d
        result[block] = g[:,None]
        mask = r < radius[i]+radius[j]+4*(t[i]+t[j])
        x,y = i[mask],j[mask]
        if len(x):
            result[block,1][mask] = sum(integrate(x,y,u,v)+integrate(y,x,v,u)
                                         for u,v in product((-3**-.5,3**-.5),repeat=2))/8
    return result


class Reuse:
    """Single prior generation. Only exact geometric pair integrals survive."""
    def __init__(self):
        self.ids = {}
        self.values = {}
        self.hits = 0

    def update(self,mesh,geo,a,b,radius):
        keys = [(x.tobytes(),t) for x,t in zip(mesh.xyz,mesh.thickness)]
        prev = [self.ids.get(k,-1) for k in keys]
        prior = [self.values.get((min(prev[i],prev[j]),max(prev[i],prev[j]))) for i,j in zip(a,b)]
        missing = np.array([v is None for v in prior],bool)
        self.hits = len(a)-int(missing.sum())
        data = np.empty((len(a),2))
        if self.hits:
            data[~missing] = [v for v in prior if v is not None]
        data[missing] = _pairs(mesh,geo,a[missing],b[missing],radius)
        self.ids = {k:i for i,k in enumerate(keys)}
        self.values = {(int(i),int(j)):tuple(v) for i,j,v in zip(a,b,data)}
        return data


def _symmetric(i,j,val,n):
    m = sp.coo_matrix((val,(i,j)),shape=(n,n)).tocsr()
    return m+m.T


class Tree:
    """Symmetric block cluster tree. Truncate only separated sibling products."""
    def __init__(self,center,far):
        self.blocks = []
        self.rank = 0
        def split(idx):
            axis = np.ptp(center[idx],axis=0).argmax()
            return np.array_split(idx[np.argsort(center[idx,axis])],2)
        def visit(i,j,same):
            x,y = center[i],center[j]
            extent = max(np.ptp(x,axis=0).max(),np.ptp(y,axis=0).max())
            gap = np.maximum(x.min(0)-y.max(0),y.min(0)-x.max(0)).max()
            separate = gap > .45*extent
            if max(len(i),len(j)) <= 24 or (separate and max(len(i),len(j))<=192):
                block = far(i,j)
                other = None
                if separate:
                    u,s,v = np.linalg.svd(block,full_matrices=False)
                    k = int(np.count_nonzero(s>1e-6*s[0]))
                    if k*(len(i)+len(j))<block.size:
                        block,other = u[:,:k]*s[:k],v[:k].copy()
                        self.rank = max(self.rank,k)
                self.blocks.append((i,j,block,other,same))
            elif same:
                a,b = split(i)
                visit(a,a,True)
                visit(a,b,False)
                visit(b,b,True)
            else:
                for a in split(i):
                    for b in split(j):
                        visit(a,b,False)
        idx = np.arange(len(center))
        visit(idx,idx,True)

    def __call__(self,x):
        out = np.zeros_like(x)
        for i,j,u,v,same in self.blocks:
            out[i] += u @ (x[j] if v is None else v @ x[j])
            if not same:
                part = u.T @ x[i]
                out[j] += part if v is None else v.T @ part
        return out


class Grid:
    """Zero-padded Green convolution, adjoint trilinear spread and gather."""
    rank = 0

    def __init__(self,center,h,grant):
        p = (center-center.min(0))/h
        if (not np.isfinite(p).all() or p.max()>1e7):
            raise MemoryError("grid extent")
        base = np.floor(p).astype(int)
        self.shape = tuple(int(x)+2 for x in base.max(0))
        self.pad = tuple(fft.next_fast_len(2*n) for n in self.shape)
        reserve(grant,96*prod(self.pad))
        corners = np.array(list(product((0,1),repeat=3)))
        nodes = base[:,None]+corners
        d = (p-base)[:,None]
        self.weights = np.prod(np.where(corners,d,1-d),axis=2)
        self.nodes = nodes
        ids = np.ravel_multi_index(nodes.transpose(2,0,1),self.shape)
        self.P = sp.csr_matrix((self.weights.ravel(),ids.ravel(),np.arange(len(p)+1)*8),
                               shape=(len(p),prod(self.shape)))
        axes = [np.minimum(np.arange(n),n-np.arange(n))**2 for n in self.pad]
        r = np.sqrt(axes[0][:,None,None]+axes[1][None,:,None]+axes[2][None,None,:])*h
        r[0,0,0] = np.inf
        self.green = fft.rfftn(1/r,workers=1)
        self.h = h

    def entry(self,a,b):
        out = np.empty(len(a))
        for k in range(0,len(a),2048):
            sl = slice(k,k+2048)
            i,j = a[sl],b[sl]
            diff = self.nodes[i,:,None]-self.nodes[j,None,:]
            r = np.sqrt((diff**2).sum(axis=3))*self.h
            r[r==0] = np.inf
            out[sl] = np.einsum('ij,ijk,ik->i',self.weights[i],1/r,self.weights[j])
        return out

    def __call__(self,x):
        out = np.empty_like(x)
        for col in range(x.shape[1]):
            src = (self.P.T @ x[:,col]).reshape(self.shape)
            grid = fft.irfftn(self.green*fft.rfftn(src,self.pad,workers=1),self.pad,workers=1)
            out[:,col] = self.P @ grid[tuple(map(slice,self.shape))].ravel()
        return out


class Panels:
    """Shared far products and exact near corrections for P and magnetic flux."""
    def __init__(self,mesh,method,grant,reuse=None,h=.00016):
        geo = geometry(mesh)
        center = geo[0]
        n = len(center)
        self.rank = self.hits = 0
        if method == "dense":
            reserve(grant,32*n*n+(24<<20))
            g = kernel(mesh,geo)
            vol = _volume(mesh,geo,g)
            self.diag = vol.diagonal().copy()
            self.electric = lambda x:g @ x
            self.magnetic = lambda x:vol @ x
            return
        if method not in ('tree','fft') or not np.isfinite(h) or h<=0:
            raise ValueError("invalid accelerator")
        delta = mesh.xyz-center[:,None]
        radius = np.linalg.norm(delta,axis=2).max(axis=1)
        support = np.maximum(2*radius,radius+4*mesh.thickness)
        cutoff = 10*h if method=='fft' else 0.
        tree = cKDTree(center)
        bound = max(2*support.max(),cutoff)
        count = (tree.count_neighbors(tree,bound)-n)//2
        reserve(grant,(40<<20)+int(count)*768+(32*n*n if method=='tree' else 0))
        a,b = tree.query_pairs(bound,output_type='ndarray').T
        keep = np.linalg.norm(center[a]-center[b],axis=1)<=np.maximum(support[a]+support[b],cutoff)
        a,b = a[keep],b[keep]
        if reuse is None:
            data = _pairs(mesh,geo,a,b,radius)
        else:
            data = reuse.update(mesh,geo,a,b,radius)
            self.hits = reuse.hits
        lengths = np.linalg.norm(mesh.xyz-np.roll(mesh.xyz,1,axis=1),axis=2)
        diagonal = (8/3)*(np.arctanh(lengths/(lengths.sum(1)[:,None]-lengths))/lengths).sum(1)
        self.diag = _volume_self(mesh,geo)
        self_delta = self.diag-diagonal
        if method=='fft':
            far = Grid(center,h,grant-(40<<20)-int(count)*768)
            correction = far.entry(a,b)
            diagonal -= far.entry(np.arange(n),np.arange(n))
        else:
            cov = delta.transpose(0,2,1) @ delta/12
            trace = np.trace(cov,axis1=1,axis2=2)
            def block(i,j):
                d = cdist(center[i],center[j])
                near = d<=support[i,None]+support[j]
                d[near] = np.inf
                u = (center[i,None]-center[j])/d[:,:,None]
                moment = np.einsum('ijk,ikl,ijl->ij',u,cov[i],u)
                moment += np.einsum('ijk,jkl,ijl->ij',u,cov[j],u)
                return (1+(3*moment-trace[i,None]-trace[j])/(2*d*d))/d
            far = Tree(center,block)
            correction = 0.
            self.rank = far.rank
        local = _symmetric(a,b,data[:,0]-correction,n)+sp.diags(diagonal)
        diff = _symmetric(a,b,data[:,1]-data[:,0],n)
        # Uncorrected electric diagonal before subtracting the grid self term.
        diff += sp.diags(self_delta)
        self.electric = lambda x:far(x)+local @ x
        self.magnetic = lambda x:far(x)+(local @ x)+(diff @ x)
