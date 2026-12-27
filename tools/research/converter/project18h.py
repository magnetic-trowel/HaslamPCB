# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Stream the magnetostatic projection for fixed port currents, without forming NxN G."""
from dataclasses import replace
from functools import lru_cache
import math
import numpy as np
from numba import njit
from kernel12d import geometry_data,pairs


@lru_cache(1)
def nodes():
    u,w = np.polynomial.legendre.leggauss(48)
    z,wz = np.polynomial.legendre.leggauss(10)
    z = (z+1)/2
    return u,w,z,wz*(1-z)


@njit(cache=True)
def integrate(shapes,u,w,z,wz):
    values = np.zeros(len(shapes))
    for i in range(len(shapes)):
        length,height,a,t = shapes[i]
        lo = math.asinh(a/height)
        half = (math.asinh((a+length)/height)-lo)/2
        total = 0.
        for j in range(len(u)):
            ratio = t/(height*math.cosh(lo+half*(u[j]+1)))
            radial = 0.
            for k in range(len(z)):
                h = ratio*z[k]
                s = math.sqrt(1+h*h)
                radial += wz[k]*((s-2*h*h*s+2*h*h*h)/3-h+h*h*math.asinh(1/h))
            total += radial*w[j]
        values[i] = 4*half/length*total
    return values


def diagonal(tri,area,t):
    # Share identical edge integrals only. No coordinate quantization.
    start = np.roll(tri,1,axis=1)-tri
    edge = np.roll(start,1,axis=1)
    length = np.linalg.norm(edge,axis=2)
    shape = np.stack((length,2*area[:,None]/length,(start*edge).sum(2)/length,
                      np.broadcast_to(t[:,None],length.shape)),axis=-1)
    items,index = np.unique(shape.reshape(-1,4),axis=0,return_inverse=True)
    return integrate(items,*nodes())[index].reshape(-1,3).sum(1)


def project(mesh,w,div,variance,block=256,*,reuse=None):
    # An exactly inactive face contributes neither self nor mutual energy.
    ids = np.flatnonzero(w.any(axis=(1,2))|div.any(axis=1))
    sub = replace(mesh,xyz=mesh.xyz[ids],thickness=mesh.thickness[ids],
                  sheet=mesh.sheet[ids],pads=tuple(mesh.pads[i] for i in ids),
                  nets=tuple(mesh.nets[i] for i in ids))
    _,args = geometry_data(sub,diagonal=False)
    diag = (reuse.diagonal if reuse else diagonal)(sub.xyz,args[3],sub.thickness)
    x = w[ids].reshape(len(ids),-1)
    d = div[ids]
    out = np.zeros_like(x)
    idx = np.arange(len(ids))
    empty = np.empty((0,0))
    old = np.full(len(ids),-1)
    for i in range(0,len(ids),block):
        a = slice(i,i+block)
        for j in range(0,i+1,block):
            b = slice(j,j+block)
            g = np.empty((len(idx[a]),len(idx[b])))
            if i==j:
                np.fill_diagonal(g,diag[a])
            if reuse and reuse.interactions:
                reuse.tile(g,idx[a],idx[b],i==j,args)
            else:
                pairs(g,idx[a],idx[b],i==j,old,empty,*args)
            if not np.isfinite(g).all() or g.min()<=0:
                raise ArithmeticError('invalid magnetic integral')
            out[a] += g@x[b]
            if i!=j:
                out[b] += g.T@x[a]
    L = w[ids].reshape(-1,d.shape[1]).T @ out.reshape(-1,d.shape[1])
    L += d.T@((diag*variance[ids])[:,None]*d)
    return L*1e-7


def extract_ports(path,drives,stage=2):
    from board15 import extract
    if stage not in (0,1,2):
        raise ValueError('unknown extraction stage')
    return extract(path,dict(kind='cell'),span=1.2,port_drives=drives,electrical_only=True,
                   projection=project if stage else None,accelerated=stage==2)
