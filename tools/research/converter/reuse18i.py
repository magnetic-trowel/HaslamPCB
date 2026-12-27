# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Worker-local, bounded cache of geometry integrals. Always solve the new DC system."""
from collections import OrderedDict
from kernel12d import near,potential
import math
from time import perf_counter
import numpy as np
from numba import njit
from project18h import project,nodes,integrate


@njit(cache=True)
def self_terms(shapes,keys,values,epochs,epoch,u,w,z,wz):
    # Hash for indexing only. Exact comparison of all four inputs on every hit.
    result = np.zeros(len(shapes)//3)
    hits = prior = 0
    for i in range(len(shapes)):
        a,b,c,d = shapes[i]
        slot = hash((a,b,c,d)) & (len(values)-1)
        if (epochs[slot] and keys[slot,0]==a and keys[slot,1]==b
                and keys[slot,2]==c and keys[slot,3]==d):
            hits += 1
            prior += epochs[slot]!=epoch
        else:
            values[slot] = integrate(shapes[i:i+1],u,w,z,wz)[0]
            keys[slot] = shapes[i]
            epochs[slot] = epoch
        result[i//3] += values[slot]
    return result,hits,prior


from refine18h import FastMesh
from mesh2 import _seam_fill


class IncrementalMesh(FastMesh):
    compact_edges = True

    def refine(self,*args,**kwargs):
        m = super().refine(*args,**kwargs)
        return IncrementalMesh(m.xyz,m.sheet,m.thickness,m.electrodes,m.pads,m.nets)


class Cache:
    mesh_type = IncrementalMesh

    def fill(self,poly,span,limit):
        # Include holes and ring order. An edge split changes the constrained triangulation.
        key = (poly.wkb,span,limit)
        self.regions += 1
        if key in self.tris:
            self.region_hits += 1
            self.tris.move_to_end(key)
            return self.tris[key]
        tris = _seam_fill(poly,span,limit)
        if len(tris)<=256 and len(key[0])<=8192:
            self.tris[key] = tris
            if len(self.tris)>256:
                self.tris.popitem(last=False)
        return tris

    def __init__(self,stage=1,size=32768):
        if size<=0 or size&(size-1):
            raise ValueError('expected power-of-two cache size')
        self.tris = OrderedDict()
        self.epoch = 0
        self.generation = None
        self.interactions = stage>1
        self.faces = OrderedDict()
        self.serial = 0
        if self.interactions:
            n = size*2
            self.store = (np.zeros((n,2),np.int64),np.empty(n),np.zeros(n,np.int64))
        self.edge = (np.empty((size,4)),np.empty(size),np.zeros(size,np.int64))

    def diagonal(self,tri,area,t):
        start = np.roll(tri,1,axis=1)-tri
        edge = np.roll(start,1,axis=1)
        length = np.linalg.norm(edge,axis=2)
        shape = np.stack((length,2*area[:,None]/length,(start*edge).sum(2)/length,
                          np.broadcast_to(t[:,None],length.shape)),axis=-1)
        diag,hits,prior = self_terms(shape.reshape(-1,4),*self.edge,self.epoch,*nodes())
        self.stats.update(edges=length.size,hits=hits,prior=prior)
        return diag

    def tile(self,g,rows,cols,symmetric,args):
        if self.ids is None:
            tri,t = args[0],args[9]
            ids = np.empty(len(tri),np.int64)
            # Never recycle a serial, even when an evicted face returns.
            for i in range(len(tri)):
                key = (tri[i].tobytes(),float(t[i]))
                ident = self.faces.get(key)
                if ident is None:
                    self.serial += 1
                    ident = self.faces[key] = self.serial
                    if len(self.faces)>8192:
                        self.faces.popitem(last=False)
                else:
                    self.faces.move_to_end(key)
                ids[i] = ident
            self.ids = ids
        count,hits = tile(g,rows,cols,symmetric,self.ids,*self.store,self.epoch,*args)
        self.stats['volume'] += count
        self.stats['prior_volume'] += hits

    def projection(self,mesh,w,div,variance):
        self.epoch = self.generation+1 if self.generation is not None else self.epoch+1
        self.stats = dict(volume=0,prior_volume=0)
        self.ids = None
        t = perf_counter()
        result = project(mesh,w,div,variance,reuse=self)
        self.stats['projection_s'] = perf_counter()-t
        return result


_caches = {}


def extract(path,drives,stage=1,generation=None):
    from board15 import extract as solve
    if stage not in _caches:
        _caches[stage] = Cache(stage)
    cache = _caches[stage]
    if generation is not None and generation<0:
        raise ValueError("negative generation")
    cache.generation = generation
    cache.regions = cache.region_hits = 0
    f = solve(path,dict(kind='cell'),span=1.2,port_drives=drives,electrical_only=True,
              projection=cache.projection,accelerated=True,incremental=cache if stage>=3 else None)
    cache.stats.update(regions=cache.regions,region_hits=cache.region_hits)
    return dict(f,reuse=cache.stats)


@njit(cache=True)
def prism(i,j,tri,points,normal,area,length,unit,offset):
    # Equal-depth contributions coincide. Opposite-depth contributions
    # are mirror images only for coplanar panels with matching thickness.
    z = tri[i,0,2]
    h = 2*abs(offset[i,2])
    if (h and h==2*abs(offset[j,2]) and z==tri[j,0,2] and
            normal[i,0]==normal[i,1]==normal[j,0]==normal[j,1]==0 and
            z==points[i,0,2]==points[i,1,2]==points[i,2,2] and (z+h)-z==z-(z-h)):
        v = 0.
        for k in range(3):
            x,y = points[i,k,0],points[i,k,1]
            v += potential(x,y,z,j,tri,normal,area,length,unit)
            v += potential(x,y,z+h,j,tri,normal,area,length,unit)
        return v/(6*area[j])
    return near(i,j,True,tri,points,normal,area,length,unit,offset)


@njit(cache=True)
def tile(G,rows,cols,symmetric,ids,keys,values,stamp,epoch,
         tri,center,normal,area,radius,length,unit,points,offset,t,cov,trace):
    count = hits = 0
    for a in range(len(rows)):
        i = rows[a]
        for b in range(a if symmetric else len(cols)):
            j = cols[b]
            x,y,z = center[i,0]-center[j,0],center[i,1]-center[j,1],center[i,2]-center[j,2]
            rr = x*x+y*y+z*z
            r = math.sqrt(rr)
            rad = radius[i]+radius[j]
            if r<rad+4*(t[i]+t[j]):
                count += 1
                lo,hi = min(ids[i],ids[j]),max(ids[i],ids[j])
                slot = ((lo*73856093)^(hi*19349663)) & (len(values)-1)
                if keys[slot,0]==lo and keys[slot,1]==hi:
                    g = values[slot]
                    hits += stamp[slot]!=epoch
                else:
                    g = .5*(prism(i,j,tri,points,normal,area,length,unit,offset)
                            +prism(j,i,tri,points,normal,area,length,unit,offset))
                    keys[slot,0],keys[slot,1] = lo,hi
                    values[slot],stamp[slot] = g,epoch
            elif r<2*rad:
                g = .5*(near(i,j,False,tri,points,normal,area,length,unit,offset)
                        +near(j,i,False,tri,points,normal,area,length,unit,offset))
            else:
                dot = 0.
                for k in (i,j):
                    dot += (x*x*cov[k,0,0]+y*y*cov[k,1,1]+z*z*cov[k,2,2]+
                            2*(x*y*cov[k,0,1]+x*z*cov[k,0,2]+y*z*cov[k,1,2]))
                g = (1+(3*dot/rr-trace[i]-trace[j])/(2*rr))/r
            G[a,b] = g
            if symmetric:
                G[b,a] = g
    return count,hits
