# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Symmetric prism integrals. Fuse the two directed quadratures and the far expansion."""
import math
import numpy as np
from numba import njit
from .surface_field import geometry,_volume_self


@njit(cache=True)
def potential(x,y,z,j,tri,normal,area,length,unit):
    ax,ay,az = tri[j,0,0]-x,tri[j,0,1]-y,tri[j,0,2]-z
    bx,by,bz = tri[j,1,0]-x,tri[j,1,1]-y,tri[j,1,2]-z
    cx,cy,cz = tri[j,2,0]-x,tri[j,2,1]-y,tri[j,2,2]-z
    a = math.sqrt(ax*ax+ay*ay+az*az)
    b = math.sqrt(bx*bx+by*by+bz*bz)
    c = math.sqrt(cx*cx+cy*cy+cz*cz)
    h = abs(ax*normal[j,0]+ay*normal[j,1]+az*normal[j,2])
    den = a*b*c+(ax*bx+ay*by+az*bz)*c+(bx*cx+by*cy+bz*cz)*a+(cx*ax+cy*ay+cz*az)*b
    value = -h*math.atan2(2*h*area[j],den)
    for k,r in enumerate((a+b,b+c,c+a)):
        s = ((tri[j,k,0]-x)*unit[j,k,0]+(tri[j,k,1]-y)*unit[j,k,1]+
             (tri[j,k,2]-z)*unit[j,k,2])
        value += s*math.atanh(min(length[j,k]/r,1-1e-15))
    return 2*value


@njit(cache=True)
def near(i,j,volume,tri,points,normal,area,length,unit,offset):
    val = 0.
    n = 2 if volume else 1
    for k in range(n):
        for l in range(n):
            x,y,z = 0.,0.,0.
            if volume:
                x = (2*k-1)*offset[i,0]-(2*l-1)*offset[j,0]
                y = (2*k-1)*offset[i,1]-(2*l-1)*offset[j,1]
                z = (2*k-1)*offset[i,2]-(2*l-1)*offset[j,2]
            for p in range(3):
                val += potential(points[i,p,0]+x,points[i,p,1]+y,points[i,p,2]+z,
                                 j,tri,normal,area,length,unit)
    return val/(n*n*3*area[j])


@njit(cache=True)
def pairs(G,rows,cols,symmetric,old,prior,tri,center,normal,area,radius,length,unit,points,offset,t,cov,trace):
    for a in range(len(rows)):
        i = rows[a]
        for b in range(a if symmetric else len(cols)):
            j = cols[b]
            if old[i]>=0 and old[j]>=0:
                g = prior[old[i],old[j]]
            else:
                x,y,z = center[i,0]-center[j,0],center[i,1]-center[j,1],center[i,2]-center[j,2]
                rr = x*x+y*y+z*z
                r = math.sqrt(rr)
                rad = radius[i]+radius[j]
                volume = r < rad+4*(t[i]+t[j])
                if volume or r<2*rad:
                    g = .5*(near(i,j,volume,tri,points,normal,area,length,unit,offset)
                            +near(j,i,volume,tri,points,normal,area,length,unit,offset))
                else:
                    dot = 0.
                    for k in (i,j):
                        dot += (x*x*cov[k,0,0]+y*y*cov[k,1,1]+z*z*cov[k,2,2]+
                                2*(x*y*cov[k,0,1]+x*z*cov[k,0,2]+y*z*cov[k,1,2]))
                    g = (1+(3*dot/rr-trace[i]-trace[j])/(2*rr))/r
            G[a,b] = g
            if symmetric:
                G[b,a] = g


def geometry_data(mesh,*,diagonal=True):
    tri,t = mesh.xyz,mesh.thickness
    c,a,n = geo = geometry(mesh)
    delta = tri-c[:,None]
    cov = delta.transpose(0,2,1) @ delta/12
    radius = np.linalg.norm(delta,axis=2).max(1)
    edge = np.roll(tri,-1,axis=1)-tri
    length = np.linalg.norm(edge,axis=2)
    unit = np.cross(edge,n[:,None])/length[:,:,None]
    return (_volume_self(mesh,geo) if diagonal else None),(tri,c,n,a,radius,length,unit,c[:,None]+delta/2,
                                  n*t[:,None]/math.sqrt(12),t,cov,cov.trace(axis1=1,axis2=2))


def magnetic(mesh,cache=None):
    tri,t = mesh.xyz,mesh.thickness
    diag,args = geometry_data(mesh)
    cache = {} if cache is None else cache
    keys = [(1,x.tobytes(),float(h)) for x,h in zip(tri,t,strict=True)]
    prev = cache.get('indices',{})
    old = np.array([prev.get(k,-1) for k in keys],dtype=np.int64)
    g = np.empty((len(t),len(t)))
    np.fill_diagonal(g,diag)
    ids = np.arange(len(t))
    pairs(g,ids,ids,True,old,cache.get('matrix',np.empty((0,0))),*args)
    if not np.isfinite(g).all() or g.min()<=0:
        raise ArithmeticError('invalid magnetic integral')
    cache.update(matrix=g,indices={k:i for i,k in enumerate(keys)},faces=len(t),retained=int(sum(old>=0)))
    return g


def warmup():
    """Compile once before child processes open the Numba cache."""
    from .surface_mesh import Mesh
    xyz = np.array([[[0.,0.,0.],[.001,0.,0.],[0.,.001,0.]]])
    magnetic(Mesh(xyz,np.ones(1),np.array([35e-6]),(),(-1,),('seed',)))
