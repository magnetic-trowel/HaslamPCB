# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Adaptive layered finite volumes with conservative hanging-face fluxes."""
from math import floor
import numpy as np
from scipy import ndimage
import shapely as sh
from surface16k import partition,restrict,skeleton,surface,stats
from noise16i import wiring,VICTIMS


def core(grid,h,d,er,depth=4,uniform=False):
    if not isinstance(depth,int) or depth<2:
        raise ValueError('at least two dielectric layers required')
    names,shape,levels = grid
    ny,nx = shape
    mask = np.zeros(shape,bool)
    for j,i,n,f in levels:
        active = np.isin(n,[k for k,name in enumerate(names) if name in VICTIMS or name in ('SW','LX')])
        mask[j[active],i[active]] = True
    # Keep the refined patch physical size independent of the mesh pitch.
    near = ndimage.maximum_filter(mask,size=2*int(np.ceil(1.5*d/h))+1)
    if uniform:
        near[:] = True
    near = np.pad(near,((0,ny%2),(0,nx%2)),constant_values=True)
    near = near.reshape((ny+1)//2,2,(nx+1)//2,2).any(axis=(1,3)).repeat(2,0).repeat(2,1)[:ny,:nx]
    # Match vertical centers across hanging faces so an exact normal
    # field cannot leak into lateral edges at a refinement transition.
    # Repeated ids denote a single coarse control volume. Sum the flux
    # over all shared subfaces using actual center distances in the normal.
    y,x = np.indices(shape)
    parent = y//2*(nx//2)+x//2
    a = int((~near).sum()//4)
    b = int(near.sum())
    ids = np.zeros(shape,int)
    ids[near] = a+np.arange(b)
    ids[~near] = np.unique(parent[~near],return_inverse=True)[1].ravel()
    pitch = np.where(near,1.,2.)
    dz = np.ones(shape)
    count = len(names)
    links = []
    def link(u,v,g):
        ok = u!=v
        links.append((u[ok],v[ok],g[ok]))
    for z in range(depth):
        slab = count+ids+z*(a+b)
        for axis in (0,1):
            u,v = np.moveaxis(slab,axis,0),np.moveaxis(pitch,axis,0)
            link(u[:-1],u[1:],(2*er*d/depth)/(v[:-1]+v[1:]))
        if z:
            link(prev,slab,er*h*h*depth/d/dz)
        else:
            top = slab
        prev = slab
    count += depth*(a+b)
    stats['adaptive_core'] += count-len(names)
    stats['uniform_core'] += depth*nx*ny
    # Reuse air hierarchy without retaining a copy per electrode pattern.
    fixed,faces,total = skeleton(shape,h,d,er,len(names))
    offset = count-(len(names)+2*nx*ny)
    links.extend((i+offset,j+offset,w) for i,j,w in fixed[5:])
    boundaries = [(layer,air+offset) for layer,(_,air) in zip((top,prev),faces)]
    return links,boundaries,total+offset,d*dz/(2*depth*er)


def adaptive_pair(path,h=.48,*,backend='COLAMD',shift=(0.,0.),depth=4,uniform=False,single=False,retain_field=False):
    _,cu,rl,gap,er = wiring(path)
    x,y,u,v = sh.total_bounds(list(cu.values()))
    bounds = (4*floor((x-3)/4)+shift[0],4*floor((y-3)/4)+shift[1],u+3,v+3)
    grid = partition(cu,h,bounds)
    def solve(g,p):
        data = core(g,p,gap,er,depth,uniform)
        callback = None
        if retain_field and p==h:
            from local16m import retain
            callback = retain(path,bounds,p)
        return g[0],surface(g,p,gap,er,backend,adaptive=data,capture=callback),rl
    if single:
        return solve(grid,h)
    return solve(restrict(grid),2*h),solve(grid,h)


def trim(cache,limit=96<<20):
    """Count distinct array storage only. Eviction never changes solver order."""
    seen = set()
    def size(obj):
        if id(obj) in seen:
            return 0
        seen.add(id(obj))
        if isinstance(obj,np.ndarray):
            return obj.nbytes if obj.base is None else size(obj.base)
        if isinstance(obj,(tuple,list)):
            return sum(map(size,obj))
        if isinstance(obj,dict):
            return sum(map(size,obj.values()))
        if hasattr(obj,'__dict__') and not isinstance(obj,type):
            return size(vars(obj))
        return 0
    total = 0
    for key in reversed(list(cache)):
        cost = size(cache[key])
        if total+cost>limit:
            del cache[key]
            stats['evictions'] += 1
        else:
            total += cost
