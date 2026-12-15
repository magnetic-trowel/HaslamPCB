# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent finite-length buck volume control in micrometres.

Integrate along the common length first. A rectangular primitive handles
the logarithmic singularity. Solve parity channels by voltage excitation.
No diffusion assembly, current constraints or compact model are imported.
"""
import numpy as np
from scipy import linalg
from integrals import reserve


def primitive(x,y):
    # d^4 F / dx²dy² = log(r). The polynomial makes the continuation
    # across the axes even with continuous first derivatives.
    x,y = abs(x),abs(y)
    a,b = x*x,y*y
    return ((6*a*b-a*a-b*b)*(.5*np.log(np.maximum(a+b,1e-100))-25/12)
            +4*x*y*(a-b)*np.arctan2(y,x)+2*np.pi*x*y*b)/24


def integral(length,y,z,w,u,h,v):
    """Average the line-pair integral over two transverse rectangles."""
    def rule(a,b):
        # Three-point quadrature of a difference of centred uniform variables.
        m2 = (a*a+b*b)/12
        m4 = (a**4+b**4)/80+a*a*b*b/24
        p = m2*m2/m4
        x = np.sqrt(m4/m2)
        return ((0,1-p),(-x,p/2),(x,p/2))
    near = y*y+z*z < 9*(w*w+u*u+h*h+v*v)
    log = np.zeros_like(y)
    if near.any():
        a,b,c,d = [x[near] for x in (w,u,h,v)]
        val = np.zeros_like(a)
        for sy in (-1,1):
            for sz in (-1,1):
                for ty in (-1,1):
                    for tz in (-1,1):
                        val += sy*sz*ty*tz*primitive(y[near]+(sy*a+ty*b)*.5,
                                                      z[near]+(sz*c+tz*d)*.5)
        log[near] = val/(a*b*c*d)
    result = 0.
    for dy,wy in rule(w,u):
        for dz,wz in rule(h,v):
            r = np.hypot(y+dy,z+dz)
            distance = np.hypot(length,r)
            logarithm = np.where(near,log,np.log(np.maximum(r,1e-100)))
            result += wy*wz*(length*(np.log(length+distance)-logarithm)-distance+r)
    return 2*result


def _axis(width,n):
    # Quadratic grading differs from the production cosine partition.
    t = np.linspace(-1,1,n+1)
    edge = width/2*t*(2-abs(t))
    return (edge[1:]+edge[:-1])/2,np.diff(edge)


def reference(ny,nz,frequencies,*,grant,profiles=None):
    n = ny*nz
    reserve(grant,(64<<20)+112*n*n)
    length = 4000.
    yc,w = _axis(400.,ny)
    zc,h = _axis(18.,nz)
    iy,iz = np.unravel_index(np.arange(n),(ny,nz))
    r = 1.72e-8*1e6*length/(w[iy]*h[iz])
    def block(my,mz):
        out = np.empty((n,n))
        # Assemble one triangle of the reciprocal matrix, in bounded tiles.
        for start in range(0,n,32):
            i,j = np.nonzero(np.arange(n)[None,:]<=np.arange(start,min(n,start+32))[:,None])
            i += start
            y = 1000-yc[iy[i]]-yc[iy[j]] if my else yc[iy[i]]-yc[iy[j]]
            z = 400-zc[iz[i]]-zc[iz[j]] if mz else zc[iz[i]]-zc[iz[j]]
            out[i,j] = 1e-13*integral(length,y,z,w[iy[i]],w[iy[j]],h[iz[i]],h[iz[j]])
            out[j,i] = out[i,j]
        return out
    own = block(False,False)-block(False,True)
    mutual = block(True,False)-block(True,True)
    s = 2j*np.pi*np.asarray(frequencies)
    def channel(sign):
        # Apply one volt to an electrode. The two-layer loop drops two volts.
        L,V = linalg.eigh(own+sign*mutual,np.diag(r))
        if min(L)<=0:
            raise ArithmeticError("reference energy")
        if profiles is not None:
            excited = V.sum(axis=0)/(1+2j*np.pi*np.asarray(profiles['Hz'])[:,None]*L)
            distribution = excited @ V.T
            distribution /= distribution.sum(axis=1,keepdims=True)
            profiles[sign] = distribution.reshape(-1,ny,nz)
        coeff = V.sum(axis=0)**2
        return np.concatenate([2/np.sum(coeff/(1+f[:,None]*L),axis=1)
                               for f in np.array_split(s,max(1,len(s)//64))])
    a,b = channel(1),channel(-1)
    return np.stack([(a+b)/2,(a-b)/2],axis=1)
