# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Independent nodal finite-volume Laplace reference for symmetric sheet pairs.

Coordinates are millimetres. Mirror in x, y and z and solve the positive
octant. A grounded outer box approximates infinity. No panel kernels.
"""
import numpy as np
from scipy.linalg import eigh_tridiagonal


def axis(cuts,n,radius):
    """Grade towards electrode edges, then expand into the exterior."""
    a = [0.]
    for stop,count in cuts:
        t = np.linspace(0,1,count*n+1)[1:]
        a.extend(a[-1]+(stop-a[-1])*(1-np.cos(np.pi*t))/2)
    step = a[-1]-a[-2]
    while a[-1]+step<radius:
        a.append(a[-1]+step)
        step *= 1+2/n
    if radius-a[-1]<step*.2:
        a.pop()
    return np.r_[a,radius]


def modes(x,odd,eps):
    # Cell-face conductances and dual volumes. Permittivity varies only
    # along z so the lumped transverse weights remain separable.
    d = np.diff(x)
    k = eps/d
    mass = eps*d/2
    w = (mass+np.r_[0,mass[:-1]])[int(odd):]
    diag = (k+np.r_[0,k[:-1]])[int(odd):]/w
    off = -k[int(odd):-1]/np.sqrt(w[:-1]*w[1:])
    values,U = eigh_tridiagonal(diag,off)
    if min(values)<=0:
        raise ArithmeticError('unresolved exterior')
    basis = np.zeros((len(x),len(values)))
    basis[int(odd):-1] = U/np.sqrt(w[:,None])
    return values,basis


def capacitance(kind,n,radius=96.):
    """Maxwell matrix in F for 4 x 0.6 mm strips. Separation is 0.4 mm."""
    if kind not in ('lateral','broadside','slab') or n<2 or radius<10:
        raise ValueError('invalid reference grid')
    flat = kind=='lateral'
    x = axis([(2.,3)],n,radius)
    y = axis([(.2,1),(.8,2)] if flat else [(.3,1)],n,radius)
    z = axis([(.2,1)],n,radius)
    ex,X = modes(x,False,1.)
    X = X[:3*n+1]
    eps = np.where(z[1:]<=.2,4.2,1.) if kind=='slab' else 1.
    charges = []
    for odd in (False,True):
        ey,Y = modes(y,odd and flat,1.)
        ez,Z = modes(z,odd and not flat,eps)
        Y = Y[n:3*n+1] if flat else Y[:n+1]
        # Restrict the inverse 3D discrete Laplacian to the driven land.
        # Sum over z modes before forming the dense contact matrix.
        A = ex[:,None]+ey
        G = np.zeros_like(A)
        for v,w in zip(ez,Z[0 if flat else n],strict=True):
            G += w*w/(A+v)
        t = np.einsum('ij,aj,bj->iab',G,Y,Y,optimize=True)
        H = np.einsum('iab,ci,di->cadb',t,X,X,optimize=True)
        count = len(X)*len(Y)
        q = np.linalg.solve(H.reshape(count,count),np.ones(count))
        # Two mirror copies along x and one more along the other even axis.
        charges.append(4*8.8541878128e-15*q.sum())
    even,odd = charges
    return np.array([[even+odd,even-odd],[even-odd,even+odd]])/2
