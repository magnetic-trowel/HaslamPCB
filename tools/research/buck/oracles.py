# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent, bounded M1 qualification calculations. No solver kernels imported.

The finite-bar comparator loads the existing NBS 1965 implementation only
when requested. The other checks are stand-alone NumPy calculations.
"""
import math
from pathlib import Path
from importlib.util import spec_from_file_location, module_from_spec

import numpy as np


def nbs_bar():
    path = Path(__file__).resolve().parents[3]/"haslam/src/haslam/em/kernels.py"
    spec = spec_from_file_location("nbs", path)
    mod = module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.bar_mutual


def direct_volume(a, b, stack, nx, *, graded=False):
    """Six-dimensional Neumann integral on disjoint boxes, independent tensor nodes."""
    if not 2 <= nx <= 100:
        raise ValueError("reference order too large")

    def points(s, other):
        x, wx = np.polynomial.legendre.leggauss(nx)
        v, w = np.polynomial.legendre.leggauss(5)
        dx, dy = s.end.x-s.start.x, s.end.y-s.start.y
        length = math.hypot(dx, dy)
        u, wu = (1+x)/2, wx/2
        if graded:
            if nx > 12:
                raise ValueError("graded verification order too large")
            # Geometrically spaced intervals about the centre-line intersection.
            cross = np.linalg.solve([[dx, other.start.x-other.end.x],
                                     [dy, other.start.y-other.end.y]],
                                    [other.start.x-s.start.x, other.start.y-s.start.y])[0]
            offsets = np.geomspace(.002, 1., 10)
            edges = np.unique(np.clip(cross + np.r_[-offsets, 0., offsets], 0, 1))
            u = (edges[:-1, None]+np.diff(edges)[:, None]*u).ravel()
            wu = np.outer(np.diff(edges), wu).ravel()
        grid = np.array(np.meshgrid(u, v*s.width/(2*length),
                                    v*stack.thickness/2, indexing="ij")).reshape(3, -1)
        u, side, h = grid
        xyz = np.column_stack([s.start.x+u*dx-side*dy, s.start.y+u*dy+side*dx, stack.z[s.layer]+h])
        return xyz, np.kron(wu, np.kron(w, w))/4, np.array([dx, dy])

    p, wp, da = points(a, b)
    q, wq, db = points(b, a)
    terms = []
    for k in range(0, len(p), 32):
        d = p[k:k+32, None, :]-q
        terms.append(wp[k:k+32] @ ((1/np.sqrt(np.sum(d*d, axis=2))) @ wq))
    return 1e-7*(da @ db)*math.fsum(terms)


def nested_loops(x, y, width, thickness, n):
    """Product rule on two independent families of rectangular filament loops.

    Offset orders avoid coincident lines. Unlike the solver, no difference
    coordinates, Duffy transform or shared radial midpoint are used.
    """
    if not 2 <= n <= 64:
        raise ValueError("invalid oracle order")

    def family(order):
        u, w = np.polynomial.legendre.leggauss(order)
        return (np.repeat(u, order)*width/2, np.tile(u, order)*thickness/2,
                np.kron(w, w)/4)
    r, z, w = family(n)
    s, h, weight = family(n+1)
    total = 0.
    for k in range(0, len(w), 32):
        section = slice(k, k+32)
        ra = r[section, None]
        za = z[section, None]
        for along, across in ((x, y), (y, x)):
            for side in (-1, 1):
                # Endpoints of filaments on the near and distant legs.
                sep = np.hypot(across/2+ra-side*(across/2+s), za-h)
                a, b = along/2+ra, along/2+s
                def f(t):
                    return t*np.arcsinh(t/sep)-np.sqrt(t*t+sep*sep)
                flux = f(a+b)-f(a-b)-f(-a+b)+f(-a-b)
                total += 2*side*(w[section] @ flux @ weight)
    return 1e-7*total


def plates(side, gap, n, eps_r=1.):
    """Uniform Galerkin cells on two aligned square sheets biased at +/-0.5 V.

    Exact double area average from fourth differences of a primitive of
    1/r. Solve only the odd charge mode, exploiting both in-plane mirrors.
    The air/slab/air odd Green function in Fourier space is
    2/(1+eps_r*coth(k*gap/2)) times the free-space interface potential.
    Expand in exp(-k*gap) and integrate each image analytically.
    """
    if n % 2 or not 2 <= n <= 64 or not 1 <= eps_r <= 5:
        raise ValueError("invalid verification mesh")
    pitch = side/n
    x, y = np.mgrid[-1:n+1, -1:n+1].astype(float)

    def table(z):
        r = np.sqrt(x*x+y*y+z*z)
        with np.errstate(invalid="ignore", divide="ignore"):
            a = np.where(y*y == z*z, 0., x*(y*y-z*z)*np.arcsinh(x/np.hypot(y, z)))
            b = np.where(x*x == z*z, 0., y*(x*x-z*z)*np.arcsinh(y/np.hypot(x, z)))
        primitive = ((a+b)/2 - x*y*z*np.arctan2(x*y, z*r)
                     - (x*x+y*y-2*z*z)*r/6)
        return np.diff(np.diff(primitive, n=2, axis=0), n=2, axis=1)

    g = (eps_r-1)/(eps_r+1)
    kernel = table(0.)
    for k in range(1, 65):
        coef = (1+g)*(-g)**(k-1)
        if abs(coef) < 1e-11:
            break
        kernel -= coef*table(k*gap/pitch)
    i, j = np.indices((n//2, n//2)).reshape(2, -1)
    matrix = sum(kernel[abs(i[:, None]-u), abs(j[:, None]-v)]
                 for u in (i, n-1-i) for v in (j, n-1-j))
    q = np.linalg.solve(matrix, np.full(len(i), .5))
    return 4*q.sum()*4*math.pi*8.8541878128e-12*pitch/(1-g)
