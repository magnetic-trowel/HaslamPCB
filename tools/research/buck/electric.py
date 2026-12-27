# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Electrostatic sheet BEM for rectangular M1 electrodes. SI, infinity at zero V."""
from dataclasses import dataclass
from math import pi, isfinite
import numpy as np

from integrals import energy_check, sheet, reserve
from strips import _faces, contacts

EPS0 = 8.8541878128e-12


@dataclass(frozen=True)
class Interface:
    """Infinite half spaces meeting at z (m). Equal relative eps gives homogeneous space."""
    z: float = 0.
    below: float = 1.
    above: float = 1.

    def __post_init__(self):
        if not all(map(isfinite, (self.z, self.below, self.above))) or min(self.below, self.above) <= 0:
            raise ValueError("invalid dielectric")

    def images(self, z, source):
        a, b = z-self.z, source-self.z
        if a*b <= 0:
            yield abs(a-b), 2/(self.above+self.below)
            return
        local, other = (self.above, self.below) if a > 0 else (self.below, self.above)
        yield abs(a-b), 1/local
        if local != other:
            yield abs(a+b), (local-other)/(local+other)/local


@dataclass(frozen=True)
class Slab:
    """Two sheets on the surfaces of a dielectric slab in air."""
    bottom: float
    top: float
    eps_r: float

    def __post_init__(self):
        if (not all(map(isfinite, (self.bottom, self.top, self.eps_r)))
                or self.bottom >= self.top or not 1 <= self.eps_r <= 20):
            raise ValueError("invalid slab")

    def images(self, z, source):
        if any(h not in (self.bottom, self.top) for h in (z, source)):
            raise ValueError("slab electrodes must lie on the boundaries")
        gap = self.top-self.bottom
        gamma = (self.eps_r-1)/(self.eps_r+1)
        # Each reflection contributes gamma. At either boundary both transmitted
        # and reflected fields are summed. Omitted positive weight bounds the tail.
        if z == source:
            yield 0., 1-gamma
        index = 2 if z == source else 1
        while gamma**(index-1) > 1e-11:
            yield index*gap, (1-gamma**2)*gamma**(index-1)
            index += 2


def _cells(length, count):
    edges = -length*.5*np.cos(np.linspace(0, pi, count+1))
    return (edges[:-1]+edges[1:])/2, np.diff(edges)/2


def _panels(strip, nx, ny):
    x, a = _cells(strip.length, nx)
    y, b = _cells(strip.width, ny)
    u = strip.axis
    v = np.array([-u[1], u[0]])
    points = (_faces(strip).mean(axis=0) + np.repeat(x, ny)[:, None]*u
              + np.tile(y, nx)[:, None]*v)
    return points, np.repeat(a, ny), np.tile(b, nx), u, v


def workspace(n):
    """Conservative dense matrix, solve, diagnostics and tiled integration bytes."""
    return 512*1024 + 160*n*n + 512*min(32768, n*n) + 1024*n


@dataclass(frozen=True)
class Solution:
    names: tuple
    shape: tuple
    maxwell: np.ndarray
    panel_charge: np.ndarray
    residual: float
    reciprocity: float

    def floating_F(self, i, j):
        """One coulomb enters i, one leaves j. Other electrodes float at zero charge."""
        if i == j:
            raise ValueError("distinct terminals required")
        q = np.zeros(len(self.names))
        q[i], q[j] = 1, -1
        return 1/(q @ np.linalg.solve(self.maxwell, q))


def solve(stack, strips, shape, *, grant, medium=Interface()):
    """One constant charge per panel, collocated at panel centres.

    Net names group ideal equipotentials. Each column excites one net at
    1 V with all others grounded. Retain unsymmetrized reciprocity error.
    """
    nx, ny = shape
    if any(type(k) is not int or k < 1 for k in shape):
        raise ValueError("positive integer panel dimensions required")
    count = nx*ny
    n = count*len(strips)
    reserve(grant, workspace(n))
    contacts(stack, strips)
    names = tuple(dict.fromkeys(s.net for s in strips))
    panels = [_panels(s, nx, ny) for s in strips]
    P = np.empty((n, n))
    excite = np.zeros((n, len(names)))
    chunk = max(1, 32768//count)
    for j, s in enumerate(strips):
        cols = slice(j*count, (j+1)*count)
        excite[cols, names.index(s.net)] = 1.
        source, a, b, u, v = panels[j]
        for i, target in enumerate(strips):
            heights = stack.z[target.layer], stack.z[s.layer]
            for k in range(0, count, chunk):
                points = panels[i][0][k:k+chunk]
                delta = points[:, None, :] - source
                x, y = delta @ u, delta @ v
                values = sum(coef*sheet(x, y, z, a, b) for z, coef in medium.images(*heights))
                row = i*count+k
                P[row:row+len(points), cols] = values/(16*pi*EPS0*a*b)
    charge = np.linalg.solve(P, excite)
    C = excite.T @ charge
    residual = np.max(abs(P @ charge-excite))
    reciprocity = np.linalg.norm(C-C.T)/np.linalg.norm(C)
    if not np.isfinite(residual) or residual > 1e-9:
        raise ArithmeticError("charge solve residual too large")
    symmetric = (C+C.T)/2
    energy_check(symmetric)
    return Solution(names, shape, symmetric, charge, float(residual), float(reciprocity))


def refine(stack, strips, shapes, *, grant, medium=Interface(), rtol=.005, floor_F=1e-18):
    """Require two successive stable changes, including weak mutual entries."""
    if not 0 < rtol < 1 or not isfinite(floor_F) or floor_F <= 0:
        raise ValueError("invalid tolerance")
    history, previous, passes = [], None, 0
    for shape in shapes:
        if previous is not None and (any(a < b for a, b in zip(shape, previous.shape))
                                     or tuple(shape) == tuple(previous.shape)):
            raise ValueError("refinement must increase panel count")
        result = solve(stack, strips, shape, grant=grant, medium=medium)
        C = result.maxwell
        error = None
        if previous is not None:
            error = float(np.max(abs(C-previous.maxwell)/(floor_F+rtol*abs(C))))
            passes = passes+1 if error <= 1 and result.reciprocity <= rtol else 0
        history.append((shape, error, result.reciprocity))
        if passes >= 2:
            return result, history
        previous = result
    raise ArithmeticError(f"capacitance unresolved: {history}")
