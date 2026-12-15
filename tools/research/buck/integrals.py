# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Free-space Coulomb integrals in SI. All quadrature arrays are local to a solve."""
import numpy as np


def reserve(grant, estimate):
    if type(grant) is not int or grant < estimate:
        raise MemoryError(f"dense workspace needs an estimated {estimate} bytes")


def unit_rule(n):
    x, w = np.polynomial.legendre.leggauss(n)
    return (x+1)/2, w/2


def sheet(x, y, z, a, b):
    """Integral of 1/r on a rectangle centred at the origin, half widths a,b.

    The primitive has finite limits on the axes. Use asinh to avoid log(0)
    on the extension of an edge. z is the absolute normal separation.
    """
    def corner(u, v):
        r = np.sqrt(u*u+v*v+z*z)
        with np.errstate(divide='ignore', invalid='ignore'):
            return (np.where(u == 0, 0., u*np.arcsinh(v/np.hypot(u, z)))
                    + np.where(v == 0, 0., v*np.arcsinh(u/np.hypot(v, z)))
                    - z*np.arctan2(u*v, z*r))
    return (corner(x+a, y+b) - corner(x-a, y+b)
            - corner(x+a, y-b) + corner(x-a, y-b))


def prism(x, y, z, a, b, c):
    """Volume integral of 1/r by div(r/|r|) = 2/|r| on the six faces."""
    def faces(u, v, h, du, dv, dh):
        return sum(d*sheet(u, v, abs(d), du, dv) for d in (dh-h, dh+h))
    return (faces(x, y, z, a, b, c) + faces(y, z, x, b, c, a)
            + faces(z, x, y, c, a, b))/2


def energy_check(matrix):
    """Reject loss of reciprocity or nonpositive energy in independent bases."""
    if not np.isfinite(matrix).all():
        raise ArithmeticError("nonfinite operator")
    norm = np.linalg.norm(matrix)
    if norm == 0 or np.linalg.norm(matrix-matrix.T) > 1e-11*norm:
        raise ArithmeticError("nonreciprocal or zero operator")
    if np.linalg.eigvalsh(matrix)[0] <= np.finfo(float).eps*len(matrix)*norm:
        raise ArithmeticError("unresolved energy mode")
