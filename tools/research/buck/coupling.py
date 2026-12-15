# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Dense reference for parallel aligned identical strips in a homogeneous medium.

Integrate the longitudinal coordinates analytically. Average over two independent
uniform transverse coordinates using their triangular difference distribution.
For charge, use one uniform, zero-thickness centre-plane panel per strip.
"""
from math import pi, isfinite
import numpy as np
from strips import EPS, contacts, _faces


def _average(length, width, thickness, dy, dz, n):
    # Integral over x,x' of 1/distance for two aligned filaments, units m.
    def line(y, z):
        d = np.hypot(y, z)
        return 2*(length*np.arcsinh(length/d) - length**2/(np.hypot(length, d)+d))

    x, w = np.polynomial.legendre.leggauss(n)
    x, w = (x+1)/2, w/2
    if thickness == 0:
        # x**4 resolves the integrable logarithmic self singularity.
        u = x**4
        return np.sum(w*4*x**3*(1-u)*(line(dy+width*u, dz)+line(dy-width*u, dz)))
    u, v = x[:, None], x[None, :]
    weight = w[:, None]*w[None, :]
    if dy == dz == 0:
        # Duffy split of one quadrant into two triangles, Jacobian u.
        return 4*np.sum(weight*u*(1-u)*(1-u*v)*(
            line(width*u, thickness*u*v)+line(width*u*v, thickness*u)))
    return sum(np.sum(weight*(1-u)*(1-v)*line(dy+i*width*u, dz+j*thickness*v))
               for i in (-1, 1) for j in (-1, 1))


def matrices(stack, strips, *, eps_r, grant, order=24):
    """Return signed partial inductance (H) and panel Maxwell C (F), infinity reference."""
    if not isfinite(eps_r) or eps_r <= 0 or type(order) is not int or order < 4:
        raise ValueError("invalid permittivity or quadrature")
    n = len(strips)
    if type(grant) is not int or grant < 128*n*n + 512*order**2 + 8192:
        raise MemoryError("dense field workspace exceeds grant")
    contacts(stack, strips)
    length, width = strips[0].length, strips[0].width
    L, P = np.zeros((n, n)), np.zeros((n, n))
    for i, a in enumerate(strips):
        for j, b in enumerate(strips[:i+1]):
            delta = _faces(a).mean(axis=0)-_faces(b).mean(axis=0)
            axis = a.axis
            sign = axis @ b.axis
            if (abs(a.length-length) > EPS or abs(a.width-width) > EPS
                    or abs(delta @ axis) > EPS or np.linalg.norm(axis-sign*b.axis) > 1e-10):
                raise ValueError("need parallel aligned equal strips")
            dy = abs(axis[0]*delta[1]-axis[1]*delta[0])
            dz = abs(stack.z[a.layer]-stack.z[b.layer])
            L[i,j] = L[j,i] = 1e-7*sign*_average(length, width, stack.thickness, dy, dz, order)
            P[i,j] = P[j,i] = _average(length, width, 0., dy, dz, order)/(
                4*pi*8.8541878128e-12*eps_r*length**2)
    return L, np.linalg.solve(P, np.eye(n))
