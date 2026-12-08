# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.em.ordering: the geometric nested dissection is a permutation whose separators really separate, and a factor
in it solves the same system as SuperLU's own ordering."""
import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as sla

from haslam.em import ordering as OR


def raster(L, ny, nx, extra=()):
    """An L-layer raster's conduction matrix (diagonally dominant), with extra links (a, b) between any nodes."""
    idx = np.arange(L * ny * nx).reshape(L, ny, nx)
    pairs = [(idx[:, :, :-1], idx[:, :, 1:]), (idx[:, :-1, :], idx[:, 1:, :]), (idx[:-1], idx[1:])]
    r = np.concatenate([a.ravel() for a, _ in pairs] + [np.array([a for a, _ in extra], int)])
    c = np.concatenate([b.ravel() for _, b in pairs] + [np.array([b for _, b in extra], int)])
    n = idx.size
    A = sp.coo_matrix((-np.ones(len(r)), (r, c)), shape=(n, n))
    A = A + A.T
    return (A + sp.diags(-np.asarray(A.sum(axis=1)).ravel() + 1e-3)).tocsc()


def test_a_permutation_that_numbers_separators_after_what_they_separate():
    L, ny, nx = 2, 40, 60
    A = raster(L, ny, nx)
    p = OR.nested_dissection(A, OR.grid_coords((L, ny, nx)), leaf=16)
    assert np.array_equal(np.sort(p), np.arange(A.shape[0]))
    # the last nodes are the top separator: a line of cells through every layer, splitting the longer side
    top = p[-L * ny:]
    assert len(np.unique(top % nx)) == 1 and len(np.unique(top // (ny * nx))) == L
    # removing it leaves no edge between the two halves
    i_sep = top[0] % nx
    i = np.arange(A.shape[0]) % nx
    C = A.tocoo()
    keep = (C.row != C.col) & ~np.isin(C.row, top) & ~np.isin(C.col, top)
    assert not np.any((i[C.row[keep]] < i_sep) & (i[C.col[keep]] > i_sep))


def test_long_links_and_nodes_without_position_are_honoured():
    """A link between far cells (a part lumped between distant pads) and a junction node (no position) linked to a few
    cells: the separators still separate, so the factor fills no more than its own structure allows."""
    L, ny, nx = 1, 30, 50
    n0 = L * ny * nx
    extra = [(3, n0 - 4), (100, 1200)]
    A = raster(L, ny, nx, extra)
    # one junction node joined to four cells
    J = sp.lil_matrix((n0 + 1, n0 + 1), dtype=float)
    J[:n0, :n0] = A
    for c in (310, 311, 340, 341):
        J[n0, c] = J[c, n0] = -0.5
    J[n0, n0] = 2.5
    J = J.tocsc()
    xy = np.full((n0 + 1, 2), np.nan)
    xy[:n0] = OR.grid_coords((L, ny, nx))
    p = OR.nested_dissection(J, xy, leaf=8)
    assert np.array_equal(np.sort(p), np.arange(n0 + 1))
    b = np.random.default_rng(0).standard_normal(n0 + 1)
    x = OR.OrderedLU(J, p, dict(SymmetricMode=True)).solve(b)
    assert np.allclose(J @ x, b, rtol=0, atol=1e-10 * np.abs(b).max())


def test_the_factor_solves_what_superlu_solves_on_a_layered_raster():
    """(Its fill is below MMD's only on large rasters, 1M+ nodes: the PR's evidence, too slow for a unit test.)"""
    L, ny, nx = 4, 100, 150
    A = raster(L, ny, nx)
    b = np.random.default_rng(1).standard_normal((A.shape[0], 3))
    mmd = sla.splu(A, permc_spec="MMD_AT_PLUS_A", options=dict(SymmetricMode=True))
    nd = OR.OrderedLU(A, OR.nested_dissection(A, OR.grid_coords((L, ny, nx)), leaf=1024), dict(SymmetricMode=True))
    xa, xb = nd.solve(b), mmd.solve(b)
    assert np.abs(xa - xb).max() < 1e-10 * np.abs(xb).max()
    assert nd.nnz == nd.L.nnz + nd.U.nnz


def test_complex_node_system_with_threshold_pivoting():
    """The node Schur complement is complex symmetric, factored with diagonal pivots at threshold 0.1."""
    L, ny, nx = 2, 20, 30
    A = raster(L, ny, nx).astype(complex)
    A = (A + 1j * sp.diags(np.linspace(0.1, 1.0, A.shape[0]))).tocsc()
    b = np.random.default_rng(2).standard_normal(A.shape[0]) + 0j
    opts = dict(SymmetricMode=True, DiagPivotThresh=0.1)
    x = OR.OrderedLU(A, OR.nested_dissection(A, OR.grid_coords((L, ny, nx)), leaf=8), opts).solve(b)
    y = sla.splu(A, permc_spec="MMD_AT_PLUS_A", options=opts).solve(b)
    assert np.abs(x - y).max() < 1e-10 * np.abs(y).max()


def test_fill_reads_superlus_wrapped_count():
    """scipy's SuperLU.nnz is a C int: past 2^31 it wraps negative (a 6.8M-cell network read -1706941576 for 2.59e9)."""
    class W:
        nnz = 2_588_025_720 - (1 << 32)
    assert OR.fill(W()) == 2_588_025_720
    A = raster(1, 10, 10)
    lu = sla.splu(A, permc_spec="MMD_AT_PLUS_A", options=dict(SymmetricMode=True))
    assert OR.fill(lu) == lu.L.nnz + lu.U.nnz


def test_degenerate_inputs():
    assert len(OR.nested_dissection(sp.csc_matrix((0, 0)), np.zeros((0, 2)))) == 0
    A = sp.identity(5, format="csc")
    assert sorted(OR.nested_dissection(A, np.zeros((5, 2)), leaf=1)) == list(range(5))     # all at one point
    assert sorted(OR.nested_dissection(A, np.full((5, 2), np.nan), leaf=1)) == list(range(5))
