# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent shared-edge reference. No triangle-potential or modal code."""
import numpy as np
from numpy.polynomial.legendre import leggauss


def strips(edge,a,b,foil,order=32,*,sampled=False):
    # Cross sections parallel to the common edge. Integrate both along-edge
    # coordinates analytically. Remaining variables are two altitudes and
    # absolute depth difference, with a triangular probability density.
    p,q = np.asarray(edge)
    length = np.linalg.norm(q-p)
    tangent = (q-p)/length
    ax,bx = (a-p) @ tangent,(b-p) @ tangent
    ah,bh = a-p-ax*tangent,b-p-bx*tangent
    if not (ah @ bh < 0 and np.linalg.norm(np.cross(ah,bh))<1e-10*np.linalg.norm(ah)*np.linalg.norm(bh)):
        raise ValueError('expected opposed coplanar faces')
    z,w = leggauss(order)
    z,w = (z+1)/2,w/2
    u,v = z[:,None,None],z[None,:,None]
    low = ax*u-bx*v
    left,right = length*(1-u),length*(1-v)
    if sampled:
        height,weight = np.array([0.,1/np.sqrt(3)]),np.array([.5,.5])
    else:
        height,weight = z*z,4*w*z*(1-z*z)
    r = np.hypot(np.linalg.norm(ah)*u+np.linalg.norm(bh)*v,foil*height)
    def primitive(x):
        return x*np.arcsinh(x/r)-np.hypot(r,x)
    total = primitive(low+left)+primitive(low-right)-primitive(low+left-right)-primitive(low)
    return float(4*np.sum((total @ weight)*w[:,None]*w)/length**2)


def shared(tri):
    first,second = [set(map(tuple,t)) for t in tri]
    edge = sorted(first&second)
    if len(edge)!=2:
        raise ValueError('not a shared side')
    return np.array(edge),np.array(next(iter(first-second))),np.array(next(iter(second-first)))
