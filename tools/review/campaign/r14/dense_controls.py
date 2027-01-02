# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent controls for layered thermal PCG. No design files or network.

From the repository root with the review dependencies installed, run

    export PYTHONPATH=haslam/src
    export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
    python tools/review/campaign/r14/dense_controls.py --extended

Omit --extended for a small check. Each solve is checked against a closed
form or the direct solution of the identical matrix and load. These checks
exercise linear algebra only. They do not grade a layout or test grid accuracy.
"""
import argparse
from types import SimpleNamespace

import numpy as np
from scipy import sparse
from scipy.sparse.linalg import spsolve

from haslam.review.heat_layered import Layered


def links(size, a, b, g):
    """Add one conservative conductance per edge."""
    rows = np.repeat(np.arange(len(a)), 2)
    cols = np.column_stack((a, b)).ravel()
    d = sparse.coo_matrix((np.tile([1., -1.], len(a)), (rows, cols)),
                          shape=(len(a), size)).tocsc()
    return (d.T @ sparse.diags(g) @ d).tocsc()


def slab(nx, ny, levels, rng=None):
    n = nx * ny
    ids = np.arange(n * levels).reshape(levels, ny, nx)
    a = np.r_[ids[:, :, :-1].ravel(), ids[:, :-1].ravel(), ids[:-1].ravel()]
    b = np.r_[ids[:, :, 1:].ravel(), ids[:, 1:].ravel(), ids[1:].ravel()]
    g = np.where(b-a == n, 1.e-4, 8.e-4)
    film = np.zeros((levels, n))
    film[[0, -1]] = 1.e-6
    if rng is not None:
        g *= np.where(rng.uniform(size=len(a)) < .17, 55, 1)
        g[np.flatnonzero(b-a == n)[::29]] = .027
        g *= rng.uniform(.5, 1.5, len(g))
        film[[0, -1]] = rng.uniform(1.2e-7, 2.e-6, (2, n))
    matrix = links(ids.size, a, b, g) + sparse.diags(film.ravel(), format="csc")
    return SimpleNamespace(matrix=matrix, sink=film, n=n, layers=tuple(range(levels)))


def analytic(levels):
    # Uniform top-face injection q. Each column has equal exterior film h
    # and vertical links g. Bottom heat f leaves temperature f/h, each
    # layer above adds f/g, and the top film rejects q-f.
    mesh = slab(8, 5, levels)
    h, g, q = 1.e-6, 1.e-4, 1.e-5
    f = q / (2 + (levels-1)*h/g)
    expected = np.repeat(f/h + np.arange(levels-1, -1, -1)*f/g, mesh.n)
    rhs = np.zeros(mesh.sink.size)
    rhs[:mesh.n] = q
    actual = Layered(mesh).solve(rhs)
    np.testing.assert_allclose(actual, expected, atol=1.e-7, rtol=0)
    print(f"{levels} layers, analytic max error {np.max(abs(actual-expected)):.3g} K")


def compare(nx, ny, levels, rng):
    m = slab(nx, ny, levels, rng)
    size = m.sink.size
    original = m.matrix.copy()
    pc = Layered(m)
    u, v = rng.normal(size=size), rng.normal(size=size)
    y = pc.apply(u)
    np.testing.assert_allclose(u @ pc.apply(v), v @ y, rtol=1.e-10, atol=1.e-9)
    if not u @ y > 0:
        raise AssertionError("nonpositive preconditioner")
    with np.testing.assert_raises(ValueError):
        pc.solve(np.zeros((size, 1)))
    top = np.unique(np.r_[np.arange(0, m.n, 193), m.n//2])
    bottom = top + (levels-1)*m.n
    core = links(size, top, bottom, np.full(len(top), .041))
    power = np.zeros(size)
    power[top], power[-1] = .076/len(top), .014
    transfer = np.zeros(size)
    transfer[top], transfer[bottom] = -power[top], power[top]
    for label, matrix in (("plated", m.matrix), ("core", m.matrix+core)):
        # Keep the plated preconditioner. Recompute every residual and
        # direct reference on the actual matrix, including solid links.
        fields, errors = [], []
        for rhs in (power, transfer, power+transfer):
            x = pc.solve(rhs, matrix=None if matrix is m.matrix else matrix)
            exact = spsolve(matrix, rhs)
            np.testing.assert_allclose(x, exact, atol=1.e-6, rtol=1.e-8)
            np.testing.assert_allclose(m.sink.ravel() @ x, rhs.sum(), atol=1.e-8, rtol=0)
            if np.linalg.norm(matrix @ x-rhs) > 1.e-6*np.linalg.norm(rhs):
                raise AssertionError("true residual")
            errors.append(np.max(abs(x-exact)))
            fields.append(x)
        mounted, delta, opposite = fields
        np.testing.assert_allclose(mounted+delta, opposite, atol=1.e-6, rtol=1.e-8)
        print(f"{size} DOF, {label}, direct max error {max(errors):.3g} K, "
              f"superposition {np.max(abs(mounted+delta-opposite)):.3g} K")
    if (original-m.matrix).nnz:
        raise AssertionError("original operator changed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--extended", action="store_true", help="include 9,408 and 23,048 DOF")
    args = parser.parse_args()
    for level_count in (2, 4):
        analytic(level_count)
    cases = [(7, 6, 2), (11, 15, 4)]
    if args.extended:
        cases += [(56, 42, 4), (86, 67, 4)]
    generator = np.random.default_rng(297)
    for case in cases:
        compare(*case, generator)
