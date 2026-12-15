# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Uniform rectangular currents. Partial elements (H) and a closed mitered loop."""
import numpy as np

from coupling import _average
from integrals import energy_check, prism, reserve, unit_rule
from strips import EPS, _faces, contacts

MU = 1e-7  # mu0 / (4 pi), matching haslam.em.kernels


def workspace(size, order):
    return 131072 + 128*size**2 + 256*order**3


def _check(size, grant, orders, rtol):
    if not 0 < rtol < 1 or len(orders) < 2 or any(type(n) is not int or n < 4 for n in orders):
        raise ValueError("invalid tolerance or orders")
    if any(i >= j for i, j in zip(orders, orders[1:])):
        raise ValueError("orders must increase")
    reserve(grant, workspace(size, orders[-1]))


def _receive(a, b, dz, t, n):
    # Integrate the exact field kernel of source b over receiver a.
    u, w = unit_rule(n)
    y = (u[None, :, None]-.5)*a.width
    z = (u[None, None, :]-.5)*t + dz
    delta = (_faces(a)-_faces(b)).mean(axis=0)
    c = b.axis @ a.axis
    normal = np.array([-b.axis[1], b.axis[0]])
    s = normal @ a.axis
    # Split the receiver at projected source edges. Otherwise a narrow
    # crossing on a different layer can fall between longitudinal nodes.
    left, right = -a.length/2, a.length/2
    cuts = {left, right}
    if abs(dz) < .2*a.length:
        for axis, scale, span in ((b.axis, c, b.length), (normal, s, b.width)):
            if abs(scale) < 1e-10:
                continue
            for edge in (-span/2, span/2):
                pos = (edge - delta @ axis)/scale
                if left < pos < right:
                    cuts.add(pos)
    total = 0.
    cuts = sorted(cuts)
    for lo, hi in zip(cuts, cuts[1:]):
        x = lo + u[:, None, None]*(hi-lo)
        field = prism(delta @ b.axis+c*x-s*y, delta @ normal+s*x+c*y, z,
                      b.length/2, b.width/2, t/2)
        total += (hi-lo)*np.einsum('ijk,i,j,k', field, w, w, w)
    return total/(b.width*t)


def _term(a, b, stack, n):
    t = stack.thickness
    dz = stack.z[a.layer]-stack.z[b.layer]
    cos = a.axis @ b.axis
    if abs(cos) < 1e-14:
        return 0., 0.
    delta = (_faces(a)-_faces(b)).mean(axis=0)
    if abs(a.width-b.width) < EPS and np.linalg.norm(a.axis-cos*b.axis) < 1e-11:
        dx = abs(delta @ a.axis)
        dy = abs(delta @ np.array([-a.axis[1], a.axis[0]]))
        if dy < EPS:
            dy = 0.

        def aligned(length):
            return 0. if length <= EPS else _average(length, a.width, t, dy, dz, n)
        # Inclusion-exclusion of the even second primitive of the averaged
        # longitudinal kernel. Handles collinear touching bars without 1/0.
        half, diff = (a.length+b.length)/2, (a.length-b.length)/2
        if dx < EPS:
            m = aligned(half)-aligned(abs(diff))
        else:
            m = (aligned(dx+half)+aligned(abs(dx-half))
                 - aligned(abs(dx+diff))-aligned(abs(dx-diff)))/2
        return MU*cos*m, 0.
    forward = _receive(a, b, dz, t, n)
    reverse = _receive(b, a, -dz, t, n)
    return MU*cos*(forward+reverse)/2, MU*abs(cos*(forward-reverse))


def _converge(sample, orders, rtol):
    previous = None
    for n in orders:
        value, mismatch = sample(n)
        limit = 1e-17 + rtol*abs(value)
        if previous is not None and abs(value-previous) <= limit and mismatch <= limit:
            return value
        previous = value
    raise ArithmeticError("magnetic quadrature unresolved at maximum order")


def partial(stack, strips, *, grant, rtol=2e-5, orders=(8, 16, 32, 48)):
    """Separate signed current bases. A failed pair fails the whole matrix."""
    size = len(strips)
    _check(size, grant, orders, rtol)
    contacts(stack, strips)
    L = np.empty((size, size))
    for i, a in enumerate(strips):
        for j, b in enumerate(strips[:i+1]):
            L[i, j] = L[j, i] = _converge(lambda n: _term(a, b, stack, n), orders, rtol)
    energy_check(L)
    return L


def _miter_side(length, spacing, width, thickness, n):
    """Average over nested rectangular filaments with uniform radial and z density.

    For fixed differences in radius and z, the radial midpoint is uniform
    over the overlap. The two aligned sides grow by twice their radial offset.
    """
    x, w = unit_rule(n)
    u, v, h = x[:, None, None], x[None, :, None], x[None, None, :]
    wt = w[:, None, None]*w[None, :, None]*w[None, None, :]
    def triangle(dr, dz):
        mid2 = width*(1-dr)*(2*h-1)
        # Filaments have lengths length + mid2 +/- width*dr.
        def parallel(d):
            def integral(s):
                return s*np.arcsinh(s/d) - np.hypot(s, d)
            return 2*(integral(length+mid2)-integral(width*dr))
        same = parallel(np.hypot(width*dr, thickness*dz))
        opposite = parallel(np.hypot(spacing+mid2, thickness*dz))
        return np.sum(wt*u*(1-dr)*(1-dz)*(same-opposite))
    # Even in the two differences. Duffy map handles coincident filaments.
    return 8*MU*(triangle(u, u*v)+triangle(u*v, u))


def rectangle(corners, width, thickness, *, grant, rtol=2e-5, orders=(8, 16, 32, 48)):
    """Self L of a closed rectangular winding. Four ordered centreline corners (m)."""
    if len(corners) != 4 or not all(np.isfinite(x) and x > 0 for x in (width, thickness)):
        raise ValueError("invalid rectangle")
    _check(0, grant, orders, rtol)
    pts = np.array([(p.x, p.y) for p in corners])
    a, b, c, d = np.roll(pts, -1, axis=0)-pts
    x, y = np.linalg.norm(a), np.linalg.norm(b)
    if (min(x, y) <= width or np.linalg.norm(a+c) > EPS or np.linalg.norm(b+d) > EPS
            or abs(a @ b) > 1e-11*x*y):
        raise ValueError("expected nondegenerate rectangle")
    def evaluate(n):
        # Orthogonal sides have zero interaction. Include both return ends.
        return (_miter_side(x, y, width, thickness, n)
                + _miter_side(y, x, width, thickness, n)), 0.
    result = _converge(evaluate, orders, rtol)
    if result <= 0:
        raise ArithmeticError("nonpositive loop energy")
    return result
