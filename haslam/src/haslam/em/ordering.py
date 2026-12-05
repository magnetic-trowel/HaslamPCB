# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A fill-reducing ordering of a sparse system on the raster from its cells' positions, and an LU factor in it.

haslam.em.thermal's conduction network lives on the raster: every unknown is a cell (layer, j, i), plus a junction
node per dissipating part. Nested dissection (George 1973) splits such a graph by a line of cells through every layer
into two halves that share no edge, orders each half first (recursively) and the line last. Inside domains of LEAF
nodes SuperLU's minimum degree (MMD_AT_PLUS_A) orders as before: it fills less than dissection on small pieces, while
the top separators keep the large raster from filling as minimum degree alone lets it (ND_LAYERS in thermal.py says
where that pays: four layers and more; see the measurements there).

    split        each domain at the median of its nodes' coordinate along its bounding box's longer side; the layers
                 are never split (a plane of cells per separator would cost far more than a line through every layer)
    separator    the domain's edges that cross the cut decide it: the nodes on the side with fewer of their ends, so
                 every edge of the matrix (a part lumped between distant pads, a relief spoke, a junction's links, the
                 preconditioner's patch couplings) is honoured, not only the raster's neighbours
    no position  a node without coordinates (a part's internal node, a junction) takes its neighbours' mean; one
                 with no placed neighbour is numbered last, with the top separator
    leaves       domains of LEAF nodes or fewer are not split further; their nodes are ordered by SuperLU's minimum
                 degree on the leaves' own graph (no edge joins two leaves)

The permutation only reorders the elimination: the factor solves the same system, its result differs by rounding.
`OrderedLU` is SuperLU's factor of P A P^T in the natural order (the symmetric ordering is the given one; SuperLU
still post-orders the elimination tree), with the same `.solve`, `.L`, `.U`, `.shape` and `.nnz` as a SuperLU object.
"""
from __future__ import annotations

import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as sla

LEAF = 16384            # nodes of a domain not split further (4 x 1086 x 1576 cells: fill 2.60e9 at 4096, 2.59e9 at 16384,
                        # 2.58e9 at 65536, 2.84e9 with no minimum degree in leaves of 64; MMD_AT_PLUS_A alone 3.38e9)
MAX_LEVEL = 38          # 3^39 < 2^63: the sort key's base-3 digits


def nested_dissection(A, xy, leaf=LEAF):
    """A permutation (int64, new position -> old index) of A's rows and columns that numbers each separator after
    the two halves it separates. A: square sparse matrix (its structure, symmetrised, is the graph). xy: (n, 2) node
    coordinates (any unit; NaN: none)."""
    n = A.shape[0]
    if n == 0:
        return np.zeros(0, np.int64)
    C = sp.coo_matrix(A)
    u, v = C.row.astype(np.int64), C.col.astype(np.int64)
    k = u != v
    u, v = u[k], v[k]
    a, b = np.minimum(u, v), np.maximum(u, v)
    e = np.unique(a * n + b)
    eu, ev = e // n, e % n
    eu0, ev0 = eu, ev
    xy = np.array(xy, float, copy=True).reshape(n, 2)
    miss = np.isnan(xy).any(axis=1)
    if miss.any():
        # a node without position sits at its placed neighbours' mean
        has = ~miss
        G = sp.coo_matrix((np.ones(2 * len(eu)), (np.r_[eu, ev], np.r_[ev, eu])), shape=(n, n)).tocsr()
        cnt = G @ has.astype(float)
        sx = G @ np.where(has, xy[:, 0], 0.0)
        sy = G @ np.where(has, xy[:, 1], 0.0)
        fill = miss & (cnt > 0)
        xy[fill, 0] = sx[fill] / cnt[fill]
        xy[fill, 1] = sy[fill] / cnt[fill]
        miss = miss & ~fill
    key = np.zeros(n, np.int64)          # base-3 digits of the node's path: 0, 1 the half taken, 2 its separator
    stop = np.zeros(n, np.int64)         # the level at which the node's digits end
    dom = np.zeros(n, np.int64)          # the node's domain at the current level (-1: numbered)
    inleaf = np.zeros(n, bool)           # in a leaf (ordered by minimum degree), not a separator
    dom[miss] = -1
    key[miss] = 2                        # no position, no placed neighbour: with the top separator
    stop[miss] = 1
    for lvl in range(MAX_LEVEL):
        act = np.nonzero(dom >= 0)[0]
        if not len(act):
            break
        nd = int(dom[act].max()) + 1
        size = np.bincount(dom[act], minlength=nd)
        split = size > leaf
        if lvl == MAX_LEVEL - 1:
            split[:] = False
        go = split[dom[act]]
        fin = act[~go]                    # leaves: their digits end here
        stop[fin] = lvl
        inleaf[fin] = True
        dom[fin] = -1
        act = act[go]
        if not len(act):
            break
        d = dom[act]
        size = np.bincount(d, minlength=nd)
        x, y = xy[act, 0], xy[act, 1]
        big = np.inf
        lo_x = np.full(nd, big)
        hi_x = np.full(nd, -big)
        lo_y = np.full(nd, big)
        hi_y = np.full(nd, -big)
        np.minimum.at(lo_x, d, x), np.maximum.at(hi_x, d, x)
        np.minimum.at(lo_y, d, y), np.maximum.at(hi_y, d, y)
        along_x = (hi_x - lo_x) >= (hi_y - lo_y)
        c = np.where(along_x[d], x, y)
        lo = np.where(along_x, lo_x, lo_y)
        span = np.where(along_x, hi_x - lo_x, hi_y - lo_y)
        # the median per domain: one sort of (domain, coordinate scaled into [0, 1))
        cs = (c - lo[d]) / np.where(span[d] > 0, span[d], 1.0) * 0.5
        order = np.argsort(d + cs, kind="stable")
        start = np.r_[0, np.cumsum(size)][:-1]
        mid = act[order[start[d[order]] + size[d[order]] // 2]]
        cut = np.full(nd, np.nan)
        dm = dom[mid]
        cut[dm] = np.where(along_x[dm], xy[mid, 0], xy[mid, 1])
        side = (c >= cut[d]).astype(np.int64)
        # a domain whose coordinate cannot split it (every node at the cut): by rank instead
        s1 = np.bincount(d, weights=side, minlength=nd)
        flat = (s1 == 0) | (s1 == size)
        if flat[d].any():
            rank = np.empty(len(act), np.int64)
            rank[order] = np.arange(len(act)) - start[d[order]]
            side = np.where(flat[d], (rank >= size[d] // 2).astype(np.int64), side)
        sd = np.full(n, -1, np.int64)
        sd[act] = side
        # the domain's edges across the cut: the side with fewer ends is its separator
        live = (dom[eu] >= 0) & (dom[eu] == dom[ev])
        eu, ev = eu[live], ev[live]
        cross = sd[eu] != sd[ev]
        cu, cv = eu[cross], ev[cross]
        ends = np.unique(np.r_[cu, cv])
        n_end = np.zeros((nd, 2))
        np.add.at(n_end, (dom[ends], sd[ends]), 1.0)
        sep_side = (n_end[:, 1] < n_end[:, 0]).astype(np.int64)
        sep = ends[sd[ends] == sep_side[dom[ends]]]
        key[act] = key[act] * 3 + side
        stop[act] = lvl + 1
        key[sep] = key[sep] - sd[sep] + 2
        dom[act] = dom[act] * 2 + side
        dom[sep] = -1
        eu, ev = eu[~cross], ev[~cross]
        # renumber the domains densely
        act = np.nonzero(dom >= 0)[0]
        if len(act):
            _, dom[act] = np.unique(dom[act], return_inverse=True)
    depth = int(stop.max())
    full = key * (3 ** (depth - stop))
    return np.lexsort((_leaf_rank(n, eu0, ev0, inleaf), full)).astype(np.int64)


def _leaf_rank(n, eu, ev, inleaf):
    """Each node's rank in a minimum-degree ordering of the leaves (SuperLU's MMD_AT_PLUS_A on the graph of the
    leaves' own nodes: no edge joins two leaves, so it orders each leaf on its own); separators keep their index."""
    rank = np.arange(n, dtype=np.int64)
    idx = np.nonzero(inleaf)[0]
    if len(idx) < 2:
        return rank
    loc = -np.ones(n, np.int64)
    loc[idx] = np.arange(len(idx))
    k = inleaf[eu] & inleaf[ev]
    a, b = loc[eu[k]], loc[ev[k]]
    m = len(idx)
    deg = np.bincount(np.r_[a, b], minlength=m).astype(float)
    # a diagonally dominant matrix of the leaves' structure: only its ordering is used
    G = sp.csc_matrix((np.r_[-np.ones(2 * len(a)), deg + 1.0], (np.r_[a, b, np.arange(m)], np.r_[b, a, np.arange(m)])),
                      shape=(m, m))
    # SuperLU computes the ordering before it factors; an incomplete factor that drops nearly everything returns the
    # same perm_c at a fraction of a full factor's time and memory
    pc = sla.spilu(G, permc_spec="MMD_AT_PLUS_A", drop_tol=0.5, fill_factor=1,
                   options=dict(SymmetricMode=True)).perm_c
    rank[idx] = pc
    return rank


def fill(lu):
    """L.nnz + U.nnz of a SuperLU factor (or OrderedLU) without building L and U (each a CSC copy of its half of the
    factor: 20 GB on a 6.8M-cell thermal network). scipy reports the sum as a C int, which wraps past 2^31; SuperLU's
    int indices keep L and U each under 2^31 nonzeros, so the sum is below 2^32 and exact modulo 2^32."""
    return int(lu.nnz) % (1 << 32)


def grid_coords(shape):
    """(n, 2) coordinates (i, j) of the cells of an (L, ny, nx) raster in C order: every layer's cell at the same
    place shares them."""
    L, ny, nx = shape
    jj, ii = np.meshgrid(np.arange(ny, dtype=float), np.arange(nx, dtype=float), indexing="ij")
    return np.tile(np.stack([ii.ravel(), jj.ravel()], axis=1), (L, 1))


def permute(A, perm):
    """P A P^T as CSC (perm: new position -> old index)."""
    inv = np.empty_like(perm)
    inv[perm] = np.arange(len(perm))
    C = sp.coo_matrix(A)
    return sp.csc_matrix((C.data, (inv[C.row], inv[C.col])), shape=A.shape)


class OrderedLU:
    """SuperLU's factor of A in a given symmetric ordering perm: P A P^T factored with permc_spec NATURAL. `solve`,
    `L`, `U` (of the permuted matrix, built on access), `shape` and `nnz` (L.nnz + U.nnz) as a SuperLU object's."""

    def __init__(self, A, perm, options=None):
        self.perm = np.asarray(perm, np.int64)
        Ap = permute(A, self.perm)
        self.lu = sla.splu(Ap, permc_spec="NATURAL", options=dict(options or {}))
        del Ap
        self.shape = A.shape
        self.nnz = fill(self.lu)            # L.nnz + U.nnz, without building them

    @property
    def L(self):
        """The permuted matrix's L as a new CSC matrix (as large as the factor: built on each access)."""
        return self.lu.L

    @property
    def U(self):
        return self.lu.U

    def solve(self, b):
        b = np.asarray(b)
        y = self.lu.solve(np.ascontiguousarray(b[self.perm]))
        x = np.empty_like(y)
        x[self.perm] = y
        return x
